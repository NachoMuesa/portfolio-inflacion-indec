"""Expected values of the Power BI measures, computed with pandas, to compare against Power BI Desktop.

Usage: python -m ipc.powerbi_validacion [--offline]
  Reads powerbi/datos/*.csv (the star schema the model loads), applies the same formulas as the DAX
  measures in powerbi/inflacion.SemanticModel, and writes:
  - powerbi/validacion/valores_esperados.csv   one row per measure and checkpoint
  - powerbi/inflacion.SemanticModel/DAXQueries/Validacion.dax   DAX query that returns the same rows from the model

Each value is also checked against a second route that does not use the star schema (the INDEC file read
with the repo's cleaning code, or the variation INDEC itself published); the difference is in the CSV.
"""

import argparse
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ipc.cleaning import read_indec_csv
from ipc.download import URL, download
from ipc.powerbi import DESDE, OUT, RAW, ROOT

SALIDA = ROOT / "powerbi" / "validacion" / "valores_esperados.csv"
PUBLICADAS = ROOT / "powerbi" / "validacion" / "incidencias_publicadas_indec_sep2026.csv"
CONTRASTE = ROOT / "powerbi" / "validacion" / "contraste_incidencias_indec.csv"
CONSULTA = ROOT / "powerbi" / "inflacion.SemanticModel" / "DAXQueries" / "Validacion.dax"

CORTES = ["2024-12-01", "2025-12-01", "2026-09-01"]
SERIES = [("Nacional", "0"), ("Nacional", "01"), ("Nacional", "04"), ("GBA", "0"), ("GBA", "07")]

# Measure name -> (kind, display format). Names must match the DAX measures.
MENSUALES = {
    "Índice": "indice",
    "Variación mensual": "pct",
    "Variación mensual publicada INDEC": "pct",
    "Variación interanual": "pct",
    "Variación interanual publicada INDEC": "pct",
    "Variación interanual (control SAMEPERIODLASTYEAR)": "pct",
    "Variación acumulada del año": "pct",
    "Índice relativo al nivel general (serie, base dic. 2022)": "indice",
}
PERIODO = {
    "Variación acumulada del período": "pct",
    "Índice relativo al nivel general": "indice",
    "Diferencia vs. nivel general (pp)": "pp",
    "Ranking de divisiones": "entero",
    "Incidencia sobre el nivel general (pp)": "pp",
}


@dataclass
class Star:
    hechos: pd.DataFrame
    regiones: pd.DataFrame
    divisiones: pd.DataFrame

    @classmethod
    def read(cls, folder: Path = OUT) -> "Star":
        hechos = pd.read_csv(folder / "hechos_ipc.csv", dtype={"codigo_division": str}, parse_dates=["fecha"])
        regiones = pd.read_csv(folder / "dim_region.csv")
        divisiones = pd.read_csv(folder / "dim_division.csv", dtype={"codigo_division": str})
        return cls(hechos, regiones, divisiones)

    def fila(self, region: str, division: str, fecha: str | pd.Timestamp) -> pd.Series:
        h = self.hechos
        rows = h[(h["region"] == region) & (h["codigo_division"] == division) & (h["fecha"] == pd.Timestamp(fecha))]
        if len(rows) != 1:
            raise KeyError((region, division, fecha, len(rows)))
        return rows.iloc[0]


def _ratio(num: float, den: float) -> float:
    return float("nan") if pd.isna(num) or pd.isna(den) or den == 0 else num / den


# --- the measures (same formulas as the DAX; 'ini' and 'fin' are the first and last month of the selection) ---


def indice(s: Star, region: str, division: str, fin: str) -> float:
    return float(s.fila(region, division, fin)["indice"])


def var_mensual(s: Star, region: str, division: str, fin: str) -> float:
    f = s.fila(region, division, fin)
    return _ratio(f["indice"], f["indice_mes_anterior"]) - 1


def var_interanual(s: Star, region: str, division: str, fin: str) -> float:
    f = s.fila(region, division, fin)
    return _ratio(f["indice"], f["indice_hace_12_meses"]) - 1


def var_acumulada_anio(s: Star, region: str, division: str, fin: str) -> float:
    f = s.fila(region, division, fin)
    return _ratio(f["indice"], f["indice_dic_anio_anterior"]) - 1


def indice_relativo_serie(s: Star, region: str, division: str, fin: str) -> float:
    """Division index over general index at 'fin', rebased to 100 at December 2022 (month before the first loaded month)."""
    first = s.hechos["fecha"].min()
    f, g = s.fila(region, division, fin), s.fila(region, "0", fin)
    b, bg = s.fila(region, division, first), s.fila(region, "0", first)
    return _ratio(_ratio(f["indice"], g["indice"]), _ratio(b["indice_mes_anterior"], bg["indice_mes_anterior"])) * 100


