const state = {
  metadata: null,
  trial: null,
  currentTrialInfo: null,
  tab: "wave",
  selected: { wave: null, pressure: null, load: null },
  charts: [],
  dragZoomPluginRegistered: false,
};

const tabConfig = {
  wave: {
    label: "Wave gages",
    kind: "wave",
    title: "Wave-gage layout",
    hint: "Click a sensor.",
  },
  pressure: {
    label: "Pressure sensors",
    kind: "pressure",
    title: "Pressure-sensor layout",
    hint: "Click a sensor.",
  },
  load: {
    label: "Load cells",
    kind: "load",
    title: "Load-cell layout",
    hint: "Click a load cell.",
  },
};

const colors = {
  wave: "#1e5f95",
  pressure: "#a33f8c",
  pressurePair: ["#a33f8c", "#1e5f95"],
  load: "#c8642a",
  force: ["#1e5f95", "#11867a", "#c8642a"],
  torque: ["#7c4c2b", "#5e7f35", "#2f6f8f"],
  unavailable: "#b9c4ca",
};

const els = {
  downloadLinks: document.querySelector("#downloadLinks"),
  trialNav: document.querySelector("#trialNav"),
  trialKicker: document.querySelector("#trialKicker"),
  trialTitle: document.querySelector("#trialTitle"),
  trialMeta: document.querySelector("#trialMeta"),
  layoutTitle: document.querySelector("#layoutTitle"),
  layoutHint: document.querySelector("#layoutHint"),
  layoutMount: document.querySelector("#layoutMount"),
  plotTitle: document.querySelector("#plotTitle"),
  plotSubtitle: document.querySelector("#plotSubtitle"),
  plotMount: document.querySelector("#plotMount"),
  errorPanel: document.querySelector("#errorPanel"),
};

async function init() {
  try {
    state.metadata = await fetchJson("data/metadata.json");
    loadDownloadManifest();
    renderSidebar();
    wireTabs();
    const firstTrial = state.metadata.days[0]?.trials[0];
    if (firstTrial) {
      await loadTrial(firstTrial);
    }
    window.addEventListener("resize", debounce(renderAll, 120));
  } catch (error) {
    showError(`Could not initialize the viewer. If you opened index.html directly, serve the web_viewer folder with a static file server first. Details: ${error.message}`);
  }
}

async function fetchJson(path) {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`${path} returned ${response.status}`);
  }
  return response.json();
}

async function loadDownloadManifest() {
  if (!els.downloadLinks) return;
  try {
    const manifest = await fetchJson("data/download_manifest.json");
    renderDownloadLinks(manifest);
  } catch (error) {
    els.downloadLinks.innerHTML = "";
    const note = document.createElement("span");
    note.className = "download-note";
    note.textContent = "Download manifest unavailable.";
    els.downloadLinks.append(note);
  }
}

function renderDownloadLinks(manifest) {
  const archives = manifest.archives || [];
  els.downloadLinks.innerHTML = "";
  if (!archives.length) {
    const note = document.createElement("span");
    note.className = "download-note";
    note.textContent = "No download files listed.";
    els.downloadLinks.append(note);
    return;
  }

  const title = document.createElement("div");
  title.className = "download-title";
  title.textContent = "Download data";
  els.downloadLinks.append(title);

  for (const archive of archives) {
    const link = document.createElement("a");
    link.className = "brand-link download-part";
    link.href = archive.file;
    link.download = "";

    const label = document.createElement("span");
    label.textContent = archive.label;
    const size = document.createElement("small");
    size.textContent = formatBytes(archive.sizeBytes);
    link.append(label, size);
    els.downloadLinks.append(link);
  }
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "";
  const mb = bytes / (1024 * 1024);
  return `${mb.toFixed(mb >= 10 ? 0 : 1)} MB`;
}

