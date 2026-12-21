<script>
  import { selectedData, yearIdx, selectedConfig, selectedNeighborhoods, highlightNeighborhoods } from '../store/store'
  import { isNumeric, formatNumber, areaLabel } from "./utils"


  function trend(val1, val2, percent = null) {
    if (!isNumeric(val1) || !isNumeric(val2)) return '--'

    // Guilford: a rate changes in percentage points; other measures change
    // in percent of the first year's value
    let trend = val2 - val1
    let label
    if (percent && $selectedConfig.format === "percent") {
      label = `${formatNumber(trend, null, 1)} pts`
    } else if (percent) {
      if (val1 === 0) return '--'
      trend = (trend / Math.abs(val1)) * 100
      label = formatNumber(trend, "percent")
    } else {
      label = formatNumber(trend)
    }

    if (Math.round(trend * 10) > 0) {
      return `
      <svg class="inline h-6 w-6"><use xlink:href="#icon-trending_up"></use></svg>
      ${label}
      `
    }
    if (Math.round(trend * 10) < 0) {
      return `
      <svg class="inline h-6 w-6"><use xlink:href="#icon-trending_down"></use></svg>
      ${label}
      `
    }
    return '<svg class="inline h-6 w-6"><use xlink:href="#icon-trending_neutral"></use></svg>'
  }

</script>

<div class="max-h-72 overflow-y-auto">
{#if $selectedData && $selectedNeighborhoods.length > 0}
<table class="w-full">
  <thead>
    <tr>
      <th class="text-center"><span class="hover:cursor-pointer" style="color: #8A6E2F"
        title="2020 Census block groups are the unit of analysis for the Guilford County Neighborhood Vitality Index. Labels show the census tract number, then the block group number.">
        Block Group</span>
      </th>
      <th class="text-right">{$selectedData.years[$yearIdx]}</th>
      {#if $selectedData.a}
      <th class="text-right">Accuracy</th>
      {/if}
      {#if $selectedData.years.length > 1}
      <th class="text-right">
        Trend<br>{$selectedData.years[0]}-{$selectedData.years[$selectedData.years.length - 1]}
      </th>
      {/if}
      {#if $selectedConfig.raw_label}
      <th class="text-right">Number</th>
        {#if $selectedData.years.length > 1}
        <th class="text-right">Trend<br>{$selectedData.years[0]}-{$selectedData.years[$selectedData.years.length - 1]}</th>
        {/if}
      {/if}
    </tr>
  </thead>
  <tbody>
    {#each $selectedNeighborhoods as neighborhood}
      {#if $selectedData.m[neighborhood]}
        <tr on:mouseleave={() => $highlightNeighborhoods = []} on:mouseenter={() => $highlightNeighborhoods = [neighborhood]} class="hover:bg-yellow-100 transition-colors">
          <td  class="text-center">
            {areaLabel(neighborhood, true)}
          </td>
          <td class="text-right">
            { formatNumber($selectedData.m[neighborhood][$yearIdx], $selectedConfig.format || null, $selectedConfig.decimals || null) }
          </td>
          {#if $selectedData.a}
          <td class="text-right">
            ± { formatNumber($selectedData.a[neighborhood][$yearIdx], "percent") }
          </td>
          {/if}
          {#if $selectedData.years.length > 1}
          <td class="text-right">
            {@html trend($selectedData.m[neighborhood][0], $selectedData.m[neighborhood][$selectedData.years.length - 1], "percent")}
          </td>
          {/if}
          {#if $selectedConfig.raw_label}
          <td class="text-right">
            { formatNumber($selectedData.m[neighborhood][$yearIdx] * $selectedData.d[neighborhood][$yearIdx]) } {@html $selectedConfig.raw_label }
          </td>
            {#if $selectedData.years.length > 1}
            <td class="text-right">
              {@html
                trend(
                  $selectedData.m[neighborhood][0] * $selectedData.d[neighborhood][0],
                  $selectedData.m[neighborhood][$selectedData.years.length - 1] * $selectedData.d[neighborhood][$selectedData.years.length - 1]
                )
              }
            </td>
            {/if}
          {/if}
        </tr>
      {/if}
    {/each}
  </tbody>
</table>
{/if}
</div>
