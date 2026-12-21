<script>
  import { help } from '../store/store'

</script>

{#if ($help)}
<div
  on:click={() => $help = false}
  on:keypress={() => $help = false}
  role="button"
  tabindex="0"
  class='fixed top-0 bottom-0 left-0 right-0 bg-gray-700 opacity-70 flex justify-center items-center'>
</div>

  <div class="modal rounded p-4 shadow-lg bg-white relative z-100 overflow-y-auto">
    <div class="text-right mb-1">
      <button aria-label="Close" class="rounded-full p-1 transition-colors duration-300 ease-in-out hover:bg-gray-300" on:click={() => $help = false} >
        <svg class="w-4 h-4 fill-current"
        ><use xlink:href="#icon-cancel" /></svg
      >
      </button>
    </div>
    <h2 class="font-bold text-xl mb-2">How to use the Explorer</h2>
    <ol class="list-decimal pl-5 text-sm leading-relaxed text-gray-800">
      <li><b>Choose a measure.</b> The tabs group measures by topic. The Vitality Index tab holds the composite score and its ten components.</li>
      <li><b>Read the map.</b> Each shape is a 2020 Census block group. Green always marks the direction of greater vitality. Gray marks block groups that are not scored or have no data.</li>
      <li><b>Select places.</b> Click block groups on the map, search for an address, ZIP code, town or tract, or use the Select menus. The legend then shows the selected value beside the county value.</li>
      <li><b>Compare.</b> The table lists each selected block group. The chart shows where the selection falls in the county distribution.</li>
      <li><b>See change.</b> Census survey measures cover 2020 to 2023. A slider under the map steps through the years, and a trend chart compares the selection with the county.</li>
      <li><b>Share &amp; print.</b> The page address records the measure and the selection. Print builds a summary report. Download exports the data for the measure on screen.</li>
    </ol>
    <p class="text-sm text-gray-800 mt-3">
      <b>Cautions.</b> Index scores are relative to Guilford County and support no comparison with other counties.
      Demographic composition is never scored. Several measures are published by census tract and repeat across the block groups in a tract.
      The information under each map explains its source and limits.
    </p>
  </div>

{/if}

<style>
  .modal {
    position: fixed;
    z-index: 2;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    background: #fff;
    filter: drop-shadow(0 0 20px #333);
    width: 640px;
    max-width: 92vw;
    max-height: 90vh;
  }
</style>
