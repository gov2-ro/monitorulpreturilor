#!/usr/bin/env python3
"""Level 3 data: pack size + unit price attributes, brands, private label (phase 1); OFF match (phase 4).

Brief: docs/briefs/2026-12-06-analytics-level3.md. Method: docs/analytics-methods.md, section "Level 3".
Writes tables into data/analytics.db (build_panel.py recreates that file, so run this after it).

Stages:
  scan    one sequential pass over source `prices_current` (rowid order, USB-friendly) -> pn_attr
          (modal brand, unit, network category per product x network).
  attr    local only: parse the pack size from the name -> products_attr (see parse_pack).
  categ   local only: correct wrong source categories by name rules -> products_attr.categ_fixed (run after attr).
Only stdlib. Use --debug for verbose logging.
"""
import argparse
import logging
import os
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
log = logging.getLogger("l3")
DB = os.path.join(ROOT, "data", "analytics.db")


# ------------------------------------------------------------------ pack size parser
NUM = r"(\d+(?:[.,]\d+)?)"
UNIT = r"(kg|kilograme?|grame?|gr|g|mililitri|ml|cl|dl|litri|litru|lt|l|bucati|bucata|buc|bc|pcs|ou[aă])"
NB = r"(?<!\d)(?<!\d[.,])"            # the number does not continue a longer number
Q = re.compile(NB + NUM + r"\s*" + UNIT + r"(?![a-zăîșțâ])", re.I)
Q2 = re.compile(NB + NUM + r"(kg|gr|g|ml|cl)(?=[a-zăîșțâ])(?!ratis)", re.I)      # "400gbest": unit glued to a word
MP1 = re.compile(NB + r"(\d+)\s*[x*]\s*" + NUM + r"\s*" + UNIT + r"(?![a-zăîșțâ])", re.I)   # 6x0.5l
PLUS = re.compile(NB + NUM + r"\s*(kg|gr|g|ml|cl|l)\s*\+\s*" + NUM + r"\s*(kg|gr|g|ml|cl|l)(?![a-zăîșțâ])", re.I)   # 1000g+200g
MP2 = re.compile(NB + NUM + r"\s*" + UNIT + r"\s*[x*]\s*(\d+)(?!\d)", re.I)                  # 500ml x 6
LOOSE = re.compile(r"(\bvrac\b|\bla kg\b|\bkg\.?$|\bkilogram\b$)", re.I)
BASE = {"kg": ("kg", 1), "kilogram": ("kg", 1), "kilograme": ("kg", 1), "g": ("kg", .001), "gr": ("kg", .001),
        "grame": ("kg", .001), "ml": ("l", .001), "mililitri": ("l", .001), "cl": ("l", .01), "dl": ("l", .1),
        "l": ("l", 1), "lt": ("l", 1), "litri": ("l", 1), "litru": ("l", 1)}
COUNT = {"buc", "bucati", "bucata", "bc", "pcs", "oua", "ouă"}
MAX_QTY = {"kg": 25, "l": 25, "buc": 200}     # above this the size is a caliber, a code or a typo


def _f(x):
    return float(x.replace(",", "."))


def parse_pack(name):
    """name -> (qty in kg / l / pieces, unit_base, n_pack, rule) or None."""
    m = MP1.search(name)
    if m and 1 < int(m[1]) <= 100 and m[3].lower() in BASE:
        b = BASE[m[3].lower()]
        return round(int(m[1]) * _f(m[2]) * b[1], 5), b[0], int(m[1]), "multipack"
    m = MP2.search(name)
    if m and 1 < int(m[3]) <= 100 and m[2].lower() in BASE:
        b = BASE[m[2].lower()]
        return round(int(m[3]) * _f(m[1]) * b[1], 5), b[0], int(m[3]), "multipack_post"
    m = PLUS.search(name)
    if m and BASE[m[2].lower()][0] == BASE[m[4].lower()][0]:
        b = BASE[m[2].lower()]
        return round(_f(m[1]) * b[1] + _f(m[3]) * BASE[m[4].lower()][1], 5), b[0], 1, "size_plus"
    sz, ct = [], []
    for pat in (Q, Q2):
        for m in pat.finditer(name):
            u, q = m[2].lower(), _f(m[1])
            if q <= 0:
                continue
            if u in BASE:
                sz.append((round(q * BASE[u][1], 5), BASE[u][0]))
            elif u in COUNT:
                ct.append((q, "buc"))
    sz = [c for c in sz if c[0] <= MAX_QTY[c[1]]]
    if sz:
        return sz[-1][0], sz[-1][1], 1, "size" if len({c for c in sz}) == 1 else "size_multi"   # the last size is usually the pack
    ct = [c for c in ct if c[0] <= MAX_QTY["buc"]]
    if ct:
        return ct[-1][0], "buc", 1, "count"
    if LOOSE.search(name):
        return 1.0, "kg", 1, "loose_name"
    return None