def indice_inicial(s: Star, region: str, division: str, ini: str) -> float:
    return float(s.fila(region, division, ini)["indice_mes_anterior"])


def var_acumulada_periodo(s: Star, region: str, division: str, ini: str, fin: str) -> float:
    return _ratio(indice(s, region, division, fin), indice_inicial(s, region, division, ini)) - 1


def indice_relativo(s: Star, region: str, division: str, ini: str, fin: str) -> float:
    d = var_acumulada_periodo(s, region, division, ini, fin)
    g = var_acumulada_periodo(s, region, "0", ini, fin)
    return _ratio(1 + d, 1 + g) * 100


def diferencia_pp(s: Star, region: str, division: str, ini: str, fin: str) -> float:
    return (var_acumulada_periodo(s, region, division, ini, fin) - var_acumulada_periodo(s, region, "0", ini, fin)) * 100


def ranking(s: Star, region: str, division: str, ini: str, fin: str) -> float:
    """RANKX(..., DESC, DENSE) over the 12 divisions (the general level is not ranked)."""
    if division == "0":
        return float("nan")
    codes = s.divisiones.loc[~s.divisiones["es_nivel_general"], "codigo_division"]
    values = [round(var_acumulada_periodo(s, region, c, ini, fin), 12) for c in codes]
    mine = round(var_acumulada_periodo(s, region, division, ini, fin), 12)
    return 1 + len({v for v in values if v > mine})


def _aporte_regional(s: Star, region: str, division: str, ini: str, fin: str) -> float:
    w = s.fila(region, division, fin)["ponderacion_dic2016"]
    if pd.isna(w):
        return float("nan")
    return w * (indice(s, region, division, fin) - indice_inicial(s, region, division, ini))


def incidencia_pp(s: Star, region: str, division: str, ini: str, fin: str) -> float:
    """Points of the general variation explained by a division: official weight x index change / initial general index.

    'Nacional': INDEC builds the national index from the regional ones, so the contribution is the sum over the
    six regions of (regional share of national spending x regional division weight x index change).
    """
    if division == "0":
        return var_acumulada_periodo(s, region, "0", ini, fin) * 100
    base = indice_inicial(s, region, "0", ini)
    if region != "Nacional":
        return _aporte_regional(s, region, division, ini, fin) / base * 100
    reg = s.regiones[~s.regiones["es_nacional"]]
    total = sum(r.ponderacion_regional * _aporte_regional(s, r.region, division, ini, fin) for r in reg.itertuples())
    return total / base * 100


# --- second route, not using the star schema --------------------------------------------------------------


def control_independiente(raw: pd.DataFrame, medida: str, region: str, division: str, ini: str, fin: str) -> tuple[float, str]:
    """Value of the measure from the INDEC file directly (or INDEC's own published variation)."""
    d = raw[(raw["region"] == region) & (raw["codigo"] == division)].set_index("fecha")
    t1, t0 = pd.Timestamp(fin), pd.Timestamp(ini)
    prev = lambda t, n: t - pd.DateOffset(months=n)  # noqa: E731
    if medida == "Variación mensual publicada INDEC":
        return float(d.loc[t1, "var_mensual"]) / 100, "publicado por INDEC (v_m_IPC)"
    if medida == "Variación interanual publicada INDEC":
        return float(d.loc[t1, "var_interanual"]) / 100, "publicado por INDEC (v_i_a_IPC)"
    if medida == "Variación mensual":
        return float(d.loc[t1, "var_mensual"]) / 100, "publicado por INDEC, 1 decimal (v_m_IPC)"
    if medida in ("Variación interanual", "Variación interanual (control SAMEPERIODLASTYEAR)"):
        return float(d.loc[t1, "var_interanual"]) / 100, "publicado por INDEC, 1 decimal (v_i_a_IPC)"
    if medida == "Índice":
        return float(d.loc[t1, "indice"]), "archivo INDEC"
    if medida == "Variación acumulada del año":
        dic = pd.Timestamp(year=t1.year - 1, month=12, day=1)
        return float(d.loc[t1, "indice"] / d.loc[dic, "indice"] - 1), "recalculado desde el archivo INDEC"
    if medida == "Variación acumulada del período":
        return float(d.loc[t1, "indice"] / d.loc[prev(t0, 1), "indice"] - 1), "recalculado desde el archivo INDEC"
    if medida == "Índice relativo al nivel general (serie, base dic. 2022)":
        g0 = raw[(raw["region"] == region) & (raw["codigo"] == "0")].set_index("fecha")
        base = pd.Timestamp(DESDE) - pd.DateOffset(months=1)
        ratio = lambda x, t: x.loc[t, "indice"] / g0.loc[t, "indice"]  # noqa: E731
        return float(ratio(d, t1) / ratio(d, base) * 100), "recalculado desde el archivo INDEC"
    g = raw[(raw["region"] == region) & (raw["codigo"] == "0")].set_index("fecha")
    acum = lambda x: x.loc[t1, "indice"] / x.loc[prev(t0, 1), "indice"] - 1  # noqa: E731
    if medida == "Índice relativo al nivel general":
        return float((1 + acum(d)) / (1 + acum(g)) * 100), "recalculado desde el archivo INDEC"
    if medida == "Diferencia vs. nivel general (pp)":
        return float((acum(d) - acum(g)) * 100), "recalculado desde el archivo INDEC"
    if medida == "Ranking de divisiones":
        codes = [c for c in DIVS if c != "0"]
        vals = {c: acum(raw[(raw["region"] == region) & (raw["codigo"] == c)].set_index("fecha")) for c in codes}
        return float(1 + len({round(v, 12) for v in vals.values() if round(v, 12) > round(vals[division], 12)})), "recalculado desde el archivo INDEC"
    if medida == "Incidencia sobre el nivel general (pp)":
        return incidencia_desde_archivo(raw, region, division, ini, fin), "recalculado desde el archivo INDEC y las ponderaciones oficiales"
    return float("nan"), ""


