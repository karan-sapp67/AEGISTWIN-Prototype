/* AegisTwin — Supply Chain Digital Twin Frontend Controller (Dynamic + Animated) */

let liveState = null;
let autoPlayTimer = null;
let liveChart = null;
let scenarioChart = null;
let allProductsCache = [];
let knownSupplierCount = 20;
let knownSkuCount = 250;
let scenarioInitialized = false;

const kpiNumericState = {};

// --- UTILS ---
function fmtCurrency(val) {
  return "$" + Number(val || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
}

function fmtNum(val) {
  return Number(val || 0).toLocaleString("en-US");
}

function utcTimestamp() {
  return new Date().toISOString().split("T")[1].slice(0, 8);
}

/**
 * Smoothly tween numeric KPI values using requestAnimationFrame (60fps, zero stutter).
 */
function animateKpi(elId, targetVal, formatter) {
  const el = document.getElementById(elId);
  if (!el) return;

  const startVal = kpiNumericState[elId];
  if (startVal === undefined || startVal === targetVal) {
    kpiNumericState[elId] = targetVal;
    el.textContent = formatter(targetVal);
    return;
  }

  const duration = 380;
  const startTime = performance.now();

  function tick(now) {
    const elapsed = now - startTime;
    const progress = Math.min(1, elapsed / duration);
    // Ease-out cubic
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = startVal + (targetVal - startVal) * eased;
    el.textContent = formatter(current);

    if (progress < 1) {
      requestAnimationFrame(tick);
    } else {
      kpiNumericState[elId] = targetVal;
      el.textContent = formatter(targetVal);
    }
  }

  requestAnimationFrame(tick);
}

function updateDynamicCounts() {
  const summaryEl = document.getElementById("topbarSummary");
  if (summaryEl) {
    summaryEl.textContent = `3 Warehouses • ${knownSupplierCount} Suppliers • ${knownSkuCount} SKUs • 8 Hubs`;
  }
  const navSku = document.getElementById("navSkuCount");
  if (navSku) navSku.textContent = knownSkuCount;

  const prodTitle = document.getElementById("productsTitleCount");
  if (prodTitle) prodTitle.textContent = knownSkuCount;

  const navSup = document.getElementById("navSupplierCount");
  if (navSup) navSup.textContent = knownSupplierCount;

  const supTitle = document.getElementById("suppliersTitleCount");
  if (supTitle) supTitle.textContent = knownSupplierCount;

  document.querySelectorAll(".sku-count-inline").forEach((el) => {
    el.textContent = knownSkuCount;
  });
}

// --- TAB SWITCHING ---
function switchTab(tabId) {
  // Desktop tab buttons
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    const isActive = btn.id === "tab-" + tabId;
    if (isActive) {
      btn.classList.add("bg-surface-container-high", "text-on-surface", "border-outline-variant");
      btn.classList.remove("text-on-surface-variant", "border-transparent", "hover:bg-surface-container", "hover:text-on-surface");
    } else {
      btn.classList.remove("bg-surface-container-high", "text-on-surface", "border-outline-variant");
      btn.classList.add("text-on-surface-variant", "border-transparent", "hover:bg-surface-container", "hover:text-on-surface");
    }
  });

  // Mobile tab buttons
  document.querySelectorAll(".mobile-tab-btn").forEach((btn) => {
    const isActive = btn.dataset.mobileTab === tabId;
    if (isActive) {
      btn.classList.add("bg-surface-container-high", "text-on-surface", "border", "border-outline-variant");
      btn.classList.remove("text-on-surface-variant");
    } else {
      btn.classList.remove("bg-surface-container-high", "text-on-surface", "border", "border-outline-variant");
      btn.classList.add("text-on-surface-variant");
    }
  });

  // Switch views with smooth entrance animation
  document.querySelectorAll('section[id^="view-"]').forEach((sec) => {
    sec.style.display = "none";
    sec.classList.remove("tab-view-active");
  });

  const target = document.getElementById("view-" + tabId);
  if (target) {
    target.style.display = "flex";
    target.classList.add("flex-col");
    // Force reflow so animation replays cleanly
    void target.offsetWidth;
    target.classList.add("tab-view-active");
  }

  if (tabId === "suppliers") loadSuppliers(false);
  if (tabId === "products") loadProducts(false);
  if (tabId === "scenarios" && !scenarioInitialized) {
    scenarioInitialized = true;
    runDecisionLab();
  }
}

// --- LIVE SIMULATION API ---
async function fetchState() {
  try {
    const res = await fetch("/api/state");
    liveState = await res.json();
    renderLiveState(liveState);
  } catch (err) {
    console.error("Failed to fetch state:", err);
  }
}

