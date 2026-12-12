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


def test_year_to_date_period_uses_spanish_month_name() -> None:
    from ipc.pipeline import periods

    dates = pd.Series(pd.to_datetime(["2016-12-01", "2017-12-01", "2018-10-01"]))
    labels = [label for label, _, _ in periods(dates)]

    assert labels == ["2017", "2018 (ene-oct)", "12/2016 a 10/2018"]


def _static_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    rows = []
    for periodo in ["2017", "12/2016 a 12/2017"]:
        for region, food, edu in [("Nacional", 6.0, 4.0), ("GBA", 7.0, 4.0), ("Cuyo", 3.0, 2.0)]:
            total = food + edu
            for nombre, inc in [("Alimentos y bebidas no alcohólicas", food), ("Educación", edu)]:
                rows.append([periodo, region, "División", nombre, 0.5, inc * 2, inc, inc / total * 100])
        rows.append([periodo, "Nacional", "Categoría", "Estacional", 0.1, 5.0, 1.0, 10.0])
    inc = pd.DataFrame(rows, columns=["periodo", "region", "grupo", "nombre", "ponderacion", "variacion_pct",
                                      "incidencia_pp", "participacion_pct"])
    rel = pd.DataFrame({
        "fecha": ["2016-12-01", "2017-06-01", "2017-12-01"] * 2,
        "region": ["Nacional"] * 3 + ["GBA"] * 3,
        "comparacion": ["Regulados/Núcleo"] * 6,
        "indice_relativo": [100.0, 80.0, 90.0, 100.0, 95.0, 99.0],
    })
    weights = pd.DataFrame({
        "region": ["Nacional", "GBA"], "grupo": ["División", "División"], "metodo": ["aproximada", "exacta"],
    })
    return inc, rel, weights, {"url": "https://example.test/ipc.csv"}


def test_static_headline_is_computed_from_the_tables() -> None:
    from ipc.static_site import build_payload

    payload = build_payload(*_static_inputs())
    top = payload["titulares"]

    assert top["rubro"] == "Alimentos y bebidas"
    assert top["rubro_participacion"] == 60.0
    assert (top["regulados_minimo"], top["regulados_minimo_fecha"]) == (80.0, "2017-06")
    assert (top["regulados_ultimo"], top["regulados_ultimo_fecha"]) == (90.0, "2017-12")
    assert top["brecha_anio"] == "2017"
    assert top["brecha_pp"] == 6.0
    assert top["brecha_max"] == {"region": "GBA", "inflacion": 11.0}


def test_static_payload_keeps_filters_and_regional_gaps() -> None:
    from ipc.static_site import build_payload

    payload = build_payload(*_static_inputs())

    assert payload["regiones"] == ["Nacional", "Cuyo", "GBA"]
    assert payload["periodos"] == ["2017", "12/2016 a 12/2017"]
    assert payload["anios"] == ["2017"]
    assert "Estacionales" in {row[3] for row in payload["incidencias"]}
    assert payload["aproximada"]["Nacional"]["División"] is True
    assert payload["aproximada"]["GBA"]["División"] is False
    assert payload["mapa"]["regiones"] == ["Cuyo", "GBA"]
    assert payload["mapa"]["diferencia"] == [[-5.0], [1.0]]
    assert payload["relativo"]["GBA"]["valor"] == [100.0, 95.0, 99.0]
