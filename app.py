"""Streamlit dashboard: who pushes inflation in Argentina, and how regulated prices moved against core.

Fallback that opens without a Power BI account. Reads the tables built by `python -m ipc.pipeline`.
"""

import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / "data" / "processed"
SOURCE = "Fuente: INDEC, IPC base dic. 2016"

# Palette (validated for CVD and contrast on the dark surface). Text never uses series colors.
SURFACE, INK, MUTED, RULE = "#0f1416", "#e9e4d8", "#93a1a6", "#2a363b"
ACCENT = "#f0b43c"
CATEGORY_COLORS = {"Núcleo": "#338ced", "Regulados": "#e76624", "Estacionales": "#00a888"}
DIVERGING = [[0, "#eb6263"], [0.5, "#383838"], [1, "#338ced"]]

st.set_page_config(page_title="Inflación en Argentina por región y rubro", layout="wide")


@st.cache_data
def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    inc = pd.read_csv(DATA / "incidencias.csv")
    rel = pd.read_csv(DATA / "precios_relativos.csv", parse_dates=["fecha"])
    weights = pd.read_csv(DATA / "ponderaciones.csv")
    meta = json.loads((DATA / "fuente.json").read_text(encoding="utf-8"))
    return inc, rel, weights, meta


def layout(fig: go.Figure, height: int = 420) -> go.Figure:
    fig.update_layout(
        height=height,
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(color=INK, family="IBM Plex Sans, Segoe UI, sans-serif", size=13),
        margin=dict(l=10, r=20, t=10, b=10),
        hoverlabel=dict(bgcolor="#172024", bordercolor=RULE, font_color=INK),
        legend=dict(orientation="h", y=1.08, x=0, font_color=INK),
    )
    fig.update_xaxes(gridcolor=RULE, zerolinecolor=MUTED, tickfont_color=MUTED, title_font_color=MUTED)
    fig.update_yaxes(gridcolor=RULE, zerolinecolor=MUTED, tickfont_color=MUTED, title_font_color=MUTED)
    return fig


def caption(technique: str, note: str = "") -> None:
    st.caption(f"Técnica: {technique} · {SOURCE}{' · ' + note if note else ''}")


inc, rel, weights, meta = load()
periods = list(dict.fromkeys(inc["periodo"]))
full_span = periods[-1]
years = [p for p in periods[:-1]]
regions = ["Nacional"] + sorted(r for r in inc["region"].unique() if r != "Nacional")
labels = {"Estacional": "Estacionales"}

st.title("¿Qué rubros y qué regiones empujan la inflación?")
st.markdown(
    "Y cómo cambió el peso de los **precios regulados** frente a la **inflación núcleo** desde 2017. "
    f"Datos mensuales del INDEC de {meta['periodo_desde']} a {meta['periodo_hasta']}."
)

# Headline results, computed from the data on every run.
nat_div = inc[(inc["region"] == "Nacional") & (inc["grupo"] == "División") & (inc["periodo"] == full_span)]
top = nat_div.iloc[0]
ratio = rel[(rel["region"] == "Nacional") & (rel["comparacion"] == "Regulados/Núcleo")].set_index("fecha")["indice_relativo"]
last_full_year = [p for p in years if p.isdigit()][-1]
gap_year = inc[(inc["grupo"] == "División") & (inc["periodo"] == last_full_year) & (inc["region"] != "Nacional")]
gap = gap_year.groupby("region")["incidencia_pp"].sum()

c1, c2, c3 = st.columns(3)
SHORT = {"Alimentos y bebidas no alcohólicas": "Alimentos y bebidas"}
c1.metric(f"{SHORT.get(top['nombre'], top['nombre'])}: parte de la inflación total", f"{top['participacion_pct']:.0f} %",
          help="Incidencia del rubro sobre la variación del nivel general, a nivel nacional.")
c2.metric(f"Atraso máximo de regulados frente a núcleo ({ratio.idxmin():%m/%Y})", f"{ratio.min() - 100:.0f} %",
          delta=f"{ratio.iloc[-1] - 100:+.0f} % en {ratio.index[-1]:%m/%Y}", delta_color="off",
          help="Precio relativo Regulados/Núcleo, base dic. 2016 = 100.")
c3.metric(f"Brecha entre regiones en {last_full_year}", f"{gap.max() - gap.min():.1f} pp",
          help=f"{gap.idxmax()} {gap.max():.1f} % frente a {gap.idxmin()} {gap.min():.1f} %.")

st.divider()

f1, f2, f3 = st.columns([1, 1, 1.4])
region = f1.selectbox("Región", regions)
period = f2.selectbox("Período", periods[::-1], index=0)
group = f3.radio("Apertura", ["División", "Categoría", "Bienes y servicios"], horizontal=True)

approx = weights[(weights["region"] == region) & (weights["grupo"] == group)]["metodo"].iloc[0] == "aproximada"
approx_note = "ponderaciones estimadas de forma aproximada para esta región (ver metodología)" if approx else ""

st.subheader(f"Qué rubros empujaron la inflación · {region} · {period}")
data = inc[(inc["region"] == region) & (inc["grupo"] == group) & (inc["periodo"] == period)].copy()
data["nombre"] = data["nombre"].replace(labels)
data = data.sort_values("incidencia_pp")
total = data["incidencia_pp"].sum()
fig = go.Figure(
    go.Bar(
        x=data["incidencia_pp"], y=data["nombre"], orientation="h", marker_color=ACCENT,
        customdata=data[["ponderacion", "variacion_pct", "participacion_pct"]].to_numpy(),
        hovertemplate="<b>%{y}</b><br>Incidencia: %{x:,.1f} pp<br>Parte de la inflación: %{customdata[2]:.1f} %"
        "<br>Variación de precios: %{customdata[1]:,.1f} %<br>Ponderación: %{customdata[0]:.1%}<extra></extra>",
    )
)
fig.update_xaxes(title=f"Puntos porcentuales de la inflación del período (total {total:,.1f} %)")
st.plotly_chart(layout(fig, 120 + 32 * len(data)), use_container_width=True)
caption("incidencia = ponderación × variación del rubro / nivel general inicial", approx_note)

