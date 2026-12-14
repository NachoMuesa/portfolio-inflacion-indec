"""Star schema (CSV) for the Power BI report: monthly CPI by region and division, 2023-01 to 2026-09.

Usage: python -m ipc.powerbi [--offline]
  --offline  reuse data/raw/serie_ipc_divisiones.csv instead of downloading it again.

Source: the same official INDEC file the rest of the repo uses (serie_ipc_divisiones.csv). Output goes to
powerbi/datos/ and is what the Power BI model loads. Facts keep the INDEC index and its published monthly and
year-on-year variations, plus the same variations recomputed from the index (using the full history, so the first
months of the window have their previous-month / 12-months-ago / previous-December references).
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from ipc.cleaning import read_indec_csv
from ipc.download import URL, download

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
REF = ROOT / "powerbi" / "referencia"
OUT = ROOT / "powerbi" / "datos"

DESDE = "2023-01-01"
HASTA = "2026-09-01"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# Display order and long names of the regions (INDEC publishes 'Nacional' plus six regions).
REGIONES = [
    ("Nacional", "Total nacional"),
    ("GBA", "Gran Buenos Aires"),
    ("Pampeana", "Pampeana"),
    ("Noreste", "Noreste (NEA)"),
    ("Noroeste", "Noroeste (NOA)"),
    ("Cuyo", "Cuyo"),
    ("Patagonia", "Patagonia"),
]

# Short labels for charts; the official name comes from the INDEC file.
DIVISIONES_CORTAS = {
    "0": "Nivel general",
    "01": "Alimentos y bebidas",
    "02": "Bebidas alcohólicas y tabaco",
    "03": "Prendas y calzado",
    "04": "Vivienda y servicios",
    "05": "Equipamiento del hogar",
    "06": "Salud",
    "07": "Transporte",
    "08": "Comunicación",
    "09": "Recreación y cultura",
    "10": "Educación",
    "11": "Restaurantes y hoteles",
    "12": "Bienes y servicios varios",
}

FACT_COLUMNS = [
    "fecha",
    "region",
    "codigo_division",
    "indice",
    "var_mensual_publicada_pct",
    "var_interanual_publicada_pct",
    "var_mensual_calculada_pct",
    "var_interanual_calculada_pct",
    "indice_mes_anterior",
    "indice_hace_12_meses",
    "indice_dic_anio_anterior",
    "ponderacion_dic2016",
    "indice_relativo_dic2016",
    "es_ultimo_mes",
    "publicada_coincide_calculada",
]


def load_division_weights(path: Path = REF / "ponderaciones_indec_dic2016.csv") -> pd.DataFrame:
    """Official INDEC Dec-2016 basket weights per region and division, as a share of 1 (file is in %)."""
    w = pd.read_csv(path, dtype={"codigo_division": str})
    w["ponderacion_dic2016"] = w["ponderacion_pct"] / 100
    return w[["region", "codigo_division", "ponderacion_dic2016"]]


def load_regional_weights(path: Path = REF / "ponderaciones_regionales_indec.csv") -> pd.DataFrame:
    """Published regional shares of national consumption (they add up to 1.001 because INDEC rounds to 3 decimals)."""
    w = pd.read_csv(path)
    w["ponderacion_regional"] = w["ponderacion_publicada"] / w["ponderacion_publicada"].sum()
    return w


def _with_references(df: pd.DataFrame) -> pd.DataFrame:
    """Add previous month, 12 months ago and previous December index, plus the variations computed from them."""
    df = df.sort_values(["region", "codigo", "fecha"]).reset_index(drop=True)
    step = df.groupby(["region", "codigo"])["fecha"].diff().dropna()
    if not (step.dt.days.between(28, 31)).all():
        raise ValueError("The INDEC series has gaps: monthly references would point at the wrong month.")
    g = df.groupby(["region", "codigo"])["indice"]
    df["indice_mes_anterior"] = g.shift(1)
    df["indice_hace_12_meses"] = g.shift(12)
    december = df[df["fecha"].dt.month == 12].copy()
    december["anio"] = december["fecha"].dt.year + 1
    december = december.rename(columns={"indice": "indice_dic_anio_anterior"})[["region", "codigo", "anio", "indice_dic_anio_anterior"]]
    df["anio"] = df["fecha"].dt.year
    df = df.merge(december, on=["region", "codigo", "anio"], how="left").drop(columns="anio")
    df["var_mensual_calculada_pct"] = (df["indice"] / df["indice_mes_anterior"] - 1) * 100
    df["var_interanual_calculada_pct"] = (df["indice"] / df["indice_hace_12_meses"] - 1) * 100
    return df


def build_star(
    df: pd.DataFrame,
    division_weights: pd.DataFrame,
    regional_weights: pd.DataFrame,
    desde: str = DESDE,
    hasta: str = HASTA,
) -> dict[str, pd.DataFrame]:
    """Return Hechos_IPC, Dim_Fecha, Dim_Region and Dim_Division as DataFrames (CSV-ready)."""
    series = df[df["grupo"].isin(["Nivel general", "División"])]
    full = _with_references(series)
    general = full[full["codigo"] == "0"].set_index(["region", "fecha"])["indice"].rename("indice_nivel_general")
    full = full.join(general, on=["region", "fecha"])
    full["indice_relativo_dic2016"] = full["indice"] / full["indice_nivel_general"] * 100

    start, end = pd.Timestamp(desde), pd.Timestamp(hasta)
    facts = full[(full["fecha"] >= start) & (full["fecha"] <= end)].copy()
    facts = facts.rename(
        columns={
            "codigo": "codigo_division",
            "var_mensual": "var_mensual_publicada_pct",
            "var_interanual": "var_interanual_publicada_pct",
        }
    )
    facts = facts.merge(division_weights, on=["region", "codigo_division"], how="left")
    facts["es_ultimo_mes"] = facts["fecha"] == facts["fecha"].max()
    # INDEC publishes one decimal, so the recomputed value must be within half a decimal (plus index rounding).
    facts["publicada_coincide_calculada"] = (
        (facts["var_mensual_publicada_pct"] - facts["var_mensual_calculada_pct"]).abs() <= 0.06
    ) & ((facts["var_interanual_publicada_pct"] - facts["var_interanual_calculada_pct"]).abs() <= 0.06)
    facts = facts[FACT_COLUMNS].sort_values(["fecha", "region", "codigo_division"]).reset_index(drop=True)
    for column in ["var_mensual_calculada_pct", "var_interanual_calculada_pct", "indice_relativo_dic2016", "ponderacion_dic2016"]:
        facts[column] = facts[column].round(6)
    facts["fecha"] = facts["fecha"].dt.strftime("%Y-%m-%d")

    days = pd.date_range(start, end + pd.offsets.MonthEnd(0), freq="D")
    dim_fecha = pd.DataFrame(
        {
            "fecha": days,
            "anio": days.year,
            "trimestre": "T" + days.quarter.astype(str),
            "mes_numero": days.month,
            "mes": [MESES[m - 1] for m in days.month],
            "mes_corto": [MESES_CORTOS[m - 1] for m in days.month],
            "anio_mes": days.strftime("%Y-%m"),
            "orden_anio_mes": days.year * 100 + days.month,
            "es_inicio_de_mes": days.day == 1,
        }
    )
    dim_fecha["fecha"] = dim_fecha["fecha"].dt.strftime("%Y-%m-%d")

    dim_region = pd.DataFrame(REGIONES, columns=["region", "nombre_completo"])
    dim_region["orden"] = range(1, len(dim_region) + 1)
    dim_region["es_nacional"] = dim_region["region"] == "Nacional"
    dim_region = dim_region.merge(regional_weights, on="region", how="left")
    dim_region["ponderacion_regional"] = dim_region["ponderacion_regional"].round(6)

    names = series[series["codigo"].isin(DIVISIONES_CORTAS)].drop_duplicates("codigo").set_index("codigo")["nombre"]
    codes = sorted(DIVISIONES_CORTAS)
    dim_division = pd.DataFrame(
        {
            "codigo_division": codes,
            "division": [names[c] for c in codes],
            "division_corta": [DIVISIONES_CORTAS[c] for c in codes],
            "orden": range(1, len(codes) + 1),
            "es_nivel_general": [c == "0" for c in codes],
        }
    )
    return {"hechos_ipc": facts, "dim_fecha": dim_fecha, "dim_region": dim_region, "dim_division": dim_division}


def write_star(tables: dict[str, pd.DataFrame], out: Path = OUT) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table = table.apply(lambda c: c.map({True: "true", False: "false"}) if c.dtype == bool else c)
        table.to_csv(out / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")


def build(offline: bool) -> dict:
    source = RAW / Path(URL).name
    if not offline or not source.exists():
        download(RAW)
    df = read_indec_csv(source)
    tables = build_star(df, load_division_weights(), load_regional_weights())
    write_star(tables)
    meta = json.loads((RAW / "metadata.json").read_text(encoding="utf-8")) if (RAW / "metadata.json").exists() else {"url": URL}
    meta.update(
        {
            "archivo": Path(URL).name,
            "periodo_desde": DESDE[:7],
            "periodo_hasta": HASTA[:7],
            "ultimo_mes_en_el_archivo": f"{df['fecha'].max():%Y-%m}",
            "filas_hechos": len(tables["hechos_ipc"]),
            "ponderaciones": json.loads((REF / "fuente_ponderaciones.json").read_text(encoding="utf-8")),
        }
    )
    (OUT / "fuente.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    print(json.dumps(build(parser.parse_args().offline), indent=2, ensure_ascii=False))