function renderSidebar() {
  els.trialNav.innerHTML = "";
  state.metadata.days.forEach((day, dayIndex) => {
    const group = document.createElement("details");
    group.className = "day-group";
    group.dataset.dayId = day.id;
    group.open = dayIndex === 0;

    const title = document.createElement("summary");
    title.className = "day-title";
    title.innerHTML = `<span>${day.label}</span><small>${day.trials.length} trials</small>`;
    group.append(title);

    const list = document.createElement("div");
    list.className = "trial-list";
    for (const trial of day.trials) {
      const button = document.createElement("button");
      button.className = "trial-link";
      button.dataset.trialId = trial.id;
      button.innerHTML = `<strong>${trial.label}</strong><small>${trial.conditions || "No conditions listed"}</small>`;
      button.addEventListener("click", () => loadTrial(trial));
      list.append(button);
    }
    group.append(list);
    els.trialNav.append(group);
  });
}

function wireTabs() {
  document.querySelectorAll(".tab").forEach((button) => {
    button.addEventListener("click", () => {
      state.tab = button.dataset.tab;
      document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === button));
      selectDefaultSensor();
      renderAll();
    });
  });
}

async function loadTrial(trialInfo) {
  state.currentTrialInfo = trialInfo;
  state.trial = await fetchJson(trialInfo.file);
  document.querySelectorAll(".trial-link").forEach((button) => {
    button.classList.toggle("active", button.dataset.trialId === trialInfo.id);
  });
  document.querySelectorAll(".day-group").forEach((group) => {
    if (group.dataset.dayId === trialInfo.day) group.open = true;
  });
  selectDefaultSensor();
  renderAll();
}

function renderAll() {
  renderHeader();
  renderLayout();
  renderPlot();
}

function renderHeader() {
  const trial = state.trial;
  els.trialKicker.textContent = trial.day;
  els.trialTitle.textContent = trial.trial;
  const rows = trial.sampleInfo;
  const waveRef = trial.waveTimeReference
    ? ` | wave time: t=0 at ${trial.waveTimeReference.channel} crest, DAQ t=${formatNumber(trial.waveTimeReference.crestTimeSeconds)} s`
    : "";
  els.trialMeta.textContent = `${trial.description || "No description"} ${trial.conditions ? " | " + trial.conditions : ""} | selected files: ${trial.selectedFiles.leader}, ${trial.selectedFiles.follower} | rows: leader ${rows.leaderRows}, follower ${rows.followerRows}${waveRef}`;
}

function selectDefaultSensor() {
  if (!state.trial) return;
  const available = visibleSensorsForTab(state.tab);
  const current = state.selected[state.tab];
  if (!current || !available.includes(current)) {
    state.selected[state.tab] = available[0] || null;
  }
}

function availableSensorsForTab(tab) {
  if (!state.trial) return [];
  if (tab === "wave") return Object.keys(state.trial.wave);
  if (tab === "pressure") return Object.keys(state.trial.pressure);
  if (tab === "load") return Object.keys(state.trial.load);
  return [];
}

function visibleSensorsForTab(tab) {
  if (!state.metadata) return [];
  const kind = tabConfig[tab]?.kind;
  if (!kind) return [];
  const available = new Set(availableSensorsForTab(tab));
  return state.metadata.layout.sensors
    .filter((sensor) => sensor.kind === kind && available.has(sensor.name) && isVisibleInCurrentLayout(sensor, tab))
    .map((sensor) => sensor.name);
}

function isVisibleInCurrentLayout(sensor, tab = state.tab) {
  if (tab !== "wave") return true;
  if (sensor.name === "uswg1" || sensor.name === "uswg2") return false;
  if (sensor.name.startsWith("uswg")) return true;
  const match = sensor.name.match(/^wg(\d+)$/);
  return Boolean(match && Number(match[1]) >= 8);
}