def run_scan(src_path, db, limit=None):
    src = sqlite3.connect(f"file:{src_path}?immutable=1", uri=True)
    snet = {r[0]: r[1] for r in src.execute("SELECT id, network_id FROM stores")}
    acc = {}  # (pid, net) -> [Counter brand, Counter unit, Counter categ]
    t0, n = time.time(), 0
    q = "SELECT product_id, store_id, brand, unit, retail_categ_name FROM prices_current"
    if limit:
        q += f" LIMIT {int(limit)}"
    for pid, sid, br, un, rc in src.execute(q):
        net = snet.get(sid)
        if net is None:
            continue
        a = acc.get((pid, net))
        if a is None:
            a = acc[(pid, net)] = (Counter(), Counter(), Counter())
        a[0][br or ""] += 1
        a[1][un or ""] += 1
        a[2][rc or ""] += 1
        n += 1
        if n % 2_000_000 == 0:
            log.info("  scan %d rows, %d keys, %.0fs", n, len(acc), time.time() - t0)
    db.executescript("DROP TABLE IF EXISTS pn_attr; CREATE TABLE pn_attr(product_id INT, network_id TEXT, brand TEXT,"
                     " unit TEXT, retail_categ TEXT, n_rows INT, PRIMARY KEY(product_id, network_id)) WITHOUT ROWID;")
    db.executemany("INSERT INTO pn_attr VALUES(?,?,?,?,?,?)",
                   [(p, nt, a[0].most_common(1)[0][0], a[1].most_common(1)[0][0], a[2].most_common(1)[0][0], sum(a[0].values()))
                    for (p, nt), a in acc.items()])
    db.commit()
    log.info("scan: %d rows, %d product-network keys, %.0fs", n, len(acc), time.time() - t0)


# ------------------------------------------------------------------ postings pass: what is on the shelf now, promotions
LIVE_DAYS = 4        # a store-product is live if its last posting reaches the last 4 days (as in build_json_l2)
SAMPLES = [7, 14, 21, 28, 35]   # sample days before the last day: the 30-day regular baseline
PROMO_MAX_DAYS = 60  # a promo posting older than this is not a current promotion
DROP_MAX_DAYS = 30   # an unflagged drop counts for 30 days after it started
DROP_MIN = 0.10      # a drop counts from 10 % below the baseline


def _reg_at(pl, d):
    """Regular (non-promo) price live on day d in one store: the live posting, or the last regular one before a promo."""
    cur = None
    for sd, ed, pr, pm in pl:
        if sd > d:
            break
        if not pm:
            cur = pr
        if d < ed:
            return cur
    return None