left, right = st.columns(2)
with left:
    st.subheader(f"Regulados frente a núcleo · {region}")
    series = rel[(rel["region"] == region) & (rel["comparacion"] == "Regulados/Núcleo")]
    low = series.loc[series["indice_relativo"].idxmin()]
    fig = go.Figure(
        go.Scatter(x=series["fecha"], y=series["indice_relativo"], mode="lines", line=dict(color=ACCENT, width=2),
                   hovertemplate="%{x|%m/%Y}: %{y:.1f}<extra></extra>")
    )
    fig.add_hline(y=100, line=dict(color=MUTED, width=1, dash="dot"))
    fig.add_annotation(x=low["fecha"], y=low["indice_relativo"], text=f"{low['fecha']:%m/%Y}: {low['indice_relativo']:.1f}",
                       showarrow=True, arrowcolor=MUTED, font_color=INK, ay=30)
    fig.update_yaxes(title="Precio relativo (dic. 2016 = 100)")
    fig.update_layout(hovermode="x unified")
    st.plotly_chart(layout(fig), use_container_width=True)
    caption("índice Regulados / índice Núcleo, rebasado a 100. Debajo de 100: los regulados se atrasaron")

with right:
    st.subheader(f"Peso de cada categoría en la inflación anual · {region}")
    cat = inc[(inc["region"] == region) & (inc["grupo"] == "Categoría") & (inc["periodo"].isin(years))].copy()
    cat["nombre"] = cat["nombre"].replace(labels)
    fig = go.Figure()
    for name, color in CATEGORY_COLORS.items():
        part = cat[cat["nombre"] == name]
        fig.add_bar(x=part["periodo"], y=part["participacion_pct"], name=name,
                    marker=dict(color=color, line=dict(color=SURFACE, width=2)),
                    hovertemplate=f"<b>{name}</b> %{{x}}: %{{y:.1f}} %<extra></extra>")
    fig.update_layout(barmode="stack")
    fig.update_xaxes(type="category")
    fig.update_yaxes(title="Parte de la inflación del año (%)")
    st.plotly_chart(layout(fig), use_container_width=True)
    caption("incidencia de cada categoría / inflación del año", "2026: enero a octubre" if any("ene-" in y for y in years) else "")

st.subheader("Qué regiones tuvieron más inflación que el promedio nacional")
reg = inc[(inc["grupo"] == "División") & (inc["periodo"].isin(years))].groupby(["periodo", "region"], sort=False)["incidencia_pp"].sum().unstack()
diff = reg.drop(columns="Nacional").sub(reg["Nacional"], axis=0).T
limit = float(diff.abs().max().max())
fig = go.Figure(
    go.Heatmap(
        z=diff.to_numpy(), x=list(diff.columns), y=list(diff.index), colorscale=DIVERGING, zmin=-limit, zmax=limit,
        customdata=reg.drop(columns="Nacional").T.to_numpy(),
        text=diff.round(1).to_numpy(), texttemplate="%{text:+.1f}", textfont=dict(color=INK, size=11),
        xgap=2, ygap=2, colorbar=dict(title=dict(text="pp", font_color=MUTED), tickfont_color=MUTED),
        hovertemplate="<b>%{y}</b> %{x}<br>Inflación: %{customdata:,.1f} %<br>Diferencia con el nacional: %{z:+.1f} pp<extra></extra>",
    )
)
fig.update_xaxes(type="category")
st.plotly_chart(layout(fig, 360), use_container_width=True)
caption("diferencia entre la inflación de la región y la nacional, en puntos porcentuales", "azul: por encima del nacional; rojo: por debajo")

with st.expander("Ver los datos en tabla"):
    st.dataframe(data.sort_values("incidencia_pp", ascending=False)[["nombre", "ponderacion", "variacion_pct", "incidencia_pp", "participacion_pct"]],
                 hide_index=True, use_container_width=True)
    st.download_button("Descargar incidencias (CSV)", (DATA / "incidencias.csv").read_bytes(), "incidencias.csv", "text/csv")

with st.expander("Metodología y limitaciones"):
    st.markdown(
        f"""
- **Fuente:** [{meta['url']}]({meta['url']}), publicado por el INDEC el {meta.get('last_modified', 's/d')}. Se permite su reproducción citando la fuente.
- **Ponderaciones:** el INDEC no las publica en este archivo. Como el IPC base dic. 2016 es un índice de canasta fija,
  el nivel general de cada región es la suma ponderada de sus rubros; las ponderaciones se recuperan por mínimos cuadrados
  sobre los {meta['filas']:,} registros. En las regiones el error de ajuste es menor a 0,1 % sobre el nivel general; el total nacional lo agrega el INDEC desde las regiones,
  por lo que sus ponderaciones son aproximadas (error máximo de 0,2 % sobre el nivel general).
- **Períodos:** cada año se mide de diciembre a diciembre; el último año va de diciembre a {meta['periodo_hasta']}.
- **Precio relativo:** índice de Regulados dividido por el de Núcleo, rebasado a 100 en dic. 2016.
"""
    )