function renderLayout() {
  const config = tabConfig[state.tab];
  els.layoutTitle.textContent = config.title;
  els.layoutHint.textContent = config.hint;
  els.layoutMount.innerHTML = "";

  const layout = state.metadata.layout;
  const sensors = layout.sensors.filter((sensor) => sensor.kind === config.kind && isVisibleInCurrentLayout(sensor));
  const available = new Set(availableSensorsForTab(state.tab));
  const selected = state.selected[state.tab];
  const layoutBox = els.layoutMount.getBoundingClientRect();
  const svgWidth = Math.max(600, Math.floor(layoutBox.width || 1000));
  const svgHeight = Math.max(145, Math.floor(layoutBox.height || 310));
  const scales = createLayoutScales(sensors, svgWidth, svgHeight, state.tab, layout.pier);

  const svg = createSvg("svg", { class: "layout-svg", viewBox: `0 0 ${svgWidth} ${svgHeight}`, role: "img" });
  svg.append(createSvg("rect", {
    x: scales.pad.left,
    y: scales.pad.top,
    width: scales.plotW,
    height: scales.plotH,
    rx: 8,
    fill: "#edf6f7",
    stroke: "#a8bec8",
  }));
  svg.append(createSvg("line", {
    x1: scales.xToPx(0),
    y1: scales.yToPx(scales.yMin),
    x2: scales.xToPx(0),
    y2: scales.yToPx(scales.yMax),
    stroke: "#17212b",
    "stroke-width": 5,
  }));
  svg.append(createSvg("text", { x: scales.xToPx(0) + 8, y: scales.pad.top + 18, class: "sensor-label", fill: "#17212b" }, "wavemaker"));

  const pier = layout.pier;
  svg.append(createSvg("rect", {
    x: scales.xToPx(pier.xMin),
    y: scales.yToPx(pier.yMax),
    width: scales.xToPx(pier.xMax) - scales.xToPx(pier.xMin),
    height: scales.yToPx(pier.yMin) - scales.yToPx(pier.yMax),
    fill: "#52585a",
    opacity: 0.44,
    stroke: "#2f3436",
    "stroke-width": 1,
  }));
  svg.append(createSvg("text", {
    x: scales.xToPx(pier.centerX) - 16,
    y: Math.max(22, scales.yToPx(pier.yMax) - 6),
    class: "sensor-label",
    fill: "#17212b",
  }, "pier"));

  for (const sensor of sensors) {
    const isAvailable = available.has(sensor.name);
    const isSelected = sensor.name === selected;
    const node = createSvg("g", { class: `sensor-node${isAvailable ? "" : " unavailable"}` });
    const fill = isAvailable ? colors[config.kind] : colors.unavailable;
    const radius = isSelected ? 6 : 4;

    node.append(createSvg("circle", {
      cx: scales.xToPx(sensor.x),
      cy: scales.yToPx(sensor.y),
      r: radius + 3,
      fill: isSelected ? "#fff7d1" : "transparent",
      stroke: isSelected ? "#a97913" : "transparent",
      "stroke-width": 1,
    }));
    node.append(createSvg("circle", {
      cx: scales.xToPx(sensor.x),
      cy: scales.yToPx(sensor.y),
      r: radius,
      fill,
      stroke: "#ffffff",
      "stroke-width": 1,
    }));
    node.append(createSvg("text", {
      x: scales.xToPx(sensor.x) + 6,
      y: scales.yToPx(sensor.y) - 5,
      class: "sensor-label",
      fill: "#17212b",
    }, sensor.name));
    if (isAvailable) {
      node.addEventListener("click", () => {
        state.selected[state.tab] = sensor.name;
        renderLayout();
        renderPlot();
      });
    }
    svg.append(node);
  }

  addAxisLabels(svg, scales);
  els.layoutMount.append(svg);
}

function renderPlot() {
  if (!state.trial) return;
  const selected = state.selected[state.tab];
  state.charts.forEach((chart) => chart.destroy());
  state.charts = [];
  els.plotMount.innerHTML = "";

  if (!selected) {
    els.plotTitle.textContent = "No sensor available";
    els.plotSubtitle.textContent = "This trial does not include channels for this tab.";
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No data available";
    els.plotMount.append(empty);
    return;
  }

  if (state.tab === "wave") renderSingleSeriesPlot("wave", selected, state.trial.wave[selected], state.trial.ylims.wave);
  if (state.tab === "pressure") renderPressurePairPlot(selected);
  if (state.tab === "load") renderLoadPlot(selected);
}

