// Static dashboard: every number comes from data.json, built by `python -m ipc.static_site`.
"use strict";

// Colors come from the site tokens (tokens.css, linked in index.html before this deferred script,
// so it has loaded when this runs). If that stylesheet fails to load, every color falls back to
// one neutral gray so the charts stay readable instead of getting empty colors.
const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#8a8a8a";
// The palette has a light and a dark theme, so the colors are read again on every theme switch.
let SURFACE, TEXT, MUTED, RULE, ACCENT, CATEGORY_COLORS, DIVERGING;
function readColors() {
  SURFACE = token("--surface"); TEXT = token("--text"); MUTED = token("--muted"); RULE = token("--rule"); ACCENT = token("--accent");
  CATEGORY_COLORS = { "Núcleo": token("--chart-1"), "Regulados": token("--chart-2"), "Estacionales": token("--chart-3") };
  DIVERGING = [[0, token("--bad")], [0.5, token("--chart-neutral")], [1, token("--chart-1")]];
}
readColors();
const SOURCE = "Fuente: INDEC, IPC base dic. 2016";
const CONFIG = { responsive: true, displayModeBar: false };

const num = (value, digits = 1) =>
  new Intl.NumberFormat("es-AR", { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
const signed = (value, digits = 0) => (value > 0 ? "+" : value < 0 ? "−" : "") + num(Math.abs(value), digits);
const monthYear = (isoMonth) => `${isoMonth.slice(5, 7)}/${isoMonth.slice(0, 4)}`;
const $ = (id) => document.getElementById(id);
const narrow = () => window.innerWidth < 640;
// Break long category names into lines of ~22 characters so the bars keep their width on phones.
const wrap = (text, width = 22) => text.split(" ").reduce((lines, word) => {
  const last = lines[lines.length - 1];
  if (last && (last + " " + word).length <= width) lines[lines.length - 1] = last + " " + word;
  else lines.push(word);
  return lines;
}, []).join("<br>");

function layout(extra = {}) {
  return {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    separators: ",.",
    font: { color: TEXT, family: "IBM Plex Sans, Segoe UI, system-ui, sans-serif", size: 13 },
    margin: { l: 10, r: 20, t: 10, b: 10 },
    hoverlabel: { bgcolor: SURFACE, bordercolor: RULE, font: { color: TEXT } },
    legend: { orientation: "h", y: 1.1, x: 0, font: { color: TEXT } },
    ...extra,
    xaxis: { gridcolor: RULE, zerolinecolor: MUTED, tickfont: { color: MUTED }, title: { font: { color: MUTED } }, automargin: true, ...(extra.xaxis || {}) },
    yaxis: { gridcolor: RULE, zerolinecolor: MUTED, tickfont: { color: MUTED }, title: { font: { color: MUTED } }, automargin: true, ...(extra.yaxis || {}) },
  };
}

function metric(label, value, detail) {
  const box = document.createElement("article");
  box.className = "metrica";
  for (const [cls, text] of [["etiqueta", label], ["valor", value], ["detalle", detail]]) {
    const p = document.createElement("p");
    p.className = cls;
    p.textContent = text;
    box.append(p);
  }
  return box;
}

function renderHeadline(data) {
  const t = data.titulares;
  $("metricas").replaceChildren(
    metric(`${t.rubro}: parte de la inflación total`, `${num(t.rubro_participacion, 0)} %`,
      `Incidencia del rubro en el nivel general nacional, ${t.periodo_total}.`),
    metric(`Atraso máximo de regulados frente a núcleo (${monthYear(t.regulados_minimo_fecha)})`,
      `${signed(t.regulados_minimo - 100)} %`,
      `${signed(t.regulados_ultimo - 100)} % en ${monthYear(t.regulados_ultimo_fecha)}. Precio relativo, dic. 2016 = 100.`),
    metric(`Brecha entre regiones en ${t.brecha_anio}`, `${num(t.brecha_pp)} pp`,
      `${t.brecha_max.region} ${num(t.brecha_max.inflacion)} % frente a ${t.brecha_min.region} ${num(t.brecha_min.inflacion)} %.`),
  );
  const f = data.fuente;
  $("periodo-datos").textContent = `Datos mensuales del INDEC de ${f.periodo_desde} a ${f.periodo_hasta}.`;
}

function rowsFor(data, region, grupo, periodo) {
  const c = Object.fromEntries(data.columnas.map((name, i) => [name, i]));
  return data.incidencias
    .filter((r) => r[c.region] === region && r[c.grupo] === grupo && r[c.periodo] === periodo)
    .map((r) => ({ nombre: r[c.nombre], ponderacion: r[c.ponderacion], variacion: r[c.variacion_pct], incidencia: r[c.incidencia_pp], participacion: r[c.participacion_pct], periodo: r[c.periodo] }));
}

function renderIncidence(data, region, periodo, grupo) {
  const rows = rowsFor(data, region, grupo, periodo).sort((a, b) => a.incidencia - b.incidencia);
  const total = rows.reduce((sum, r) => sum + r.incidencia, 0);
  $("t-incidencia").textContent = `Qué rubros empujaron la inflación · ${region} · ${periodo}`;
  Plotly.react("g-incidencia", [{
    type: "bar", orientation: "h", x: rows.map((r) => r.incidencia), y: rows.map((r) => (narrow() ? wrap(r.nombre) : r.nombre)),
    marker: { color: ACCENT, cornerradius: 4 },
    customdata: rows.map((r) => [r.ponderacion, r.variacion, r.participacion, r.nombre]),
    hovertemplate: "<b>%{customdata[3]}</b><br>Incidencia: %{x:,.1f} pp<br>Parte de la inflación: %{customdata[2]:.1f} %" +
      "<br>Variación de precios: %{customdata[1]:,.1f} %<br>Ponderación: %{customdata[0]:.1%}<extra></extra>",
  }], layout({
    height: 120 + (narrow() ? 40 : 32) * rows.length, bargap: 0.25,
    xaxis: { title: { text: narrow() ? `pp · total ${num(total)} %` : `Puntos porcentuales de la inflación del período (total ${num(total)} %)` } },
  }), CONFIG);

  const approx = data.aproximada[region]?.[grupo];
  $("n-incidencia").textContent = `Técnica: incidencia = ponderación × variación del rubro / nivel general inicial · ${SOURCE}` +
    (approx ? " · ponderaciones estimadas de forma aproximada para esta región (ver metodología)" : "");

  $("tabla-titulo").textContent = `${region} · ${periodo} · ${grupo}`;
  const body = $("tabla").tBodies[0];
  body.replaceChildren(...[...rows].reverse().map((r) => {
    const tr = document.createElement("tr");
    // Each cell carries its column name so narrow screens can stack rows as cards.
    const nombres = [...$("tabla").tHead.rows[0].cells].map((c) => c.textContent.trim());
    for (const [i, text] of [r.nombre, `${num(r.ponderacion * 100)} %`, `${num(r.variacion)} %`, num(r.incidencia, 2), `${num(r.participacion)} %`].entries()) {
      const td = document.createElement("td");
      td.textContent = text;
      td.setAttribute("data-rotulo", nombres[i]);
      tr.append(td);
    }
    return tr;
  }));
}

function renderRelative(data, region) {
  const series = data.relativo[region];
  const dates = series.fecha.map((m) => `${m}-01`);
  let low = 0;
  series.valor.forEach((v, i) => { if (v < series.valor[low]) low = i; });
  $("t-relativo").textContent = `Regulados frente a núcleo · ${region}`;
  Plotly.react("g-relativo", [{
    type: "scatter", mode: "lines", x: dates, y: series.valor, line: { color: ACCENT, width: 2 },
    hovertemplate: "%{x|%m/%Y}: %{y:.1f}<extra></extra>",
  }], layout({
    height: 400, hovermode: "x unified", showlegend: false,
    yaxis: { title: { text: "Precio relativo (dic. 2016 = 100)" } },
    shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 100, y1: 100, line: { color: MUTED, width: 1, dash: "dot" } }],
    annotations: [{ x: dates[low], y: series.valor[low], text: `${monthYear(series.fecha[low])}: ${num(series.valor[low])}`, showarrow: true, arrowcolor: MUTED, font: { color: TEXT }, ay: 30 }],
  }), CONFIG);
}

