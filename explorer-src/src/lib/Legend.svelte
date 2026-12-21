<script>
  import { selectedConfig, selectedData, breaks, minBreak, yearIdx, colors, calcCounty, calcCountyRaw, calcSelected, calcSelectedRaw, selectedNeighborhoods, highlightNeighborhoods, parcelLayers } from "../store/store"
  import { formatNumber, isNumeric, legendNumber, areaLabel, parcelOwners } from "./utils"

  // filter id's by break range for hover and select
  function getIds(rIdx) {
    const range = [...$breaks]
    range.unshift(-Infinity)
    const ids = []
    rIdx += 1
    for (const key in $selectedData.m) {
      const yearval = $selectedData.m[key][$yearIdx]
      if (isNumeric(yearval) && yearval > range[rIdx - 1] && yearval <= range[rIdx])  {
        ids.push(key)
      }
    }
    return ids
  }


  // with fixed breaks, the top label is the data maximum. Hide it when the
  // maximum falls short of the last fixed break, so labels stay in order.
  function endLabel(brake, idx) {
    const fixed = $selectedConfig.breaks
    if (fixed && idx === $breaks.length - 1 && brake <= fixed[fixed.length - 1]) return ""
    return legendNumber(brake, $selectedConfig)
  }
</script>

<div
  class="bg-white inline-block absolute top-0 left-0 shadow-md"
  style="width: 240px;"
>
  <h2 class="border-b-2 border-stone-200 p-1 text-sm font-medium text-center">
    {$selectedConfig.title},
    {#if $selectedData}
      {$selectedData.years[$yearIdx]}
    {/if}
  </h2>
  {#if $selectedConfig.subtitle}
  <div class="text-xs text-center text-stone-600 p-1 leading-tight">
    {@html $selectedConfig.subtitle}
    {#if $selectedConfig.label}
    (<span class="italic">{@html $selectedConfig.label}</span>)
    {/if}
  </div>
  {/if}

  {#if $selectedData}
  <div class="flex columns-2 p-1  gap-1">
    {#if $selectedNeighborhoods.length > 0}
    <!-- selected -->
    <div class="flex-grow text-center" style="color: #8A6E2F">
      <div class="font-medium leading-none">SELECTED{#if $selectedNeighborhoods.length > 1}&nbsp;({$selectedNeighborhoods.length}){/if}</div>
      <div class="font-bold text-2xl leading-7">
        {formatNumber($calcSelected[$yearIdx], $selectedConfig.format || null, $selectedConfig.decimals || null)}
      </div>
      {#if $selectedConfig.raw_label}
      <div class="text-xs leading-none pt-1">
        {formatNumber($calcSelectedRaw[$yearIdx])} <span class="whitespace-nowrap">{@html $selectedConfig.raw_label}</span>
      </div>
      {/if}
    </div>
    {/if}

    <!-- county -->
    <div class="flex-grow text-center text-slate-600">
      <div class="font-medium leading-none">COUNTY</div>
      <div class="font-bold text-2xl leading-7">
        {formatNumber($calcCounty[$yearIdx], $selectedConfig.format || null, $selectedConfig.decimals || null)}
      </div>
      {#if $selectedConfig.raw_label}
      <div class="text-xs leading-none pt-1">
        {formatNumber($calcCountyRaw[$yearIdx])} <span class="whitespace-nowrap">{@html $selectedConfig.raw_label}</span>
      </div>
      {/if}
    </div>
  </div>
  {/if}

  {#if $selectedConfig.overlay}
  <!-- Guilford: owner key with a switch for each parcel layer -->
  <div class="px-2 pb-2 pt-1 border-t-2 border-stone-200">
    {#each Object.keys(parcelOwners) as key}
    <label class="flex items-center gap-2 text-sm py-0.5 cursor-pointer">
      <input type="checkbox" bind:checked={$parcelLayers[key]} aria-label="Show {parcelOwners[key].label} parcels" />
      <span class="inline-block w-4 h-4" style="background: {parcelOwners[key].color}"></span>
      {parcelOwners[key].label}
    </label>
    {/each}
    <div class="text-stone-600 leading-tight pt-1" style="font-size: 10px;">
      Dots mark parcels when zoomed out. Zoom in to see parcel shapes. Hover for the owner and acreage.
    </div>
  </div>
  {:else if $breaks}
  <div>
    <svg width='100%' height='45px' role="img" aria-label="choropleth legend">
      <g class='bars'>
        {#each $colors as color, idx}
        <rect fill="{color}" x="{(100 / $colors.length) * idx}%" y="20" width='{100 / $colors.length}%' height='25'
          on:mouseenter={() => $highlightNeighborhoods = getIds(idx)}
          on:click={() => $selectedNeighborhoods = getIds(idx)}
          on:keypress={() => $selectedNeighborhoods = getIds(idx)}
          on:mouseleave={() => $highlightNeighborhoods = []}
          role="button"
          tabindex="0"
        ></rect>
        {/each}
      </g>
      <g class="labels">
        <text class="legendText" x='0' y='19'>{legendNumber($minBreak, $selectedConfig)}</text>
        {#each $breaks as brake, idx}
        <text class="legendText" x='{(idx + 1) * (100 / $colors.length)}%' y='19'>{endLabel(brake, idx)}</text>
        {/each}
      </g>
    </svg>
    {#if $selectedConfig.class_labels && $selectedConfig.class_labels.length === $colors.length}
    <div class="flex text-center leading-tight text-stone-700" style="font-size: 9px;">
      {#each $selectedConfig.class_labels as lab}
      <div style="width: {100 / $colors.length}%" class="py-0.5">{lab}</div>
      {/each}
    </div>
    {/if}
    <div class="flex items-center gap-1 px-1 pb-1 text-stone-600" style="font-size: 10px;">
      <span class="inline-block w-3 h-3 border border-stone-300" style="background: rgb(204,204,204)"></span>
      Not scored or no data
      {#if $selectedConfig.polarity}
      <span class="ml-auto">Green = greater vitality</span>
      {/if}
    </div>
  </div>
  {/if}
</div>


<style>
  .legendText {
  font-family: Roboto,sans-serif;
  font-size: 10px;
  letter-spacing: 0;
  line-height: 100%;
  stroke-width: 1px;
  text-align: center;
  text-anchor: middle;
  word-spacing: 0;
}
.legendText:last-of-type {
  text-anchor: end;
}
.legendText:first-of-type {
  text-anchor: start;
}
rect {
  cursor: pointer;
}
</style>
