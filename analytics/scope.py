"""Shared scope of the analytics site: food and drinks from supermarkets only.

One constant (NON_FOOD_TOP) and one function (prune) decide what the builders drop.
Every JSON builder calls `ensure_food_only()` first, so a rebuild cannot miss a place.
`use_fixed_categ(db)` makes the corrected category (build_l3.py --categ) available as view `pdim_fix`.
"""
import logging
import sqlite3

log = logging.getLogger("scope")
NON_FOOD_TOP = ("MASTI, MANUSI, DEZINFECTANTI",)     # source top categories that are not food

# tables keyed by product_id / by categ_id
PID_TABLES = ["net_day", "pn_attr", "prod_now", "promo_cand", "postings", "products_attr",
              "products_dim", "prod_net_cv", "off_match"]
GEO_TABLES = ["a_obs", "a_state", "first_seen"]
CID_TABLES = ["chg_agg", "expo", "promo_agg"]


def non_food_categs(db):
    """categ ids of the non-food top categories and of all their children."""
    par = dict(db.execute("SELECT categ_id, parent_id FROM categories_dim"))
    nm = dict(db.execute("SELECT categ_id, name FROM categories_dim"))
    bad = {c for c, n in nm.items() if n in NON_FOOD_TOP and par.get(c) == 1}
    while True:
        more = {c for c, p in par.items() if p in bad} - bad
        if not more:
            return bad
        bad |= more


def prune(path):
    """Delete the non-food rows from data/analytics.db. Idempotent. Returns the number of products dropped."""
    db = sqlite3.connect(path)
    try:
        bad = non_food_categs(db)
        if not bad:
            return 0
        ids = ",".join(str(c) for c in bad)
        db.execute(f"CREATE TEMP TABLE _nf AS SELECT product_id FROM products_dim WHERE categ_id IN ({ids})")
        n = db.execute("SELECT COUNT(*) FROM _nf").fetchone()[0]
        db.execute("CREATE INDEX temp._nf_i ON _nf(product_id)")
        for t in PID_TABLES:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone():
                log.info("scope: %s -%d rows", t, db.execute(f"DELETE FROM {t} WHERE product_id IN (SELECT product_id FROM _nf)").rowcount)
        for t in CID_TABLES:
            db.execute(f"DELETE FROM {t} WHERE categ_id IN ({ids})")
        db.execute(f"DELETE FROM categories_dim WHERE categ_id IN ({ids})")
        db.commit()
        return n
    finally:
        db.close()


def prune_geo(geo_path, analytics_path):
    """Delete the geo rows of products that are not in the (pruned) analytics.db."""
    db = sqlite3.connect(geo_path)
    try:
        db.execute("ATTACH ? AS a", (analytics_path,))
        tot = 0
        for t in GEO_TABLES:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone():
                tot += db.execute(f"DELETE FROM {t} WHERE product_id NOT IN (SELECT product_id FROM a.products_dim)").rowcount
        db.commit()
        return tot
    finally:
        db.close()


def ensure_food_only(analytics_path):
    n = prune(analytics_path)
    if n:
        log.info("scope: dropped %d non-food products from %s", n, analytics_path)
    return n


def use_fixed_categ(db):
    """TEMP VIEW pdim_fix(product_id, name, categ_id): the corrected category when a rule moved the product.
    Builders read categories from pdim_fix, never from products_dim. The source category stays in products_dim."""
    has = db.execute("SELECT 1 FROM pragma_table_info('products_attr') WHERE name='categ_fixed'").fetchone()
    cat = "COALESCE(a.categ_fixed, d.categ_id)" if has else "d.categ_id"
    join = "LEFT JOIN products_attr a USING(product_id)" if has else ""
    db.execute(f"CREATE TEMP VIEW IF NOT EXISTS pdim_fix AS SELECT d.product_id, d.name, {cat} AS categ_id FROM products_dim d {join}")