function renderCategories(data, region) {
  const years = data.anios;
  const traces = Object.entries(CATEGORY_COLORS).map(([name, color]) => {
    const byYear = Object.fromEntries(years.map((y) => [y, rowsFor(data, region, "Categoría", y).find((r) => r.nombre === name)?.participacion ?? null]));
    return {
      type: "bar", name, x: years, y: years.map((y) => byYear[y]),
      marker: { color, line: { color: SURFACE, width: 2 } },
      hovertemplate: `<b>${name}</b> %{x}: %{y:.1f} %<extra></extra>`,
    };
  });
  $("t-categorias").textContent = `Peso de cada categoría en la inflación anual · ${region}`;
  Plotly.react("g-categorias", traces, layout({
    height: 400, barmode: "stack",
    xaxis: { type: "category" }, yaxis: { title: { text: "Parte de la inflación del año (%)" } },
  }), CONFIG);
  const partial = years.find((y) => y.includes("ene-"));
  $("n-categorias").textContent = `Técnica: incidencia de cada categoría / inflación del año · ${SOURCE}` +
    (partial ? ` · ${partial}: año en curso, hasta ${data.fuente.periodo_hasta}` : "");
}

function renderMap(data) {
  const m = data.mapa;
  const limit = Math.max(...m.diferencia.flat().map(Math.abs));
  Plotly.react("g-mapa", [{
    type: "heatmap", z: m.diferencia, x: m.periodos, y: m.regiones, colorscale: DIVERGING, zmin: -limit, zmax: limit,
    customdata: m.inflacion, text: m.diferencia.map((row) => row.map((v) => signed(v, 1))),
    // No fixed text color: Plotly picks a light or dark one per cell that contrasts with its fill.
    texttemplate: narrow() ? "" : "%{text}", textfont: { size: 11 },
    xgap: 2, ygap: 2,
    colorbar: { title: { text: "pp", font: { color: MUTED } }, tickfont: { color: MUTED }, thickness: 12 },
    hovertemplate: "<b>%{y}</b> %{x}<br>Inflación: %{customdata:,.1f} %<br>Diferencia con el nacional: %{text} pp<extra></extra>",
  }], layout({ height: 360, xaxis: { type: "category", gridcolor: "rgba(0,0,0,0)" }, yaxis: { gridcolor: "rgba(0,0,0,0)" } }), CONFIG);
}

