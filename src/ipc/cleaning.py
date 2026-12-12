"""Read and tidy INDEC CPI CSV files (serie_ipc_divisiones.csv)."""

from pathlib import Path

import pandas as pd

# INDEC classifier -> group label used across the dashboard.
GROUPS = {
    "Nivel general y divisiones COICOP": "División",
    "Categorias": "Categoría",
    "Bienes y servicios": "Bienes y servicios",
}

# Category and goods/services rows have an empty description: the label is the code.
CODE_LABELS = {
    "B": "Bienes",
    "S": "Servicios",
    "Estacional": "Estacionales",
    "Núcleo": "Núcleo",
    "Regulados": "Regulados",
}

COLUMNS = ["fecha", "region", "grupo", "codigo", "nombre", "indice", "var_mensual", "var_interanual"]


def _number(series: pd.Series) -> pd.Series:
    """INDEC uses decimal comma and the literal 'NA' for missing values."""
    return pd.to_numeric(series.str.replace(",", ".", regex=False), errors="coerce").astype(float)


def read_indec_csv(path: str | Path) -> pd.DataFrame:
    """Return one row per month, region and series, with Spanish labels for the dashboard.

    Decisions:
    - The file is Latin-1 (not UTF-8); decoding it as UTF-8 breaks accented names.
    - Code '0' is the general level; it gets its own group so it is never summed with its parts.
    - Rows without description take their label from the code (see CODE_LABELS).
    """
    raw = pd.read_csv(path, sep=";", encoding="latin-1", dtype=str, keep_default_na=False)

    df = pd.DataFrame(
        {
            "fecha": pd.to_datetime(raw["Periodo"], format="%Y%m"),
            "region": raw["Region"].str.strip(),
            "grupo": raw["Clasificador"].str.strip().map(GROUPS),
            "codigo": raw["Codigo"].str.strip(),
            "nombre": raw["Descripcion"].str.strip(),
            "indice": _number(raw["Indice_IPC"]),
            "var_mensual": _number(raw["v_m_IPC"]),
            "var_interanual": _number(raw["v_i_a_IPC"]),
        }
    )

    unknown = df["grupo"].isna()
    if unknown.any():
        found = sorted(raw.loc[unknown, "Clasificador"].unique())
        raise ValueError(f"Unknown INDEC classifier(s): {found}")

    general = df["codigo"] == "0"
    df.loc[general, "grupo"] = "Nivel general"
    df.loc[general, "nombre"] = "Nivel general"

    missing = df["nombre"] == ""
    df.loc[missing, "nombre"] = df.loc[missing, "codigo"].map(CODE_LABELS)
    if df["nombre"].isna().any():
        found = sorted(df.loc[df["nombre"].isna(), "codigo"].unique())
        raise ValueError(f"Series without a label: {found}")

    return df[COLUMNS].sort_values(["region", "grupo", "codigo", "fecha"]).reset_index(drop=True)
