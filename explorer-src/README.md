# Guilford County Neighborhood Explorer

A rebuild of the Charlotte/Mecklenburg Quality of Life Explorer for Guilford County, with the
Guilford County Neighborhood Vitality Index (GCNVI) as a map layer.

This folder holds the source. The built site is in `../explorer/` and is served by GitHub Pages
at `/GCNVI/explorer/`. The original map at the repository root is unchanged.

## Origin & license

Forked from [tobinbradley/quality-of-life-explorer](https://github.com/tobinbradley/quality-of-life-explorer)
v4.2.0 (commit of January 2, 2024), created by Mecklenburg County, the City of Charlotte, and UNC Charlotte.
MIT license; see `LICENSE`. Stack: Svelte 4, Vite 4, MapLibre GL, ApexCharts, Tailwind CSS.

## Contents

- 338 block groups (2020 Census), keyed on the 12-digit GEOID.
- 95 measures in ten tabs: the GCNVI composite, its ten components, eight government-parcel measures, and 76 indicators.
- A Government Parcels tab that draws 3,026 parcels as six map layers: Guilford County, the City of Greensboro, the City of High Point, the Board of Education, and the Greensboro and High Point housing authorities.
- 21 American Community Survey measures carry four periods (2016-2020 through 2019-2023).
- Selection groups: pilot areas, 10 municipalities, 28 ZIP codes, vitality categories, 126 census tracts.
- All Explorer features: tabbed measure menu, choropleth with legend, click and group selection,
  selected-versus-county values, table, distribution and trend charts, time slider, metadata, search,
  print report, embed page, per-measure and bulk downloads, shareable addresses, offline caching.

## What changed from the Mecklenburg code

| Area | Change |
| --- | --- |
| Classification | A measure may set fixed class breaks (`breaks`) and class names (`class_labels`) in `data/data.json`. The composite uses the GCNVI cutpoints. Other measures keep the original ckmeans breaks. |
| Color | A measure with `polarity` (+1 or -1) draws red to green, with green as the direction of greater vitality. Measures without a direction draw in a neutral ramp. Areas without data draw gray. |
| Aggregation | ACS rates and voter turnout carry true numerators and denominators, so selections and the county are recomputed from counts. `weight: true` attaches block-group population (`data/weights.csv`) as the weight for other measures. Index scores use simple averages. Counts flagged `sum` are totaled. |
| Parcel overlay | A measure with `overlay` (a list of owners) leaves block groups unshaded and draws parcel layers instead, with a switch for each layer in the legend. |
| Search | Mecklenburg's API is replaced by local tract, block group, town, ZIP and pilot-area search, plus the U.S. Census Bureau geocoder for street addresses. |
| Basemap | OpenFreeMap "positron" style (`.env`). The data layer still draws if the tile host cannot be reached. |
| Contact | The mail form is replaced by links to the repository. |
| Branding | Mecklenburg and Charlotte seals, text, links and the analytics tag are removed. |

## Data sources in this folder

| File | Content | How it was made |
| --- | --- | --- |
| `data/source/acs_2020_2023.csv` | ACS counts, rates and medians for four periods | `build/pull_acs.py`, from the Census Bureau's table-based summary files. No API key is needed. Every 2019-2023 value reproduces the GCNVI v10.6 flat file exactly. |
| `data/source/place_zip_groups.json` | Block groups in each municipality and ZIP code | Census TIGERweb boundaries (incorporated places; 2020 ZIP Code Tabulation Areas). A block group joins a municipality when at least half of its area lies inside. Each block group joins the ZIP code that covers most of it. These groups are approximate. |
| `public/data/parcels/government.geojson`, `data/source/government_parcels_by_bg.csv` | Government-owned parcels and their counts per block group | `build/pull_government_parcels.py`, from the Guilford County GIS parcel layer (current tax roll, retrieved December 21, 2026). The script documents the ownership rule. Requires `shapely`. |
| `data/weights.csv` | Block-group population | From `../data/gcnvi_blockgroups.geojson`. |

## Rebuilding

```
python build/pull_acs.py                      # only when adding ACS years or measures
python build/pull_government_parcels.py --geojson ../data/gcnvi_blockgroups.geojson   # to refresh parcel ownership
python build/make_guilford_data.py --flatfile GCNVI_v10_6_FlatFile.csv \
    --scored ../data/GCNVI_v1_Scored_Dataset.csv --geojson ../data/gcnvi_blockgroups.geojson
npm install
npm run build
rm -rf ../explorer && cp -r dist ../explorer
```

The flat file is not in this repository because it carries fields flagged REVIEW for publication.
`make_guilford_data.py` exports only the measures listed in the script. To add a measure, add one
entry to `INDICATORS` and rebuild.

## Excluded on purpose

- The twelve REVIEW fields: raw AGS CrimeRisk indexes, demographic-composition fields, and
  owner-demographic HUB subsets. The Personal Safety component appears only as a standardized score.
- Sources with redistribution limits: Area Deprivation Index, Distressed Communities Index,
  HUD/USPS vacancy data, and Candid nonprofit records.
- Measures with partial county coverage: code violations and building permits.

## Known limits

- ACS periods overlap, so year-to-year change is smoothed. Dollar amounts are not inflation-adjusted.
- Margins of error are not displayed. Block-group estimates are imprecise.
- Medians (income, home value, rent) cannot be recombined. Selection values are population-weighted averages.
- Tract-level measures repeat across the block groups of a tract. The metadata for each measure says so.
- Three ACS measures (child poverty, prime-age employment, preschool enrollment) carry 2023 only,
  because their flat-file derivations could not be reproduced exactly from the public tables.
- Scores are relative to Guilford County and support no cross-county comparison.
