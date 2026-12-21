#!/usr/bin/env python3
"""Pull ACS 5-year estimates for Guilford County block groups, 2020 to 2023.

Reads the Census Bureau's table-based summary files (no API key needed) and writes
data/source/acs_2020_2023.csv in long form:

    key, year, id, num, den, value

`id` is a 12-digit block group GEOID, or "county". For rates, `num` and `den` are the
ACS counts and `value` is num / den * 100. For medians and the Gini index, `value` is
the published estimate. Tract-level tables are broadcast to their block groups.

Every derivation here reproduces the 2019-2023 values in the GCNVI v10.6 flat file
exactly (verified December 2026). All four periods use 2020 block-group boundaries.

Usage:  python build/pull_acs.py [--cache DIR]
"""
import argparse
import csv
import io
import os
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YEARS = [2020, 2021, 2022, 2023]
COUNTY = "37081"
R = range

# key: (table, numerator cells, denominator cells, cells subtracted from the denominator, level)
RATES = {
    "poverty": ("c17002", [2, 3], [1], [], "bg"),
    "deep_poverty": ("c17002", [2], [1], [], "bg"),
    "snap": ("b22010", [2], [1], [], "bg"),
    "unemployment": ("b23025", [5], [3], [], "bg"),
    "lt_hs": ("b15003", list(R(2, 17)), [1], [], "bg"),
    "bachelors": ("b15003", [22, 23, 24, 25], [1], [], "bg"),
    "homeown": ("b25003", [2], [1], [], "bg"),
    "vacancy": ("b25002", [3], [1], [], "bg"),
    "rent_burden": ("b25070", [7, 8, 9, 10], [1], [11], "bg"),
    "severe_rent_burden": ("b25070", [10], [1], [11], "bg"),
    "owner_burden": ("b25091", [8, 9, 10, 11, 19, 20, 21, 22], [1], [12, 23], "bg"),
    "pre1950": ("b25034", [10, 11], [1], [], "bg"),
    "mobile_home": ("b25024", [10], [1], [], "bg"),
    "no_vehicle": ("b25044", [3, 10], [1], [], "bg"),
    "broadband": ("b28002", [4], [1], [], "bg"),
    "computer": ("b28001", [2], [1], [], "bg"),
    "mobile_only": ("b28002", [6], [1], [], "bg"),
}
# key: (table, level)
ESTIMATES = {
    "income": ("b19013", "bg"),
    "home_value": ("b25077", "bg"),
    "rent": ("b25064", "bg"),
    "gini": ("b19083", "tract"),
}


def url(table, year):
    folder = "prototype/5YRData" if year == 2020 else "table-based-SF/data/5YRData"
    return f"https://www2.census.gov/programs-surveys/acs/summary_file/{year}/{folder}/acsdt5y{year}-{table}.dat"


def fetch(table, year, cache):
    """Return {geo_id: {column: float or None}} for Guilford block groups, tracts and the county."""
    path = os.path.join(cache, f"{table}_{year}.txt") if cache else None
    if path and os.path.exists(path):
        lines = open(path).read().splitlines()
    else:
        keep = tuple(f"{p}US{COUNTY}" for p in ("1500000", "1400000", "0500000"))
        lines = []
        with urllib.request.urlopen(url(table, year), timeout=600) as resp:
            for raw in io.TextIOWrapper(resp, encoding="utf-8", errors="replace"):
                if raw.startswith("GEO_ID") or raw.startswith(keep):
                    lines.append(raw.rstrip("\n"))
        if path:
            open(path, "w").write("\n".join(lines) + "\n")
    head = lines[0].split("|")
    out = {}
    for line in lines[1:]:
        cells = line.split("|")
        row = {}
        for name, cell in zip(head[1:], cells[1:]):
            try:
                v = float(cell)
                row[name] = v if v > -1e8 else None  # large negatives are Census missing codes
            except ValueError:
                row[name] = None
        out[cells[0]] = row
    return out


def total(row, table, cells):
    vals = [row.get(f"{table.upper()}_E{i:03d}") for i in cells]
    return None if any(v is None for v in vals) else sum(vals)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=None, help="folder for the filtered table extracts")
    a = ap.parse_args()
    if a.cache:
        os.makedirs(a.cache, exist_ok=True)

    rows = []
    for year in YEARS:
        tables = {}
        get = lambda t: tables.setdefault(t, fetch(t, year, a.cache))
        bgs = sorted(g[9:] for g in get("b25003") if g.startswith("1500000US"))
        assert len(bgs) == 338, (year, len(bgs))

        def geo(level, bg):
            if bg == "county":
                return f"0500000US{COUNTY}"
            return f"1500000US{bg}" if level == "bg" else f"1400000US{bg[:11]}"

        for key, (table, n, d, dm, level) in RATES.items():
            data = get(table)
            for bg in bgs + ["county"]:
                row = data.get(geo(level, bg), {})
                num, den = total(row, table, n), total(row, table, d)
                if den is not None and dm:
                    minus = total(row, table, dm)
                    den = None if minus is None else den - minus
                val = None if num is None or not den else num / den * 100
                rows.append([key, year, bg, num, den, val])
        for key, (table, level) in ESTIMATES.items():
            data = get(table)
            for bg in bgs + ["county"]:
                row = data.get(geo(level, bg), {})
                rows.append([key, year, bg, None, None, row.get(f"{table.upper()}_E001")])

    out = os.path.join(ROOT, "data", "source", "acs_2020_2023.csv")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["key", "year", "id", "num", "den", "value"])
        for key, year, gid, num, den, val in rows:
            fmt = lambda v, nd: "" if v is None else (str(int(v)) if nd == 0 else repr(round(v, nd)))
            w.writerow([key, year, gid, fmt(num, 0), fmt(den, 0), fmt(val, 4)])
    print(f"wrote {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