def incidencia_desde_archivo(raw: pd.DataFrame, region: str, division: str, ini: str, fin: str) -> float:
    """Same contribution, built straight from the INDEC file and the reference weights (no star schema)."""
    from ipc.powerbi import load_division_weights, load_regional_weights

    t1, t0 = pd.Timestamp(fin), pd.Timestamp(ini) - pd.DateOffset(months=1)

    def idx(reg: str, code: str, t: pd.Timestamp) -> float:
        return float(raw[(raw["region"] == reg) & (raw["codigo"] == code) & (raw["fecha"] == t)]["indice"].iloc[0])

    if division == "0":
        return (idx(region, "0", t1) / idx(region, "0", t0) - 1) * 100
    weights = load_division_weights().set_index(["region", "codigo_division"])["ponderacion_dic2016"]
    regions = [region] if region != "Nacional" else list(load_regional_weights()["region"])
    shares = {"Nacional": 1.0} if region != "Nacional" else load_regional_weights().set_index("region")["ponderacion_regional"].to_dict()
    total = sum(
        shares.get(r, 1.0) * weights[(r, division)] * (idx(r, division, t1) - idx(r, division, t0)) for r in regions
    )
    return total / idx(region, "0", t0) * 100


def suma_de_incidencias(s: Star, region: str, ini: str, fin: str) -> tuple[float, float]:
    """Sum of the 12 division contributions and the variation of the general level, both in points."""
    codes = s.divisiones.loc[~s.divisiones["es_nivel_general"], "codigo_division"]
    return sum(incidencia_pp(s, region, c, ini, fin) for c in codes), incidencia_pp(s, region, "0", ini, fin)


DIVS = ["0"] + [f"{i:02d}" for i in range(1, 13)]


def mostrar(valor: float, formato: str) -> str:
    def es(x: str) -> str:
        return x.replace(",", "X").replace(".", ",").replace("X", ".")

    if pd.isna(valor):
        return ""
    if formato == "pct":
        return es(f"{valor * 100:,.1f}") + " %"
    if formato == "pp":
        return es(f"{valor:,.1f}") + " pp"
    if formato == "entero":
        return f"{valor:.0f}"
    return es(f"{valor:,.2f}")


def calcular(s: Star, medida: str, region: str, division: str, ini: str, fin: str) -> float:
    if medida == "Índice":
        return indice(s, region, division, fin)
    if medida == "Variación mensual":
        return var_mensual(s, region, division, fin)
    if medida == "Variación mensual publicada INDEC":
        return float(s.fila(region, division, fin)["var_mensual_publicada_pct"]) / 100
    if medida == "Variación interanual":
        return var_interanual(s, region, division, fin)
    if medida == "Variación interanual publicada INDEC":
        return float(s.fila(region, division, fin)["var_interanual_publicada_pct"]) / 100
    if medida == "Variación interanual (control SAMEPERIODLASTYEAR)":
        return var_interanual(s, region, division, fin)
    if medida == "Variación acumulada del año":
        return var_acumulada_anio(s, region, division, fin)
    if medida == "Índice relativo al nivel general (serie, base dic. 2022)":
        return indice_relativo_serie(s, region, division, fin)
    if medida == "Variación acumulada del período":
        return var_acumulada_periodo(s, region, division, ini, fin)
    if medida == "Índice relativo al nivel general":
        return indice_relativo(s, region, division, ini, fin)
    if medida == "Diferencia vs. nivel general (pp)":
        return diferencia_pp(s, region, division, ini, fin)
    if medida == "Ranking de divisiones":
        return ranking(s, region, division, ini, fin)
    if medida == "Incidencia sobre el nivel general (pp)":
        return incidencia_pp(s, region, division, ini, fin)
    raise ValueError(medida)


