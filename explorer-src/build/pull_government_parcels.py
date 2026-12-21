#!/usr/bin/env python3
"""Pull parcels owned by Guilford County, the City of Greensboro, the City of High Point,
the Board of Education, and the Greensboro and High Point housing authorities.

Source: Guilford County GIS, GC_Cadastral_Current/GC_Parcels FeatureServer (current tax roll).

Writes:
  public/data/parcels/government.geojson        parcel polygons with owner flags (map overlay)
  data/source/government_parcels_by_bg.csv      parcel counts and acres per block group

Ownership rule. The owner field is split into co-owner names (on ";", "&" and " AND ").
A parcel belongs to an owner when one co-owner name is that body's own name, allowing for
the spellings found in the tax roll ("H P" for High Point, "BD OF ED"). A parcel held
jointly by two of the six owners belongs to both. The Board of Education layer includes
parcels still titled to the former Greensboro and High Point city school boards, which
merged into Guilford County Schools in 1993. Other public bodies are NOT included:
redevelopment commissions, ABC boards, community colleges and other towns.

Requires shapely.  Usage:  python build/pull_government_parcels.py --geojson ../data/gcnvi_blockgroups.geojson
"""
import argparse
import csv
import json
import os
import re
import urllib.parse
import urllib.request

from shapely.geometry import shape
from shapely.strtree import STRtree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://gcgis.guilfordcountync.gov/arcgis/rest/services/GC_Cadastral_Current/GC_Parcels/FeatureServer/0/query"
WHERE = ("PROPERTY_OWNER LIKE '%GUILFORD CO%' OR PROPERTY_OWNER LIKE '%COUNTY OF GUILFORD%' "
         "OR PROPERTY_OWNER LIKE '%CITY OF GREENSBORO%' OR PROPERTY_OWNER LIKE 'GREENSBORO CITY%' "
         "OR PROPERTY_OWNER LIKE '%CITY OF HIGH POINT%' OR PROPERTY_OWNER LIKE 'HIGH POINT CITY%' "
         "OR PROPERTY_OWNER LIKE '%BOARD OF ED%' OR PROPERTY_OWNER LIKE '%BD OF ED%' OR PROPERTY_OWNER LIKE '%BOARD EDUC%' "
         "OR PROPERTY_OWNER LIKE '%HOUSING AUTH%'")
FIELDS = "OBJECTID,PROPERTY_OWNER,REID,PIN,LOCATION_ADDR,CALCULATED_ACRES,LAND_CLASS,ZONING,TOTAL_PROP_VALUE"

SUFFIX = r"( NORTH CAROLINA| NC)?"
RULES = {
    "county": re.compile(r"^(THE )?(GUILFORD COUNTY|GUILFORD CO|COUNTY OF GUILFORD)" + SUFFIX + r"( GOVERNMENT)?$"),
    "greensboro": re.compile(r"^((THE )?CITY OF GREENSBORO" + SUFFIX +
                             r"( PROPERTY MANAGEMENT( ADMIN)?| REAL ESTATE (DEPT|DIVISION))?|GREENSBORO CITY)$"),
    "highpoint": re.compile(r"^((THE )?CITY OF HIGH POINT" + SUFFIX + r"|HIGH POINT CITY)$"),
    "education": re.compile(r"^(THE )?(GUILFORD COUNTY|GREENSBORO CITY|CITY OF H P|CITY OF HIGH POINT|HIGH POINT CITY) "
                            r"(BOARD|BD)( OF)? (EDUCATION|ED)$"),
    "gha": re.compile(r"^(THE )?(HOUSING AUTHORITY( OF)?( THE)? CITY OF GREENSBORO|GREENSBORO HOUSING AUTHORITY)$"),
    "hpha": re.compile(r"^(THE )?(HOUSING AUTHORITY( OF)?( THE)?( CITY OF)? (HIGH POINT|H P)|HIGH POINT HOUSING AUTHORITY)$"),
}
# short property name for each owner in the map file
PROPS = {"county": "c", "greensboro": "g", "highpoint": "h", "education": "e", "gha": "ga", "hpha": "ha"}


