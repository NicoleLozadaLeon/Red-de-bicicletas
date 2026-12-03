"""Definición única de los indicadores del panel (fuente de verdad para panel, pruebas y catálogo).

Cada indicador declara: nombre, definición en lenguaje de negocio, fórmula, tabla(s) fuente y dueño.
Los cálculos se hacen con SQL sobre el modelo estrella gold (DuckDB sobre el snapshot Delta).
"""
from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd

from . import lakehouse as lh

TABLAS_GOLD = ["fact_viajes", "dim_tiempo", "dim_estacion", "dim_usuario", "dim_segmento", "agg_estacion_mes"]


@dataclass(frozen=True)
class Indicador:
    codigo: str
    nombre: str
    definicion: str
    formula: str
    fuente: str
    owner: str
    formato: str = "{:,.0f}"


INDICADORES = [
    Indicador("KPI1", "Viajes", "Número de viajes iniciados en el periodo y filtros elegidos (todos los viajes registrados, incluidos los marcados por calidad).",
              "SUM(fact_viajes.viajes)", "gold.fact_viajes + dim_tiempo", "Gerencia de Operaciones"),
    Indicador("KPI2", "% viajes casuales", "Proporción de viajes hechos por clientes sin membresía (pago por viaje o pase).",
              "SUM(viajes de dim_usuario.tipo_usuario='casual') / SUM(viajes)", "gold.fact_viajes + dim_usuario", "Gerencia Comercial", "{:.1f} %"),
    Indicador("KPI3", "Duración mediana", "Mitad de los viajes dura menos que este valor (excluye falsos inicios < 1 min y > 24 h).",
              "MEDIAN(duracion_min) WHERE viajes_duracion_atipica = 0", "gold.fact_viajes", "Gerencia de Operaciones", "{:.1f} min"),
    Indicador("KPI4", "% llegadas fuera de estación", "Viajes en bici eléctrica que terminan estacionados en la vía pública, sin anclaje.",
              "SUM(viajes_destino_fuera_estacion) / SUM(viajes)", "gold.fact_viajes", "Gerencia de Operaciones", "{:.1f} %"),
    Indicador("KPI5", "Estaciones desbalanceadas", "Estaciones con ≥ 500 movimientos cuya diferencia salidas − llegadas supera el 15 % de sus movimientos (se vacían o se llenan sistemáticamente).",
              "COUNT(estaciones con |salidas − llegadas| / (salidas + llegadas) > 0,15)", "gold.agg_estacion_mes + dim_estacion", "Gerencia de Operaciones"),
    Indicador("KPI6", "Segmento principal", "Segmento de viaje con más viajes en la selección y su participación.",
              "argmax_segmento SUM(viajes)", "gold.fact_viajes + dim_segmento (versión vigente al cargar)", "Gerencia Comercial", "{}"),
]
POR_CODIGO = {i.codigo: i for i in INDICADORES}


def conexion(version: dict | None = None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for t in TABLAS_GOLD:
        lh.a_duckdb(con, t, "gold", t, (version or {}).get(t))
    con.sql("""CREATE VIEW v AS
               SELECT f.*, t.fecha, t.anio_mes, t.mes AS mes_num, t.tipo_dia, t.franja,
                      u.tipo_usuario, u.tipo_vehiculo, s.segmento_nombre,
                      eo.zona_nombre AS zona_origen, eo.nombre AS estacion_origen
               FROM fact_viajes f
               JOIN dim_tiempo t ON f.sk_tiempo_inicio = t.sk_tiempo
               JOIN dim_usuario u USING (sk_usuario)
               JOIN dim_segmento s USING (sk_segmento)
               JOIN dim_estacion eo ON eo.sk_estacion = f.sk_estacion_origen""")
    return con


def filtro_sql(meses=None, zonas=None, segmentos=None, tipos_usuario=None) -> str:
    def lista(xs):
        return ", ".join("'" + str(x).replace("'", "''") + "'" for x in xs)
    c = ["fecha >= DATE '2025-01-01'"]
    if meses:
        c.append(f"anio_mes BETWEEN '{meses[0]}' AND '{meses[1]}'")
    if zonas:
        c.append(f"zona_origen IN ({lista(zonas)})")
    if segmentos:
        c.append(f"segmento_nombre IN ({lista(segmentos)})")
    if tipos_usuario:
        c.append(f"tipo_usuario IN ({lista(tipos_usuario)})")
    return " AND ".join(c)


def calcular(con, **filtros) -> dict:
    w = filtro_sql(**filtros)
    r = con.sql(f"""SELECT sum(viajes) AS viajes,
                           100.0 * sum(CASE WHEN tipo_usuario = 'casual' THEN viajes END) / sum(viajes) AS pct_casual,
                           median(duracion_min) FILTER (WHERE viajes_duracion_atipica = 0) AS duracion_mediana,
                           100.0 * sum(viajes_destino_fuera_estacion) / sum(viajes) AS pct_fuera
                    FROM v WHERE {w}""").df().iloc[0]
    bal = balance_estaciones(con, **filtros)
    seg = con.sql(f"SELECT segmento_nombre, sum(viajes) n FROM v WHERE {w} GROUP BY 1 ORDER BY n DESC").df()
    top = seg.iloc[0] if len(seg) else None
    return {
        "KPI1": float(r.viajes or 0), "KPI2": float(r.pct_casual or 0), "KPI3": float(r.duracion_mediana or 0),
        "KPI4": float(r.pct_fuera or 0), "KPI5": int(bal.desbalanceada.sum()),
        "KPI6": f"{top.segmento_nombre} ({100 * top.n / seg.n.sum():.0f} %)" if top is not None else "–",
    }


def balance_estaciones(con, meses=None, zonas=None, **_) -> pd.DataFrame:
    c = ["d.tipo_miembro = 'estación'"]
    if meses:
        c.append(f"a.anio_mes BETWEEN '{meses[0]}' AND '{meses[1]}'")
    if zonas:
        c.append("d.zona_nombre IN (" + ", ".join("'" + z.replace("'", "''") + "'" for z in zonas) + ")")
    df = con.sql(f"""SELECT d.nombre AS estacion, d.zona_nombre AS zona, d.tipo_estacion, d.lat, d.lng,
                            sum(a.salidas) AS salidas, sum(a.llegadas) AS llegadas,
                            sum(a.salidas) - sum(a.llegadas) AS balance
                     FROM agg_estacion_mes a JOIN dim_estacion d USING (sk_estacion)
                     WHERE {' AND '.join(c) if c else 'true'} AND a.anio_mes >= '2025-01'
                     GROUP BY ALL""").df()
    df["movimientos"] = df.salidas + df.llegadas
    df["balance_relativo"] = df.balance / df.movimientos.where(df.movimientos > 0)
    df["desbalanceada"] = (df.movimientos >= 500) & (df.balance_relativo.abs() > 0.15)
    df["diagnostico"] = df.balance_relativo.apply(lambda b: "se vacía (reponer bicis)" if b > 0.15 else
                                                  ("se llena (retirar bicis)" if b < -0.15 else "equilibrada"))
    return df.sort_values("balance", key=abs, ascending=False)


def fechas_actualizacion() -> pd.DataFrame:
    return pd.DataFrame([{"tabla": f"gold.{t}", "version_delta": lh.delta("gold", t).version(),
                          "actualizado": lh.fecha_actualizacion("gold", t)} for t in TABLAS_GOLD])