def tabla_esperada(s: Star, raw: pd.DataFrame | None = None) -> pd.DataFrame:
    """Expected values; with the INDEC file ('raw') it also fills the independent control columns."""
    nombres = s.divisiones.set_index("codigo_division")["division_corta"]
    rows = []
    for region, division in SERIES:
        for corte in CORTES:
            for contexto, medidas, ini in (("mes", MENSUALES, corte), ("período", PERIODO, DESDE)):
                for medida, formato in medidas.items():
                    valor = calcular(s, medida, region, division, ini, corte)
                    if pd.isna(valor):
                        continue
                    ctrl, tipo = (float("nan"), "") if raw is None else control_independiente(raw, medida, region, division, ini, corte)
                    rows.append(
                        {
                            "id": f"{region}-{division}-{corte[:7]}-{'M' if contexto == 'mes' else 'P'}",
                            "region": region,
                            "codigo_division": division,
                            "division": nombres[division],
                            "contexto": contexto,
                            "fecha_inicio": ini,
                            "fecha_fin": corte,
                            "medida": medida,
                            "valor_esperado": round(valor, 8),
                            "formato": formato,
                            "valor_mostrado": mostrar(valor, formato),
                            "control": "" if pd.isna(ctrl) else round(ctrl, 8),
                            "control_tipo": tipo,
                            "diferencia_con_control": "" if pd.isna(ctrl) else round(valor - ctrl, 8),
                        }
                    )
    return pd.DataFrame(rows)


def consulta_dax(tabla: pd.DataFrame) -> str:
    """One DAX query that returns id, medida, valor for every row of the CSV."""

    def fecha(f: str) -> str:
        t = pd.Timestamp(f)
        return f"DATE ( {t.year}, {t.month}, {t.day} )"

    parts = []
    for r in tabla.itertuples():
        filtros = f'Dim_Region[Región] = "{r.region}", Dim_Division[Código de división] = "{r.codigo_division}"'
        if r.contexto == "mes":
            filtros += f", Dim_Fecha[Fecha] = {fecha(r.fecha_fin)}"
        else:
            filtros += f", Dim_Fecha[Fecha] >= {fecha(r.fecha_inicio)}, Dim_Fecha[Fecha] <= {fecha(r.fecha_fin)}"
        parts.append(f'    ROW ( "id", "{r.id}", "medida", "{r.medida}", "valor", CALCULATE ( [{r.medida}], {filtros} ) )')
    return (
        "// Compara el resultado con powerbi/validacion/valores_esperados.csv (columnas id, medida, valor_esperado).\n"
        "// Generado por: python -m ipc.powerbi_validacion. No lo edites a mano.\n"
        "EVALUATE\nUNION (\n" + ",\n".join(parts) + "\n)\nORDER BY [id], [medida]\n"
    )


def contraste_incidencias(s: Star) -> pd.DataFrame:
    """Our contributions (official weights) against the ones INDEC published in the September 2026 press release.

    INDEC publishes them for the six regions (not for 'Nacional'), rounded to 2 decimals for divisions and 1 decimal for
    the general level, so differences up to half the last decimal are rounding.
    """
    p = pd.read_csv(PUBLICADAS, dtype={"codigo_division": str})
    p["incidencia_calculada_pp"] = [incidencia_pp(s, r.region, r.codigo_division, r.fecha_inicio, r.fecha_fin) for r in p.itertuples()]
    p["diferencia_pp"] = p["incidencia_calculada_pp"] - p["incidencia_publicada_pp"]
    p["incidencia_calculada_pp"] = p["incidencia_calculada_pp"].round(6)
    p["diferencia_pp"] = p["diferencia_pp"].round(6)
    return p


def main(offline: bool = True) -> pd.DataFrame:
    source = RAW / Path(URL).name
    if not offline or not source.exists():
        download(RAW)
    raw = read_indec_csv(source)
    tabla = tabla_esperada(Star.read(), raw)
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    tabla.to_csv(SALIDA, index=False, encoding="utf-8", lineterminator="\n")
    contraste_incidencias(Star.read()).to_csv(CONTRASTE, index=False, encoding="utf-8", lineterminator="\n")
    CONSULTA.parent.mkdir(parents=True, exist_ok=True)
    CONSULTA.write_text(consulta_dax(tabla), encoding="utf-8")
    return tabla


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    t = main(parser.parse_args().offline)
    print(f"{len(t)} valores en {SALIDA}")