function renderSingleSeriesPlot(tab, name, series, ylim) {
  const stack = document.createElement("div");
  stack.className = "plot-stack";
  const wrap = document.createElement("div");
  wrap.className = "plot-wrap";
  const canvas = document.createElement("canvas");
  canvas.className = "plot-canvas";
  wrap.append(canvas);
  stack.append(wrap);
  els.plotMount.append(stack);

  const label = tab === "wave" ? "baseline-removed water surface response" : "baseline-removed pressure";
  els.plotTitle.textContent = `${state.trial.trial} ${name}`;
  els.plotSubtitle.textContent = `${label}; hover for values, drag across the plot to zoom time.`;
  createChartPlot(canvas, {
    title: `${name} (${series.units})`,
    xLabel: "wave time, t - t_{wg8 crest} (s)",
    yLabel: series.units,
    xlim: state.metadata.windowSeconds,
    ylim,
    series: [{ name, t: series.t, y: series.y, color: colors[tab] }],
  });
}

function renderPressurePairPlot(name) {
  const pairNames = pressurePairFor(name).filter((sensorName) => state.trial.pressure[sensorName]);
  if (pairNames.length <= 1) {
    renderSingleSeriesPlot("pressure", name, state.trial.pressure[name], state.trial.ylims.pressure);
    return;
  }

  const stack = document.createElement("div");
  stack.className = "plot-stack";
  const wrap = document.createElement("div");
  wrap.className = "plot-wrap";
  const canvas = document.createElement("canvas");
  canvas.className = "plot-canvas";
  wrap.append(canvas);
  stack.append(wrap);
  els.plotMount.append(stack);

  const pairTitle = `${pairNames[0]} and ${pairNames[1]}`;
  els.plotTitle.textContent = `${state.trial.trial} ${pairTitle}`;
  els.plotSubtitle.textContent = "baseline-removed pressure; hover for values, drag across the plot to zoom time.";
  createChartPlot(canvas, {
    title: `${pairTitle} (${state.trial.pressure[pairNames[0]].units})`,
    xLabel: "wave time, t - t_{wg8 crest} (s)",
    yLabel: state.trial.pressure[pairNames[0]].units,
    xlim: state.metadata.windowSeconds,
    ylim: state.trial.ylims.pressure,
    series: pairNames.map((sensorName, idx) => ({
      name: sensorName,
      t: state.trial.pressure[sensorName].t,
      y: state.trial.pressure[sensorName].y,
      color: colors.pressurePair[idx % colors.pressurePair.length],
      dashed: idx === 1,
    })),
  });
}

function pressurePairFor(name) {
  const match = name.match(/^press(\d+)$/);
  if (!match) return [name];
  const num = Number(match[1]);
  const first = num % 2 === 0 ? num - 1 : num;
  return [`press${first}`, `press${first + 1}`];
}

function renderLoadPlot(name) {
  const stack = document.createElement("div");
  stack.className = "plot-stack two";
  const forceWrap = document.createElement("div");
  const torqueWrap = document.createElement("div");
  forceWrap.className = "plot-wrap";
  torqueWrap.className = "plot-wrap";
  const forceCanvas = document.createElement("canvas");
  const torqueCanvas = document.createElement("canvas");
  forceCanvas.className = "plot-canvas";
  torqueCanvas.className = "plot-canvas";
  forceWrap.append(forceCanvas);
  torqueWrap.append(torqueCanvas);
  stack.append(forceWrap, torqueWrap);
  els.plotMount.append(stack);

  const compareLoads = name === "load1" || name === "load2";
  const loadNames = compareLoads ? ["load1", "load2"] : [name];
  const titleName = compareLoads ? "load1 and load2" : name;

  els.plotTitle.textContent = `${state.trial.trial} ${titleName}`;
  const loadUnits = state.trial.load[loadNames[0]]?.units || { forces: "N", torques: "Nm" };
  els.plotSubtitle.textContent = "MATLAB NFT-processed load data; Python web filter/time alignment applied. Hover for values, drag across the plot to zoom time.";

  const forceSeries = makeLoadSeries(loadNames, "forces", ["Fx", "Fy", "Fz"], colors.force);
  const torqueSeries = makeLoadSeries(loadNames, "torques", ["Tx", "Ty", "Tz"], colors.torque);

  createChartPlot(forceCanvas, {
    title: `${titleName} forces`,
    xLabel: "wave time, t - t_{wg8 crest} (s)",
    yLabel: loadUnits.forces,
    xlim: state.metadata.windowSeconds,
    ylim: limitsForSeries(forceSeries),
    series: forceSeries,
  });
  createChartPlot(torqueCanvas, {
    title: `${titleName} torques`,
    xLabel: "wave time, t - t_{wg8 crest} (s)",
    yLabel: loadUnits.torques,
    xlim: state.metadata.windowSeconds,
    ylim: limitsForSeries(torqueSeries),
    series: torqueSeries,
  });
}