async function stepSimulation(steps = 1) {
  try {
    const res = await fetch("/api/step", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ steps }),
    });
    liveState = await res.json();
    renderLiveState(liveState);
  } catch (err) {
    console.error("Failed to step simulation:", err);
  }
}

async function applyLiveConfig() {
  const payload = {
    demand_multiplier: parseFloat(document.getElementById("liveDemandMult").value),
    unavailable_warehouse_id: document.getElementById("liveUnavailWh").value || null,
    transport_cost_multiplier: parseFloat(document.getElementById("liveTransportMult").value),
  };
  try {
    const res = await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    liveState = await res.json();
    renderLiveState(liveState);
  } catch (err) {
    console.error("Failed to update config:", err);
  }
}

async function resetLiveTwin() {
  if (autoPlayTimer) togglePlay();
  document.getElementById("liveDemandMult").value = "1.0";
  document.getElementById("liveUnavailWh").value = "";
  document.getElementById("liveTransportMult").value = "1.0";

  try {
    const res = await fetch("/api/reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    liveState = await res.json();
    renderLiveState(liveState);
  } catch (err) {
    console.error("Failed to reset twin:", err);
  }
}

function togglePlay() {
  const btn = document.getElementById("btnPlayPause");
  const ping = document.getElementById("simPingDot");
  if (autoPlayTimer) {
    clearInterval(autoPlayTimer);
    autoPlayTimer = null;
    btn.innerHTML = "<span>▶ Auto-Play</span>";
    btn.classList.remove("bg-secondary", "text-on-secondary");
    btn.classList.add("bg-primary-container", "text-on-primary-fixed");
    if (ping) ping.classList.remove("duration-75");
  } else {
    autoPlayTimer = setInterval(() => stepSimulation(1), 1300);
    btn.innerHTML = "<span>⏸ Pause</span>";
    btn.classList.remove("bg-primary-container", "text-on-primary-fixed");
    btn.classList.add("bg-secondary", "text-on-secondary");
  }
  if (liveState) {
    document.getElementById("simDayLabel").textContent = `Day ${liveState.day} — ${autoPlayTimer ? "Running" : "Live"}`;
    renderTopologyMap(liveState);
  }
}

// --- RENDER LIVE STATE ---
function renderLiveState(state) {
  const k = state.kpis;
  document.getElementById("simDayLabel").textContent = `Day ${state.day} — ${autoPlayTimer ? "Running" : "Live"}`;

  // Smoothly animated KPIs
  animateKpi("kpiInventory", k.total_inventory, (v) => fmtNum(Math.round(v)));
  animateKpi("kpiFillRate", k.fill_rate_pct, (v) => v.toFixed(1) + "%");
  animateKpi("kpiLosses", k.estimated_losses, (v) => fmtCurrency(Math.round(v)));
  animateKpi("kpiBottlenecks", k.active_bottlenecks, (v) => Math.round(v));
  animateKpi("kpiOpenPos", k.open_pos, (v) => Math.round(v));

  const bnTag = document.getElementById("kpiBottlenecksTag");
  if (bnTag) {
    bnTag.textContent = k.active_bottlenecks > 0 ? `${k.active_bottlenecks} Active` : "Nominal";
    bnTag.className = `font-mono-data text-mono-data ${k.active_bottlenecks > 3 ? "text-error" : k.active_bottlenecks > 0 ? "text-tertiary" : "text-secondary"}`;
  }

  const bnHeaderTag = document.getElementById("bottleneckCountTag");
  if (bnHeaderTag) {
    bnHeaderTag.textContent = `${state.bottlenecks.length} Active`;
  }

  // 3-Column Compact Warehouse Status Strip
  const whGrid = document.getElementById("warehouseGrid");
  whGrid.innerHTML = (state.warehouses || [])
    .map((w) => {
      const isDown = w.status !== "Operational";
      const pct = Math.min(100, w.utilization_pct);
      const barColor = isDown ? "bg-error" : pct > 85 ? "bg-tertiary" : "bg-secondary";
      const textColor = isDown ? "text-error" : pct > 85 ? "text-tertiary" : "text-secondary";
      const borderClass = isDown ? "border-error/60" : "border-outline-variant";

      return `
      <div class="bg-surface-container-low border ${borderClass} rounded-lg p-3 flex flex-col gap-2 transition-colors duration-200">
        <div class="flex items-center justify-between gap-2">
          <span class="font-mono-data text-mono-data text-on-surface font-semibold truncate">${w.id} • ${w.city}</span>
          <span class="font-mono-data text-mono-data ${textColor} tabular-nums shrink-0">${isDown ? "OFFLINE" : pct + "%"}</span>
        </div>
        <div class="w-full h-1.5 bg-surface-container-lowest rounded-full overflow-hidden">
          <div class="h-full ${barColor} meter-fill" style="width: ${isDown ? 100 : pct}%"></div>
        </div>
        <div class="flex items-center justify-between font-mono-log text-mono-log text-on-surface-variant tabular-nums">
          <span>${fmtNum(w.total_units)} / ${fmtNum(w.max_capacity)}</span>
          <span>Cap: ${fmtNum(w.daily_throughput_cap)}/d</span>
        </div>
      </div>`;
    })
    .join("");

  // Supply Chain Bottlenecks
  const bnBody = document.getElementById("bottleneckTableBody");
  if (!state.bottlenecks.length) {
    bnBody.innerHTML = `
      <tr>
        <td colspan="3" class="px-3 py-6 text-center font-body-sm text-body-sm text-on-surface-variant">
          No active bottlenecks detected. Network operating within thresholds.
        </td>
      </tr>`;
  } else {
    bnBody.innerHTML = state.bottlenecks
      .map((b) => {
        const pillClass =
          b.severity === "CRITICAL"
            ? "bg-error-container/40 text-error-bright border border-error/40"
            : b.severity === "HIGH" || b.severity === "ELEVATED"
              ? "bg-tertiary-container/25 text-tertiary-bright border border-tertiary/40"
              : "bg-surface-container-high text-on-surface-variant border border-outline-variant";
        return `
        <tr class="hover:bg-surface-container transition-colors duration-150">
          <td class="px-3 py-2 align-top">
            <div class="font-mono-data text-mono-data text-on-surface-variant">${b.type}</div>
            <div class="font-mono-log text-mono-log text-on-surface-variant/70">${b.metric}</div>
          </td>
          <td class="px-3 py-2 align-top">
            <div class="font-body-sm text-body-sm font-medium text-on-surface">${b.entity}</div>
            <div class="font-mono-log text-mono-log text-on-surface-variant">${b.impact}</div>
          </td>
          <td class="px-3 py-2 text-right align-top">
            <span class="inline-block px-1.5 py-0.5 rounded font-mono-log text-mono-log font-medium ${pillClass}">${b.severity}</span>
          </td>
        </tr>`;
      })
      .join("");
  }

  // Distribution Locations (8 Hubs)
  const dcBody = document.getElementById("dcTableBody");
  dcBody.innerHTML = (state.distribution_locations || [])
    .map((dc) => {
      const fillColor =
        dc.fill_rate_pct >= 97 ? "text-secondary" : dc.fill_rate_pct >= 88 ? "text-tertiary" : "text-error";
      const rerouteColor = dc.rerouted_today > 0 ? "text-tertiary" : "text-on-surface-variant";
      return `
      <tr class="hover:bg-surface-container transition-colors duration-150">
        <td class="px-3 py-1.5 text-on-surface whitespace-nowrap">${dc.id} <span class="text-on-surface-variant/70 text-[10px]">${dc.name.split(" ")[0]}</span></td>
        <td class="px-3 py-1.5 text-on-surface-variant whitespace-nowrap">${dc.primary_warehouse.replace("WH-", "")}</td>
        <td class="px-3 py-1.5 text-right text-on-surface">${fmtNum(dc.demand_today)}</td>
        <td class="px-3 py-1.5 text-right ${rerouteColor}">${fmtNum(dc.rerouted_today)}</td>
        <td class="px-3 py-1.5 text-right font-medium ${fillColor}">${dc.fill_rate_pct.toFixed(1)}%</td>
      </tr>`;
    })
    .join("");

  // Event Telemetry Stream
  const term = document.getElementById("simTerminal");
  term.innerHTML = (state.telemetry || [])
    .slice()
    .reverse()
    .map((ev) => {
      const catColor =
        ev.category === "Alert" || ev.category === "Bottleneck"
          ? "text-error"
          : ev.category === "Reroute" || ev.category === "Config"
            ? "text-tertiary"
            : "text-secondary";
      return `
      <div class="log-entry text-on-surface-variant">
        <span class="text-on-surface">[Day ${ev.day}]</span>
        <span class="${catColor} font-medium">${ev.category.toUpperCase()}</span>
        ${ev.message}
      </div>`;
    })
    .join("");

  renderTopologyMap(state);
  renderLiveChart(state.history || []);
}

// --- DYNAMIC ANIMATED TOPOLOGY SVG ---
function renderTopologyMap(state) {
  const svg = document.getElementById("topologySvg");
  if (!svg) return;

  const isRunning = Boolean(autoPlayTimer);
  const flowSpeedClass = isRunning ? "fast" : "";

  const supRegions = [
    { id: "APAC", label: "APAC", sub: "7 Suppliers", y: 54, color: "#c99342", status: "ACTIVE" },
    { id: "EMEA", label: "EMEA", sub: "5 Suppliers", y: 112, color: "#52a382", status: "NOMINAL" },
    { id: "NA", label: "NA-NORTH", sub: "5 Suppliers", y: 170, color: "#52a382", status: "NOMINAL" },
    { id: "LATAM", label: "LATAM", sub: "3 Suppliers", y: 228, color: "#52a382", status: "NOMINAL" },
  ];

  const whCoords = {
    "WH-EAST": { x: 315, y: 62 },
    "WH-CENTRAL": { x: 315, y: 141 },
    "WH-WEST": { x: 315, y: 220 },
  };

  const dcs = state.distribution_locations || [];
  const whMap = {};
  (state.warehouses || []).forEach((w) => (whMap[w.id] = w));

  let gridHtml = `
    <g stroke="#2a2a2c" stroke-dasharray="2 4" stroke-width="1">
      <line x1="215" x2="215" y1="8" y2="262"></line>
      <line x1="510" x2="510" y1="8" y2="262"></line>
      <line x1="680" x2="680" y1="8" y2="262"></line>
    </g>
    <text fill="#e4beb3" font-family="Inter, sans-serif" font-size="10" font-weight="600" letter-spacing="0.06em" x="20" y="18">GLOBAL SUPPLIER REGIONS (${knownSupplierCount})</text>
    <text fill="#e4beb3" font-family="Inter, sans-serif" font-size="10" font-weight="600" letter-spacing="0.06em" x="315" y="18">FULFILLMENT WAREHOUSES (3)</text>
    <text fill="#e4beb3" font-family="Inter, sans-serif" font-size="10" font-weight="600" letter-spacing="0.06em" x="690" y="18">DISTRIBUTION HUBS (8)</text>
  `;

  let linesHtml = "";
  // Supplier -> Warehouse animated flows
  supRegions.forEach((sr) => {
    Object.keys(whCoords).forEach((whId) => {
      const wc = whCoords[whId];
      const isDown = whMap[whId] && whMap[whId].status !== "Operational";
      const stroke = isDown ? "#c45b5b" : sr.color;
      const cls = isDown ? `flow-path alert ${flowSpeedClass}` : `flow-path ${flowSpeedClass}`;
      linesHtml += `<path class="${cls}" d="M 180 ${sr.y} C 245 ${sr.y}, 255 ${wc.y}, 315 ${wc.y}" stroke="${stroke}" stroke-opacity="${isDown ? 0.85 : 0.45}" stroke-width="1.35" />`;
    });
  });

  // Warehouse -> 8 Distribution Hubs animated flows
  dcs.forEach((dc, idx) => {
    const dcY = 40 + idx * 30;
    const wc = whCoords[dc.primary_warehouse] || whCoords["WH-CENTRAL"];
    const isDown = whMap[dc.primary_warehouse] && whMap[dc.primary_warehouse].status !== "Operational";
    const isCrit = isDown || dc.fill_rate_pct < 90;
    const isWarn = !isCrit && dc.fill_rate_pct < 96;
    const stroke = isCrit ? "#c45b5b" : isWarn ? "#c99342" : "#52a382";
    const cls = isCrit ? `flow-path alert ${flowSpeedClass}` : isWarn ? `flow-path warn ${flowSpeedClass}` : `flow-path ${flowSpeedClass}`;
    linesHtml += `<path class="${cls}" d="M 485 ${wc.y} C 585 ${wc.y}, 595 ${dcY}, 690 ${dcY}" stroke="${stroke}" stroke-width="1.5" />`;
  });

  let nodesHtml = "";

  // Supplier Nodes (4)
  supRegions.forEach((sr) => {
    nodesHtml += `
      <g class="topo-node" transform="translate(20, ${sr.y - 21})">
        <rect fill="#1c1b1d" height="42" rx="4" stroke="${sr.color}" stroke-opacity="0.7" stroke-width="1" width="160"></rect>
        <circle cx="14" cy="15" fill="${sr.color}" r="3.5"></circle>
        <text fill="#e5e1e4" font-family="Inter, sans-serif" font-size="11.5" font-weight="600" x="24" y="19">${sr.label}</text>
        <text fill="${sr.color}" font-family="JetBrains Mono, monospace" font-size="10" text-anchor="end" x="148" y="19">${sr.status}</text>
        <text fill="#e4beb3" font-family="JetBrains Mono, monospace" font-size="9.5" x="14" y="34">${sr.sub}</text>
      </g>`;
  });

  // Warehouse Nodes (3)
  (state.warehouses || []).forEach((w) => {
    const wc = whCoords[w.id];
    if (!wc) return;
    const isDown = w.status !== "Operational";
    const accent = isDown ? "#c45b5b" : w.utilization_pct > 85 ? "#c99342" : "#52a382";
    const leftBar = isDown ? "#c45b5b" : "#ff5a1f";
    nodesHtml += `
      <g class="topo-node" transform="translate(315, ${wc.y - 24})">
        <rect fill="#201f22" height="48" rx="4" stroke="${isDown ? "#c45b5b" : "#5b4038"}" stroke-width="1.2" width="170"></rect>
        <rect fill="${leftBar}" height="48" rx="1" width="3" x="0" y="0"></rect>
        <text fill="#e5e1e4" font-family="JetBrains Mono, monospace" font-size="11.5" font-weight="600" x="14" y="19">${w.id}</text>
        <text fill="${accent}" font-family="JetBrains Mono, monospace" font-size="10.5" text-anchor="end" x="158" y="19">${isDown ? "OFFLINE" : w.utilization_pct + "% CAP"}</text>
        <text fill="#e4beb3" font-family="JetBrains Mono, monospace" font-size="10" x="14" y="37">${fmtNum(w.total_units)} u • ${w.city}</text>
      </g>`;
  });

  // Distribution Hub Nodes (8)
  dcs.forEach((dc, idx) => {
    const dcY = 40 + idx * 30;
    const isCrit = dc.fill_rate_pct < 90;
    const isWarn = !isCrit && dc.fill_rate_pct < 96;
    const stroke = isCrit ? "#c45b5b" : isWarn ? "#c99342" : "#5b4038";
    const textCol = isCrit ? "#ffb4ab" : isWarn ? "#ffb95f" : "#4edea3";
    const pulseCls = isCrit ? "node-pulse" : "";
    nodesHtml += `
      <g class="topo-node ${pulseCls}" transform="translate(690, ${dcY - 12})">
        <rect fill="#1c1b1d" height="24" rx="3" stroke="${stroke}" stroke-width="1" width="210"></rect>
        <text fill="#e5e1e4" font-family="JetBrains Mono, monospace" font-size="10.5" x="10" y="16">${dc.id}</text>
        <text fill="${textCol}" font-family="JetBrains Mono, monospace" font-size="10.5" text-anchor="end" x="200" y="16">${dc.fill_rate_pct.toFixed(1)}% Fill</text>
      </g>`;
  });

  svg.innerHTML = gridHtml + linesHtml + nodesHtml;
}

// --- CHART.JS DEFAULTS & LIVE CHART ---
Chart.defaults.color = "#e4beb3";
Chart.defaults.borderColor = "rgba(91, 64, 56, 0.35)";
Chart.defaults.font.family = "'JetBrains Mono', monospace";
Chart.defaults.font.size = 10;

function renderLiveChart(history) {
  const canvas = document.getElementById("liveChart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");

  const labels = history.map((h) => "D" + h.day);
  const invData = history.map((h) => h.total_inventory);
  const lossData = history.map((h) => h.cumulative_loss);

  if (liveChart) {
    liveChart.data.labels = labels;
    liveChart.data.datasets[0].data = invData;
    liveChart.data.datasets[1].data = lossData;
    liveChart.update();
    return;
  }

  liveChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Inventory Units",
          data: invData,
          borderColor: "#52a382",
          backgroundColor: "rgba(82, 163, 130, 0.10)",
          yAxisID: "y",
          tension: 0.3,
          borderWidth: 2,
          pointRadius: 2.5,
          pointHoverRadius: 5,
          fill: true,
        },
        {
          label: "Cumulative Loss ($)",
          data: lossData,
          borderColor: "#c45b5b",
          backgroundColor: "rgba(196, 91, 91, 0.08)",
          yAxisID: "y1",
          tension: 0.3,
          borderWidth: 2,
          pointRadius: 2.5,
          pointHoverRadius: 5,
          borderDash: [4, 3],
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 420,
        easing: "easeOutQuart",
      },
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
      },
      scales: {
        x: {
          grid: { color: "rgba(91, 64, 56, 0.22)" },
        },
        y: {
          type: "linear",
          position: "left",
          grid: { color: "rgba(91, 64, 56, 0.22)" },
          title: { display: true, text: "Inventory Units", color: "#52a382" },
        },
        y1: {
          type: "linear",
          position: "right",
          grid: { drawOnChartArea: false },
          title: { display: true, text: "Loss ($)", color: "#c45b5b" },
        },
      },
    },
  });
}

