<script>
  import {
    selectedData,
    selectedConfig,
    calcCounty,
    calcSelected,
    selectedNeighborhoods,
    yearIdx,
    breaks,
    colors,
  } from "../store/store"
  import { formatNumber, isNumeric, legendNumber } from "./utils"
  import { equalIntervalBreaks } from 'simple-statistics'
  import { onMount } from "svelte"

  let tchart
  let dchart
  let ApexCharts
  let mounted = false

  onMount(async () => {
    const { default: apexcharts } = await import("apexcharts")
    ApexCharts = apexcharts
    mounted = true
  })

  // trend chart
  $: if (
    mounted &&
    $selectedData &&
    $selectedNeighborhoods &&
    $selectedData.years.length > 1
  ) {
    trendChart()
  } else {
    if (tchart) {
      tchart.destroy()
      tchart = null
    }
  }

  // histogram
  $: if (mounted && $selectedNeighborhoods && $selectedData && $breaks && $colors && $yearIdx >= 0) {
    distributionChart()
  }

  function trendChart() {
    const countySeries = []
    $calcCounty.forEach((el, idx) => {
      countySeries.push({
        x: $selectedData.years[idx],
        y: el,
      })
    })

    // so we don't duplicate years
    const usedYears = []

    let options = {
      title: {
        text: $selectedConfig.title,
      },
      legend: {
        showForSingleSeries: true,
      },
      chart: {
        type: "line",
        height: "240px",
        zoom: {
          enabled: false,
        },
        toolbar: {
          export: {
            csv: {
              filename: $selectedConfig.title,
              headerCategory: "Year",
            },
            svg: {
              filename: $selectedConfig.title,
            },
            png: {
              filename: $selectedConfig.title,
            },
          },
        },
      },
      series: [
        {
          name: "County",
          data: countySeries,
        },
      ],
      xaxis: {
        // Guilford: one tick per data year
        type: "category",
        tooltip: {
          enabled: false,
        },
      },
      stroke: {
        curve: "smooth",
      },
      colors: ["#595959", "#8A6E2F"],
      yaxis: {
        labels: {
          formatter: (value) =>
            formatNumber(value, $selectedConfig.format || null, $selectedConfig.decimals || null),
        },
      },
    }

    if ($selectedNeighborhoods.length > 0) {
      const selectSeries = []
      $calcSelected.forEach((el, idx) => {
        if (el !== null) {
          selectSeries.push({
            x: $selectedData.years[idx],
            y: el,
          })
        }
      })
      options.series.push({
        name: "Selected",
        data: selectSeries,
      })
    }

    // Guilford: let the axis fit the data, so small changes in a rate stay visible

    if (!tchart) {
      tchart = new ApexCharts(document.querySelector("#tchart"), options)
      tchart.render()
    } else {
      tchart.updateOptions(options)
    }
  }

  function distributionChart() {
    const binCount = 10
    const data = []

    const histDataArray = Object.values($selectedData.m).map(el => {
      if (el[$yearIdx] !== null) return el[$yearIdx]
    })

    const equalBreaks = equalIntervalBreaks(histDataArray, binCount)
    // Guilford: keep the lower edge of the first bin, to label and color each bar
    const binStart = equalBreaks[0]
    equalBreaks.shift()
    const equalBins= Array(binCount).fill(0)
    const equalSelectBins = Array(binCount).fill(0)

    for (const key in $selectedData.m) {
      equalBreaks.every((el, idx) => {
        if (!isNumeric($selectedData.m[key][$yearIdx])) return false

        if ($selectedData.m[key][$yearIdx] <= el) {
          equalBins[idx] += 1
          return false
        }
        return true
      })
    }

    $selectedNeighborhoods.forEach(n => {
      equalBreaks.every((el, idx) => {
        if (!$selectedData.m[n] || !isNumeric($selectedData.m[n][$yearIdx])) return false

        if ($selectedData.m[n][$yearIdx] <= el) {
          equalSelectBins[idx] += 1
          return false
        }
        return true
      })
    })

    equalBins.forEach((el, idx) => {
      // Guilford: each bar takes the map color of the class that holds its midpoint,
      // so the chart reads with the same legend as the map
      const lo = idx === 0 ? binStart : equalBreaks[idx - 1]
      const hi = equalBreaks[idx]
      const mid = (lo + hi) / 2
      let cls = $breaks.findIndex((b) => mid <= b)
      if (cls === -1) cls = $breaks.length - 1
      const datum = {
        x: `${legendNumber(lo, $selectedConfig)} to ${legendNumber(hi, $selectedConfig)}`,
        y: el,
        fillColor: $colors[Math.min(cls, $colors.length - 1)],
        strokeColor: "#8c8c8c",
      }

      if (equalSelectBins[idx] > 0) {
        datum.goals = [
          {
            name: "Selected",
            value: equalSelectBins[idx],
            strokeHeight: 3,
            strokeColor: "#0A0A0A",
          },
        ]
      }
      data.push(datum)
    })


    const options = {
      title: {
        text: `Block Group Distribution, ${$selectedData.years[$yearIdx]}`,
        margin: 0,
        offsetY: 20,
      },
      series: [
        {
          name: "Block Groups",
          data: data,
        }
      ],
      chart: {
        height: 180,
        type: "bar",
        stacked: false,
        sparkline: {
          enabled: false,
        },
        toolbar: {
          offsetY: 20,
          tools: {
            download: true,
            selection: false,
            zoom: false,
            zoomin: false,
            zoomout: false,
            pan: false,
            reset: false,
          },
          export: {
            csv: {
              filename: $selectedConfig.title + " Histogram",
              headerCategory: "Year",
            },
            svg: {
              filename: $selectedConfig.title + " Histogram",
            },
            png: {
              filename: $selectedConfig.title + " Histogram",
            },
          },
        },
      },
      plotOptions: {
        bar: {
          columnWidth: "92%",
          dataLabels: {
            position: "top",
          },
        },
      },
      // Guilford: the number of block groups sits above each bar
      dataLabels: {
        enabled: true,
        formatter: (val) => (val > 0 ? val : ""),
        offsetY: -16,
        style: {
          fontSize: "10px",
          fontWeight: 600,
          colors: ["#2B2B2B"],
        },
      },
      stroke: {
        show: true,
        width: 1,
        colors: ["#8c8c8c"],
      },
      legend: {
        show: false
      },
      yaxis: {
        show: false,
        max: Math.max(...equalBins) * 1.22,
      },
      colors: ["#595959", "#8A6E2F"],
      xaxis: {
        axisBorder: {
          show: false,
        },
        axisTicks: {
          show: false,
        },
        // Guilford: each bar is labeled with the lower edge of its range
        labels: {
          show: true,
          rotate: 0,
          hideOverlappingLabels: true,
          trim: false,
          formatter: (val) => String(val).split(" to ")[0],
          style: {
            fontSize: "9px",
            colors: "#595959",
          },
        },
        tooltip: {
          enabled: false,
        },
      },
      grid: {
        show: false,
      },
      tooltip: {
        enabled: true,
        followCursor: true,
        marker: {
          show: false,
        },
        x: {
          show: true,
          formatter: (val, opts) => (opts && opts.w ? opts.w.config.series[0].data[opts.dataPointIndex].x : val),
        },
        y: {
          title: {
            formatter: () => "Block groups:",
          },
        },

      },
    }

    if (!dchart) {
      dchart = new ApexCharts(document.querySelector("#dchart"), options)
      dchart.render()
    } else {
      dchart.updateOptions(options)
    }
  }
</script>


<div class="bg-white shadow-md p-2">
  <div id="tchart" class="pt-2" />
  <div id="dchart" class="pb-2" />
</div>