function makeLoadSeries(loadNames, group, components, palette) {
  const series = [];
  for (const loadName of loadNames) {
    const loadData = state.trial.load[loadName];
    if (!loadData) continue;
    components.forEach((comp, idx) => {
      const channel = loadData[group][comp];
      if (!channel) return;
      series.push({
        name: loadNames.length > 1 ? `${loadName} ${comp}` : comp,
        t: channel.t,
        y: channel.y,
        color: palette[idx],
        dashed: loadName === "load2",
      });
    });
  }
  return series;
}

function limitsForSeries(seriesList) {
  let vmin = Infinity;
  let vmax = -Infinity;
  for (const series of seriesList) {
    for (const value of series.y) {
      if (value == null || Number.isNaN(value)) continue;
      vmin = Math.min(vmin, value);
      vmax = Math.max(vmax, value);
    }
  }
  if (!Number.isFinite(vmin) || !Number.isFinite(vmax)) return [-1, 1];
  if (vmin === vmax) {
    const pad = Math.abs(vmin) * 0.1 || 1;
    return [vmin - pad, vmax + pad];
  }
  const pad = (vmax - vmin) * 0.07;
  return [vmin - pad, vmax + pad];
}

function createChartPlot(canvas, options) {
  if (!window.Chart) {
    throw new Error("Chart.js did not load. Check web_viewer/vendor/chart.umd.min.js.");
  }
  registerDragZoomPlugin();
  sizeCanvasOnce(canvas);

  const datasets = options.series.map((series) => ({
    label: series.name,
    data: series.t.map((x, idx) => ({ x, y: series.y[idx] })),
    borderColor: series.color,
    backgroundColor: series.color,
    borderWidth: 1.2,
    borderDash: series.dashed ? [7, 5] : [],
    pointRadius: 0,
    pointHoverRadius: 3,
    tension: 0,
  }));

  const chart = new Chart(canvas, {
    type: "line",
    data: { datasets },
    options: {
      animation: false,
      responsive: false,
      maintainAspectRatio: false,
      parsing: false,
      normalized: true,
      interaction: { mode: "nearest", axis: "x", intersect: false },
      plugins: {
        title: {
          display: true,
          text: options.title,
          align: "start",
          color: "#17212b",
          font: { size: 11, weight: "700" },
          padding: { top: 2, bottom: 2 },
        },
        legend: {
          display: options.series.length > 1,
          labels: { boxWidth: 16, color: "#17212b", font: { size: 10 }, usePointStyle: false },
        },
        tooltip: {
          callbacks: {
            title: (items) => `t = ${formatNumber(items[0].parsed.x)} s`,
            label: (item) => `${item.dataset.label}: ${formatNumber(item.parsed.y)} ${options.yLabel}`,
          },
        },
      },
      scales: {
        x: {
          type: "linear",
          min: options.xlim[0],
          max: options.xlim[1],
          title: { display: true, text: options.xLabel, color: "#617080", font: { size: 10 } },
          grid: { color: "#e4ebef" },
          ticks: { color: "#617080", font: { size: 10 }, maxTicksLimit: 8 },
        },
        y: {
          type: "linear",
          min: options.ylim[0],
          max: options.ylim[1],
          title: { display: true, text: options.yLabel, color: "#617080", font: { size: 10 } },
          grid: { color: "#e4ebef" },
          ticks: { color: "#617080", font: { size: 10 }, maxTicksLimit: 6 },
        },
      },
    },
  });

  chart.$fixedLimits = { x: [...options.xlim], y: [...options.ylim] };
  installXDragZoom(chart);
  state.charts.push(chart);
}

