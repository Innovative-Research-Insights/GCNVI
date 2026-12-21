#!/usr/bin/env python3
"""Build the Guilford County data package for the Explorer.

Reads the GCNVI pipeline outputs and writes the files the Explorer's Node build
(build/build.cjs) consumes:

  public/data/geography/geography.geojson.json   block groups, one `id` each
  data/metric/r<N>.csv                           one CSV per metric (id,y_<year>)
  data/meta/m<N>.md                              metadata, three fixed sections
  data/data.json                                 metric configuration
  data/weights.csv                               block-group population weights

ACS time series come from data/source/acs_2020_2023.csv (run build/pull_acs.py first).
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
            "wide margins of error. Estimates that the Census Bureau does not publish are shown as not available.")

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

ACS_SERIES = ("Each year is the last year of a five-year survey period (2023 means 2019-2023). Adjacent periods share "
              "four years of responses, so year-to-year change is smoothed. All periods use 2020 block-group boundaries.")
ACS_TS = "U.S. Census Bureau, American Community Survey 5-Year Estimates, 2016-2020 through 2019-2023"
COUNT_NOTE = "Values for selections and for the county are recomputed from the ACS counts, not averaged."
PARCELS = "Guilford County GIS parcel records"
PARCEL_URL = "https://www.guilfordcountync.gov/"
LODES = "U.S. Census Bureau, LEHD Origin-Destination Employment Statistics (LODES 8), workplace area characteristics, 2023"
LODES_URL = "https://lehd.ces.census.gov/data/"
OVERTURE = "Overture Maps Foundation, Places theme (release 2026-06-17)"
OVERTURE_URL = "https://overturemaps.org/"
SCA = "Social Capital Atlas (Chetty et al., 2022)"
SCA_URL = "https://socialcapital.org/"
SLD = "U.S. EPA Smart Location Database, version 3"
SLD_URL = "https://www.epa.gov/smartgrowth/smart-location-mapping"
FARA = "USDA Economic Research Service, Food Access Research Atlas, 2019"
FARA_URL = "https://www.ers.usda.gov/data-products/food-access-research-atlas/"
BDC = "NC OneMap and the NC Broadband Infrastructure Office, from FCC Broadband Data Collection version 6"
BDC_URL = "https://www.nconemap.gov/"
EJ = "U.S. EPA EJScreen 2024 (version 2.32), preserved copy on Harvard Dataverse"
EJ_URL = "https://doi.org/10.7910/DVN/RLR5AX"
MODELED = "Estimates are modeled, not directly surveyed, at the tract level."
MEDIAN_NOTE = ("Medians cannot be recombined. Values for selections are population-weighted averages of block-group "
               "medians and are approximations. The county value is the published ACS county median.")
ZIP_NOTE = "The source publishes this measure by ZIP code. Values were allocated to block groups, so nearby block groups share a value."
POINT_NOTE = "Locations were assigned to block groups by point location. Values for selections and for the county are totals."


def acs_rate(cat, title, subtitle, key, polarity, table, why, notes=()):
    return dict(cat=cat, title=title, subtitle=subtitle, acs=key, fmt="percent", polarity=polarity, source=ACS_TS, url=ACS_URL,
                table=table, notes=[ACS_NOTE, ACS_SERIES, COUNT_NOTE, *notes], why=why)


def acs_est(cat, title, subtitle, key, polarity, table, why, fmt="money", label="dollars", decimals=None, tract=False, notes=()):
    m = dict(cat=cat, title=title, subtitle=subtitle, acs=key, fmt=fmt, label=label, polarity=polarity, weight=True,
             source=ACS_TS, url=ACS_URL, table=table, tract=tract, notes=[ACS_NOTE, ACS_SERIES, MEDIAN_NOTE, *notes], why=why)
    if decimals:
        m["decimals"] = decimals
    return m


def places(title, subtitle, col, polarity, why, cat="Health"):
    return dict(cat=cat, title=title, subtitle=subtitle, col=col, year=2024, fmt="percent", polarity=polarity, weight=True,
                tract=True, source=PLACES, url=PLACES_URL, notes=[MODELED], why=why)


INDICATORS = [
    # ---------------------------------------------------------------- Economy
    acs_est("Economy", "Household Income", "Median household income", "income", 1, "B19013",
            "Household income shapes what a family can afford in housing, food, transportation, and savings. It is the most widely used summary of a neighborhood's economic position.",
            notes=["Dollar amounts are not adjusted for inflation across years."]),
    acs_rate("Economy", "Poverty", "Residents below the federal poverty level", "poverty", -1, "C17002",
             "Concentrated poverty limits access to quality housing, schools, and jobs. Research on neighborhood effects links it to weaker health and mobility outcomes for children."),
    acs_rate("Economy", "Deep Poverty", "Residents below half of the federal poverty level", "deep_poverty", -1, "C17002",
             "Households in deep poverty face the most severe material hardship. They are the least likely to be reached by programs tied to employment."),
    dict(cat="Economy", title="Child Poverty", subtitle="Children under 18 below the federal poverty level", col="A5_est", scale=100, year=2023,
         fmt="percent", polarity=-1, weight=True, source=ACS, url=ACS_URL, table="B17006", notes=[ACS_NOTE],
         why="Poverty in childhood has lasting effects on health, schooling, and adult earnings. The rate shows where families with children face the greatest economic strain."),
    acs_rate("Economy", "SNAP Participation", "Households receiving SNAP (food stamp) benefits", "snap", -1, "B22010",
             "SNAP participation marks households whose incomes are low enough to qualify for food assistance. It complements the poverty rate as a measure of economic need."),
    acs_rate("Economy", "Unemployment", "Civilian labor force that is unemployed", "unemployment", -1, "B23025",
             "Unemployment reduces household income and weakens attachment to the labor market. Persistent local unemployment signals a mismatch between residents and available jobs."),
    dict(cat="Economy", title="Prime-Age Employment", subtitle="Residents ages 25 to 54 who are employed", col="A8_est", scale=100, year=2023,
         fmt="percent", polarity=1, weight=True, source=ACS, url=ACS_URL, table="B23001", notes=[ACS_NOTE],
         why="The prime-age employment ratio captures attachment to work among adults in their main earning years. It is less sensitive to retirement and school enrollment than the unemployment rate."),
    acs_est("Economy", "Income Inequality", "Gini index of household income (0 = equal, 1 = unequal)", "gini", -1, "B19083",
            "The Gini index summarizes how unevenly income is distributed among households. High inequality within an area can coexist with a moderate median income.",
            fmt=None, label="index", decimals=2, tract=True),
    dict(cat="Economy", title="Small-Business Lending", subtitle="Loans to businesses with revenues under $1 million", col="K10b_cra_sb_rev_lt1m_count", year=2024,
         label="loans", polarity=1, tract=True, source="FFIEC Community Reinvestment Act aggregate flat files, 2024 (Table A1-1)", url="https://www.ffiec.gov/cra/",
         notes=["Counts are reported by census tract. Values for selections and for the county are simple averages of block-group values, not totals."],
         why="Access to credit allows small firms to start, hire, and grow. Lending volume to small businesses indicates how well capital reaches a neighborhood's commercial base."),
    dict(cat="Economy", title="All Small-Business Loans", subtitle="Small-business loan originations by CRA-reporting banks", col="K10_cra_sb_orig_count", year=2024,
         label="loans", polarity=1, tract=True, source="FFIEC Community Reinvestment Act aggregate flat files, 2024 (Table A1-1)", url="https://www.ffiec.gov/cra/",
         notes=["Counts cover large reporting banks only and are reported by census tract. Values for selections and for the county are simple averages of block-group values, not totals."],
         why="Total small-business lending reflects the flow of bank credit into an area's firms. Low volumes can indicate limited banking relationships."),
    dict(cat="Economy", title="SBA Loans", subtitle="SBA 7(a) and 504 loans per 10,000 residents, fiscal years 2023-2025", col="K8_sba_loans_per10k", year=2025,
         decimals=1, label="per 10,000 residents", polarity=1, weight=True, source="U.S. Small Business Administration, 7(a) and 504 loan data", url="https://data.sba.gov/",
         notes=["Borrower addresses were geocoded to block groups (90 percent matched). Most block groups have no loans in the period."],
         why="SBA-guaranteed loans extend credit to firms that may not qualify for conventional financing. Their distribution shows where that support reaches."),
    dict(cat="Economy", title="HUB-Certified Businesses", subtitle="NC Historically Underutilized Business certifications per 10,000 residents", col="K14_hub_cert_per10k", year=2026,
         decimals=1, label="per 10,000 residents", polarity=1, weight=True, source="NC Office for Historically Underutilized Businesses, Guilford County extract (July 2026)", url="https://www.doa.nc.gov/divisions/historically-underutilized-businesses-hub",
         notes=["Certification is voluntary and oriented to public procurement. It is not a census of business ownership. Addresses were geocoded to block groups (88 percent matched)."],
         why="Certification positions firms to compete for public contracts. The measure shows where procurement-ready businesses are located."),
    dict(cat="Economy", title="SBE-Certified Businesses", subtitle="NC Small Business Enterprise certifications per 10,000 residents", col="K15_sbe_cert_per10k", year=2026,
         decimals=1, label="per 10,000 residents", polarity=1, weight=True, source="NC Small Business Enterprise program, Guilford County extract (July 2026)", url="https://www.doa.nc.gov/",
         notes=["Certification is voluntary. Addresses were geocoded to block groups (90 percent matched). Most block groups have none."],
         why="Small Business Enterprise certification opens state contracting opportunities to small local firms."),
    dict(cat="Economy", title="Small-Firm Employment", subtitle="Private jobs in firms with fewer than 50 employees", col="K2_smallfirm_emp_share", year=2023,
         fmt="percent", weight=True, source=LODES, url=LODES_URL,
         notes=["Jobs are counted where people work, not where they live. Firm size refers to the whole firm, not the local establishment."],
         why="Small firms anchor neighborhood commercial corridors and are a common path to business ownership."),
    dict(cat="Economy", title="Young-Firm Employment", subtitle="Private jobs in firms three years old or younger", col="K5_youngfirm_emp_share", year=2023,
         fmt="percent", polarity=1, weight=True, source=LODES, url=LODES_URL,
         notes=["Jobs are counted where people work, not where they live."],
         why="Employment in young firms indicates recent business formation and local economic dynamism."),
    dict(cat="Economy", title="Jobs", subtitle="Jobs located in the block group", col="K2_wac_total_emp", year=2023,
         label="jobs", sum=True, source=LODES, url=LODES_URL,
         notes=["Jobs are counted where people work, not where they live. Values for selections and for the county are totals."],
         why="The number of jobs located in an area shows where employment is concentrated and how close residents live to work."),
    dict(cat="Economy", title="Business Establishments", subtitle="Businesses and other points of interest", col="K1_places_count", year=2026,
         label="establishments", sum=True, source=OVERTURE, url=OVERTURE_URL,
         notes=[POINT_NOTE, "Only places with a confidence score of 0.5 or higher are counted. Categories follow Overture's taxonomy, not NAICS."],
         why="The count of establishments describes the density of commercial and civic activity in a neighborhood."),
    dict(cat="Economy", title="Mortgage Originations", subtitle="Average home mortgage originations per year, 2019-2024", col="HMDA_K7_mean_orig_2019_2024", year=2024,
         decimals=1, label="loans per year", polarity=1, tract=True, source="FFIEC Home Mortgage Disclosure Act data, 2019-2024", url="https://ffiec.cfpb.gov/",
         notes=["Counts are reported by census tract. Values for selections and for the county are simple averages of block-group values, not totals."],
         why="Mortgage lending volume reflects housing market activity and access to home finance. Historically low lending marks areas of disinvestment."),
    # ---------------------------------------------------------------- Education
    acs_rate("Education", "Bachelor's Degree", "Adults 25 and older with a bachelor's degree or higher", "bachelors", 1, "B15003",
             "Educational attainment is closely tied to earnings, employment stability, and health. It also reflects the human capital available to local employers and institutions."),
    acs_rate("Education", "No High School Diploma", "Adults 25 and older without a high school diploma or equivalent", "lt_hs", -1, "B15003",
             "Adults without a high school credential face the narrowest job prospects and the lowest earnings. The measure identifies where adult education and training are most needed."),
    dict(cat="Education", title="Preschool Enrollment", subtitle="Children ages 3 and 4 enrolled in school", col="B6_est", scale=100, year=2023,
         fmt="percent", polarity=1, weight=True, source=ACS, url=ACS_URL, table="B14003",
         notes=[ACS_NOTE, "The number of children ages 3 and 4 in a block group is small, so estimates are especially imprecise."],
         why="Early education supports school readiness and later achievement. Enrollment gaps point to barriers of cost and access."),
    # ---------------------------------------------------------------- Housing
    acs_rate("Housing", "Homeownership", "Occupied housing units that are owner-occupied", "homeown", 1, "B25003",
             "Homeownership is the main source of household wealth for most families. Higher ownership is associated with residential stability and neighborhood investment."),
    acs_est("Housing", "Home Value (ACS)", "Median value of owner-occupied homes, as reported by owners", "home_value", 1, "B25077",
            "Home value reflects accumulated housing wealth and market demand. Persistent gaps across neighborhoods often trace to historical patterns of lending and investment.",
            notes=["Dollar amounts are not adjusted for inflation across years."]),
    dict(cat="Housing", title="Home Value (Assessed)", subtitle="Median assessed value of residential parcels", col="E4_median_home_value", year=2026, zero_na=True,
         fmt="money", label="dollars", polarity=1, weight=True, source=PARCELS + " (current assessment)", url=PARCEL_URL,
         notes=["Parcels are assigned to block groups by location. Values for selections and for the county are population-weighted averages of block-group medians and are approximations.",
                "Two block groups with a recorded median of $0 are shown as not available."],
         why="Assessed value is the county's own record of property worth and the basis for the tax levy. It is the home-value measure used in the Neighborhood Vitality Index."),
    acs_est("Housing", "Gross Rent", "Median gross rent, including utilities", "rent", None, "B25064",
            "Rent levels determine what renter households must earn to live in a neighborhood. Rising rents can signal both demand and displacement pressure.",
            notes=["Dollar amounts are not adjusted for inflation across years. Many block groups have too few renters for an estimate."]),
    acs_rate("Housing", "Renter Cost Burden", "Renter households paying 30 percent or more of income for rent", "rent_burden", -1, "B25070",
             "Households that spend a large share of income on rent have less for food, health care, and savings. Cost burden is a standard measure of housing affordability."),
    acs_rate("Housing", "Severe Renter Cost Burden", "Renter households paying 50 percent or more of income for rent", "severe_rent_burden", -1, "B25070",
             "Renters who spend half of their income on housing are at high risk of eviction and homelessness after any loss of income."),
    acs_rate("Housing", "Owner Cost Burden", "Owner households paying 30 percent or more of income for housing costs", "owner_burden", -1, "B25091",
             "Cost-burdened owners have difficulty keeping up with maintenance, taxes, and insurance. Older owners on fixed incomes are especially exposed."),
    acs_rate("Housing", "Housing Vacancy", "Housing units that are vacant", "vacancy", -1, "B25002",
             "Elevated vacancy can indicate weak housing demand and disinvestment. Vacant units also affect the safety and property values of surrounding blocks."),
    acs_rate("Housing", "Older Housing", "Housing units built before 1950", "pre1950", None, "B25034",
             "Older housing carries higher maintenance costs and a greater risk of lead paint and outdated systems. It can also be a neighborhood's historic and architectural asset."),
    acs_rate("Housing", "Mobile Homes", "Housing units that are mobile homes", "mobile_home", None, "B25024",
             "Manufactured housing is an important source of unsubsidized affordable housing. Residents often own the home but not the land, which limits their security."),
    dict(cat="Housing", title="Eviction Judgments", subtitle="Eviction judgments per 100 renter households", col="E10_eviction_rate", year=2016,
         decimals=1, label="per 100 renter households", polarity=-1, weight=True, source="Eviction Lab, Princeton University (legacy validated series)", url="https://evictionlab.org/",
         notes=["The most recent valid year in the series is 2016. Values were crosswalked from 2010 to 2020 block groups. Current conditions may differ."],
         why="Eviction disrupts employment, schooling, and health, and it leaves a record that restricts future housing options. High rates signal housing instability among renters."),
    dict(cat="Housing", title="Eviction Filings", subtitle="Eviction filings per 100 renter households", col="E10_filing_rate", year=2016,
         decimals=1, label="per 100 renter households", polarity=-1, weight=True, source="Eviction Lab, Princeton University (legacy validated series)", url="https://evictionlab.org/",
         notes=["Average of the three most recent valid years, ending in 2016. Values were crosswalked from 2010 to 2020 block groups. One household can receive several filings in a year."],
         why="A filing appears on a tenant's record even when no judgment follows. Filing rates show how often landlords use the court process."),
    dict(cat="Housing", title="Foreclosures", subtitle="Foreclosure-flagged parcels per 1,000 residential parcels", col="E6_foreclosure_rate_per1k_res", year=2026,
         decimals=1, label="per 1,000 residential parcels", polarity=-1, weight=True, source="Guilford County GIS Data Hub, parcel foreclosure layer (July 8, 2026)", url=PARCEL_URL,
         why="Foreclosure removes household wealth and can leave properties vacant. Clusters of foreclosures depress nearby values."),
    dict(cat="Housing", title="Out-of-State Owners", subtitle="Residential parcels with an owner mailing address outside North Carolina", col="E2_pct_absentee_owner", scale=100, year=2026,
         fmt="percent", polarity=-1, weight=True, source=PARCELS + " (current assessment)", url=PARCEL_URL,
         notes=["This is a proxy for absentee and investor ownership. In-state investors and limited liability companies are not identified."],
         why="Absentee ownership is associated with lower maintenance investment and weaker ties between owners and the neighborhood."),
    dict(cat="Housing", title="Recent Home Sales", subtitle="Residential parcels sold since 2023", col="E8_pct_recent_turnover_3yr", scale=100, year=2026,
         fmt="percent", weight=True, source=PARCELS, url=PARCEL_URL,
         why="Sales turnover measures housing market activity. Very high turnover can indicate investor activity or displacement, and very low turnover a stagnant market."),
    dict(cat="Housing", title="Vacant Land", subtitle="Parcels classified as vacant land", col="E7_pct_vacant_land", scale=100, year=2026,
         fmt="percent", weight=True, source=PARCELS + " (current assessment)", url=PARCEL_URL,
         why="Vacant parcels can be sites of blight or opportunities for infill housing and commercial development."),
    dict(cat="Housing", title="Year Built", subtitle="Median year built, residential parcels", col="E5_median_year_built", year=2026,
         fmt="plain", label="year", weight=True, source=PARCELS + " (current assessment)", url=PARCEL_URL,
         notes=["Values for selections and for the county are population-weighted averages of block-group medians and are approximations."],
         why="The age of the housing stock shapes repair needs, energy costs, and exposure to hazards such as lead paint."),
    # ---------------------------------------------------------------- Health
    places("Social & Emotional Support", "Adults who lack social and emotional support", "PLACES_EMOTIONSPT", -1,
           "Social and emotional support buffers stress and is associated with better physical and mental health. Its absence marks social isolation within a community."),
    dict(cat="Health", title="Low Birthweight", subtitle="Births under 2,500 grams, 2022-2023 pooled", col="G8_lbw_pct_2223", year=2023,
         fmt="percent", polarity=-1, weight=True, tract=True, source=GCHD, url="https://www.guilfordcountync.gov/",
         notes=["Tracts with fewer than 20 pooled births are suppressed and shown as not available."],
         why="Low birthweight is a sensitive marker of maternal health, chronic stress, and access to prenatal care. It also predicts later developmental and health risks for the child."),
    dict(cat="Health", title="Life Expectancy", subtitle="Life expectancy at birth, 2016-2020", col="G7_life_expectancy_1620", year=2020,
         decimals=1, label="years", polarity=1, weight=True, tract=True, source=GCHD, url="https://www.guilfordcountync.gov/",
         notes=["Estimates were produced for 2010 census tracts and assigned to 2020 tracts by a population-weighted crosswalk. Tracts suppressed at the source are shown as not available."],
         why="Life expectancy is the most direct summary of population health. Differences between neighborhoods reflect cumulative differences in living conditions and access to care."),
    places("Fair or Poor Health", "Adults reporting fair or poor health", "PLACES_GHLTH", -1,
           "Self-rated health is a reliable predictor of illness and mortality. It summarizes the overall burden of chronic conditions in a community."),
    places("Uninsured Adults", "Adults ages 18 to 64 without health insurance", "PLACES_ACCESS2", -1,
           "Adults without insurance are more likely to delay care and to face medical debt. Coverage gaps point to barriers in access to preventive and primary care."),
    places("Diabetes", "Adults with diagnosed diabetes", "PLACES_DIABETES", -1,
           "Diabetes is among the chronic conditions most strongly associated with social and economic conditions. It is a leading cause of disability and early death."),
    places("High Blood Pressure", "Adults with high blood pressure", "PLACES_BPHIGH", -1,
           "High blood pressure is a major risk factor for heart disease and stroke. It is often manageable with regular primary care."),
    places("Obesity", "Adults with obesity", "PLACES_OBESITY", -1,
           "Obesity raises the risk of diabetes, heart disease, and other chronic conditions. Rates reflect the local food and activity environment as well as individual factors."),
    places("Smoking", "Adults who currently smoke", "PLACES_CSMOKING", -1,
           "Tobacco use remains the leading preventable cause of death. Smoking rates are highest where economic stress is greatest."),
    places("Frequent Mental Distress", "Adults reporting 14 or more days of poor mental health in the past month", "PLACES_MHLTH", -1,
           "Frequent mental distress indicates a sustained burden of stress, anxiety, or depression. Residents in several local studies have named mental health as a top concern."),
    places("Food Insecurity", "Adults who experienced food insecurity in the past 12 months", "PLACES_FOODINSECU", -1,
           "Food insecurity harms health and child development and forces trade-offs with rent and medicine."),
    places("Housing Insecurity", "Adults who experienced housing insecurity in the past 12 months", "PLACES_HOUSINSECU", -1,
           "Difficulty paying for housing is a source of chronic stress and often precedes eviction or a forced move."),
    places("Dental Visits", "Adults who visited a dentist in the past year", "PLACES_DENTAL", 1,
           "Regular dental care prevents pain, infection, and tooth loss. Dental visits are a sensitive indicator of access to affordable care."),
    dict(cat="Health", title="Pollution Burden", subtitle="Average national percentile on six EJScreen pollution measures", col="G9_ejscreen_pollution_burden", year=2024,
         decimals=1, label="percentile", polarity=-1, weight=True, source=EJ, url=EJ_URL,
         notes=["The six measures are fine particulates, ozone, diesel particulates, toxic releases to air, traffic proximity, and lead paint. A higher percentile means greater exposure than other U.S. block groups."],
         why="Exposure to air pollution and traffic raises the risk of asthma, heart disease, and other conditions. Burdens often fall on neighborhoods near highways and industry."),
    dict(cat="Health", title="Lead Paint Risk", subtitle="Housing units built before 1960", col="G10_lead_paint_pre1960_pct", year=2024,
         fmt="percent", polarity=-1, weight=True, source=EJ, url=EJ_URL,
         why="Homes built before 1960 are likely to contain lead-based paint. Lead exposure in early childhood causes lasting cognitive harm."),
    # ---------------------------------------------------------------- Safety
    dict(cat="Safety", title="Violent Crime (2014-2018)", subtitle="Violent crimes per 1,000 residents, 2014-2018", col="I1_uncg_violent_rate", year=2018,
         decimals=1, label="per 1,000 residents", polarity=-1, weight=True, source="UNCG Center for Housing and Community Studies, three-agency build (Greensboro Police, High Point Police, Guilford County Sheriff)", url="https://chcs.uncg.edu/",
         notes=["These records are eight to twelve years old and describe the period before the current data. Values were crosswalked from 2010 to 2020 block groups. Rates can be very high where few people live."],
         why="Violence harms victims directly and shapes how safe residents feel in public space. Exposure to violence affects children's health and schooling."),
    dict(cat="Safety", title="Property Crime (2014-2018)", subtitle="Property crimes per 1,000 residents, 2014-2018", col="I2_uncg_property_rate", year=2018,
         decimals=1, label="per 1,000 residents", polarity=-1, weight=True, source="UNCG Center for Housing and Community Studies, three-agency build (Greensboro Police, High Point Police, Guilford County Sheriff)", url="https://chcs.uncg.edu/",
         notes=["These records are eight to twelve years old and describe the period before the current data. Values were crosswalked from 2010 to 2020 block groups. Rates are very high in commercial areas where few people live."],
         why="Property crime imposes costs on households and businesses and can discourage investment."),
    # ---------------------------------------------------------------- Engagement
    dict(cat="Engagement", title="Census Self-Response", subtitle="Households that self-responded to the 2020 Census", col="J8_self_response", year=2020,
         fmt="percent", polarity=1, weight=True, tract=True, source="U.S. Census Bureau, 2020 Census self-response rates", url="https://www.census.gov/",
         why="Self-response to the census reflects trust in public institutions and the reach of civic outreach. It also affects the accuracy of the counts used to allocate resources."),
    dict(cat="Engagement", title="Voter Turnout", subtitle="Registered voters who voted in the November 2024 general election", col="J3_turnout_2024_rate", year=2024,
         fmt="percent", polarity=1, num="J3_voted_2024_count", den="J2_reg_voters_count",
         source="North Carolina State Board of Elections voter registration and history files", url="https://www.ncsbe.gov/",
         notes=["Registrant addresses were geocoded to block groups. The denominator is the July 2026 registration snapshot, not the November 2024 roll, which biases rates slightly.",
                "Values for selections and for the county are recomputed from the counts of voters and registrants."],
         why="Voting is the most common form of political participation. Turnout indicates how fully a neighborhood's residents are represented in public decisions."),
    dict(cat="Engagement", title="Economic Connectedness", subtitle="Share of friends with high incomes among residents with low incomes (relative to their population share)", col="J5_econ_connectedness", year=2022,
         decimals=2, label="index", polarity=1, weight=True, source=SCA, url=SCA_URL, notes=[ZIP_NOTE],
         why="Friendships that cross income lines are among the strongest known predictors of upward economic mobility for children."),
    dict(cat="Engagement", title="Volunteering", subtitle="Residents who belong to volunteering or activism groups", col="J7a_volunteering", scale=100, year=2022,
         fmt="percent", polarity=1, weight=True, source=SCA, url=SCA_URL, notes=[ZIP_NOTE, "The measure is based on membership in online groups and understates total volunteering."],
         why="Volunteering builds the relationships and organizations that communities rely on to solve shared problems."),
    dict(cat="Engagement", title="Religious Organizations", subtitle="Places of worship and religious organizations", col="J4_religious_count", year=2026,
         label="organizations", sum=True, source=OVERTURE, url=OVERTURE_URL, notes=[POINT_NOTE],
         why="Congregations are long-standing anchors of social support, service delivery, and civic leadership in many neighborhoods."),
    dict(cat="Engagement", title="Distance to a Library", subtitle="Miles to the nearest public library", col="J10_library_dist_mi", year=2024,
         decimals=1, label="miles", polarity=-1, weight=True, source="Institute of Museum and Library Services, Public Libraries Survey, fiscal year 2024", url="https://www.imls.gov/",
         notes=["Distance is measured in a straight line from the block group's internal point."],
         why="Public libraries provide free internet access, learning programs, and gathering space. Distance limits their use."),
    # ---------------------------------------------------------------- Access
    acs_rate("Access", "Households Without a Vehicle", "Occupied housing units with no vehicle available", "no_vehicle", -1, "B25044",
             "In a county with limited transit coverage, a household without a vehicle has restricted access to jobs, groceries, and health care."),
    places("Lack of Transportation", "Adults who lacked reliable transportation in the past 12 months", "PLACES_LACKTRPT", -1,
           "Unreliable transportation causes missed work, missed medical appointments, and difficulty reaching food and services.", cat="Access"),
    dict(cat="Access", title="Food Desert Designation", subtitle="Residents in low-income, low-access tracts (half mile urban, 10 miles rural)", col="FARA_LILATracts_halfAnd10", scale=100, year=2019,
         fmt="percent", polarity=-1, weight=True, tract=True, breaks=[50], class_labels=["Not designated", "Designated"], source=FARA, url=FARA_URL,
         notes=["The designation is a yes or no flag for each tract, crosswalked from 2010 to 2020 tracts. A block group shows 100 percent when its tract is designated and 0 percent when it is not. For a selection or the county, the value is the share of residents living in designated tracts."],
         why="Distance from a full-service grocery store, combined with low income, constrains diet quality. The designation identifies areas where healthy food is hardest to reach."),
    dict(cat="Access", title="Low Food Access", subtitle="Residents living more than half a mile from a supermarket", col="FARA_lapophalfshare", year=2019,
         fmt="percent", polarity=-1, weight=True, tract=True, source=FARA, url=FARA_URL,
         notes=["Values were crosswalked from 2010 to 2020 tracts. The half-mile standard is strict for suburban and rural areas, where most residents drive."],
         why="Proximity to a supermarket matters most for households without a vehicle."),
    dict(cat="Access", title="Supermarkets", subtitle="SNAP-authorized supermarkets, grocery stores, and superstores", col="H2_supermarket_count", year=2026,
         label="stores", polarity=1, sum=True, source="USDA Food and Nutrition Service, SNAP authorized retailer file", url="https://www.fns.usda.gov/snap/retailer-locator",
         notes=[POINT_NOTE, "Only 85 block groups contain a store."],
         why="Full-service food stores are the main source of fresh and affordable groceries."),
    dict(cat="Access", title="Walkability", subtitle="EPA National Walkability Index (1 to 20)", col="SLD_NatWalkInd", year=2021,
         decimals=1, label="index", polarity=1, weight=True, source=SLD, url=SLD_URL,
         notes=["Values were published for 2010 block groups and joined to 2020 block groups directly or through a tract crosswalk."],
         why="Walkable street networks and a mix of nearby destinations support physical activity and reduce dependence on a car."),
    dict(cat="Access", title="Jobs Within Reach", subtitle="Jobs within a 45-minute drive", col="SLD_D5AR", year=2021,
         label="jobs", polarity=1, weight=True, source=SLD, url=SLD_URL,
         notes=["Values were published for 2010 block groups and joined to 2020 block groups directly or through a tract crosswalk."],
         why="The number of jobs reachable in a reasonable commute shapes residents' employment options."),
    acs_rate("Access", "Broadband Subscription", "Households with a broadband internet subscription", "broadband", 1, "B28002",
             "Home broadband is now required for school, job applications, telehealth, and many public services. Subscription gaps mark the digital divide."),
    acs_rate("Access", "Computer Ownership", "Households with a computer, tablet, or smartphone", "computer", 1, "B28001",
             "A computing device is the precondition for using the internet at home."),
    acs_rate("Access", "Mobile-Only Internet", "Households whose only internet subscription is a cellular data plan", "mobile_only", -1, "B28002",
             "Households that rely on a phone plan alone face data limits and small screens that make schoolwork and job applications difficult."),
    dict(cat="Access", title="Broadband Availability", subtitle="Locations with service of at least 100/20 Mbps available", col="M3_pct_served_100_20", year=2025,
         fmt="percent", polarity=1, weight=True, source=BDC, url=BDC_URL,
         notes=["Availability is reported by providers and can overstate actual service."],
         why="Availability measures whether adequate service can be purchased at an address. It differs from subscription, which also depends on cost."),
    dict(cat="Access", title="Fiber Availability", subtitle="Locations with fiber internet service available", col="M3_pct_fiber", year=2025,
         fmt="percent", polarity=1, weight=True, source=BDC, url=BDC_URL,
         notes=["Availability is reported by providers and can overstate actual service."],
         why="Fiber is the most capable and durable broadband technology. Its footprint shows where recent network investment has gone."),
    # ---------------------------------------------------------------- Benchmarks
    dict(cat="Benchmarks", title="Child Opportunity Index", subtitle="Child Opportunity Index 3.0, national z-score, 2023", col="Y4", year=2023,
         decimals=2, label="z-score", polarity=1, weight=True, tract=True, source="diversitydatakids.org, Child Opportunity Index 3.0", url="https://www.diversitydatakids.org/child-opportunity-index",
         notes=["Unlike the Neighborhood Vitality Index, this score is standardized against all U.S. tracts. It was a criterion measure in validating the index (r = .87)."],
         why="The Child Opportunity Index combines education, health, and economic conditions that shape children's development."),
    dict(cat="Benchmarks", title="Upward Mobility", subtitle="Average adult income percentile of children raised in low-income families", col="Y1", scale=100, year=2015,
         decimals=1, label="percentile", polarity=1, weight=True, tract=True, source="Opportunity Atlas (Chetty et al., 2018)", url="https://www.opportunityatlas.org/",
         notes=["The measure follows children born from 1978 to 1983 whose parents were at the 25th income percentile. Incomes were measured in 2014 and 2015. It describes the neighborhoods of a generation ago. It was a criterion measure in validating the index (r = .76). Values were crosswalked from 2010 to 2020 tracts."],
         why="Upward mobility is the outcome the index was designed to anticipate: whether children from low-income families do better as adults."),
    dict(cat="Benchmarks", title="Social Vulnerability", subtitle="CDC/ATSDR Social Vulnerability Index, overall percentile, 2022", col="SVI_RPL_THEMES", scale=100, year=2022,
         decimals=1, label="percentile", polarity=-1, weight=True, tract=True, source="CDC/ATSDR Social Vulnerability Index, 2022", url="https://www.atsdr.cdc.gov/place-health/php/svi/",
         notes=["A higher percentile means greater vulnerability than other North Carolina tracts. Unlike the Neighborhood Vitality Index, the SVI includes demographic composition among its inputs."],
         why="The Social Vulnerability Index is widely used in emergency planning and public health to identify communities that need support during disasters."),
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


def write_wide(n, wide, prefix):
    """One CSV with a column per year: id,y_2020,y_2021,..."""
    path = os.path.join(ROOT, "data", "metric", f"{prefix}{n}.csv")
    wide = wide.sort_index()
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id"] + [f"y_{int(y)}" for y in wide.columns])
        for gid, row in wide.iterrows():
            w.writerow([gid] + ["" if pd.isna(v) else repr(round(float(v), 4)) for v in row])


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
    acs = None
    acs_path = os.path.join(ROOT, "data", "source", "acs_2020_2023.csv")
    if os.path.exists(acs_path):
        acs = pd.read_csv(acs_path, dtype={"id": str})
    for m in INDICATORS:
        n += 1
        years = None
        world = None
        if m.get("acs"):
            sub = acs[acs.key == m["acs"]]
            bg = sub[sub.id != "county"]
            years = sorted(bg.year.unique())
            is_rate = bg.num.notna().any()
            if is_rate:
                write_wide(n, bg.pivot(index="id", columns="year", values="num") * 100, "r")
                write_wide(n, bg.pivot(index="id", columns="year", values="den"), "d")
            else:
                write_wide(n, bg.pivot(index="id", columns="year", values="value"), "r")
                world = {f"y_{int(r.year)}": round(float(r.value), 4) for r in sub[sub.id == "county"].itertuples() if pd.notna(r.value)}
            s = bg[bg.year == years[-1]].set_index("id").value
        else:
            s = pd.to_numeric(flat[m["col"]], errors="coerce") * m.get("scale", 1)
            if m.get("zero_na"):
                s = s.where(s != 0)
            if m.get("num"):
                # true numerator and denominator: the Explorer recomputes the rate for any selection
                write_metric(n, pd.to_numeric(flat[m["num"]], errors="coerce") * 100, m["year"])
                write_metric(n, pd.to_numeric(flat[m["den"]], errors="coerce"), m["year"], prefix="d")
            else:
                write_metric(n, s, m["year"])
        c = dict(metric=f"m{n}", category=m["cat"], title=m["title"], subtitle=m["subtitle"])
        if m.get("polarity"):
            c["polarity"] = m["polarity"]
        for k_src, k_dst in (("fmt", "format"), ("label", "label"), ("decimals", "decimals"), ("breaks", "breaks"),
                             ("class_labels", "class_labels"), ("sum", "sum")):
            if m.get(k_src):
                c[k_dst] = m[k_src]
        if m.get("weight"):
            c["weight"] = True
        if world:
            c["world_val"] = world
        config.append(c)
        about = [f"Source: {m['source']}." + (f" Table {m['table']}." if m.get("table") else "")]
        if m.get("tract"):
            about.append(TRACT_NOTE)
        about += list(m.get("notes", []))
        own_agg = any(k in x for x in m.get("notes", []) for k in ("approximations", "share of residents", "recomputed", "totals", "simple averages"))
        if m.get("weight") and not own_agg:
            about.append("Values for selections and for the county are population-weighted averages of block-group values.")
        about.append(f"Coverage: {int(s.notna().sum())} of 338 block groups" + (f" in {years[-1]}" if years else "") + f". Compiled for {VERSION}.")
        write_meta(n, m["title"], m["subtitle"] + ".", m["why"], " ".join(x for x in about if x),
                   f"[{m['source'].split(',')[0].split(' (')[0]}]({m['url']})")

    # government parcels: counts per block group, drawn with a parcel overlay (see pull_government_parcels.py)
    gov_path = os.path.join(ROOT, "data", "source", "government_parcels_by_bg.csv")
    if os.path.exists(gov_path):
        gov = pd.read_csv(gov_path, dtype={"id": str}).set_index("id")
        everyone = ["county", "greensboro", "highpoint", "education", "gha", "hpha"]
        # (column, title, subtitle, layers switched on, unit, position in the tab)
        # Listed in metric-id order, which stays fixed; the last field sets the order on screen.
        entries = [
            ("any", "All Government Parcels", "Parcels owned by the six public bodies on this tab", everyone, "parcels", 0),
            ("county", "Guilford County", "Parcels owned by Guilford County", ["county"], "parcels", 1),
            ("greensboro", "City of Greensboro", "Parcels owned by the City of Greensboro", ["greensboro"], "parcels", 2),
            ("highpoint", "City of High Point", "Parcels owned by the City of High Point", ["highpoint"], "parcels", 3),
            ("acres", "Government-Owned Acres", "Acres in parcels owned by the six public bodies on this tab", everyone, "acres", 7),
            ("education", "Board of Education", "Parcels owned by the Guilford County Board of Education", ["education"], "parcels", 4),
            ("gha", "Greensboro Housing Authority", "Parcels owned by the Housing Authority of the City of Greensboro", ["gha"], "parcels", 5),
            ("hpha", "High Point Housing Authority", "Parcels owned by the Housing Authority of the City of High Point", ["hpha"], "parcels", 6),
        ]
        about = ("Source: Guilford County GIS, parcel layer of the current tax roll (retrieved December 21, 2026). "
                 "Ownership follows the owner name on the tax record, including the spellings and abbreviations found there. "
                 "The six public bodies are Guilford County, the City of Greensboro, the City of High Point, the Guilford County "
                 "Board of Education, and the housing authorities of Greensboro and High Point. A parcel held jointly by two "
                 "of them is counted for each and once in the combined total. The Board of Education layer includes four "
                 "parcels still titled to the former Greensboro and High Point city school boards. Other public bodies are "
                 "not included: redevelopment commissions, ABC boards, community colleges, and other towns. Parcels are "
                 "assigned to the block group that contains them. Values for selections and for the county are totals. "
                 "Rights-of-way and other land without a parcel record are not shown. Confirm ownership with the Register "
                 "of Deeds before any transaction.")
        placed = []
        for col, title, subtitle, owners, label, pos in entries:
            n += 1
            write_metric(n, gov[col], 2026)
            placed.append((pos, dict(metric=f"m{n}", category="Government Parcels", title=title, subtitle=subtitle,
                                     label=label, sum=True, overlay=owners)))
            write_meta(n, title, subtitle + ".",
                       "Publicly owned land is a direct lever for community development. Public bodies can use it for parks, "
                       "schools, facilities, affordable housing, and infill without first acquiring a site.",
                       about, "[Guilford County GIS](https://www.guilfordcountync.gov/)")
        for i, (pos, entry) in enumerate(sorted(placed, key=lambda t: t[0])):
            config.insert(11 + i, entry)

    with open(os.path.join(ROOT, "data", "data.json"), "w") as fh:
        json.dump(config, fh, indent=2)

    # selection groups
    groups = {"Pilot Area": {}, "Municipality": {}, "ZIP Code": {}, "Vitality Category": {}, "Census Tract": {}}
    gso = {"112.01", "112.02", "113", "114", "115"}
    hp = {"138", "139", "142", "143"}
    groups["Pilot Area"]["Greensboro pilot tracts"] = [g for g in ids if bg_label(g)[0] in gso]
    groups["Pilot Area"]["High Point pilot tracts"] = [g for g in ids if bg_label(g)[0] in hp]
    # municipalities and ZIP codes: built from Census TIGERweb boundaries (see README)
    geo_path = os.path.join(ROOT, "data", "source", "place_zip_groups.json")
    if os.path.exists(geo_path):
        gg = json.load(open(geo_path))
        placed = set()
        for name in sorted(gg["places"], key=lambda k: (-len(gg["places"][k]), k)):
            groups["Municipality"][name] = gg["places"][name]
            placed.update(gg["places"][name])
        groups["Municipality"]["Unincorporated & other"] = [g for g in ids if g not in placed]
        for z in sorted(gg["zips"]):
            groups["ZIP Code"][f"ZIP {z}"] = gg["zips"][z]
    for lab in ("1 Very Low Vitality", "2 Low Vitality", "3 Moderate Vitality", "4 High Vitality", "5 Very High Vitality"):
        groups["Vitality Category"][lab[2:]] = [g for g in ids if scored.loc[g, "GCNVI_category"] == lab]
    tracts = {}
    for g in ids:
        tracts.setdefault(bg_label(g)[0], []).append(g)
    for t in sorted(tracts, key=float):
        groups["Census Tract"][f"Tract {t}"] = tracts[t]
    groups = {k: v for k, v in groups.items() if v}
    with open(os.path.join(ROOT, "src", "assets", "neighborhod-groups.json"), "w") as fh:
        json.dump(groups, fh, indent=1)

    # bulk download
    zpath = os.path.join(ROOT, "public", "downloads", "gcnvi-explorer-data.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        cols = {}
        for c in config:
            k = c["metric"][1:]
            d = pd.read_csv(os.path.join(ROOT, "data", "metric", f"r{k}.csv"), dtype={"id": str}).set_index("id")
            dpath = os.path.join(ROOT, "data", "metric", f"d{k}.csv")
            if os.path.exists(dpath):
                d = d / pd.read_csv(dpath, dtype={"id": str}).set_index("id")
            for col in d.columns:
                cols[f"{c['metric']}_{col}"] = d[col].round(4)
        wide = pd.DataFrame(cols, index=ids)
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