// --- SCENARIO & DECISION LAB ---
function applyPreset(name) {
  document.getElementById("scSupplier").value = "";
  document.getElementById("scDelayDays").value = 0;
  document.getElementById("scDemandPct").value = 0;
  document.getElementById("scTransportPct").value = 0;
  document.getElementById("scUnavailWh").value = "";

  if (name === "supplier_delay") {
    document.getElementById("scSupplier").value = "ALL_HIGH_RISK";
    document.getElementById("scDelayDays").value = 14;
  } else if (name === "demand_30") {
    document.getElementById("scDemandPct").value = 30;
  } else if (name === "transport_spike") {
    document.getElementById("scTransportPct").value = 45;
  } else if (name === "wh_outage") {
    document.getElementById("scUnavailWh").value = "WH-EAST";
  } else if (name === "compound") {
    document.getElementById("scSupplier").value = "ALL_HIGH_RISK";
    document.getElementById("scDelayDays").value = 10;
    document.getElementById("scDemandPct").value = 30;
    document.getElementById("scTransportPct").value = 35;
    document.getElementById("scUnavailWh").value = "WH-EAST";
  }
  runDecisionLab();
}

async function runDecisionLab() {
  const btn = document.getElementById("btnRunScenario");
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = `<span class="material-symbols-outlined text-[14px] animate-spin">progress_activity</span><span>Simulating...</span>`;
  }

  const horizonDays = parseInt(document.getElementById("scHorizon").value || 30, 10);
  const demandPct = parseFloat(document.getElementById("scDemandPct").value || 0);
  const transportPct = parseFloat(document.getElementById("scTransportPct").value || 0);

  const payload = {
    horizon_days: horizonDays,
    delayed_supplier_id: document.getElementById("scSupplier").value || null,
    supplier_delay_days: parseInt(document.getElementById("scDelayDays").value || 0, 10),
    demand_multiplier: 1.0 + demandPct / 100.0,
    transport_cost_multiplier: 1.0 + transportPct / 100.0,
    unavailable_warehouse_id: document.getElementById("scUnavailWh").value || null,
    safety_stock_boost_pct: document.getElementById("decSafetyStock").checked ? 0.35 : 0.0,
    enable_dual_sourcing: document.getElementById("decDualSource").checked,
    enable_warehouse_rebalancing: document.getElementById("decRebalance").checked,
    enable_expedited_freight: document.getElementById("decExpedite").checked,
  };

  try {
    const res = await fetch("/api/simulate-scenario", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    renderDecisionLab(data, horizonDays);
  } catch (err) {
    console.error("Failed to run scenario simulation:", err);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.innerHTML = `<span>Run ${horizonDays}-Day Simulation</span>`;
    }
  }
}

