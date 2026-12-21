#!/usr/bin/env python3
"""Build the Guilford County data package for the Explorer.

Reads the GCNVI pipeline outputs and writes the files the Explorer's Node build
(build/build.cjs) consumes:

  public/data/geography/geography.geojson.json   block groups, one `id` each
  data/metric/r<N>.csv                           one CSV per metric (id,y_<year>)
  data/meta/m<N>.md                              metadata, three fixed sections
  data/data.json                                 metric configuration
  data/weights.csv                               block-group population weights
  src/assets/neighborhod-groups.json             selection groups
  public/downloads/gcnvi-explorer-data.zip       bulk download

Usage:
  python build/make_guilford_data.py --flatfile GCNVI_v10_6_FlatFile.csv \
      --scored ../data/GCNVI_v1_Scored_Dataset.csv \
      --geojson ../data/gcnvi_blockgroups.geojson

The flat file is NOT in the public repository. It holds fields that are flagged
REVIEW for publication. Only the variables listed in METRICS below are exported.
"""
import argparse
import csv
import io
import json
import os
import zipfile

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

VERSION = "GCNVI v1.0 (pipeline v10.6, data as of 2026-08-24)"
REPORT = "https://github.com/Innovative-Research-Insights/GCNVI"

# Composite cutpoints: county mean +/- 0.5 and 1.5 SD (GCNVI v1.0 documentation).
COMPOSITE_BREAKS = [-1.1425, -0.3802, 0.3821, 1.1443]
Z_BREAKS = [-1.5, -0.5, 0.5, 1.5]
VITALITY_LABELS = ["Very Low", "Low", "Moderate", "High", "Very High"]
Z_LABELS = ["Far below", "Below", "Near average", "Above", "Far above"]

ACS = "U.S. Census Bureau, American Community Survey 5-Year Estimates, 2019-2023"
ACS_URL = "https://data.census.gov/"
PLACES = "CDC PLACES, 2024 release (model-based small-area estimates from the Behavioral Risk Factor Surveillance System)"
PLACES_URL = "https://www.cdc.gov/places/"
GCHD = "Guilford County Health Department, from North Carolina vital records (delivered July 2026)"

TRACT_NOTE = ("This measure is published for census tracts. Every block group in a tract carries "
              "the tract value, so differences between block groups in the same tract are not observed.")
ACS_NOTE = ("Block-group estimates from the American Community Survey rest on small samples and carry "
            "wide margins of error. Where the block-group estimate is suppressed, the tract estimate is used.")

# Each metric: id, category, title, subtitle, source column, year, and display rules.
#   scale     multiply the source value (ACS shares are stored 0-1)
#   polarity  +1 when higher values mean greater vitality, -1 when lower values do
#   weight    population-weighted aggregation for selections and the county value
#   zero_na   treat a source value of 0 as missing
COMPONENTS = [
    # (z column, short title, underlying measure, direction sentence)
    ("z_A12_est", "Vehicle Access", "Households without a vehicle (ACS 2019-2023)", "Fewer households without a vehicle score higher."),
    ("z_D1_est", "Homeownership", "Homeownership rate (ACS 2019-2023)", "Higher homeownership scores higher."),
    ("z_E4_median_home_value", "Home Value", "Median assessed value of residential parcels (Guilford County GIS)", "Higher assessed value scores higher."),
    ("z_E10_eviction_rate", "Eviction", "Eviction judgments per 100 renter households (Eviction Lab)", "Fewer eviction judgments score higher."),
    ("z_PLACES_EMOTIONSPT", "Social & Emotional Support", "Adults lacking social and emotional support (CDC PLACES)", "Fewer adults lacking support scores higher."),
    ("z_G8_lbw_pct_2223", "Birth Outcomes", "Low birthweight births, 2022-2023 (Guilford County Health Department)", "Fewer low birthweight births score higher."),
    ("z_FARA_LILATracts_halfAnd10", "Food Access", "Low-income and low-access tract designation (USDA Food Access Research Atlas)", "Block groups outside designated tracts score higher."),
    ("z_I6b_ags_personal_idx", "Personal Safety", "Modeled personal-crime risk index (licensed vendor index)", "Lower modeled risk scores higher."),
    ("z_J8_self_response", "Civic Participation", "2020 Census self-response rate", "Higher self-response scores higher."),
    ("z_K10b_cra_sb_rev_lt1m_count", "Small-Business Lending", "CRA loan originations to firms with revenues under $1 million, 2024", "More originations score higher."),
]

