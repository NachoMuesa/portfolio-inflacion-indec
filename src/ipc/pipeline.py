"""Build the processed tables used by the Streamlit app and the Power BI report.

Usage: python -m ipc.pipeline [--offline]
  --offline  reuse data/raw/serie_ipc_divisiones.csv instead of downloading it again.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

from ipc.analysis import contributions, estimate_weights, relative_price
from ipc.cleaning import read_indec_csv
from ipc.download import URL, download

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
GROUPS = ["División", "Categoría", "Bienes y servicios"]
RELATIVE = [("Regulados", "Núcleo"), ("Estacional", "Núcleo"), ("S", "B")]
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def periods(dates: pd.Series) -> list[tuple[str, pd.Timestamp, pd.Timestamp]]:
    """Calendar years measured December to December, the last one year-to-date, plus the whole span."""
    first, last = dates.min(), dates.max()
    out = []
    for year in range(first.year + 1, last.year + 1):
        start = pd.Timestamp(year=year - 1, month=12, day=1)
        end = min(pd.Timestamp(year=year, month=12, day=1), last)
        label = str(year) if end.month == 12 else f"{year} (ene-{MONTHS[end.month - 1]})"
        out.append((label, start, end))
    out.append((f"{first:%m/%Y} a {last:%m/%Y}", first, last))
    return out


def build(offline: bool) -> dict:
    source = RAW / Path(URL).name
    if not offline or not source.exists():
        download(RAW)
    df = read_indec_csv(source)
    OUT.mkdir(parents=True, exist_ok=True)

    weights = pd.concat(
        [estimate_weights(df, region, group) for region in sorted(df["region"].unique()) for group in GROUPS],
        ignore_index=True,
    )
    weights["metodo"] = weights["residuo_max_pct"].map(lambda r: "exacta" if r < 0.01 else "aproximada")

    rows = []
    for label, start, end in periods(df["fecha"]):
        for (region, group), w in weights.groupby(["region", "grupo"], sort=False):
            c = contributions(df, w.reset_index(drop=True), start=str(start.date()), end=str(end.date()))
            c.insert(0, "periodo", label)
            c.insert(1, "desde", start.date())
            c.insert(2, "hasta", end.date())
            rows.append(c)
    incidences = pd.concat(rows, ignore_index=True)

    relative = []
    for region in sorted(df["region"].unique()):
        for num, den in RELATIVE:
            series = relative_price(df, region, num, den)
            relative.append(pd.DataFrame({"fecha": series.index.date, "region": region, "comparacion": f"{num}/{den}", "indice_relativo": series.to_numpy()}))
    relative = pd.concat(relative, ignore_index=True)

    df.to_csv(OUT / "ipc_series.csv", index=False, encoding="utf-8")
    weights.to_csv(OUT / "ponderaciones.csv", index=False, encoding="utf-8")
    incidences.to_csv(OUT / "incidencias.csv", index=False, encoding="utf-8")
    relative.to_csv(OUT / "precios_relativos.csv", index=False, encoding="utf-8")
    meta = json.loads((RAW / "metadata.json").read_text(encoding="utf-8")) if (RAW / "metadata.json").exists() else {"url": URL}
    meta.update({"periodo_desde": f"{df['fecha'].min():%Y-%m}", "periodo_hasta": f"{df['fecha'].max():%Y-%m}", "filas": len(df)})
    (OUT / "fuente.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    print(json.dumps(build(parser.parse_args().offline), indent=2, ensure_ascii=False))