function renderDecisionLab(data, horizonDays = 30) {
  const imp = data.decision_impact;

  animateKpi("resLossAvoided", imp.loss_avoided, (v) => fmtCurrency(Math.round(v)));
  animateKpi("resFillGain", imp.fill_rate_gain_pct, (v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%");
  animateKpi("resStockoutsPrevented", imp.stockouts_prevented, (v) => fmtNum(Math.round(v)));
  animateKpi("resBottlenecksResolved", imp.bottlenecks_resolved, (v) => Math.round(v));

  const horizonEl = document.getElementById("matrixHorizonLabel");
  if (horizonEl) horizonEl.textContent = `${horizonDays}d`;

  const b = data.baseline.kpis;
  const s = data.stressed.kpis;
  const m = data.mitigated.kpis;

  const rows = [
    ["Network Fill Rate", b.fill_rate_pct + "%", s.fill_rate_pct + "%", m.fill_rate_pct + "%"],
    ["Est. Financial Losses", fmtCurrency(b.estimated_losses), fmtCurrency(s.estimated_losses), fmtCurrency(m.estimated_losses)],
    ["Lost Margin (Stockouts)", fmtCurrency(b.loss_breakdown.stockout_margin), fmtCurrency(s.loss_breakdown.stockout_margin), fmtCurrency(m.loss_breakdown.stockout_margin)],
    ["Rerouting Surcharges", fmtCurrency(b.loss_breakdown.rerouting_surcharge), fmtCurrency(s.loss_breakdown.rerouting_surcharge), fmtCurrency(m.loss_breakdown.rerouting_surcharge)],
    ["Unfulfilled Units", fmtNum(b.stockout_units), fmtNum(s.stockout_units), fmtNum(m.stockout_units)],
    ["Active Bottlenecks (End)", b.active_bottlenecks, s.active_bottlenecks, m.active_bottlenecks],
  ];

  document.getElementById("comparisonTableBody").innerHTML = rows
    .map(
      (r) => `
      <tr class="hover:bg-surface-container transition-colors duration-150">
        <td class="px-4 py-2.5 font-body-md text-body-md text-on-surface">${r[0]}</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface-variant text-right tabular-nums">${r[1]}</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-error text-right tabular-nums font-medium">${r[2]}</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-secondary text-right tabular-nums font-medium">${r[3]}</td>
      </tr>`
    )
    .join("");

  const ctx = document.getElementById("scenarioChart").getContext("2d");
  const labels = data.baseline.history.map((h) => "D" + h.day);
  const baseLoss = data.baseline.history.map((h) => h.cumulative_loss);
  const stressLoss = data.stressed.history.map((h) => h.cumulative_loss);
  const mitLoss = data.mitigated.history.map((h) => h.cumulative_loss);

  if (scenarioChart) {
    scenarioChart.data.labels = labels;
    scenarioChart.data.datasets[0].data = baseLoss;
    scenarioChart.data.datasets[1].data = stressLoss;
    scenarioChart.data.datasets[2].data = mitLoss;
    scenarioChart.update();
    return;
  }

  scenarioChart = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: "Baseline",
          data: baseLoss,
          borderColor: "#e4beb3",
          borderDash: [4, 4],
          borderWidth: 1.75,
          pointRadius: 0,
          tension: 0.3,
        },
        {
          label: "Stressed",
          data: stressLoss,
          borderColor: "#c45b5b",
          backgroundColor: "rgba(196, 91, 91, 0.10)",
          borderWidth: 2,
          pointRadius: 0,
          fill: true,
          tension: 0.3,
        },
        {
          label: "With Decisions",
          data: mitLoss,
          borderColor: "#52a382",
          backgroundColor: "rgba(82, 163, 130, 0.14)",
          borderWidth: 2,
          pointRadius: 0,
          fill: true,
          tension: 0.3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: {
        duration: 480,
        easing: "easeOutQuart",
      },
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { color: "rgba(91, 64, 56, 0.22)" } },
        y: {
          grid: { color: "rgba(91, 64, 56, 0.22)" },
          title: { display: true, text: "Cumulative Loss ($)", color: "#e4beb3" },
        },
      },
    },
  });
}

