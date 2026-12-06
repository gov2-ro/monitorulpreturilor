#!/usr/bin/env python3
"""Stream the Open Food Facts CSV dump and keep only the rows sold in Romania (countries_tags has en:romania).

The dump is read as a stream: nothing but the filtered file touches the disk (data/off/off-ro.csv.gz).
Licence: ODbL (data). One download; no per-product API calls. Brief: docs/briefs/2026-12-06-analytics-level3.md, phase 4.
"""
import csv
import gzip
import io
import os
import sys
import time
import urllib.request

URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "off", "off-ro.csv.gz")
KEEP = ["code", "product_name", "generic_name", "quantity", "product_quantity", "brands", "categories_tags", "countries_tags",
        "origins", "origins_tags", "manufacturing_places", "labels_tags", "nutriscore_grade", "nova_group", "environmental_score_grade",
        "energy-kcal_100g", "proteins_100g", "fat_100g", "sugars_100g", "salt_100g", "last_modified_t"]
MAX_BYTES = 2 * 10 ** 9


def main():
    req = urllib.request.Request(URL, headers={"User-Agent": "price-analytics-research/1.0"})
    resp = urllib.request.urlopen(req, timeout=120)
    size = int(resp.headers.get("Content-Length", 0))
    if size > MAX_BYTES:
        sys.exit(f"dump is {size} bytes (> 2 GB): stop and ask")
    print("download size", size, "last-modified", resp.headers.get("Last-Modified"), flush=True)
    csv.field_size_limit(10 ** 8)
    rd = csv.reader(io.TextIOWrapper(gzip.GzipFile(fileobj=resp), encoding="utf-8", errors="replace", newline=""),
                    delimiter="\t", quoting=csv.QUOTE_NONE)
    head = next(rd)
    ix = {c: i for i, c in enumerate(head)}
    keep = [c for c in KEEP if c in ix]
    print("columns missing:", [c for c in KEEP if c not in ix], flush=True)
    ci = ix["countries_tags"]
    n = k = 0
    t0 = time.time()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\")
        w.writerow(keep)
        for r in rd:
            n += 1
            if len(r) > ci and "en:romania" in r[ci].split(","):
                w.writerow([r[ix[c]].replace("\t", " ") if len(r) > ix[c] else "" for c in keep])
                k += 1
            if n % 500000 == 0:
                print(f"  {n} rows, {k} kept, {time.time() - t0:.0f}s", flush=True)
    print(f"done: {n} rows read, {k} Romanian rows kept, {time.time() - t0:.0f}s; last-modified {resp.headers.get('Last-Modified')}", flush=True)


if __name__ == "__main__":
    main()
