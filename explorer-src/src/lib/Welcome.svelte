<script>
  import { help } from '../store/store'
  let show = null
  try { show = localStorage.getItem("prouser") } catch (error) { /* storage may be unavailable */ }

  function seen(node) {
    try { localStorage.setItem("prouser", "true") } catch (error) { /* storage may be unavailable */ }
  }
</script>

{#if !show}
<div class="bg-highlight text-white rounded p-5 shadow-md text-center relative" use:seen>
  <div class="absolute top-3 right-3">
  <button aria-label="Close" class="rounded-full p-1 transition-colors duration-300 ease-in-out hover:bg-stone-500" on:click={() => show = "false"} >
    <svg class="w-4 h-4 fill-current"
    ><use xlink:href="#icon-cancel" /></svg
  >
  </button>
</div>
  <p class="pb-1">
  <span class="font-semibold text-lg">Guilford County Neighborhood Explorer</span><br> Neighborhood conditions for all 338 block groups of Guilford County, with the Neighborhood Vitality Index as a map layer.
  </p>
  <p class="pb-1">
    Green always marks the direction of greater vitality. Index scores are relative to Guilford County. Demographic composition is never scored.
  </p>
  <p>
    Need help getting started? Read the <button class="underline" on:click={() => $help = true}>short guide</button>. This is a proof of concept built on the open-source Mecklenburg Quality of Life Explorer.
  </p>
</div>
{/if}
