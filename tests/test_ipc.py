"""Tests for the INDEC CPI cleaning and analysis pipeline.

The fixture mimics the real INDEC file: Latin-1 encoding, ';' separator, decimal comma,
'NA' for missing variations, and category rows whose label lives in `Codigo`.
"""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ipc.analysis import contributions, estimate_weights, relative_price
from ipc.cleaning import read_indec_csv

HEADER = "Codigo;Descripcion;Clasificador;Periodo;Indice_IPC;v_m_IPC;v_i_a_IPC;Region"
DIV = "Nivel general y divisiones COICOP"

# Synthetic GBA series built so both decompositions add up exactly:
# general = 0.6 * food + 0.4 * education = 0.7 * core + 0.3 * regulated.
GENERAL = [100.0, 102.0, 105.0]
FOOD = [100.0, 103.0, 104.0]
CORE = [100.0, 101.0, 106.0]
EDU = [(g - 0.6 * f) / 0.4 for g, f in zip(GENERAL, FOOD)]
REG = [(g - 0.7 * c) / 0.3 for g, c in zip(GENERAL, CORE)]
PERIODS = ["201612", "201701", "201702"]


def _fmt(x: float) -> str:
    return f"{x:.4f}".replace(".", ",")


@pytest.fixture
def indec_file(tmp_path: Path) -> Path:
    series = [
        ("0", "NIVEL GENERAL", DIV, GENERAL),
        ("01", "Alimentos y bebidas no alcohólicas", DIV, FOOD),
        ("10", "Educación", DIV, EDU),
        ("Núcleo", "", "Categorias", CORE),
        ("Regulados", "", "Categorias", REG),
    ]
    lines = [HEADER]
    for code, desc, clas, values in series:
        for i, (period, value) in enumerate(zip(PERIODS, values)):
            vm = "NA" if i == 0 else f"{(value / values[i - 1] - 1) * 100:.1f}".replace(".", ",")
            lines.append(f"{code};{desc};{clas};{period};{_fmt(value)};{vm};NA;GBA")
    path = tmp_path / "serie_ipc_divisiones.csv"
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("latin-1"))
    return path


def test_read_decodes_latin1_and_decimal_comma(indec_file: Path) -> None:
    df = read_indec_csv(indec_file)

    edu = df[df["codigo"] == "10"].sort_values("fecha")
    assert edu["nombre"].iloc[0] == "Educación"
    assert edu["indice"].dtype == float
    assert edu["indice"].iloc[1] == pytest.approx(EDU[1], abs=1e-4)
    assert np.isnan(edu["var_mensual"].iloc[0])
    assert edu["var_mensual"].iloc[1] == pytest.approx((EDU[1] / EDU[0] - 1) * 100, abs=0.05)
    assert edu["fecha"].iloc[0] == pd.Timestamp("2016-12-01")
    assert set(df["region"]) == {"GBA"}


def test_read_labels_categories_from_code(indec_file: Path) -> None:
    df = read_indec_csv(indec_file)

    labels = df.drop_duplicates("codigo").set_index("codigo")[["grupo", "nombre"]]
    assert labels.loc["Núcleo"].tolist() == ["Categoría", "Núcleo"]
    assert labels.loc["Regulados"].tolist() == ["Categoría", "Regulados"]
    assert labels.loc["0"].tolist() == ["Nivel general", "Nivel general"]
    assert labels.loc["01"].tolist() == ["División", "Alimentos y bebidas no alcohólicas"]


def test_estimate_weights_recovers_fixed_basket(indec_file: Path) -> None:
    df = read_indec_csv(indec_file)

    weights = estimate_weights(df, region="GBA", group="División").set_index("codigo")

    assert weights.loc["01", "ponderacion"] == pytest.approx(0.6, abs=1e-4)
    assert weights.loc["10", "ponderacion"] == pytest.approx(0.4, abs=1e-4)
    assert weights["residuo_max_pct"].max() < 0.01


def test_contributions_add_up_to_cumulative_inflation(indec_file: Path) -> None:
    df = read_indec_csv(indec_file)
    weights = estimate_weights(df, region="GBA", group="Categoría")

    result = contributions(df, weights, start="2016-12-01", end="2017-02-01").set_index("codigo")

    cumulative = (GENERAL[2] / GENERAL[0] - 1) * 100
    assert result["incidencia_pp"].sum() == pytest.approx(cumulative, abs=1e-3)
    assert result.loc["Núcleo", "incidencia_pp"] == pytest.approx(0.7 * (CORE[2] - CORE[0]), abs=1e-3)
    assert result.loc["Núcleo", "variacion_pct"] == pytest.approx((CORE[2] / CORE[0] - 1) * 100, abs=1e-3)


def test_relative_price_is_ratio_rebased_to_start(indec_file: Path) -> None:
    df = read_indec_csv(indec_file)

    rel = relative_price(df, region="GBA", numerator="Regulados", denominator="Núcleo")

    assert rel.iloc[0] == pytest.approx(100.0)
    assert rel.iloc[-1] == pytest.approx(REG[2] / CORE[2] * 100, abs=1e-3)
