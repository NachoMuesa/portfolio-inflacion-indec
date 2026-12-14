"""Tests for the Power BI kit: star schema builder, official weights, and consistency of the PBIP/TMDL files."""

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ipc.powerbi import FACT_COLUMNS, build_star, load_division_weights, load_regional_weights, write_star
from ipc.powerbi_validacion import (
    CONTRASTE,
    Star,
    ranking,
    suma_de_incidencias,
    tabla_esperada,
    var_acumulada_anio,
    var_acumulada_periodo,
)

ROOT = Path(__file__).resolve().parents[1]
PBI = ROOT / "powerbi"
MODEL = PBI / "inflacion.SemanticModel" / "definition"
CODES = ["0"] + [f"{i:02d}" for i in range(1, 13)]


def _synthetic() -> pd.DataFrame:
    """Two regions, 13 series, 30 months from 2016-12, with INDEC-like columns (as read_indec_csv returns them)."""
    dates = pd.date_range("2016-12-01", periods=30, freq="MS")
    rows = []
    for r, region in enumerate(["Nacional", "GBA"]):
        for c, code in enumerate(CODES):
            level = 100 * np.cumprod(np.r_[1.0, np.full(len(dates) - 1, 1 + 0.01 * (1 + (c + r) % 4))])
            level = np.round(level, 4)
            vm = np.r_[np.nan, np.round((level[1:] / level[:-1] - 1) * 100, 1)]
            vi = np.r_[[np.nan] * 12, np.round((level[12:] / level[:-12] - 1) * 100, 1)]
            for d, i, m, y in zip(dates, level, vm, vi):
                rows.append((d, region, "Nivel general" if code == "0" else "División", code, f"División {code}", i, m, y))
    df = pd.DataFrame(rows, columns=["fecha", "region", "grupo", "codigo", "nombre", "indice", "var_mensual", "var_interanual"])
    # a category row that must be ignored
    extra = df[df["codigo"] == "01"].assign(grupo="Categoría", codigo="Núcleo", nombre="Núcleo")
    return pd.concat([df, extra], ignore_index=True)


@pytest.fixture
def star() -> dict[str, pd.DataFrame]:
    weights = pd.DataFrame({"region": ["Nacional", "GBA"] * 13, "codigo_division": [c for c in CODES for _ in range(2)], "ponderacion_dic2016": 1.0})
    regional = pd.DataFrame({"region": ["GBA"], "ponderacion_publicada": [1.0], "ponderacion_regional": [1.0]})
    return build_star(_synthetic(), weights, regional, desde="2018-01-01", hasta="2018-04-01")


def test_facts_cover_window_and_ignore_other_groups(star: dict[str, pd.DataFrame]) -> None:
    facts = star["hechos_ipc"]

    assert list(facts.columns) == FACT_COLUMNS
    assert facts["fecha"].min() == "2018-01-01" and facts["fecha"].max() == "2018-04-01"
    assert len(facts) == 4 * 2 * 13
    assert not facts.duplicated(["fecha", "region", "codigo_division"]).any()
    assert set(facts["codigo_division"]) == set(CODES)


def test_references_come_from_the_full_history(star: dict[str, pd.DataFrame]) -> None:
    facts = star["hechos_ipc"]
    series = _synthetic()
    row = facts[(facts["fecha"] == "2018-01-01") & (facts["region"] == "GBA") & (facts["codigo_division"] == "04")].iloc[0]
    full = series[(series["region"] == "GBA") & (series["codigo"] == "04")].set_index("fecha")["indice"]

    assert row["indice_mes_anterior"] == full[pd.Timestamp("2017-12-01")]
    assert row["indice_hace_12_meses"] == full[pd.Timestamp("2017-01-01")]
    assert row["indice_dic_anio_anterior"] == full[pd.Timestamp("2017-12-01")]
    assert row["var_mensual_calculada_pct"] == pytest.approx((row["indice"] / row["indice_mes_anterior"] - 1) * 100, abs=1e-5)
    assert row["var_interanual_calculada_pct"] == pytest.approx((row["indice"] / row["indice_hace_12_meses"] - 1) * 100, abs=1e-5)
    assert bool(row["publicada_coincide_calculada"])


def test_last_month_flag_and_relative_index(star: dict[str, pd.DataFrame]) -> None:
    facts = star["hechos_ipc"]

    assert facts.loc[facts["es_ultimo_mes"], "fecha"].unique().tolist() == ["2018-04-01"]
    general = facts[facts["codigo_division"] == "0"]
    assert (general["indice_relativo_dic2016"] == 100).all()


