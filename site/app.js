"use strict";

const css = getComputedStyle(document.documentElement);
const v = (name) => css.getPropertyValue(name).trim();
const COLORS = { BR: v("--series-br"), US: v("--series-us"), GL: v("--series-gl") };
const TEXT = v("--text");
const TEXT_2 = v("--text-2");
const SURFACE = v("--surface");
const GRID = "rgba(255,255,255,0.06)";

const charts = [];
let DATA = null;
let RANGE_MONTHS = 60;

const fmt = (x, d = 2) =>
  x === null || x === undefined ? "–" : Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const monthLabel = (iso) => new Date(iso + "T00:00:00Z").toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });

async function main() {
  const res = await fetch("data/dashboard.json", { cache: "no-cache" });
  DATA = await res.json();
  renderKpis();
  renderHealth();
  renderCatalog();
  renderCharts();
  renderTable();
  document.getElementById("generated").textContent = `Last built ${new Date(DATA.generated_at).toUTCString()}.`;

  document.querySelectorAll(".controls button").forEach((btn) =>
    btn.addEventListener("click", () => {
      document.querySelectorAll(".controls button").forEach((b) => {
        b.classList.toggle("active", b === btn);
        b.setAttribute("aria-pressed", String(b === btn));
      });
      RANGE_MONTHS = Number(btn.dataset.range);
      renderCharts();
    }),
  );

  const toggle = document.getElementById("toggle-table");
  toggle.addEventListener("click", () => {
    const table = document.getElementById("data-table");
    table.hidden = !table.hidden;
    toggle.setAttribute("aria-expanded", String(!table.hidden));
    toggle.textContent = table.hidden ? "Show table" : "Hide table";
  });

  window.addEventListener("resize", () => charts.forEach((c) => c.resize()));
}

/* ---------- KPIs ---------- */
function renderKpis() {
  const root = document.getElementById("kpis");
  root.innerHTML = DATA.kpis
    .map((k) => {
      const d = k.delta_12m;
      const digits = k.delta_kind === "pct" ? 1 : 2;
      const deltaTxt =
        d === null
          ? ""
          : Math.abs(d) < 0.5 * 10 ** -digits
            ? "no change vs 12m"
            : `${d > 0 ? "▲" : "▼"} ${fmt(Math.abs(d), digits)}${k.delta_kind === "pct" ? "%" : " pp"} vs 12m`;
      return `<div class="kpi" role="listitem" style="--kpi-color:${COLORS[k.country]}">
        <div class="label"><span>${k.label}</span><span class="country">${k.country}</span></div>
        <div class="value">${fmt(k.value, k.decimals)}<small>${k.unit}</small></div>
        <div class="meta">${monthLabel(k.as_of)} <span class="delta">${deltaTxt}</span></div>
      </div>`;
    })
    .join("");
}

/* ---------- Charts ---------- */
function windowed() {
  const s = DATA.series;
  const n = s.months.length;
  const start = RANGE_MONTHS > 0 ? Math.max(0, n - RANGE_MONTHS) : 0;
  const pick = (key) => s[key].slice(start);
  return { months: s.months.slice(start), pick };
}

function baseOption(months, unit) {
  return {
    backgroundColor: "transparent",
    textStyle: { fontFamily: "Inter, system-ui, sans-serif", color: TEXT_2 },
    grid: { left: 8, right: 112, top: 16, bottom: 8, containLabel: true },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "line", lineStyle: { color: "rgba(255,255,255,0.35)" } },
      backgroundColor: v("--surface-2"),
      borderColor: "rgba(255,255,255,0.16)",
      textStyle: { color: TEXT, fontSize: 12 },
      valueFormatter: (x) => (x === null || x === undefined ? "–" : `${fmt(x)} ${unit}`),
    },
    xAxis: {
      type: "category",
      data: months.map(monthLabel),
      boundaryGap: false,
      axisLine: { lineStyle: { color: "rgba(255,255,255,0.16)" } },
      axisTick: { show: false },
      axisLabel: { color: TEXT_2, hideOverlap: true },
    },
    yAxis: {
      type: "value",
      scale: true,
      splitLine: { lineStyle: { color: GRID } },
      axisLabel: { color: TEXT_2 },
    },
  };
}

function line(name, data, color, endLabel = true) {
  return {
    name,
    type: "line",
    data,
    showSymbol: false,
    symbolSize: 8,
    connectNulls: true,
    lineStyle: { width: 2, color },
    itemStyle: { color, borderColor: SURFACE, borderWidth: 2 },
    emphasis: { focus: "series" },
    endLabel: endLabel
      ? { show: true, formatter: "{a}", color: TEXT, fontSize: 12, distance: 6 }
      : { show: false },
  };
}

const zeroLine = { silent: true, symbol: "none", lineStyle: { color: "rgba(255,255,255,0.3)", type: "dashed", width: 1 }, label: { show: false }, data: [{ yAxis: 0 }] };

function mount(id, option) {
  const el = document.getElementById(id);
  let chart = echarts.getInstanceByDom(el);
  if (!chart) {
    chart = echarts.init(el, null, { renderer: "svg" });
    charts.push(chart);
  }
  chart.setOption(option, true);
}

