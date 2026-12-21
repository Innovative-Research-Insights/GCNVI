# Guilford County Neighborhood Explorer (proof of concept)

A rebuild of the Charlotte/Mecklenburg Quality of Life Explorer for Guilford County, with the
Guilford County Neighborhood Vitality Index (GCNVI) as a map layer.

This folder holds the source. The built site is in `../explorer/` and is served by GitHub Pages
at `/GCNVI/explorer/` once this branch is merged. The existing map at the repository root is unchanged.

## Origin & license

Forked from [tobinbradley/quality-of-life-explorer](https://github.com/tobinbradley/quality-of-life-explorer)
v4.2.0 (commit of January 2, 2024), created by Mecklenburg County, the City of Charlotte, and UNC Charlotte.
MIT license; see `LICENSE`. Stack: Svelte 4, Vite 4, MapLibre GL, ApexCharts, Tailwind CSS.

## What is in the proof of concept

- 338 block groups (2020 Census), keyed on the 12-digit GEOID.
- 33 measures in seven tabs: the GCNVI composite, its ten components, and 22 indicators.
- All Explorer features: tabbed measure menu, choropleth with legend, click and group selection,
  selected-versus-county values, table, distribution chart, metadata, search, print report, embed page,
  per-measure and bulk downloads, shareable addresses, offline caching.

## What changed from the Mecklenburg code

| Area | Change |
| --- | --- |
| Classification | A measure may set fixed class breaks (`breaks`) and class names (`class_labels`) in `data/data.json`. The composite uses the GCNVI cutpoints. Other measures keep the original ckmeans breaks. |
| Color | A measure with `polarity` (+1 or -1) draws red to green, with green as the direction of greater vitality. Not scored or suppressed areas draw gray. |
| Aggregation | `weight: true` attaches block-group population (`data/weights.csv`) as the weight for selections and the county value. Voter turnout uses true numerator and denominator files. Index scores use simple averages. |
| Search | Mecklenburg's API is replaced by local tract, block group and pilot-area search, plus the U.S. Census Bureau geocoder for street addresses. |
| Basemap | OpenFreeMap "positron" style (`.env`). The data layer still draws if the tile host cannot be reached. |
| Contact | The mail form is replaced by links to the repository. |
| Branding | Mecklenburg and Charlotte seals, text, links and the analytics tag are removed. |

## Rebuilding

```
python build/make_guilford_data.py --flatfile GCNVI_v10_6_FlatFile.csv \
    --scored ../data/GCNVI_v1_Scored_Dataset.csv --geojson ../data/gcnvi_blockgroups.geojson
npm install
npm run build
rm -rf ../explorer && cp -r dist ../explorer
```

The flat file is not in this repository because it carries fields flagged REVIEW for publication.
`make_guilford_data.py` exports only the measures listed in the script. To add a measure, add one
entry to `INDICATORS` and rebuild.

## Known limits

- One data year per measure. The time slider and trend chart appear when a measure has two or more years.
- Medians (income, home value) cannot be recombined. Selection values are population-weighted averages.
- Tract-level measures repeat across the block groups of a tract. The metadata for each measure says so.
- Selection groups cover pilot areas, vitality categories and census tracts. Municipal boundaries are not yet included.
- Scores are relative to Guilford County and support no cross-county comparison.