def test_dimensions(star: dict[str, pd.DataFrame]) -> None:
    dates = star["dim_fecha"]

    assert dates["fecha"].iloc[0] == "2018-01-01" and dates["fecha"].iloc[-1] == "2018-04-30"
    assert dates["fecha"].is_unique and len(dates) == 31 + 28 + 31 + 30
    assert dates.drop_duplicates("mes_numero").set_index("mes_numero")["mes"].to_dict() == {1: "enero", 2: "febrero", 3: "marzo", 4: "abril"}
    assert dates.loc[dates["es_inicio_de_mes"], "fecha"].tolist() == ["2018-01-01", "2018-02-01", "2018-03-01", "2018-04-01"]
    assert star["dim_division"]["es_nivel_general"].sum() == 1
    assert star["dim_region"]["region"].tolist()[0] == "Nacional"


def test_csv_booleans_are_lowercase(star: dict[str, pd.DataFrame], tmp_path: Path) -> None:
    write_star(star, tmp_path)

    header, first = (tmp_path / "hechos_ipc.csv").read_text(encoding="utf-8").splitlines()[:2]
    assert header.split(",") == FACT_COLUMNS
    assert first.split(",")[-1] in {"true", "false"}


# --- the committed files -------------------------------------------------------------------------------------------


def test_official_weights_add_up_and_rebuild_the_general_index() -> None:
    weights = load_division_weights()
    regional = load_regional_weights()
    series = pd.read_csv(ROOT / "data" / "processed" / "ipc_series.csv", parse_dates=["fecha"], dtype={"codigo": str})

    totals = weights[weights["codigo_division"] != "0"].groupby("region")["ponderacion_dic2016"].sum()
    assert totals.between(0.9998, 1.0002).all()
    assert regional["ponderacion_publicada"].sum() == pytest.approx(1.001)
    assert regional["ponderacion_regional"].sum() == pytest.approx(1.0)
    for region in totals.index:
        parts = series[(series["region"] == region) & (series["grupo"] == "División")].pivot(index="fecha", columns="codigo", values="indice")
        general = series[(series["region"] == region) & (series["grupo"] == "Nivel general")].set_index("fecha")["indice"]
        w = weights[(weights["region"] == region) & (weights["codigo_division"] != "0")].set_index("codigo_division")["ponderacion_dic2016"]
        error = ((parts * w.reindex(parts.columns)).sum(axis=1) / general - 1).abs().max()
        assert error < 0.0005, (region, error)


def test_committed_star_schema_shape() -> None:
    s = Star.read()
    h = s.hechos

    assert len(h) == 7 * 13 * 45
    assert h["fecha"].min() == pd.Timestamp("2023-01-01") and h["fecha"].max() == pd.Timestamp("2026-09-01")
    assert not h.duplicated(["fecha", "region", "codigo_division"]).any()
    assert h["publicada_coincide_calculada"].all()
    assert h.loc[h["region"] == "Nacional", "ponderacion_dic2016"].isna().all()
    assert h.loc[h["region"] != "Nacional", "ponderacion_dic2016"].notna().all()
    assert (PBI / "datos" / "fuente.json").exists()


def test_incidences_add_up_to_the_general_variation() -> None:
    s = Star.read()

    for region in s.regiones["region"]:
        total, general = suma_de_incidencias(s, region, "2023-01-01", "2026-09-01")
        assert abs(total - general) / general < 0.001, region


def test_incidences_match_the_ones_published_by_indec() -> None:
    contraste = pd.read_csv(CONTRASTE, dtype={"codigo_division": str})

    divisions = contraste[contraste["codigo_division"] != "0"]
    assert len(divisions) == 3 * 6 * 12
    assert divisions["diferencia_pp"].abs().max() < 0.0075  # INDEC publishes 2 decimals
    assert contraste.loc[contraste["codigo_division"] == "0", "diferencia_pp"].abs().max() < 0.06  # 1 decimal


def test_expected_values_file_is_reproducible() -> None:
    s = Star.read()
    committed = pd.read_csv(PBI / "validacion" / "valores_esperados.csv", dtype={"codigo_division": str})
    fresh = tabla_esperada(s)

    assert len(fresh) == len(committed)
    assert np.allclose(fresh["valor_esperado"].to_numpy(float), committed["valor_esperado"].to_numpy(float), atol=1e-7)
    assert committed["diferencia_con_control"].replace("", np.nan).dropna().astype(float).abs().max() < 0.0006
    assert (PBI / "inflacion.SemanticModel" / "DAXQueries" / "Validacion.dax").read_text(encoding="utf-8").count("ROW (") == len(committed)