function sizeCanvasOnce(canvas) {
  const wrap = canvas.parentElement;
  const rect = wrap.getBoundingClientRect();
  canvas.width = Math.max(320, Math.floor(rect.width));
  canvas.height = Math.max(180, Math.floor(rect.height));
  canvas.style.width = `${canvas.width}px`;
  canvas.style.height = `${canvas.height}px`;
}

function registerDragZoomPlugin() {
  if (state.dragZoomPluginRegistered) return;
  Chart.register({
    id: "xDragZoomOverlay",
    afterDatasetsDraw(chart) {
      const drag = chart.$dragZoom;
      if (!drag) return;
      const { ctx, chartArea } = chart;
      const x1 = Math.min(drag.startX, drag.currentX);
      const x2 = Math.max(drag.startX, drag.currentX);
      ctx.save();
      ctx.fillStyle = "rgba(17, 134, 122, 0.14)";
      ctx.fillRect(x1, chartArea.top, x2 - x1, chartArea.bottom - chartArea.top);
      ctx.strokeStyle = "rgba(17, 134, 122, 0.72)";
      ctx.lineWidth = 1;
      ctx.strokeRect(x1, chartArea.top, x2 - x1, chartArea.bottom - chartArea.top);
      ctx.restore();
    },
  });
  state.dragZoomPluginRegistered = true;
}

function installXDragZoom(chart) {
  const canvas = chart.canvas;
  canvas.addEventListener("mousedown", (event) => {
    const point = canvasPoint(canvas, event);
    if (!isInChartArea(chart, point)) return;
    chart.$dragZoom = { startX: point.x, currentX: point.x };
    canvas.style.cursor = "col-resize";
    event.preventDefault();
    chart.draw();
  });

  canvas.addEventListener("mousemove", (event) => {
    const point = canvasPoint(canvas, event);
    if (chart.$dragZoom) {
      chart.$dragZoom.currentX = clamp(point.x, chart.chartArea.left, chart.chartArea.right);
      chart.draw();
      return;
    }
    canvas.style.cursor = isInChartArea(chart, point) ? "crosshair" : "default";
  });

  canvas.addEventListener("mouseup", (event) => finishXDragZoom(chart, event));
  canvas.addEventListener("mouseleave", () => {
    if (chart.$dragZoom) {
      chart.$dragZoom = null;
      chart.draw();
    }
    canvas.style.cursor = "default";
  });
}

function finishXDragZoom(chart, event) {
  if (!chart.$dragZoom) return;
  const point = canvasPoint(chart.canvas, event);
  const startX = chart.$dragZoom.startX;
  const endX = clamp(point.x, chart.chartArea.left, chart.chartArea.right);
  chart.$dragZoom = null;

  if (Math.abs(endX - startX) >= 8) {
    const x1 = chart.scales.x.getValueForPixel(Math.min(startX, endX));
    const x2 = chart.scales.x.getValueForPixel(Math.max(startX, endX));
    setChartXLimits(chart, x1, x2);
  } else {
    chart.draw();
  }
  chart.canvas.style.cursor = "default";
}

function setChartXLimits(chart, min, max) {
  const [boundMin, boundMax] = chart.$fixedLimits.x;
  const minRange = 0.2;
  let nextMin = Math.max(boundMin, Math.min(min, max));
  let nextMax = Math.min(boundMax, Math.max(min, max));
  if (nextMax - nextMin < minRange) {
    chart.draw();
    return;
  }
  chart.options.scales.x.min = nextMin;
  chart.options.scales.x.max = nextMax;
  chart.options.scales.y.min = chart.$fixedLimits.y[0];
  chart.options.scales.y.max = chart.$fixedLimits.y[1];
  chart.update("none");
}