INDICATORS = [
    dict(cat="Economy", title="Household Income", subtitle="Median household income", col="A1_est", year=2023,
         fmt="money", label="dollars", polarity=1, weight=True, world_val=66027, source=ACS, url=ACS_URL, table="B19013", notes=[ACS_NOTE,
         "Medians cannot be recombined. Values for selections are population-weighted averages of block-group medians and are approximations. The county value is the ACS county median ($66,027)."],
         why="Household income shapes what a family can afford in housing, food, transportation, and savings. It is the most widely used summary of a neighborhood's economic position."),
    dict(cat="Economy", title="Poverty", subtitle="Residents below the federal poverty level", col="A3_est", scale=100, year=2023,
         fmt="percent", polarity=-1, weight=True, source=ACS, url=ACS_URL, table="B17001", notes=[ACS_NOTE],
         why="Concentrated poverty limits access to quality housing, schools, and jobs. Research on neighborhood effects links it to weaker health and mobility outcomes for children."),
    dict(cat="Economy", title="Child Poverty", subtitle="Children under 18 below the federal poverty level", col="A5_est", scale=100, year=2023,
         fmt="percent", polarity=-1, weight=True, source=ACS, url=ACS_URL, table="B17006", notes=[ACS_NOTE],
         why="Poverty in childhood has lasting effects on health, schooling, and adult earnings. The rate shows where families with children face the greatest economic strain."),
    dict(cat="Economy", title="Prime-Age Employment", subtitle="Residents ages 25 to 54 who are employed", col="A8_est", scale=100, year=2023,
         fmt="percent", polarity=1, weight=True, source=ACS, url=ACS_URL, table="B23001", notes=[ACS_NOTE],
         why="The prime-age employment ratio captures attachment to work among adults in their main earning years. It is less sensitive to retirement and school enrollment than the unemployment rate."),
    dict(cat="Economy", title="Small-Business Lending", subtitle="Loans to businesses with revenues under $1 million", col="K10b_cra_sb_rev_lt1m_count", year=2024,
         label="loans", polarity=1, weight=False, tract=True, source="FFIEC Community Reinvestment Act aggregate flat files, 2024 (Table A1-1)", url="https://www.ffiec.gov/cra/",
         notes=["Counts are reported by census tract. Values for selections and for the county are simple averages of block-group values, not totals."],
         why="Access to credit allows small firms to start, hire, and grow. Lending volume to small businesses indicates how well capital reaches a neighborhood's commercial base."),
    dict(cat="Education", title="Bachelor's Degree", subtitle="Adults 25 and older with a bachelor's degree or higher", col="B3_est", scale=100, year=2023,
         fmt="percent", polarity=1, weight=True, source=ACS, url=ACS_URL, table="B15003", notes=[ACS_NOTE],
         why="Educational attainment is closely tied to earnings, employment stability, and health. It also reflects the human capital available to local employers and institutions."),
    dict(cat="Housing", title="Homeownership", subtitle="Occupied housing units that are owner-occupied", col="D1_est", scale=100, year=2023,
         fmt="percent", polarity=1, weight=True, source=ACS, url=ACS_URL, table="B25003", notes=[ACS_NOTE],
         why="Homeownership is the main source of household wealth for most families. Higher ownership is associated with residential stability and neighborhood investment."),
    dict(cat="Housing", title="Home Value", subtitle="Median assessed value of residential parcels", col="E4_median_home_value", year=2026, zero_na=True,
         fmt="money", label="dollars", polarity=1, weight=True, source="Guilford County GIS parcel records (current assessment)", url="https://www.guilfordcountync.gov/",
         notes=["Parcels are assigned to block groups by location. Values for selections and for the county are population-weighted averages of block-group medians and are approximations.",
                "Two block groups with a recorded median of $0 are shown as not available."],
         why="Assessed value reflects accumulated housing wealth and market demand. Persistent gaps in value across neighborhoods often trace to historical patterns of lending and investment."),
    dict(cat="Housing", title="Eviction", subtitle="Eviction judgments per 100 renter households", col="E10_eviction_rate", year=2016,
         decimals=1, label="per 100 renter households", polarity=-1, weight=True, source="Eviction Lab, Princeton University (legacy validated series)", url="https://evictionlab.org/",
         notes=["The most recent valid year in the series is 2016. Values were crosswalked from 2010 to 2020 block groups. Current conditions may differ."],
         why="Eviction disrupts employment, schooling, and health, and it leaves a record that restricts future housing options. High rates signal housing instability among renters."),
    dict(cat="Housing", title="Renter Cost Burden", subtitle="Renter households paying 30 percent or more of income for rent", col="D7_est", scale=100, year=2023,
         fmt="percent", polarity=-1, weight=True, source=ACS, url=ACS_URL, table="B25070", notes=[ACS_NOTE],
         why="Households that spend a large share of income on rent have less for food, health care, and savings. Cost burden is a standard measure of housing affordability."),
    dict(cat="Housing", title="Housing Vacancy", subtitle="Housing units that are vacant", col="D2_est", scale=100, year=2023,
         fmt="percent", polarity=-1, weight=True, source=ACS, url=ACS_URL, table="B25002", notes=[ACS_NOTE],
         why="Elevated vacancy can indicate weak housing demand and disinvestment. Vacant units also affect the safety and property values of surrounding blocks."),
    dict(cat="Health", title="Social & Emotional Support", subtitle="Adults who lack social and emotional support", col="PLACES_EMOTIONSPT", year=2024,
         fmt="percent", polarity=-1, weight=True, tract=True, source=PLACES, url=PLACES_URL, notes=["Estimates are modeled, not directly surveyed, at the tract level."],
         why="Social and emotional support buffers stress and is associated with better physical and mental health. Its absence marks social isolation within a community."),
    dict(cat="Health", title="Low Birthweight", subtitle="Births under 2,500 grams, 2022-2023 pooled", col="G8_lbw_pct_2223", year=2023,
         fmt="percent", polarity=-1, weight=True, tract=True, source=GCHD, url="https://www.guilfordcountync.gov/",
         notes=["Tracts with fewer than 20 pooled births are suppressed and shown as not available."],
         why="Low birthweight is a sensitive marker of maternal health, chronic stress, and access to prenatal care. It also predicts later developmental and health risks for the child."),
    dict(cat="Health", title="Life Expectancy", subtitle="Life expectancy at birth, 2016-2020", col="G7_life_expectancy_1620", year=2020,
         decimals=1, label="years", polarity=1, weight=True, tract=True, source=GCHD, url="https://www.guilfordcountync.gov/",
         notes=["Estimates were produced for 2010 census tracts and assigned to 2020 tracts by a population-weighted crosswalk. Tracts suppressed at the source are shown as not available."],
         why="Life expectancy is the most direct summary of population health. Differences between neighborhoods reflect cumulative differences in living conditions and access to care."),
    dict(cat="Health", title="Fair or Poor Health", subtitle="Adults reporting fair or poor health", col="PLACES_GHLTH", year=2024,
         fmt="percent", polarity=-1, weight=True, tract=True, source=PLACES, url=PLACES_URL, notes=["Estimates are modeled, not directly surveyed, at the tract level."],
         why="Self-rated health is a reliable predictor of illness and mortality. It summarizes the overall burden of chronic conditions in a community."),
    dict(cat="Health", title="Uninsured Adults", subtitle="Adults ages 18 to 64 without health insurance", col="PLACES_ACCESS2", year=2024,
         fmt="percent", polarity=-1, weight=True, tract=True, source=PLACES, url=PLACES_URL, notes=["Estimates are modeled, not directly surveyed, at the tract level."],
         why="Adults without insurance are more likely to delay care and to face medical debt. Coverage gaps point to barriers in access to preventive and primary care."),
    dict(cat="Engagement", title="Census Self-Response", subtitle="Households that self-responded to the 2020 Census", col="J8_self_response", year=2020,
         fmt="percent", polarity=1, weight=True, tract=True, source="U.S. Census Bureau, 2020 Census self-response rates", url="https://www.census.gov/",
         why="Self-response to the census reflects trust in public institutions and the reach of civic outreach. It also affects the accuracy of the counts used to allocate resources."),
    dict(cat="Engagement", title="Voter Turnout", subtitle="Registered voters who voted in the November 2024 general election", col="J3_turnout_2024_rate", year=2024,
         fmt="percent", polarity=1, num="J3_voted_2024_count", den="J2_reg_voters_count",
         source="North Carolina State Board of Elections voter registration and history files", url="https://www.ncsbe.gov/",
         notes=["Registrant addresses were geocoded to block groups. The denominator is the July 2026 registration snapshot, not the November 2024 roll, which biases rates slightly.",
                "Values for selections and for the county are recomputed from the counts of voters and registrants."],
         why="Voting is the most common form of political participation. Turnout indicates how fully a neighborhood's residents are represented in public decisions."),
    dict(cat="Access", title="Households Without a Vehicle", subtitle="Occupied housing units with no vehicle available", col="A12_est", scale=100, year=2023,
         fmt="percent", polarity=-1, weight=True, source=ACS, url=ACS_URL, table="B25044", notes=[ACS_NOTE],
         why="In a county with limited transit coverage, a household without a vehicle has restricted access to jobs, groceries, and health care."),
    dict(cat="Access", title="Food Desert Designation", subtitle="Residents in low-income, low-access tracts (half mile urban, 10 miles rural)", col="FARA_LILATracts_halfAnd10", scale=100, year=2019,
         fmt="percent", polarity=-1, weight=True, tract=True, breaks=[50], class_labels=["Not designated", "Designated"],
         source="USDA Economic Research Service, Food Access Research Atlas, 2019", url="https://www.ers.usda.gov/data-products/food-access-research-atlas/",
         notes=["The designation is a yes or no flag for each tract, crosswalked from 2010 to 2020 tracts. A block group shows 100 percent when its tract is designated and 0 percent when it is not. For a selection or the county, the value is the share of residents living in designated tracts."],
         why="Distance from a full-service grocery store, combined with low income, constrains diet quality. The designation identifies areas where healthy food is hardest to reach."),
    dict(cat="Access", title="Walkability", subtitle="EPA National Walkability Index (1 to 20)", col="SLD_NatWalkInd", year=2021,
         decimals=1, label="index", polarity=1, weight=True, source="U.S. EPA Smart Location Database, version 3", url="https://www.epa.gov/smartgrowth/smart-location-mapping",
         notes=["Values were published for 2010 block groups and joined to 2020 block groups directly or through a tract crosswalk."],
         why="Walkable street networks and a mix of nearby destinations support physical activity and reduce dependence on a car."),
    dict(cat="Access", title="Broadband Subscription", subtitle="Households with a broadband internet subscription", col="M1_est", scale=100, year=2023,
         fmt="percent", polarity=1, weight=True, source=ACS, url=ACS_URL, table="B28002", notes=[ACS_NOTE],
         why="Home broadband is now required for school, job applications, telehealth, and many public services. Subscription gaps mark the digital divide."),
]


