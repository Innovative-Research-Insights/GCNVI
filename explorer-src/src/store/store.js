import { writable, readable, derived } from 'svelte/store'
import dataJSON from '../../data/data.json'
import geoStats from '../assets/geostats.json'
import { ckmeans } from 'simple-statistics'
import { calcAggregate, calcRaw } from '../lib/utils'

// sort data JSON by category and title
// Guilford: keep the order of data.json, so the Vitality Index leads


// This will control the number of breaks
const colorList = ["rgb(238,250,227)", "rgb(186,228,188)", "rgb(123,204,196)", "rgb(67,162,202)", "rgb(8,104,172)"]

// Guilford: red-to-green ramp. Green is always the direction of greater vitality.
const vitalityRamp = ["#d7191c", "#fdae61", "#ffffbf", "#a6d96a", "#1a9641"]
const vitalityPair = ["#d7191c", "#a6d96a"]
function paletteFor(config) {
  if (!config) return colorList
  const n = config.breaks ? config.breaks.length + 1 : colorList.length
  if (!config.polarity) return colorList.slice(0, n)
  const ramp = n === 2 ? [...vitalityPair] : [...vitalityRamp]
  return config.polarity < 0 ? ramp.reverse() : ramp
}

// Browser navigation detector
let browserNav = false

// toggle help modal
export let help = writable(false)

// geojson extent
export const mapFullExtent = readable(geoStats.bounds)

// Set initial metric and selected sets
let metric = dataJSON[0].metric
const hashArgs = readHashArgs()
if (hashArgs[0]) metric = hashArgs[0]
let selected = hashArgs[1]

// read URL hash args
function readHashArgs() {
  const args = window.location.hash.replace('#', '').split('/')
  return [
    args[0] && dataJSON.filter(el => el.metric === 'm' + args[0]).length === 1 ?
    'm' + args[0] : null,
    args[1] && args[1].length > 0 && args[1].split(',').filter((r) => geoStats.keys.includes(r)) ?
    args[1].split(',') : []
  ]
}


// readable data config
export const dataConfig = readable(dataJSON)

// data categories
export const dataCategories = derived(dataConfig, val => {
  return [...new Set(val.map(el => el.category))]
})

// what's new list
export const whatsnew = readable([])


// the selected metric, either random or from url hash
export let selectedMetric = writable(metric)

// map zoom to selected toggle
export let mapZoom = writable(selected.length > 0 ? true : false)


// derived selected data config
export let selectedConfig = derived([dataConfig, selectedMetric], $values => {
  return $values[0].filter(el => el.metric === $values[1])[0]
})

// writable selected metric data
export let selectedData = writable(null)
selectedMetric.subscribe(value => {
  fetch(`./data/metric/${value}.json`)
    .then(response => response.json())
    .then(json => {
      json.metric = value
      selectedData.set(json)
    })
    .catch(error => {
      console.error('There has been a problem with your fetch operation:', error);
    })
})

// breaks
// Guilford: a metric may fix its own class breaks (config.breaks). Otherwise
// the breaks come from ckmeans, as in the original Explorer.
function allValues(value) {
  let breakSet = []
  for (const key in value.m) {
    breakSet = breakSet.concat(value.m[key])
  }
  return breakSet.filter(el => el !== null)
}
export let breakCkmeans = derived(selectedData, value => {
  if (!value) return null
  // use the config that belongs to the loaded data, not the pending selection
  const config = dataJSON.find(el => el.metric === value.metric)
  const vals = allValues(value)
  if (config && config.breaks) {
    const groups = config.breaks.map(() => [])
    groups.push([])
    vals.forEach(v => {
      let i = config.breaks.findIndex(b => v <= b)
      if (i === -1) i = config.breaks.length
      groups[i].push(v)
    })
    return { config: config, fixed: config.breaks, groups: groups, min: Math.min(...vals), max: Math.max(...vals) }
  }
  const n = Math.min(colorList.length, new Set(vals).size)
  const groups = ckmeans(vals, n)
  return { config: config, fixed: null, groups: groups, min: Math.min(...vals), max: Math.max(...vals) }
})
export let breaks = derived(breakCkmeans, value => {
  if (!value) return null
  if (value.fixed) return [...value.fixed, value.max]
  return value.groups.map(el => Math.max(...el))
})
export let minBreak = derived(breakCkmeans, value => {
  if (!value) return null
  return value.min
})


// year info
export let yearIdx = writable(null)
selectedData.subscribe(value => {
  if (!value) return null
  yearIdx.set(value.years.length - 1)
})

// selected NPA
export let selectedNeighborhoods = writable(selected)

// highlight NPA's
export let highlightNeighborhoods = writable([])

// colors
export const colors = derived(breakCkmeans, value => {
  if (!value) return colorList
  return paletteFor(value.config).slice(0, value.groups.length)
})

// Aggregate county value
export let calcCounty = derived([selectedData, selectedConfig], ([data, config]) => {
  if (!data) return null
  return calcAggregate(data, config, true)
})

// Aggregate selected value
export let calcSelected = derived([selectedData, selectedNeighborhoods, selectedConfig], ([data, neighborhoods, config]) => {
  if (!data || neighborhoods.length === 0) return null
  return calcAggregate(data, config, false, neighborhoods)
})

// Aggregate selected value
export let calcSelectedRaw = derived([selectedData, selectedNeighborhoods, selectedConfig], ([data, neighborhoods, config]) => {
  if (!data || !config.raw_label || neighborhoods.length === 0) return null
  return calcRaw(data, config, false, neighborhoods)
})

// Aggregate selected value
export let calcCountyRaw = derived([selectedData, selectedConfig], ([data, config]) => {
  if (!data || !config.raw_label) return null
  return calcRaw(data, config, true)
})

// handle the hash
const hash = derived([selectedMetric, selectedNeighborhoods], ([v1, v2]) => {
  return `#${v1.replace('m', '')}/${v2.join(',')}`
})
hash.subscribe(value => {
  if (!browserNav) {
    try { history.pushState( {} , '', value ) } catch (error) { /* embedded frames may refuse */ }
  }
  browserNav = false
})
window.addEventListener('popstate', (event) => {
  browserNav = true
  const hashArgs = readHashArgs()
  if (hashArgs[0]) selectedMetric.set(hashArgs[0])
  if (hashArgs[1]) selectedNeighborhoods.set(hashArgs[1])
})
window.addEventListener('pushstate', (event) => {
  browserNav = true
  const hashArgs = readHashArgs()
  if (hashArgs[0]) selectedMetric.set(hashArgs[0])
  if (hashArgs[1]) selectedNeighborhoods.set(hashArgs[1])
})

// Guilford: parcel layers shown on the Government Parcels tab. Each measure
// turns on its own owners; the legend lets the viewer switch layers on and off.
export let parcelLayers = writable({ county: true, greensboro: true, highpoint: true })
selectedConfig.subscribe(config => {
  if (config && config.overlay) {
    parcelLayers.set({
      county: config.overlay.includes("county"),
      greensboro: config.overlay.includes("greensboro"),
      highpoint: config.overlay.includes("highpoint"),
    })
  }
})