// --- SUPPLIERS ---
async function loadSuppliers(animateSpin = false) {
  if (animateSpin) {
    const icon = document.getElementById("suppliersSpinIcon");
    if (icon) {
      icon.classList.remove("spin-once");
      void icon.offsetWidth;
      icon.classList.add("spin-once");
    }
  }

  try {
    const res = await fetch("/api/suppliers");
    const data = await res.json();
    const suppliers = data.suppliers || [];
    knownSupplierCount = suppliers.length;
    updateDynamicCounts();

    const syncEl = document.getElementById("suppliersSyncMeta");
    if (syncEl) syncEl.textContent = `SYNC: ${utcTimestamp()} UTC`;

    const tbody = document.getElementById("suppliersTableBody");
    tbody.innerHTML = suppliers
      .map((s) => {
        const tier = s.risk_score >= 70 ? "HIGH" : s.risk_score >= 45 ? "MEDIUM" : "LOW";
        const barColor = tier === "HIGH" ? "bg-error" : tier === "MEDIUM" ? "bg-tertiary" : "bg-secondary";
        const pillClass =
          tier === "HIGH"
            ? "bg-error-container/30 text-error-bright border border-error/40"
            : tier === "MEDIUM"
              ? "bg-tertiary-container/20 text-tertiary-bright border border-tertiary/40"
              : "bg-secondary-container/20 text-secondary-bright border border-secondary/40";

        return `
        <tr class="hover:bg-surface-container transition-colors duration-150">
          <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface-variant tabular-nums">${s.id}</td>
          <td class="px-4 py-2.5 font-body-md text-body-md font-medium text-on-surface">${s.name}</td>
          <td class="px-4 py-2.5 font-mono-log text-mono-log text-on-surface-variant">${s.region} (${s.country})</td>
          <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface text-right tabular-nums">${s.base_lead_time}d</td>
          <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface text-right tabular-nums">${(s.reliability_score * 100).toFixed(0)}%</td>
          <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface text-right tabular-nums">${s.supplied_skus.length} (${s.single_source_skus})</td>
          <td class="px-4 py-2.5">
            <div class="flex items-center gap-3">
              <span class="font-mono-data text-mono-data text-on-surface tabular-nums w-7 text-right">${s.risk_score}</span>
              <div class="flex-1 h-1.5 bg-surface-container-highest overflow-hidden">
                <div class="h-full ${barColor} meter-fill" style="width: ${Math.min(100, s.risk_score)}%"></div>
              </div>
            </div>
          </td>
          <td class="px-4 py-2.5 text-right">
            <span class="inline-block px-2 py-0.5 rounded font-mono-log text-mono-log font-medium ${pillClass}">${tier}</span>
          </td>
        </tr>`;
      })
      .join("");
  } catch (err) {
    console.error("Failed to load suppliers:", err);
  }
}

