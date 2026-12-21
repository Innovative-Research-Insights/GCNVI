<script>
import { dataConfig, selectedNeighborhoods } from '../store/store'
import { printOptions } from '../store/print'
import { formatNumber, calcAggregate } from './utils'

// Guilford: headline tiles for the report cover (metric id, heading, caption)
// Tiles name a measure by title, so they survive renumbering of the metric list.
const tiles = [
  ["Neighborhood Vitality Index", "Vitality Index", "composite score (county = 0)"],
  ["Household Income", "Economy", "household income"],
  ["Bachelor's Degree", "Education", "bachelor's degree or higher"],
  ["Homeownership", "Housing", "homeownership"],
  ["Life Expectancy", "Health", "life expectancy, years"],
  ["Voter Turnout", "Engagement", "voter turnout, 2024"],
]

async function fetchData(title, selected) {
  const config = $dataConfig.filter(el => el.title === title)[0]
  const response = await fetch(`./data/metric/${config.metric}.json`)
  const data = await response.json()
  const county = !selected || selected.length === 0
  return formatNumber(
    calcAggregate(data, config, county, county ? null : selected)[data.years.length - 1],
    config.format || null,
    config.decimals || null
  )
}

</script>


<div class="relative bg-white shadow-md print:shadow-none p-2 page" class:hidden="{!$printOptions.cover}">
  <div class="text-center pt-6">
    <div class="uppercase tracking-widest text-sm font-bold" style="color: #8A6E2F">Guilford County Neighborhood Explorer</div>
  </div>
  <h1 class="font-bold text-3xl text-center mb-2">
    {$printOptions.title}
  </h1>
  <p class="text-center mb-8 text-slate-600">
    {#if $selectedNeighborhoods.length > 0}
      Selected area: {$selectedNeighborhoods.length} block group{$selectedNeighborhoods.length > 1 ? 's' : ''}
    {:else}
      Guilford County, all block groups
    {/if}
  </p>
  <div class="columns-2 gap-4">
    <p>
      The Guilford County Neighborhood Explorer presents neighborhood conditions for the 338 block groups of
      Guilford County. It includes the Neighborhood Vitality Index, a composite of ten components validated
      against economic mobility and child opportunity outcomes.
    </p>
    <p>
      The pages that follow report economic, housing, health, engagement and access conditions for the selected
      area beside the county value. Index scores are relative to Guilford County. Demographic composition is
      never scored. The index measures the conditions of places.
    </p>
  </div>
  <div>
    <div class="grid grid-cols-3 items-center justify-center mt-8">
      {#each tiles as tile, i}
      <div class="grid place-items-center border-slate-300 p-2"
        class:border-b-2={i < 3}
        class:border-r-2={i % 3 !== 2}>
        <h3 class="text-lg font-semibold uppercase">{tile[1]}</h3>
        <h2 class="text-3xl font-semibold pt-3 pb-2">
          {#await fetchData(tile[0], $selectedNeighborhoods)}
            &nbsp;
          {:then result}
            {result}
          {:catch error}
            --
          {/await}
        </h2>
        <h4 class="lowercase">{tile[2]}</h4>
      </div>
      {/each}
    </div>
  </div>
  <p class="text-center text-sm text-slate-600 mt-8">
    Sponsored by the Guilford County Register of Deeds and the Guilford County Small Business Entrepreneurship
    Department. Produced by Innovative Research Insights, LLC.
  </p>
</div>
