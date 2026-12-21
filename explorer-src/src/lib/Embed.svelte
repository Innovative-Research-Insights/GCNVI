<script>
  import { selectedMetric, selectedNeighborhoods } from '../store/store'
  let embedCode = ""

  // Guilford: build the embed address from wherever this copy is hosted
  $: if ($selectedMetric || $selectedNeighborhoods) {
    const base = new URL("embed.html", window.location.href.split("#")[0]).href
    embedCode = `<iframe src="${base}#${$selectedMetric.replace("m", "")}/${$selectedNeighborhoods.join(",")}" style="width: 500px; height: 500px; border: 1px solid #595959"></iframe>`
  }

</script>

<div class="bg-white shadow-md p-2">
  <label class="block text-gray-500 font-bold" for="mapembedtext">
    Map Embed Code
  </label>
  <textarea id="mapembedtext" aria-label="map embed code" rows="4" class="border-b-2 border-gray-200 w-full py-2 px-1 text-sm text-gray-700 leading-tight focus:outline-none focus:border-stone-600"  bind:value={embedCode} onclick="this.select()"></textarea>

</div>