def median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def run_posts(db, limit=None):
    import networks as nets
    t0 = time.time()
    last = db.execute("SELECT MAX(end_day) FROM postings").fetchone()[0] - 1
    snet = {s: n for s, n in db.execute("SELECT store_id, network_id FROM stores_dim")}
    b2b = {s for s, n in snet.items() if nets.is_b2b(n)}
    db.executescript("DROP TABLE IF EXISTS prod_now; DROP TABLE IF EXISTS promo_cand;"
                     "CREATE TABLE prod_now(product_id INT, network_id TEXT, n_live INT, n_promo INT, p_reg REAL, p_promo REAL,"
                     " p_min REAL, PRIMARY KEY(product_id, network_id)) WITHOUT ROWID;"
                     "CREATE TABLE promo_cand(product_id INT, network_id TEXT, price REAL, base REAL, n_stores INT, flagged INT,"
                     " hist_ok INT, PRIMARY KEY(product_id, network_id)) WITHOUT ROWID;")
    now_rows, cand_rows = [], []
    nprod = 0

    def flush(pid, srows):
        by = {}
        for sid, pl in srows.items():
            net = snet.get(sid)
            if net is None or sid in b2b or pl[-1][1] <= last - LIVE_DAYS:
                continue
            by.setdefault(net, []).append(pl)
        for net, pls in by.items():
            reg = [pl[-1][2] for pl in pls if not pl[-1][3]]
            pro = [pl[-1][2] for pl in pls if pl[-1][3]]
            now_rows.append((pid, net, len(pls), len(pro), median(reg) if reg else None, median(pro) if pro else None,
                             min(pl[-1][2] for pl in pls)))
            # candidates: a live promo posting, or a regular price 10 % below the last regular price before it
            cs = []
            for pl in pls:
                sd, ed, pr, pm = pl[-1]
                if pm:
                    if last - sd <= PROMO_MAX_DAYS:      # an older promo flag is a zombie (same rule as build_panel)
                        cs.append((pr, 1))
                elif len(pl) > 1 and last - sd <= DROP_MAX_DAYS:
                    pv = next((q[2] for q in reversed(pl[:-1]) if not q[3]), None)
                    if pv and pr <= (1 - DROP_MIN) * pv:
                        cs.append((pr, 0))
            if not cs:
                continue
            samp = []
            for k in SAMPLES:
                v = [x for x in (_reg_at(pl, last - k) for pl in pls) if x is not None]
                if len(v) >= max(1, len(pls) // 2):
                    samp.append(median(v))
            if len(samp) < 3:
                continue
            hist_ok = int(any(not q[3] and q[0] <= last - 49 for pl in pls for q in pl))
            cand_rows.append((pid, net, median([c[0] for c in cs]), median(samp), len(cs), int(sum(c[1] for c in cs) * 2 >= len(cs)), hist_ok))

    cur, srows = None, {}
    for pid, sid, sd, ed, pr, pm in db.execute("SELECT product_id, store_id, start_day, end_day, price, promo_flag FROM postings"):
        if pid != cur:
            if cur is not None:
                flush(cur, srows)
                nprod += 1
                if nprod % 20000 == 0:
                    log.info("  posts: %d products, %d now rows, %d candidates, %.0fs", nprod, len(now_rows), len(cand_rows), time.time() - t0)
                if limit and nprod >= limit:
                    cur = None
                    break
            cur, srows = pid, {}
        srows.setdefault(sid, []).append((sd, ed, pr, pm))
    if cur is not None:
        flush(cur, srows)
    db.executemany("INSERT INTO prod_now VALUES(?,?,?,?,?,?,?)", now_rows)
    db.executemany("INSERT INTO promo_cand VALUES(?,?,?,?,?,?,?)", cand_rows)
    db.execute("INSERT OR REPLACE INTO build_meta VALUES('l3_last_day', ?)", (str(last),))
    db.commit()
    log.info("posts: %d products, %d now rows, %d promo candidates, %.0fs", nprod, len(now_rows), len(cand_rows), time.time() - t0)


# ------------------------------------------------------------------ attributes: pack, brand, private label, ambiguity
JUNK_BRAND = {"", "NONE", "-", "N/A", "KEINE MARKENNR VORHANDEN", "KEINE MARKE", "PIECES"}
# Private-label brands, per owner group. Hand-reviewed from the brand x network table (brands sold in one group only,
# >= 40 product-network rows). Carrefour and Cora share labels (same owner, 2026). Auchan and Penny give no brand in the API:
# they are found by a word in the product name.
PL = {
    "Kaufland": (r"^K-|^KLC$", None),
    "Carrefour+Cora": (r"^(CRF|MN\+?($| )|SIMPL$|RDF$|DVPR|CARREFOUR)", None),
    "Mega": (r"^(MEGA|GUSTURI ROMANESTI)", None),
    "Profi": (r"^(PROXI|GRADINA BUNICII|PROFI)$", None),
    "Lidl": (r"^(PILOS|MILBONA|FRESHONA|CHEF SELECT|DELUXE|SOLEVITA|TASTINO|SONDEY|KANIA|PIKOK|GELATELLI|SNACK DAY|CAMARA NOASTRA|CIEN|DULANO|ALESTO|W5|VITASIA|BELBAKE)$", None),
    "Auchan": (None, r"\b(auchan|pouce)\b"),
    "Penny": (None, r"\bpenny\b"),
}
PL_RE = {g: (re.compile(b) if b else None, re.compile(n, re.I) if n else None) for g, (b, n) in PL.items()}


def bkey(b):
    import unicodedata
    return re.sub(r"[^A-Z0-9]", "", unicodedata.normalize("NFD", b.upper()))


def unit_class(u):
    u = (u or "").upper().strip()
    if u in ("KG", "K", "KILOGRAM", "KILOGRAME"):
        return "kg"
    if u in ("L", "LITRU", "LITRI", "LT"):
        return "l"
    return "buc" if u in ("BUC", "PCS", "BUCATI", "BU", "BUCATA", "BC", "PIECES") else "x"


def run_attr(db):
    import random
    t0 = time.time()
    prods = db.execute("SELECT product_id, name, categ_id, categ_name, n_networks, n_stores FROM products_dim").fetchall()
    per = defaultdict(list)        # pid -> [(net, brand, unit, categ, n_rows)]
    for pid, net, br, un, rc, n in db.execute("SELECT product_id, network_id, brand, unit, retail_categ, n_rows FROM pn_attr"):
        per[pid].append((net, br, un, rc, n))
    # brand: one vote per network; the most voted key wins; the display form is the most frequent raw spelling
    brand, vocab, raw_n = {}, Counter(), defaultdict(Counter)
    for pid, rows in per.items():
        votes = Counter()
        for net, br, un, rc, n in rows:
            b = (br or "").strip()
            if b.upper() in JUNK_BRAND or b.startswith("("):
                continue
            k = bkey(b)
            if k:
                votes[k] += 1 + n / 1e9
                raw_n[k][b] += n
        if votes:
            k = votes.most_common(1)[0][0]
            brand[pid] = k
            vocab[k] += 1
    disp = {}
    for k, c in raw_n.items():
        r = c.most_common(1)[0][0]
        disp[k] = r.title() if r.isupper() and len(r) > 3 else r
    vk = {k for k, c in vocab.items() if c >= 15 and len(k) >= 3}
    log.info("brands: %d products with an API brand, %d brand keys, %d in the name vocabulary", len(brand), len(vocab), len(vk))
    # pack-size ambiguity: >= 4 weeks in which the regular network medians of a product differ by more than 1.8x
    amb = {r[0]: r[1] for r in db.execute(
        "SELECT product_id, COUNT(*) FROM (SELECT product_id, day, MAX(p_med_reg) / MIN(p_med_reg) r, COUNT(*) c FROM net_day"
        " WHERE p_med_reg > 0 GROUP BY product_id, day HAVING c >= 2 AND r > 1.8) GROUP BY product_id HAVING COUNT(*) >= 4")}
    # current price per product (median of network regular medians; promo if no regular)
    price = {}
    pn = defaultdict(list)
    for pid, net, preg, ppro in db.execute("SELECT product_id, network_id, p_reg, p_promo FROM prod_now"):
        pn[pid].append(preg if preg is not None else ppro)
    for pid, v in pn.items():
        price[pid] = median(v)
    out, cats = [], defaultdict(list)
    for pid, name, cid, cname, nn, ns in prods:
        pk = parse_pack(name or "")
        rows = per.get(pid, [])
        ucl = Counter(unit_class(r[2]) for r in rows).most_common(1)
        ucl = ucl[0][0] if ucl else "x"
        if pk is None and ucl == "kg" and rows:
            pk = (1.0, "kg", 1, "unit_kg")
        qty = base = None
        npk, rule, conf = 1, None, None
        if pk:
            qty, base, npk, rule = pk
            if rule == "unit_kg":
                conf = "low"
            elif rule in ("count", "loose_name", "size_multi") or (ucl in ("kg", "l") and ucl != base and base != "buc"):
                conf = "medium"
            else:
                conf = "high"
        out.append([pid, name, cid, cname, nn, ns, qty, base, npk, rule, conf, ucl])
    # plausibility: unit price against the category median (same base unit); far off = a wrong size
    for r in out:
        if r[6] and r[0] in price:
            cats[(r[2], r[7])].append(price[r[0]] / r[6])
    med_c = {k: median(v) for k, v in cats.items() if len(v) >= 20}
    nflag = 0
    rows_out = []
    for pid, name, cid, cname, nn, ns, qty, base, npk, rule, conf, ucl in out:
        up_flag = 0
        if qty and pid in price and (cid, base) in med_c:
            ratio = price[pid] / qty / med_c[(cid, base)]
            if ratio > 8 or ratio < 1 / 8:
                up_flag = 1
                conf = "low"
                nflag += 1
        # brand
        k = brand.get(pid)
        bsrc = "api" if k else None
        if not k and name:
            toks = [re.sub(r"[^A-Za-z0-9]", "", t) for t in re.split(r"[\s,]+", name)]
            toks = [t for t in toks if t]
            # prefix match (1-2 words) on the vocabulary; a last word only when it is a private-label code ("... Crf")
            for cand in [toks[:n] for n in (1, 2)] + [toks[-1:]]:
                kk = bkey("".join(cand))
                if kk in vk and (cand is not toks[-1:] or any(bre and bre.search(kk) for bre, _ in PL_RE.values())):
                    k, bsrc = kk, "name"
                    break
        braw = disp.get(k) if k else None
        # private label
        grp = None
        for g, (bre, nre) in PL_RE.items():
            if (bre and k and any(bre.search(r.upper()) for r in raw_n[k])) or (nre and name and nre.search(name)):
                grp = g
                break
        rc = Counter(r[3] for r in per.get(pid, []) if r[3]).most_common(1)
        rows_out.append((pid, braw, bsrc, int(grp is not None), grp, qty, base, npk, rule, conf, int(pid in amb), up_flag, ucl,
                         rc[0][0] if rc else None, price.get(pid)))
    db.executescript("DROP TABLE IF EXISTS products_attr; CREATE TABLE products_attr(product_id INTEGER PRIMARY KEY, brand TEXT,"
                     " brand_src TEXT, private_label INT, pl_group TEXT, qty REAL, unit_base TEXT, n_pack INT, parse_rule TEXT,"
                     " confidence TEXT, pack_ambiguous INT, price_implausible INT, unit_class TEXT, retail_categ TEXT, price REAL);")
    db.executemany("INSERT INTO products_attr VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows_out)
    db.commit()
    log.info("attr: %d products, %d price-implausible, %d ambiguous, %.0fs", len(rows_out), nflag, len(amb), time.time() - t0)


# ------------------------------------------------------------------ Open Food Facts match (no barcode in our data)
OFF = os.path.join(ROOT, "data", "off", "off-ro.csv.gz")
SZ_TOK = re.compile(r"\d+([.,]\d+)?\s*(kg|gr|g|ml|cl|l|buc|x)?\b", re.I)


def _norm(t):
    import unicodedata
    return re.sub(r"[^a-z0-9 ]", " ", unicodedata.normalize("NFD", (t or "").lower()).encode("ascii", "ignore").decode())


def _toks(name, brand_key=None):
    out = []
    for w in SZ_TOK.sub(" ", _norm(name)).split():
        if len(w) >= 3 and w != "buc" and bkey(w) != brand_key:
            out.append(w)
    return out


def run_off(db):
    import csv, gzip
    t0 = time.time()
    csv.field_size_limit(10 ** 8)
    idx = defaultdict(list)       # (brand key, base) -> [(qty, tokens, code)]
    keep = []
    n_off = n_idx = 0
    with gzip.open(OFF, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            n_off += 1
            keep.append(r)
            pk = parse_pack(r["quantity"] or "")
            if not pk or pk[3] == "loose_name" or not r["brands"]:
                continue
            nm = (r["product_name"] or "") + " " + (r["generic_name"] or "")
            for b in r["brands"].split(","):
                bk = bkey(b)
                if bk:
                    tk = _toks(nm, bk)
                    if tk:
                        idx[(bk, pk[1])].append((pk[0], tk, r["code"]))
                        n_idx += 1
    log.info("OFF: %d Romanian rows, %d brand+pack+name entries", n_off, n_idx)
    db.executescript("DROP TABLE IF EXISTS off_match; CREATE TABLE off_match(product_id INTEGER PRIMARY KEY, code TEXT, score REAL, rule TEXT);"
                     "DROP TABLE IF EXISTS off_attr; CREATE TABLE off_attr(code TEXT PRIMARY KEY, name TEXT, brand TEXT, quantity TEXT, nutriscore TEXT,"
                     " nova INT, ecoscore TEXT, origins TEXT, manufacturing TEXT, labels TEXT, kcal REAL, protein REAL, fat REAL, sugars REAL, salt REAL);")
    prods = db.execute("SELECT a.product_id, d.name, a.brand, a.qty, a.unit_base FROM products_attr a JOIN products_dim d USING(product_id)"
                       " WHERE a.brand IS NOT NULL AND a.qty IS NOT NULL AND a.confidence IN ('high','medium')").fetchall()
    out = []
    for pid, name, brand, qty, base in prods:
        bk = bkey(brand)
        cands = idx.get((bk, base))
        if not cands:
            continue
        mine = _toks(name, bk)
        if not mine:
            continue
        best = []
        for q, tk, code in cands:
            if abs(q - qty) / qty > 0.02:
                continue
            m = sum(1 for w in mine if any(w == o or (len(w) >= 4 and (o.startswith(w) or (len(o) >= 4 and w.startswith(o)))) for o in tk))
            sc = m / len(mine)
            if m >= 1 and sc >= 0.6:
                best.append((sc, code))
        if not best:
            continue
        best.sort(reverse=True)
        if len(best) > 1 and best[1][0] >= best[0][0] - 0.15 and best[1][1] != best[0][1]:
            continue      # two OFF products fit equally well
        out.append((pid, best[0][1], round(best[0][0], 2), "brand+pack+name"))
    db.executemany("INSERT INTO off_match VALUES(?,?,?,?)", out)
    codes = {c for _, c, _, _ in out}
    rows = []
    fl = lambda x: float(x) if x not in ("", None) else None
    for r in keep:
        if r["code"] in codes:
            rows.append((r["code"], r["product_name"], r["brands"], r["quantity"], r["nutriscore_grade"], int(r["nova_group"]) if r["nova_group"].isdigit() else None,
                         r["environmental_score_grade"], r["origins"], r["manufacturing_places"], r["labels_tags"], fl(r["energy-kcal_100g"]),
                         fl(r["proteins_100g"]), fl(r["fat_100g"]), fl(r["sugars_100g"]), fl(r["salt_100g"])))
    db.executemany("INSERT OR REPLACE INTO off_attr VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    db.commit()
    log.info("OFF match: %d products matched to %d OFF codes, %.0fs", len(out), len(codes), time.time() - t0)


# ------------------------------------------------------------------ category correction (local, from the name)
# (rule, target leaf categ_id, name regex, excluding regex, source top categories where the product stays)
# Source category names are wrong for some products (the same product id has different network categories).
# Each rule needs a strong name signal; a product already in a plausible top category stays.
_X = r"carnati|carnaciori|cascaval|branza|aperitiv|pt\.? bere|pentru bere|covrig|chips|arahide|biscuit|sos\b|otet|cond\b|condiment|ulei|dulceata|lemonade|ingh|jeleu|bomboane|napolitan|cereale|musli|baton|crois|cornulete|ministicle|tort|prajitur|eclere|desert|ciocolateria|otel|chocolad|\bbr\b"
CATEG_RULES = [
    ("guma", 127, r"\bgum[aă]\b|^(orbit|dirol|hubba bubba|trident|airwaves)\b", r"ingh|bil\.|jeleu|gumate|dulceata", ()),
    ("vin", 105, r"^vin\b|\bvin (alb|ros[ui]|roze|rose|spumant|demisec|sec|dulce)\b|\b(cabernet|merlot|sauvignon|chardonnay|feteasca|pinot|prosecco|riesling|tamaioasa|busuioaca)\b",
     _X, ("BAUTURI ALCOOLICE",)),
    ("bere", 104, r"^bere\b|\bbere (blonda|bruna|fara|nefilt|sticla|doza|dz)\b|^(heineken|tuborg|ursus|bergenbier|timisoreana|stella artois|carlsberg|corona|budweiser|staropramen|skol)\b",
     _X, ("BAUTURI ALCOOLICE", "BAUTURI NEALCOOLICE")),
    ("ciocolata", 126, r"^ciocolata\b|^(milka|lindt|ritter sport|toblerone)\b.*\b(tableta|tab)\b",
     _X + r"|calda|bautura|cake|cornet|brioss|delice|felie|calendar|lapte \d", ("COFETARIE, DESERT, DULCIURI", "SNACKS", "CEREALE", "CAFEA, CEAI", "BAUTURI NEALCOOLICE")),
    ("cafea", 111, r"^cafea\b", _X + r"|bautura|filtre|lapte|crema|fursecuri|trufe|dulce|praline|rulou", ("CAFEA, CEAI",)),
]
_CR = [(n, t, re.compile(p, re.I), re.compile(x, re.I) if x else None, skip) for n, t, p, x, skip in CATEG_RULES]


def fix_categ(name, top_name):
    """-> (target categ id, rule) or None."""
    for n, t, p, x, skip in _CR:
        if top_name in skip or not p.search(name) or (x and x.search(name)):
            continue
        return t, n
    return None


def run_categ(db):
    """products_attr.categ_fixed + categ_fix_rule. The source category stays in products_dim.categ_id."""
    par = dict(db.execute("SELECT categ_id, parent_id FROM categories_dim"))
    nm = dict(db.execute("SELECT categ_id, name FROM categories_dim"))

    def top(c):
        while par.get(c, 1) != 1 and c in par:
            c = par[c]
        return c

    cols = {r[1] for r in db.execute("PRAGMA table_info(products_attr)")}
    for c, ty in (("categ_fixed", "INT"), ("categ_fix_rule", "TEXT")):
        if c not in cols:
            db.execute(f"ALTER TABLE products_attr ADD COLUMN {c} {ty}")
    db.execute("UPDATE products_attr SET categ_fixed = NULL, categ_fix_rule = NULL")
    out, cnt = [], Counter()
    for pid, name, cid in db.execute("SELECT product_id, name, categ_id FROM products_dim"):
        r = fix_categ(name, nm.get(top(cid), ""))
        if r and r[0] != cid:
            out.append((r[0], r[1], pid))
            cnt[(r[1], nm.get(top(cid), ""))] += 1
    db.executemany("UPDATE products_attr SET categ_fixed=?, categ_fix_rule=? WHERE product_id=?", out)
    db.commit()
    log.info("categ: %d products moved", len(out))
    for k, v in sorted(cnt.items(), key=lambda x: -x[1]):
        log.info("  %-10s from %-35s %d", k[0], k[1], v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="/Volumes/DCx2/tmp/prices-full-merge.db")
    ap.add_argument("--out", default=DB)
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--attr", action="store_true")
    ap.add_argument("--posts", action="store_true")
    ap.add_argument("--off", action="store_true")
    ap.add_argument("--categ", action="store_true", help="local: correct source categories by name rules")
    ap.add_argument("--limit-products", type=int)
    ap.add_argument("--limit-rows", type=int)
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if a.debug else logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    db = sqlite3.connect(a.out)
    if a.scan:
        run_scan(a.db, db, a.limit_rows)
    if a.posts:
        run_posts(db, a.limit_products)
    if a.attr:
        run_attr(db)
    if a.categ:
        run_categ(db)
    if a.off:
        run_off(db)


if __name__ == "__main__":
    main()
