"""Pruebas de conciliación: las cifras del panel deben coincidir con el modelo y con silver.

Ejecutar:  .venv\\Scripts\\python.exe -m pytest codigo\\tests -q
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb
import pytest

from bicis import indicadores as ind
from bicis import lakehouse as lh


@pytest.fixture(scope="module")
def con_panel():
    return ind.conexion()


@pytest.fixture(scope="module")
def con_silver():
    c = duckdb.connect()
    lh.a_duckdb(c, "s", "silver", "viajes")
    return c


def test_kpi1_viajes_igual_a_silver(con_panel, con_silver):
    k = ind.calcular(con_panel)
    n = con_silver.sql("SELECT count(*) FROM s WHERE inicio >= TIMESTAMP '2025-01-01'").fetchall()[0][0]
    assert k["KPI1"] == n


def test_kpi2_pct_casual_igual_a_silver(con_panel, con_silver):
    k = ind.calcular(con_panel)
    p = con_silver.sql("SELECT 100 * avg((tipo_usuario = 'casual')::INT) FROM s WHERE inicio >= TIMESTAMP '2025-01-01'").fetchall()[0][0]
    assert abs(k["KPI2"] - p) < 1e-9


def test_kpi3_duracion_mediana_igual_a_silver(con_panel, con_silver):
    k = ind.calcular(con_panel)
    m = con_silver.sql("""SELECT median(round(duracion_min, 3)) FROM s WHERE inicio >= TIMESTAMP '2025-01-01'
                          AND NOT es_falso_inicio AND NOT es_duracion_extrema""").fetchall()[0][0]
    assert abs(k["KPI3"] - m) < 1e-6


def test_kpi4_pct_fuera_estacion_igual_a_silver(con_panel, con_silver):
    k = ind.calcular(con_panel)
    p = con_silver.sql("SELECT 100 * avg(es_sin_estacion_destino::INT) FROM s WHERE inicio >= TIMESTAMP '2025-01-01'").fetchall()[0][0]
    assert abs(k["KPI4"] - p) < 1e-9


def test_filtro_por_mes_suma_el_total(con_panel):
    total = ind.calcular(con_panel)["KPI1"]
    por_mes = sum(ind.calcular(con_panel, meses=(f"2025-{m:02d}", f"2025-{m:02d}"))["KPI1"] for m in range(1, 13))
    assert por_mes == total


def test_agregado_estacion_concilia_con_hechos(con_panel):
    """Cada viaje cuenta exactamente una salida y una llegada (incluidos los miembros especiales de dim_estacion)."""
    sal, lle = con_panel.sql("SELECT sum(salidas), sum(llegadas) FROM agg_estacion_mes").fetchall()[0]
    n = con_panel.sql("SELECT sum(viajes) FROM fact_viajes").fetchall()[0][0]
    assert sal == lle == n


def test_claves_sustitutas_unicas(con_panel):
    for t, k in [("dim_tiempo", "sk_tiempo"), ("dim_estacion", "sk_estacion"), ("dim_usuario", "sk_usuario"),
                 ("dim_segmento", "sk_segmento")]:
        n, d = con_panel.sql(f"SELECT count(*), count(DISTINCT {k}) FROM {t}").fetchall()[0]
        assert n == d, t