def classify(owner):
    """Return the set of governments that own the parcel."""
    parts = re.split(r";|&| AND ", (owner or "").upper())
    parts = [re.sub(r"\s+", " ", re.sub(r" T/C$", "", p.strip())).strip() for p in parts]
    return {key for key, rx in RULES.items() if any(rx.match(p) for p in parts)}


def fetch_all(cache):
    if cache and os.path.exists(cache):
        return json.load(open(cache))["features"]
    feats, off = [], 0
    while True:
        q = urllib.parse.urlencode({"where": WHERE, "outFields": FIELDS, "outSR": "4326", "f": "geojson",
                                    "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID",
                                    "geometryPrecision": 6})
        with urllib.request.urlopen(f"{URL}?{q}", timeout=180) as resp:
            page = json.load(resp).get("features", [])
        feats += page
        if len(page) < 1000:
            break
        off += 1000
    if cache:
        json.dump({"type": "FeatureCollection", "features": feats}, open(cache, "w"))
    return feats


def round_coords(c, nd=5):
    if isinstance(c[0], (int, float)):
        return [round(c[0], nd), round(c[1], nd)]
    return [round_coords(x, nd) for x in c]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--geojson", required=True, help="block group layer with a GEOID property")
    ap.add_argument("--cache", default=None, help="raw download to reuse (GeoJSON)")
    a = ap.parse_args()

    bg = json.load(open(a.geojson))
    ids = [f["properties"]["GEOID"] for f in bg["features"]]
    polys = [shape(f["geometry"]).buffer(0) for f in bg["features"]]
    tree = STRtree(polys)

    out, rows, skipped = [], {g: dict({k: 0 for k in PROPS}, any=0, acres=0.0) for g in ids}, {}
    for f in fetch_all(a.cache):
        p = f["properties"]
        owners = classify(p["PROPERTY_OWNER"])
        if not owners or not f.get("geometry"):
            skipped[p["PROPERTY_OWNER"]] = skipped.get(p["PROPERTY_OWNER"], 0) + 1
            continue
        geom = shape(f["geometry"]).buffer(0)
        pt = geom.representative_point()
        hit = [i for i in tree.query(pt) if polys[i].contains(pt)]
        i = hit[0] if hit else int(tree.nearest(pt))
        gid = ids[i]
        acres = float(p.get("CALCULATED_ACRES") or 0)
        for k in owners:
            rows[gid][k] += 1
        rows[gid]["any"] += 1
        rows[gid]["acres"] += acres
        out.append({"type": "Feature", "geometry": {"type": f["geometry"]["type"], "coordinates": round_coords(f["geometry"]["coordinates"])},
                    "properties": {"o": p["PROPERTY_OWNER"], "a": (p.get("LOCATION_ADDR") or "").strip(), "ac": round(acres, 2),
                                   "lc": p.get("LAND_CLASS") or "", "r": p.get("REID") or "", "bg": gid,
                                   **{prop: int(key in owners) for key, prop in PROPS.items()}}})

    os.makedirs(os.path.join(ROOT, "public", "data", "parcels"), exist_ok=True)
    with open(os.path.join(ROOT, "public", "data", "parcels", "government.geojson"), "w") as fh:
        json.dump({"type": "FeatureCollection", "features": out}, fh, separators=(",", ":"))
    with open(os.path.join(ROOT, "data", "source", "government_parcels_by_bg.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", *PROPS, "any", "acres"])
        for g in sorted(ids):
            r = rows[g]
            w.writerow([g, *[r[k] for k in PROPS], r["any"], round(r["acres"], 2)])
    tot = {k: (sum(1 for x in out if x["properties"][p]), round(sum(x["properties"]["ac"] for x in out if x["properties"][p])))
           for k, p in PROPS.items()}
    print(f"kept {len(out)} parcels, {round(sum(x['properties']['ac'] for x in out))} acres; parcels and acres by owner: {tot}; "
          f"joint {sum(1 for x in out if sum(x['properties'][p] for p in PROPS.values()) > 1)}")
    print("not counted (separate bodies or private):")
    for k, v in sorted(skipped.items(), key=lambda kv: -kv[1]):
        print(f"  {v:5d}  {k}")


if __name__ == "__main__":
    main()