function renderMethodology(data) {
  const f = data.fuente;
  const items = [
    ["Fuente:", ` ${f.url}, publicado por el INDEC el ${f.last_modified ?? "s/d"}. Se permite su reproducción citando la fuente.`],
    ["Ponderaciones:", ` el INDEC no las publica en este archivo. Como el IPC base dic. 2016 es un índice de canasta fija, el nivel general de cada región es la suma ponderada de sus rubros; las ponderaciones se recuperan por mínimos cuadrados sobre los ${f.filas.toLocaleString("es-AR")} registros. En las regiones el error de ajuste es menor a 0,1 % sobre el nivel general; el total nacional lo agrega el INDEC desde las regiones, por lo que sus ponderaciones son aproximadas (error máximo de 0,2 % sobre el nivel general).`],
    ["Períodos:", ` cada año se mide de diciembre a diciembre; el último año va de diciembre a ${f.periodo_hasta}.`],
    ["Precio relativo:", " índice de Regulados dividido por el de Núcleo, rebasado a 100 en dic. 2016."],
  ];
  $("metodologia").replaceChildren(...items.map(([title, text]) => {
    const li = document.createElement("li");
    const strong = document.createElement("strong");
    strong.textContent = title;
    li.append(strong, text);
    return li;
  }));
}

function fillSelect(select, values) {
  select.replaceChildren(...values.map((v) => new Option(v, v)));
}

async function main() {
  const status = $("estado");
  status.textContent = "Cargando datos…";
  let data;
  try {
    const response = await fetch("data.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    data = await response.json();
  } catch (error) {
    status.textContent = `No se pudieron cargar los datos (${error.message}). Prueba recargar la página.`;
    return;
  }

  renderHeadline(data);
  renderMethodology(data);
  fillSelect($("f-region"), data.regiones);
  fillSelect($("f-periodo"), [...data.periodos].reverse());

  const update = () => {
    const region = $("f-region").value;
    const periodo = $("f-periodo").value;
    const grupo = document.querySelector("input[name=grupo]:checked").value;
    renderIncidence(data, region, periodo, grupo);
    renderRelative(data, region);
    renderCategories(data, region);
    status.textContent = `Mostrando ${region}, ${periodo}, apertura por ${grupo.toLowerCase()}.`;
  };
  document.querySelector(".filtros").addEventListener("change", update);
  update();
  renderMap(data);

  // Phone and desktop layouts differ (wrapped labels, cell text), so redraw when crossing the breakpoint.
  let wasNarrow = narrow();
  window.addEventListener("resize", () => {
    if (narrow() === wasNarrow) return;
    wasNarrow = narrow();
    update();
    renderMap(data);
  });
  // Theme switch (tema.js fires it): repaint every chart with the colors of the new theme.
  document.addEventListener("themechange", () => {
    readColors();
    update();
    renderMap(data);
  });
}

document.addEventListener("DOMContentLoaded", main);
