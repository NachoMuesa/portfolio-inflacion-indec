"""Build the static version of the dashboard (no server, no account) for GitHub Pages.

Usage: `python -m ipc.static_site [--out site]` after `python -m ipc.pipeline`.
It copies the page in `web/` and writes `data.json` with everything the page draws, so the
filters run in the browser and every number on the page comes from the processed tables.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed"
WEB = ROOT / "web"

LABELS = {"Estacional": "Estacionales"}
SHORT = {"Alimentos y bebidas no alcohólicas": "Alimentos y bebidas"}
GROUPS = ["División", "Categoría", "Bienes y servicios"]


def _round(value: float, digits: int = 4) -> float:
    return round(float(value), digits)


def headline(inc: pd.DataFrame, rel: pd.DataFrame) -> dict:
    """The three results shown on top of the page, computed from the data."""
    periods = list(dict.fromkeys(inc["periodo"]))
    full_span = periods[-1]
    years = [p for p in periods[:-1] if p.isdigit()]
    last_full_year = years[-1]

    nat = inc[(inc["region"] == "Nacional") & (inc["grupo"] == "División") & (inc["periodo"] == full_span)]
    top = nat.loc[nat["participacion_pct"].idxmax()]

    ratio = rel[(rel["region"] == "Nacional") & (rel["comparacion"] == "Regulados/Núcleo")].sort_values("fecha")
    low = ratio.loc[ratio["indice_relativo"].idxmin()]
    last = ratio.iloc[-1]

    year = inc[(inc["grupo"] == "División") & (inc["periodo"] == last_full_year) & (inc["region"] != "Nacional")]
    gap = year.groupby("region")["incidencia_pp"].sum()

    return {
        "rubro": SHORT.get(top["nombre"], top["nombre"]),
        "rubro_participacion": _round(top["participacion_pct"], 1),
        "periodo_total": full_span,
        "regulados_minimo": _round(low["indice_relativo"]),
        "regulados_minimo_fecha": str(low["fecha"])[:7],
        "regulados_ultimo": _round(last["indice_relativo"]),
        "regulados_ultimo_fecha": str(last["fecha"])[:7],
        "brecha_anio": last_full_year,
        "brecha_pp": _round(gap.max() - gap.min(), 1),
        "brecha_max": {"region": gap.idxmax(), "inflacion": _round(gap.max(), 1)},
        "brecha_min": {"region": gap.idxmin(), "inflacion": _round(gap.min(), 1)},
    }


def build_payload(inc: pd.DataFrame, rel: pd.DataFrame, weights: pd.DataFrame, meta: dict) -> dict:
    periods = list(dict.fromkeys(inc["periodo"]))
    years = periods[:-1]
    regions = ["Nacional"] + sorted(r for r in inc["region"].unique() if r != "Nacional")

    rows = [
        [r.periodo, r.region, r.grupo, LABELS.get(r.nombre, r.nombre), _round(r.ponderacion, 6),
         _round(r.variacion_pct), _round(r.incidencia_pp), _round(r.participacion_pct)]
        for r in inc.itertuples(index=False)
    ]

    relative = {}
    reg_vs_core = rel[rel["comparacion"] == "Regulados/Núcleo"].sort_values("fecha")
    for region, part in reg_vs_core.groupby("region"):
        relative[region] = {
            "fecha": [str(f)[:7] for f in part["fecha"]],
            "valor": [_round(v) for v in part["indice_relativo"]],
        }

    approx = {
        region: {g: bool((part[part["grupo"] == g]["metodo"] == "aproximada").any()) for g in GROUPS}
        for region, part in weights.groupby("region")
    }

    annual = (inc[(inc["grupo"] == "División") & (inc["periodo"].isin(years))]
              .groupby(["periodo", "region"], sort=False)["incidencia_pp"].sum().unstack())
    others = [r for r in regions if r != "Nacional"]
    heatmap = {
        "periodos": years,
        "regiones": others,
        "diferencia": [[_round(annual.loc[p, r] - annual.loc[p, "Nacional"], 2) for p in years] for r in others],
        "inflacion": [[_round(annual.loc[p, r], 2) for p in years] for r in others],
    }

    return {
        "fuente": meta,
        "regiones": regions,
        "periodos": periods,
        "anios": years,
        "columnas": ["periodo", "region", "grupo", "nombre", "ponderacion", "variacion_pct", "incidencia_pp",
                     "participacion_pct"],
        "incidencias": rows,
        "relativo": relative,
        "aproximada": approx,
        "mapa": heatmap,
        "titulares": headline(inc, rel),
    }


def write_site(out: Path, data: Path = DATA, web: Path = WEB) -> Path:
    inc = pd.read_csv(data / "incidencias.csv", dtype={"periodo": str, "codigo": str})
    rel = pd.read_csv(data / "precios_relativos.csv")
    weights = pd.read_csv(data / "ponderaciones.csv")
    meta = json.loads((data / "fuente.json").read_text(encoding="utf-8"))

    # Empty the folder instead of deleting it, so a local preview server can keep it open.
    for child in out.glob("*") if out.exists() else []:
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    shutil.copytree(web, out, dirs_exist_ok=True)
    shutil.copy2(data / "incidencias.csv", out / "incidencias.csv")
    payload = build_payload(inc, rel, weights, meta)
    (out / "data.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "site")
    args = parser.parse_args()
    out = write_site(args.out)
    print(f"Sitio estático en {out}")


if __name__ == "__main__":
    main()
