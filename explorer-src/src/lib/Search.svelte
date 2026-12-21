<script>
  // Guilford rebuild of the Explorer search.
  // The original queried Mecklenburg County's own API. This version searches
  // block groups, tracts and selection groups locally, and sends street
  // addresses to the U.S. Census Bureau geocoder (JSONP, no key required).
  import { selectedNeighborhoods, mapZoom } from "../store/store"
  import groups from "../assets/neighborhod-groups.json"
  import geoStats from "../assets/geostats.json"
  import { areaLabel } from "./utils"

  let searchString = ""
  let searchResults = []
  let message = ""
  let timer
  let seq = 0

  const keys = geoStats.keys
  const tracts = groups["Census Tract"] || {}

  function localSearch(str) {
    const out = []
    const q = str.toLowerCase().replace(/^tract\s*/, "").trim()

    // full GEOID
    if (/^\d{12}$/.test(q) && keys.includes(q)) {
      out.push({ cat: "BG", label: areaLabel(q), ids: [q] })
    }

    // tract number, optionally with a block group: 112.01, 112.01-2, 139 2
    const m = q.match(/^(\d{1,4}(?:\.\d{1,2})?)(?:\s*[-,\s]\s*(?:bg\s*)?(\d))?$/)
    if (m) {
      Object.keys(tracts)
        .filter((t) => t.replace("Tract ", "").startsWith(m[1]))
        .slice(0, 8)
        .forEach((t) => {
          if (m[2]) {
            tracts[t]
              .filter((id) => id.slice(11) === m[2])
              .forEach((id) => out.push({ cat: "BG", label: areaLabel(id), ids: [id] }))
          } else {
            out.push({ cat: "TRACT", label: `${t} (${tracts[t].length} block groups)`, ids: tracts[t] })
          }
        })
    }

    // named selection groups (pilot areas, vitality categories)
    if (q.length >= 3) {
      Object.keys(groups)
        .filter((g) => g !== "Census Tract")
        .forEach((g) => {
          Object.keys(groups[g])
            .filter((name) => name.toLowerCase().includes(q))
            .forEach((name) => out.push({ cat: "AREA", label: `${name} (${groups[g][name].length} block groups)`, ids: groups[g][name] }))
        })
    }
    return out
  }

  function looksLikeAddress(str) {
    return /^\d+\s+\S+.*[a-zA-Z]{2,}/.test(str) && str.length >= 8
  }

  // JSONP call to the Census geocoder. Resolves with the parsed response.
  function geocode(str) {
    return new Promise((resolve, reject) => {
      const cb = `gcnviGeocode${Date.now()}`
      const address = /\bnc\b|north carolina/i.test(str) ? str : `${str}, NC`
      const script = document.createElement("script")
      const done = () => {
        delete window[cb]
        script.remove()
      }
      const timeout = setTimeout(() => {
        done()
        reject(new Error("timeout"))
      }, 12000)
      window[cb] = (json) => {
        clearTimeout(timeout)
        done()
        resolve(json)
      }
      script.onerror = () => {
        clearTimeout(timeout)
        done()
        reject(new Error("network"))
      }
      script.src =
        "https://geocoding.geo.census.gov/geocoder/geographies/onelineaddress" +
        `?address=${encodeURIComponent(address)}` +
        "&benchmark=Public_AR_Current&vintage=Census2020_Current&layers=10" +
        `&format=jsonp&callback=${cb}`
      document.head.appendChild(script)
    })
  }

  // The geocoder returns the census block. Its first 12 digits are the block group.
  function blockGroupOf(match) {
    const geos = match.geographies || {}
    for (const layer in geos) {
      for (const g of geos[layer]) {
        const geoid = String(g.GEOID || "")
        if (geoid.length >= 12 && keys.includes(geoid.slice(0, 12))) return geoid.slice(0, 12)
      }
    }
    return null
  }

  function search() {
    const str = searchString.trim()
    message = ""
    clearTimeout(timer)
    seq++
    searchResults = str.length > 0 ? localSearch(str) : []

    if (looksLikeAddress(str)) {
      const mine = seq
      timer = setTimeout(() => {
        message = "Looking up address..."
        geocode(str)
          .then((json) => {
            if (mine !== seq) return
            const matches = (json.result && json.result.addressMatches) || []
            const found = matches
              .map((el) => ({ id: blockGroupOf(el), label: el.matchedAddress }))
              .filter((el) => el.id)
            if (found.length === 0) {
              message = matches.length > 0 ? "That address is outside Guilford County." : "No matching address was found."
            } else {
              message = ""
              searchResults = searchResults.concat(
                found.map((el) => ({ cat: "ADDRESS", label: `${el.label} (${areaLabel(el.id, true)})`, ids: [el.id] }))
              )
            }
          })
          .catch(() => {
            if (mine === seq) message = "The address lookup service did not respond."
          })
      }, 700)
    }
  }

  function selectResults(result) {
    $selectedNeighborhoods = [...result.ids]
    $mapZoom = true
    searchResults = []
  }
</script>

<div class="relative">
  <div class="mb-2">
    <input
      class="border-b-stone-200 border-b-2 w-full focus:border-b-stone-800"
      bind:value={searchString}
      on:input={search}
      on:focus={search}
      on:blur={() => setTimeout(() => (searchResults = []), 250)}
      placeholder="Search..."
      aria-label="Search for an address, census tract or block group"
    />
  </div>

  {#if searchResults.length > 0}
    <div
      class="absolute w-full bg-white overflow-y-auto overflow-x-hidden z-50 shadow-md"
      style="max-height: 200px;"
    >
      {#each searchResults as result}
        <div
          class="cursor-pointer whitespace-nowrap text-sm rounded text-stone-800 py-2 px-1 hover:bg-stone-700 hover:text-white transition-colors"
          on:click={() => selectResults(result)}
          on:keypress={() => selectResults(result)}
          role="button"
          tabindex="0"
        >
          <span class="bg-stone-600 text-white mr-2 p-1 font-semibold"
            >{result.cat.substring(0, 3)}</span
          >
          {result.label}
        </div>
      {/each}
    </div>
  {/if}

  <p class="text-sm text-stone-600">
    {#if message}
      {message}
    {:else}
      Enter a street address, a census tract (112.01), a block group (112.01-2), or a pilot area.
    {/if}
  </p>
</div>

<style>
  input:focus {
    outline: none;
  }
</style>