function canvasPoint(canvas, event) {
  const rect = canvas.getBoundingClientRect();
  return {
    x: event.clientX - rect.left,
    y: event.clientY - rect.top,
  };
}

function isInChartArea(chart, point) {
  const area = chart.chartArea;
  return Boolean(area && point.x >= area.left && point.x <= area.right && point.y >= area.top && point.y <= area.bottom);
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function createLayoutScales(sensors, width, height, tab, pier) {
  const sensorXs = sensors.length ? sensors.map((sensor) => sensor.x) : [0, 30];
  const sensorYs = sensors.length ? sensors.map((sensor) => sensor.y) : [-1, 1];
  let rawXMin = Math.min(...sensorXs);
  let rawXMax = Math.max(...sensorXs);
  let rawYMin = Math.min(...sensorYs);
  let rawYMax = Math.max(...sensorYs);

  if (tab === "load" || tab === "pressure") {
    rawXMin = Math.min(rawXMin, pier.xMin);
    rawXMax = Math.max(rawXMax, pier.xMax);
    rawYMin = Math.min(rawYMin, pier.yMin);
    rawYMax = Math.max(rawYMax, pier.yMax);
  } else {
    rawXMin = -0.25;
    rawXMax = 30.25;
  }

  const xSpan = Math.max(rawXMax - rawXMin, 0.5);
  const xPad = tab === "load" || tab === "pressure" ? Math.max(xSpan * 0.04, 0.08) : 0;
  const xMin = rawXMin - xPad;
  const xMax = rawXMax + xPad;

  const span = Math.max(rawYMax - rawYMin, 0.35);
  const pad = Math.max(span * 0.12, 0.08);
  const yMin = rawYMin - pad;
  const yMax = rawYMax + pad;
  const edgePad = { left: 14, right: 14, top: 10, bottom: 24 };
  const plotW = Math.max(1, width - edgePad.left - edgePad.right);
  const plotH = Math.max(1, height - edgePad.top - edgePad.bottom);

  return {
    xMin,
    xMax,
    yMin,
    yMax,
    width,
    height,
    pad: edgePad,
    plotW,
    plotH,
    xToPx: (x) => edgePad.left + ((x - xMin) / (xMax - xMin)) * plotW,
    yToPx: (y) => edgePad.top + (1 - (y - yMin) / (yMax - yMin)) * plotH,
  };
}

function addAxisLabels(svg, scales) {
  for (const x of [0, 10, 20, 30]) {
    svg.append(createSvg("text", { x: scales.xToPx(x) - 6, y: scales.height - 8, fill: "#617080", "font-size": 9 }, `${x}`));
  }
  svg.append(createSvg("text", { x: scales.width / 2 - 58, y: scales.height - 2, fill: "#617080", "font-size": 9 }, "x from wavemaker (m)"));
  svg.append(createSvg("text", { x: scales.pad.left + 4, y: scales.pad.top + 14, fill: "#617080", "font-size": 9 }, `y ${formatNumber(scales.yMin)} to ${formatNumber(scales.yMax)} m`));
}

function createSvg(tag, attrs = {}, text = "") {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attrs)) {
    el.setAttribute(key, value);
  }
  if (text) el.textContent = text;
  return el;
}

function formatNumber(value) {
  const abs = Math.abs(value);
  if (abs >= 100) return value.toFixed(0);
  if (abs >= 10) return value.toFixed(1);
  if (abs >= 1) return value.toFixed(2);
  return value.toFixed(3);
}

function debounce(fn, delay) {
  let handle;
  return () => {
    clearTimeout(handle);
    handle = setTimeout(fn, delay);
  };
}

function showError(message) {
  els.errorPanel.textContent = message;
  els.errorPanel.classList.remove("hidden");
}

init();