// --- PRODUCTS (Dynamic SKU Count — 250 SKUs) ---
async function loadProducts(animateSpin = false) {
  if (animateSpin) {
    const icon = document.getElementById("productsSpinIcon");
    if (icon) {
      icon.classList.remove("spin-once");
      void icon.offsetWidth;
      icon.classList.add("spin-once");
    }
  }

  try {
    const res = await fetch("/api/products");
    const data = await res.json();
    allProductsCache = data.products || [];
    knownSkuCount = allProductsCache.length;
    updateDynamicCounts();

    const syncEl = document.getElementById("productsSyncMeta");
    if (syncEl) syncEl.textContent = `SYNC: ${utcTimestamp()} UTC`;

    filterProducts();
  } catch (err) {
    console.error("Failed to load products:", err);
  }
}

function filterProducts() {
  const q = (document.getElementById("skuSearchInput").value || "").trim().toLowerCase();
  const st = document.getElementById("skuStatusFilter").value;
  const cat = document.getElementById("skuCatFilter").value;

  const filtered = allProductsCache.filter((p) => {
    if (q && !p.sku.toLowerCase().includes(q) && !p.name.toLowerCase().includes(q)) return false;
    if (st && p.status !== st) return false;
    if (cat && p.category !== cat) return false;
    return true;
  });

  const showingEl = document.getElementById("productsShowingCount");
  if (showingEl) {
    showingEl.textContent = filtered.length === allProductsCache.length
      ? `(${allProductsCache.length} total)`
      : `(Showing ${filtered.length} of ${allProductsCache.length})`;
  }

  const tbody = document.getElementById("productsTableBody");
  if (!filtered.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="9" class="px-4 py-10 text-center font-body-sm text-body-sm text-on-surface-variant">
          No SKUs match the active filter criteria.
        </td>
      </tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map((p) => {
      const pillClass =
        p.status === "STOCKOUT"
          ? "bg-error-container/30 text-error-bright"
          : p.status === "LOW STOCK"
            ? "bg-tertiary-container/20 text-tertiary-bright"
            : "bg-secondary-container/20 text-secondary-bright";

      return `
      <tr class="sku-row hover:bg-surface-container transition-colors duration-150">
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface-variant tabular-nums whitespace-nowrap">${p.sku}</td>
        <td class="px-4 py-2.5 font-body-md text-body-md font-medium text-on-surface whitespace-nowrap">${p.name}</td>
        <td class="px-4 py-2.5 font-body-sm text-body-sm text-on-surface-variant whitespace-nowrap">${p.category}</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface text-right tabular-nums whitespace-nowrap">${p.base_daily_demand}/d</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface text-right tabular-nums whitespace-nowrap">${fmtNum(p.wh_east)}</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface text-right tabular-nums whitespace-nowrap">${fmtNum(p.wh_central)}</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data text-on-surface text-right tabular-nums whitespace-nowrap">${fmtNum(p.wh_west)}</td>
        <td class="px-4 py-2.5 font-mono-data text-mono-data font-medium text-on-surface text-right tabular-nums whitespace-nowrap">${fmtNum(p.total_stock)}</td>
        <td class="px-4 py-2.5 text-right whitespace-nowrap">
          <span class="inline-block px-2 py-0.5 rounded font-mono-log text-mono-log font-medium ${pillClass}">${p.status}</span>
        </td>
      </tr>`;
    })
    .join("");
}

// --- INITIALIZATION ---
window.addEventListener("DOMContentLoaded", () => {
  fetchState();
  // Pre-fetch product & supplier counts so header/tabs reflect exact backend dataset (e.g., 250 SKUs) immediately
  loadProducts(false);
  loadSuppliers(false);

  // Re-run scenario automatically when decision toggles change
  document.querySelectorAll(".decision-toggle").forEach((cb) => {
    cb.addEventListener("change", () => {
      if (scenarioInitialized) runDecisionLab();
    });
  });
});
