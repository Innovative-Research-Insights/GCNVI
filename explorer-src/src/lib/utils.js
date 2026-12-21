// return true if convertable to number
export function isNumeric(n) {
  return !isNaN(parseFloat(n)) && isFinite(n)
}

// format numbers
export function formatNumber(n, format = null, decimals = 0) {
  if (!isNumeric(n)) return "--"

  if (format === "money") {
    return Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 0,
    }).format(n)
  }
  if (format === "percent") {
    return Intl.NumberFormat("en-US", {
      style: "percent",
      maximumFractionDigits: 1
    }).format(n / 100)
  }
  if (format === "plain") {
    // Guilford: whole numbers without a thousands separator, such as years
    return String(Math.round(n))
  }
  if (format === "short") {
    return Intl.NumberFormat('en-US', { notation: "compact",  maximumFractionDigits: 1}).format(n)
  }

  // Guilford: fixed decimals when a metric asks for them, and no "-0"
  const d = decimals || 0
  const out = Intl.NumberFormat("en-US", {
    minimumFractionDigits: d,
    maximumFractionDigits: d
  }).format(n)
  return /^-0(\.0+)?$/.test(out) ? out.slice(1) : out
}

// calc raw values
export function calcRaw(data, config, county = false, selected = null) {
  const raw = []

  data.years.forEach((year, yearIdx) => {
    // short circuit if override present
    if (county && config.raw_val && config.raw_val[`y_${data.years[yearIdx]}`]) {
      raw.push(config.raw_val[`y_${data.years[yearIdx]}`])
    } else {

      let total = 0
      for (const key in data.d) {
        const n = data.m[key][yearIdx]
        const d = data.d[key][yearIdx]
        if (isNumeric(n) && isNumeric(d) && ((selected && selected.indexOf(key) !== -1) || !selected)) total += n * d
      }
      raw.push(total)
    }
  })

  return raw
}

// calculate agg values
export function calcAggregate(data, config, county = false, selected = null) {
  const agg = []

  data.years.forEach((year, yearIdx) => {
    // short circuit if override present
    if (county && config.world_val && config.world_val[`y_${data.years[yearIdx]}`]) {
      agg.push(config.world_val[`y_${data.years[yearIdx]}`])
    }
    else if (config.sum) {
      // handle sum

      // Guilford: a total of zero is a real value when at least one area has data
      let total = 0
      let counted = 0
      for (const key in data.m) {
        const yearval = data.m[key][yearIdx]
        if (isNumeric(yearval) && ((selected && selected.indexOf(key) !== -1) || !selected)) {
          total += yearval
          counted++
        }
      }
      agg.push(counted === 0 ? null : total)
    } else {

      if (data.m && data.d) {
        // aggregate
        let n = 0
        let d = 0
        for (const key in data.m) {
          const mval = data.m[key][yearIdx]
          const dval = data.d[key][yearIdx]
          if (isNumeric(mval) && isNumeric(dval) && ((selected && selected.indexOf(key) !== -1) || !selected)) {
            d = d + dval
            n = n + mval * dval
          }
        }
        agg.push(n / d)
      } else {
        // average
        let val = 0
        let count = 0
        for (const key in data.m) {
          const mval = data.m[key][yearIdx]
          if (isNumeric(mval) && ((selected && selected.indexOf(key) !== -1) || !selected)) {
            val += mval
            count++
          }
        }
        agg.push(val / count)
      }
    }
  })
  return agg
}

// send download
export function sendDownload(payload, encoding = null, filename) {
  const downloadLink = document.createElement("a")

  if (encoding) {
    downloadLink.href = `${encoding}base64,${btoa(payload)}`
  } else {
    downloadLink.href = payload
  }
  downloadLink.download = `${filename}`
  document.body.appendChild(downloadLink)
  downloadLink.click()
  document.body.removeChild(downloadLink)
}

// Guilford: readable label for a 12-digit block group GEOID
export function areaLabel(id, short = false) {
  if (!id || id.length !== 12) return id
  const tract = id.slice(5, 11)
  const name = String(parseInt(tract.slice(0, 4), 10)) + (tract.slice(4) !== "00" ? "." + tract.slice(4) : "")
  return short ? `${name}-${id.slice(11)}` : `Tract ${name}, Block Group ${id.slice(11)}`
}

// Guilford: class label for a value, when the metric defines class labels
export function classLabel(val, config, breaks) {
  if (!config || !config.class_labels || !breaks || !isNumeric(val)) return null
  for (let i = 0; i < breaks.length; i++) {
    if (val <= breaks[i]) return config.class_labels[i]
  }
  return config.class_labels[config.class_labels.length - 1]
}

// Guilford: legend break label that respects the metric's format and decimals
export function legendNumber(n, config) {
  if (config && config.decimals) return formatNumber(n, null, config.decimals)
  if (config && (config.format === "percent" || config.format === "plain")) return formatNumber(n, config.format)
  return formatNumber(n, "short")
}

// Guilford: the public owners drawn on the Government Parcels tab
export const parcelOwners = {
  county: { prop: "c", color: "#0072B2", label: "Guilford County" },
  greensboro: { prop: "g", color: "#E69F00", label: "City of Greensboro" },
  highpoint: { prop: "h", color: "#882E72", label: "City of High Point" },
  education: { prop: "e", color: "#009E73", label: "Board of Education" },
  gha: { prop: "ga", color: "#D55E00", label: "Greensboro Housing Authority" },
  hpha: { prop: "ha", color: "#56B4E9", label: "High Point Housing Authority" },
}