def test_measures_behave_on_real_data() -> None:
    s = Star.read()

    assert var_acumulada_anio(s, "Nacional", "0", "2025-12-01") == pytest.approx(0.3155, abs=0.0005)  # INDEC: 31,5 % in 2025
    assert var_acumulada_periodo(s, "Nacional", "0", "2023-01-01", "2023-12-01") == pytest.approx(2.114, abs=0.001)  # INDEC: 211,4 % in 2023
    ranks = [ranking(s, "Nacional", c, "2023-01-01", "2026-09-01") for c in CODES[1:]]
    assert sorted(ranks) == list(range(1, 13))


# --- PBIP / TMDL consistency ---------------------------------------------------------------------------------------


def _tmdl_tables() -> dict[str, dict]:
    tables = {}
    for path in (MODEL / "tables").glob("*.tmdl"):
        text = path.read_text(encoding="utf-8")
        name = re.search(r"^table (\S+)$", text, re.M).group(1)
        unq = lambda x: x.strip("'").replace("''", "'")  # noqa: E731
        columns = {unq(m.group(1)): m.group(2).strip('"') for m in re.finditer(r"^\tcolumn (.+)\n(?:\t\t.*\n)*?\t\tsourceColumn: (.+)$", text, re.M)}
        measures = {}
        for m in re.finditer(r"^((?:\t///.*\n)*)\tmeasure (.+?) =", text, re.M):
            measures[unq(m.group(2))] = m.group(1)
        csv = re.search(r'RutaDatos & "(.+?)"', text).group(1)
        renames = dict(re.findall(r'\{"(\w+)", "([^"]+)"\}', re.search(r"RenameColumns\(.*", text).group(0)))
        tables[name] = {"text": text, "columns": columns, "measures": measures, "csv": csv, "renames": renames}
    return tables


def test_tmdl_columns_match_the_csv_files() -> None:
    for name, t in _tmdl_tables().items():
        header = pd.read_csv(PBI / "datos" / t["csv"], nrows=0).columns.tolist()
        expected = [t["renames"].get(c, c) for c in header]
        assert list(t["columns"].values()) == expected, name
        assert set(t["columns"]) == set(t["columns"].values()), name  # model name == source column name


def test_tmdl_relationships_point_at_existing_columns() -> None:
    tables = _tmdl_tables()
    text = (MODEL / "relationships.tmdl").read_text(encoding="utf-8")
    ends = re.findall(r"(?:from|to)Column: (\w+)\.(.+)", text)

    assert len(ends) == 6
    for table, column in ends:
        assert column.strip("'") in tables[table]["columns"], (table, column)


def test_dax_references_exist_and_measures_are_described() -> None:
    tables = _tmdl_tables()
    measures = tables["Hechos_IPC"]["measures"]
    dax = "\n".join(t["text"].split("\tpartition")[0] for t in tables.values()) + (PBI / "inflacion.SemanticModel" / "DAXQueries" / "Validacion.dax").read_text(encoding="utf-8")

    for table, column in re.findall(r"\b(Hechos_IPC|Dim_Fecha|Dim_Region|Dim_Division)\[([^\]]+)\]", dax):
        assert column in tables[table]["columns"], (table, column)
    for name in set(re.findall(r"(?<![\w\]])\[([^\]]+)\]", dax)) - {"id", "medida"}:  # ORDER BY columns of the query
        assert name in measures, name
    for name, description in measures.items():
        assert description.strip(), f"measure without description: {name}"
    for name in pd.read_csv(PBI / "validacion" / "valores_esperados.csv")["medida"].unique():
        assert name in measures, name
    required = {"Variación mensual", "Variación interanual", "Variación acumulada del año", "Variación acumulada del período", "Índice relativo al nivel general", "Índice relativo al nivel general (serie, base dic. 2022)", "Primera fecha cargada", "Diferencia vs. nivel general (pp)", "Ranking de divisiones", "Última fecha disponible"}
    assert required <= set(measures)


def test_pbip_files_reference_each_other() -> None:
    import json

    pbip = json.loads((PBI / "inflacion.pbip").read_text(encoding="utf-8"))
    pbir = json.loads((PBI / "inflacion.Report" / "definition.pbir").read_text(encoding="utf-8"))

    assert (PBI / pbip["artifacts"][0]["report"]["path"] / "definition.pbir").exists()
    assert (PBI / "inflacion.Report" / pbir["datasetReference"]["byPath"]["path"] / "definition.pbism").exists()
    pages = json.loads((PBI / "inflacion.Report" / "definition" / "pages" / "pages.json").read_text(encoding="utf-8"))
    for page in pages["pageOrder"]:
        assert (PBI / "inflacion.Report" / "definition" / "pages" / page / "page.json").exists()
    for theme in ("serie-claro", "serie-oscuro"):
        assert json.loads((PBI / "tema" / f"{theme}.json").read_text(encoding="utf-8"))["dataColors"]