function renderCharts() {
  const { months, pick } = windowed();

  mount("chart-rates", {
    ...baseOption(months, "%"),
    series: [line("Brazil · Selic", pick("br_selic"), COLORS.BR), line("US · Fed funds", pick("us_fed_funds"), COLORS.US)],
  });

  mount("chart-inflation", {
    ...baseOption(months, "%"),
    series: [line("Brazil", pick("br_ipca_12m"), COLORS.BR), line("US", pick("us_cpi_yoy"), COLORS.US)],
  });

  const real = baseOption(months, "%");
  mount("chart-real", {
    ...real,
    series: [
      { ...line("Brazil", pick("br_real_rate"), COLORS.BR), markLine: zeroLine },
      line("US", pick("us_real_rate"), COLORS.US),
    ],
  });

  const single = (key, name, color, unit) => ({
    ...baseOption(months, unit),
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    series: [line(name, pick(key), color, false)],
  });
  mount("chart-fx", single("usd_brl", "USD/BRL", COLORS.BR, "BRL"));
  mount("chart-brent", single("brent_usd", "Brent", COLORS.GL, "USD/bbl"));
  mount("chart-unemp", single("br_unemployment", "Unemployment", COLORS.BR, "%"));

  // GDP is quarterly: keep only months that carry a value, draw bars rounded at the data end.
  const gdpRaw = pick("br_gdp_qoq");
  const gdpMonths = months.filter((_, i) => gdpRaw[i] !== null);
  const gdp = gdpRaw.filter((x) => x !== null);
  const gdpOpt = baseOption(gdpMonths, "%");
  gdpOpt.xAxis.boundaryGap = true;
  gdpOpt.grid = { left: 8, right: 16, top: 16, bottom: 8, containLabel: true };
  gdpOpt.tooltip.trigger = "item";
  gdpOpt.tooltip.formatter = (p) => `${p.name}<br/><b>${fmt(p.value, 1)}%</b> q/q`;
  mount("chart-gdp", {
    ...gdpOpt,
    series: [
      {
        name: "GDP q/q",
        type: "bar",
        barMaxWidth: 18,
        data: gdp.map((x) => ({
          value: x,
          itemStyle: { color: COLORS.BR, borderRadius: x >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4] },
        })),
        markLine: zeroLine,
      },
    ],
  });
}

/* ---------- Tables & health ---------- */
function renderTable() {
  const s = DATA.series;
  const cols = [
    ["br_selic", "Selic %"],
    ["br_ipca_12m", "IPCA 12m %"],
    ["br_real_rate", "BR real %"],
    ["us_fed_funds", "Fed funds %"],
    ["us_cpi_yoy", "US CPI YoY %"],
    ["us_real_rate", "US real %"],
    ["usd_brl", "USD/BRL"],
    ["br_unemployment", "Unemp. %"],
    ["brent_usd", "Brent"],
  ];
  const n = s.months.length;
  const rows = [];
  for (let i = n - 1; i >= Math.max(0, n - 24); i--) {
    rows.push(`<tr><td>${monthLabel(s.months[i])}</td>${cols.map(([k]) => `<td>${fmt(s[k][i])}</td>`).join("")}</tr>`);
  }
  document.getElementById("data-table").innerHTML =
    `<table><thead><tr><th>Month</th>${cols.map(([, l]) => `<th>${l}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
}

function renderHealth() {
  const p = DATA.pipeline;
  const testsOk = p.tests_total && p.tests_passed === p.tests_total;
  const items = [
    ["Data tests", p.tests_total ? `${p.tests_passed}/${p.tests_total}` : "–", testsOk ? "all passing" : ""],
    ["Models built", p.models_built ?? "–", ""],
    ["Indicators", p.indicators, ""],
    ["Gold observations", Number(p.gold_rows).toLocaleString("en-US"), ""],
    ["Last ingestion (UTC)", p.last_ingested_at ? p.last_ingested_at.replace("T", " ").slice(0, 16) : "–", ""],
    ["Page built (UTC)", DATA.generated_at.replace("T", " ").slice(0, 16), ""],
  ];
  document.getElementById("health").innerHTML = items
    .map(([k, val, ok]) => `<div><dt>${k}</dt><dd>${val} ${ok ? `<span class="ok">✓ ${ok}</span>` : ""}</dd></div>`)
    .join("");
}

function renderCatalog() {
  const rows = DATA.indicators
    .map(
      (i) => `<tr><td class="left"><code>${i.indicator_id}</code></td><td class="left">${i.indicator_name}</td>
        <td class="left">${i.source.toUpperCase()}</td><td class="left">${i.frequency}</td><td class="left">${i.unit}</td>
        <td>${Number(i.observations).toLocaleString("en-US")}</td><td>${i.last_observation ?? "–"}</td></tr>`,
    )
    .join("");
  document.getElementById("catalog").innerHTML =
    `<table><thead><tr><th class="left">id</th><th class="left">Name</th><th class="left">Source</th><th class="left">Frequency</th><th class="left">Unit</th><th>Obs.</th><th>Last obs.</th></tr></thead><tbody>${rows}</tbody></table>`;
}

main().catch((err) => {
  console.error(err);
  document.getElementById("kpis").innerHTML = `<p>Could not load data: ${err.message}</p>`;
});
