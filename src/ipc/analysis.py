"""Metrics that answer the business question: who pushes inflation, and how regulated prices moved vs core."""

import numpy as np
import pandas as pd


def _wide(df: pd.DataFrame, region: str, group: str) -> tuple[pd.Series, pd.DataFrame]:
    data = df[df["region"] == region]
    general = data[data["grupo"] == "Nivel general"].set_index("fecha")["indice"]
    parts = data[data["grupo"] == group].pivot(index="fecha", columns="codigo", values="indice")
    return general, parts.loc[general.index]


def estimate_weights(df: pd.DataFrame, region: str, group: str) -> pd.DataFrame:
    """Recover the fixed basket weights of a breakdown from index levels.

    INDEC's CPI (base Dec 2016 = 100) is a fixed-weight index, so for each region
    general_t = sum(w_i * part_i_t). Least squares over all months recovers w_i; the residual
    shows how exact the identity is (0 for regions, small but non-zero for 'Nacional',
    which INDEC aggregates from the regions).
    """
    general, parts = _wide(df, region, group)
    w, *_ = np.linalg.lstsq(parts.to_numpy(), general.to_numpy(), rcond=None)
    fitted = parts.to_numpy() @ w
    residual = float(np.max(np.abs(fitted - general.to_numpy()) / general.to_numpy()) * 100)
    names = df.drop_duplicates("codigo").set_index("codigo")["nombre"]
    return pd.DataFrame(
        {
            "region": region,
            "grupo": group,
            "codigo": parts.columns,
            "nombre": names.reindex(parts.columns).to_numpy(),
            "ponderacion": w,
            "residuo_max_pct": residual,
        }
    )


def contributions(df: pd.DataFrame, weights: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Percentage points each component adds to general inflation between two months.

    incidence_i = w_i * (I_i,end - I_i,start) / I_general,start * 100.
    With exact weights the incidences add up to the general change over the period.
    """
    region = weights["region"].iloc[0]
    group = weights["grupo"].iloc[0]
    general, parts = _wide(df, region, group)
    t0, t1 = pd.Timestamp(start), pd.Timestamp(end)
    w = weights.set_index("codigo")["ponderacion"]
    delta = parts.loc[t1] - parts.loc[t0]
    out = pd.DataFrame(
        {
            "region": region,
            "grupo": group,
            "codigo": parts.columns,
            "nombre": weights.set_index("codigo")["nombre"].reindex(parts.columns).to_numpy(),
            "ponderacion": w.reindex(parts.columns).to_numpy(),
            "variacion_pct": ((parts.loc[t1] / parts.loc[t0] - 1) * 100).to_numpy(),
            "incidencia_pp": (w.reindex(parts.columns) * delta / general.loc[t0] * 100).to_numpy(),
        }
    )
    total = (general.loc[t1] / general.loc[t0] - 1) * 100
    out["participacion_pct"] = out["incidencia_pp"] / total * 100
    return out.sort_values("incidencia_pp", ascending=False).reset_index(drop=True)


def relative_price(df: pd.DataFrame, region: str, numerator: str, denominator: str) -> pd.Series:
    """Index of numerator prices relative to denominator prices, 100 at the first month.

    Above 100: the numerator became relatively more expensive since the start.
    """
    data = df[df["region"] == region].pivot(index="fecha", columns="codigo", values="indice")
    ratio = data[numerator] / data[denominator]
    return ratio / ratio.iloc[0] * 100