def bg_label(geoid):
    tract = geoid[5:11]
    name = str(int(tract[:4])) + ("." + tract[4:] if tract[4:] != "00" else "")
    return name, geoid[11]


def write_metric(n, series, year, prefix="r"):
    path = os.path.join(ROOT, "data", "metric", f"{prefix}{n}.csv")
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", f"y_{year}"])
        for gid in sorted(series.index):
            v = series[gid]
            w.writerow([gid, "" if pd.isna(v) else repr(round(float(v), 4))])


def write_meta(n, title, body, why, about, resources):
    md = (f"## {title}\n\n{body}\n\n### Why is this important?\n\n{why}\n\n"
          f"### About the Data\n\n{about}\n\n### Additional Resources\n\n{resources}\n")
    with open(os.path.join(ROOT, "data", "meta", f"m{n}.md"), "w") as fh:
        fh.write(md)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--flatfile", required=True)
    ap.add_argument("--scored", required=True)
    ap.add_argument("--geojson", required=True)
    a = ap.parse_args()

    flat = pd.read_csv(a.flatfile, dtype={"GEOID": str}).set_index("GEOID")
    scored = pd.read_csv(a.scored, dtype={"GEOID": str}).set_index("GEOID")
    geo = json.load(open(a.geojson))
    ids = sorted(f["properties"]["GEOID"] for f in geo["features"])
    assert len(ids) == 338 and set(ids) == set(flat.index) == set(scored.index)

    for d in ("data/metric", "data/meta", "public/data/geography", "public/downloads"):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)

    # geography: keep geometry and a single string id
    props = {f["properties"]["GEOID"]: f["properties"] for f in geo["features"]}
    out = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"id": f["properties"]["GEOID"]}, "geometry": f["geometry"]}
        for f in sorted(geo["features"], key=lambda f: f["properties"]["GEOID"])]}
    with open(os.path.join(ROOT, "public/data/geography/geography.geojson.json"), "w") as fh:
        json.dump(out, fh, separators=(",", ":"))

    # population weights
    with open(os.path.join(ROOT, "data", "weights.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "population"])
        for gid in ids:
            w.writerow([gid, props[gid].get("pop") or 0])

    config = []
    n = 0
    z_about = ("Scores are z-scores computed within Guilford County, so 0 is the county average and one unit is one "
               "standard deviation. They support no comparison with other counties. Every score is oriented so that "
               "higher always means greater vitality. Values for selections and for the county are simple averages of "
               f"block-group scores. Source: {VERSION}.")

    # 1. composite
    n += 1
    write_metric(n, scored["GCNVI_score"], 2026)
    config.append(dict(metric=f"m{n}", category="Vitality Index", title="Neighborhood Vitality Index",
                       subtitle="Composite score: the average of ten county-standardized components",
                       label="z-score", decimals=2, polarity=1, breaks=COMPOSITE_BREAKS, class_labels=VITALITY_LABELS,
                       related=[f"m{i}" for i in range(2, 12)]))
    write_meta(n, "Neighborhood Vitality Index",
               "Composite score for each block group: the equal-weight average of ten vitality-aligned component z-scores.",
               "The index summarizes neighborhood conditions that research links to economic mobility and child opportunity. "
               "It measures the conditions of places. Demographic composition is excluded from scoring by design.",
               z_about + " A block group is scored when at least nine of the ten components are present (335 of 338). "
               "The five categories use fixed cutpoints at the county mean plus or minus 0.5 and 1.5 standard deviations "
               "(-1.1425, -0.3802, 0.3821, 1.1443). Internal consistency: alpha = .92. Criterion validity: r = .76 with "
               "Opportunity Atlas income mobility and r = .87 with the Child Opportunity Index 3.0.",
               f"[GCNVI final report, methodology, and atlas]({REPORT})")

    # 2-11. components
    for col, title, measure, direction in COMPONENTS:
        n += 1
        write_metric(n, scored[col], 2026)
        config.append(dict(metric=f"m{n}", category="Vitality Index", title=f"Component: {title}",
                           subtitle=f"Vitality-aligned z-score. {measure}",
                           label="z-score", decimals=2, polarity=1, breaks=Z_BREAKS, class_labels=Z_LABELS, related=["m1"]))
        extra = ""
        if col == "z_I6b_ags_personal_idx":
            extra = (" The underlying index is a modeled vendor product. Only the standardized score is shown here, and "
                     "the vendor license governs any further republication.")
        write_meta(n, f"Component: {title}",
                   f"One of the ten components of the Neighborhood Vitality Index. Underlying measure: {measure}.",
                   f"{direction} Each component was retained through criterion validation against mobility and child "
                   "opportunity outcomes.",
                   z_about + extra, f"[GCNVI final report, methodology, and atlas]({REPORT})")

    # indicators
    for m in INDICATORS:
        n += 1
        s = pd.to_numeric(flat[m["col"]], errors="coerce") * m.get("scale", 1)
        if m.get("zero_na"):
            s = s.where(s != 0)
        if m.get("num"):
            # true numerator and denominator: the Explorer recomputes the rate for any selection
            num = pd.to_numeric(flat[m["num"]], errors="coerce") * 100
            den = pd.to_numeric(flat[m["den"]], errors="coerce")
            write_metric(n, num, m["year"])
            write_metric(n, den, m["year"], prefix="d")
        else:
            write_metric(n, s, m["year"])
        c = dict(metric=f"m{n}", category=m["cat"], title=m["title"], subtitle=m["subtitle"], polarity=m["polarity"])
        for k_src, k_dst in (("fmt", "format"), ("label", "label"), ("decimals", "decimals"),
                             ("breaks", "breaks"), ("class_labels", "class_labels")):
            if k_src in m:
                c[k_dst] = m[k_src]
        if m.get("weight"):
            c["weight"] = True
        if m.get("world_val") is not None:
            c["world_val"] = {f"y_{m['year']}": m["world_val"]}
        config.append(c)
        about = [f"Source: {m['source']}." + (f" Table {m['table']}." if m.get("table") else "")]
        if m.get("tract"):
            about.append(TRACT_NOTE)
        about += m.get("notes", [])
        about.append("Values for selections and for the county are population-weighted averages of block-group values."
                     if m.get("weight") and not any("approximations" in x or "share of residents" in x for x in m.get("notes", []))
                     else "")
        about.append(f"Coverage: {int(s.notna().sum())} of 338 block groups. Compiled for {VERSION}.")
        write_meta(n, m["title"], m["subtitle"] + ".", m["why"], " ".join(x for x in about if x),
                   f"[{m['source'].split(',')[0]}]({m['url']})")

    with open(os.path.join(ROOT, "data", "data.json"), "w") as fh:
        json.dump(config, fh, indent=2)

    # selection groups
    groups = {"Pilot Area": {}, "Vitality Category": {}, "Census Tract": {}}
    gso = {"112.01", "112.02", "113", "114", "115"}
    hp = {"138", "139", "142", "143"}
    groups["Pilot Area"]["Greensboro pilot tracts"] = [g for g in ids if bg_label(g)[0] in gso]
    groups["Pilot Area"]["High Point pilot tracts"] = [g for g in ids if bg_label(g)[0] in hp]
    for lab in ("1 Very Low Vitality", "2 Low Vitality", "3 Moderate Vitality", "4 High Vitality", "5 Very High Vitality"):
        groups["Vitality Category"][lab[2:]] = [g for g in ids if scored.loc[g, "GCNVI_category"] == lab]
    tracts = {}
    for g in ids:
        tracts.setdefault(bg_label(g)[0], []).append(g)
    for t in sorted(tracts, key=float):
        groups["Census Tract"][f"Tract {t}"] = tracts[t]
    with open(os.path.join(ROOT, "src", "assets", "neighborhod-groups.json"), "w") as fh:
        json.dump(groups, fh, indent=1)

    # bulk download
    zpath = os.path.join(ROOT, "public", "downloads", "gcnvi-explorer-data.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        wide = pd.DataFrame(index=ids)
        for c in config:
            k = c["metric"][1:]
            d = pd.read_csv(os.path.join(ROOT, "data", "metric", f"r{k}.csv"), dtype={"id": str}).set_index("id")
            wide[f"{c['metric']}_{d.columns[0]}"] = d.iloc[:, 0]
        buf = io.StringIO()
        wide.rename_axis("GEOID").to_csv(buf)
        z.writestr("gcnvi_explorer_metrics.csv", buf.getvalue())
        z.writestr("metric_dictionary.json", json.dumps(config, indent=2))
        z.write(os.path.join(ROOT, "public/data/geography/geography.geojson.json"), "block_groups.geojson")
        z.writestr("README.txt", f"{VERSION}\nColumns are named <metric id>_y_<data year>. See metric_dictionary.json.\n"
                   "Scores are county-relative and support no cross-county comparison.\n" + REPORT + "\n")
    print(f"wrote {n} metrics, {len(ids)} block groups")


if __name__ == "__main__":
    main()
