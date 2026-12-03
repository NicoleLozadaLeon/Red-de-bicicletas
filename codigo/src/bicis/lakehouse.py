"""Lakehouse medallion (bronze / silver / gold) sobre tablas Delta.

Escritura: delta-rs (`deltalake`) + DuckDB para las transformaciones SQL.
Lectura analítica: DuckDB (pandas/arrow) o Spark (snapshot de archivos Delta).
"""
from __future__ import annotations

import datetime as dt
import shutil
import time
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
from deltalake import DeltaTable, write_deltalake

from .config import CFG, ruta, tabla

# ----------------------------------------------------------------------------
# Utilidades de lectura
# ----------------------------------------------------------------------------

def delta(capa: str, nombre: str, version: int | None = None) -> DeltaTable:
    return DeltaTable(tabla(capa, nombre), version=version)


def a_duckdb(con: duckdb.DuckDBPyConnection, alias: str, capa: str, nombre: str,
             version: int | None = None) -> None:
    """Registra una tabla Delta como vista en DuckDB (lectura del snapshot)."""
    con.register(alias, delta(capa, nombre, version).to_pyarrow_dataset())


def a_spark(spark, capa: str, nombre: str, version: int | None = None):
    """DataFrame de Spark con el snapshot Delta (lista exacta de archivos vigentes).

    `basePath` permite a Spark reconstruir las columnas de partición (p. ej. `mes=202501/`)."""
    base = Path(tabla(capa, nombre)).as_posix()
    archivos = delta(capa, nombre, version).file_uris()
    return spark.read.option("basePath", base).parquet(*archivos)


def info_tabla(capa: str, nombre: str) -> dict:
    t = delta(capa, nombre)
    archivos = [Path(u) for u in t.file_uris()]
    tamanos = [p.stat().st_size for p in archivos]
    return {
        "tabla": f"{capa}.{nombre}", "version": t.version(), "archivos": len(archivos),
        "mb_total": round(sum(tamanos) / 1e6, 2),
        "mb_promedio_archivo": round(sum(tamanos) / max(len(tamanos), 1) / 1e6, 3),
    }


def historial(capa: str, nombre: str) -> pd.DataFrame:
    h = pd.DataFrame(delta(capa, nombre).history())
    cols = [c for c in ["version", "timestamp", "operation", "operationParameters", "operationMetrics"] if c in h]
    h = h[cols].copy()
    h["timestamp"] = pd.to_datetime(h["timestamp"], unit="ms")
    return h


def fecha_actualizacion(capa: str, nombre: str) -> dt.datetime:
    h = next(iter(delta(capa, nombre).history(limit=1)))
    return dt.datetime.fromtimestamp(h["timestamp"] / 1000)


# ----------------------------------------------------------------------------
# BRONZE: viajes crudos sin modificar + metadatos de ingesta
# ----------------------------------------------------------------------------

def ingestar_bronze(lote: str = "dia") -> pd.DataFrame:
    """Carga los CSV tal cual (todo como texto) en bronze.viajes.

    Simula la operación real de un sistema que recibe cargas diarias: cada día se
    agrega (append) como un commit Delta independiente. Esto produce el problema
    de los *archivos pequeños*, que luego se resuelve con OPTIMIZE.
    """
    destino = Path(tabla("bronze", "viajes"))
    if destino.exists():
        shutil.rmtree(destino)
    con = duckdb.connect()
    registros = []
    for csv in sorted(ruta("raw_csv").glob("*.csv")):
        mes = csv.name[:6]
        df = con.sql(
            f"""SELECT *, '{csv.name}' AS _archivo_origen,
                       '{mes}' AS _mes_archivo,
                       substr(started_at, 1, 10) AS _lote
                FROM read_csv('{csv.as_posix()}', all_varchar = true, header = true)"""
        ).to_arrow_table()
        lotes = sorted(set(df.column("_lote").to_pylist())) if lote == "dia" else [None]
        t0 = time.time()
        for l in lotes:
            parte = df if l is None else df.filter(pc.equal(df.column("_lote"), l))
            parte = parte.append_column(
                "_fecha_ingesta", pa.array([dt.datetime.now().isoformat(timespec="seconds")] * parte.num_rows))
            write_deltalake(str(destino), parte, mode="append", partition_by=["_mes_archivo"])
        registros.append({"archivo": csv.name, "filas": df.num_rows, "lotes": len(lotes),
                          "segundos": round(time.time() - t0, 1)})
        print(f"bronze <- {csv.name}: {df.num_rows:,} filas en {len(lotes)} lotes")
    DeltaTable(str(destino)).create_checkpoint()
    return pd.DataFrame(registros)


def compactar(capa: str, nombre: str, tamano_objetivo_mb: int = 128) -> pd.DataFrame:
    """OPTIMIZE (bin-packing): consolida archivos pequeños. Devuelve antes/después."""
    antes = info_tabla(capa, nombre)
    t0 = time.time()
    metricas = delta(capa, nombre).optimize.compact(target_size=tamano_objetivo_mb * 1024 * 1024)
    despues = info_tabla(capa, nombre)
    antes["momento"], despues["momento"] = "antes de OPTIMIZE", "después de OPTIMIZE"
    despues["segundos_optimize"] = round(time.time() - t0, 1)
    despues["archivos_eliminados_del_snapshot"] = metricas.get("numFilesRemoved")
    despues["archivos_agregados"] = metricas.get("numFilesAdded")
    return pd.DataFrame([antes, despues])


# ----------------------------------------------------------------------------
# SILVER: tipado, deduplicación, reglas de calidad (marcar, no borrar)
# ----------------------------------------------------------------------------

FERIADOS_2025 = [
    "2025-01-01", "2025-01-20", "2025-02-17", "2025-04-16", "2025-05-26", "2025-06-19",
    "2025-07-04", "2025-09-01", "2025-10-13", "2025-11-11", "2025-11-27", "2025-12-25",
]

REGLAS_CALIDAD = pd.DataFrame([
    # id, regla, tratamiento, destino, responsable (rol)
    ("R1", "ride_id único (sin duplicados)", "Se conserva la primera ocurrencia; las copias van a cuarentena", "cuarentena", "Steward de Viajes"),
    ("R2", "Fechas válidas y fin >= inicio", "Filas con fecha ilegible o fin < inicio van a cuarentena", "cuarentena", "Steward de Viajes"),
    ("R3", "tipo_usuario ∈ {member, casual} y tipo_vehiculo conocido", "Valores fuera de dominio van a cuarentena", "cuarentena", "Steward de Clientes"),
    ("R4", "Viaje sin estación de destino (bici eléctrica dejada en vía pública)", "Se conserva, se marca es_sin_estacion_destino y se asigna zona por coordenadas", "silver (marcado)", "Steward de Estaciones"),
    ("R5", "Viaje sin coordenadas de destino (bici no devuelta / perdida)", "Se conserva, se marca es_destino_desconocido; se excluye de distancia", "silver (marcado)", "Steward de Viajes"),
    ("R6", "Duración entre 1 min y 24 h", "< 1 min = falso inicio; > 24 h = duración extrema; ambos marcados y excluidos de métricas de demanda", "silver (marcado)", "Steward de Viajes"),
    ("R7", "Coordenadas dentro del área de servicio", "Se marca es_coord_fuera_area; se excluye de análisis espacial", "silver (marcado)", "Steward de Estaciones"),
], columns=["id", "regla", "tratamiento", "destino", "responsable"])


def _sql_silver(bb: dict, dmin: int, dmax_h: int) -> str:
    feriados = ", ".join(f"DATE '{d}'" for d in FERIADOS_2025)
    hav = ("2 * 6371 * asin(sqrt(pow(sin(radians(lat_destino - lat_origen) / 2), 2) + "
           "cos(radians(lat_origen)) * cos(radians(lat_destino)) * "
           "pow(sin(radians(lng_destino - lng_origen) / 2), 2)))")
    return f"""
    WITH tipado AS (
        SELECT *,
            try_cast(started_at AS TIMESTAMP) AS inicio,
            try_cast(ended_at   AS TIMESTAMP) AS fin,
            try_cast(start_lat AS DOUBLE) AS lat_origen,
            try_cast(start_lng AS DOUBLE) AS lng_origen,
            try_cast(end_lat   AS DOUBLE) AS lat_destino,
            try_cast(end_lng   AS DOUBLE) AS lng_destino,
            row_number() OVER (PARTITION BY ride_id ORDER BY _fecha_ingesta, _archivo_origen) AS _n
        FROM bronze
    ), clasificado AS (
        SELECT *,
            CASE
                WHEN ride_id IS NULL THEN 'R1 ride_id nulo'
                WHEN _n > 1 THEN 'R1 duplicado'
                WHEN inicio IS NULL OR fin IS NULL THEN 'R2 fecha ilegible'
                WHEN fin < inicio THEN 'R2 fin anterior al inicio'
                WHEN member_casual NOT IN ('member', 'casual') OR member_casual IS NULL THEN 'R3 tipo_usuario fuera de dominio'
                WHEN rideable_type NOT IN ('classic_bike', 'electric_bike', 'docked_bike') OR rideable_type IS NULL THEN 'R3 tipo_vehiculo fuera de dominio'
                ELSE NULL END AS motivo_cuarentena
        FROM tipado
    )
    SELECT * EXCLUDE (_n) FROM clasificado
    """, f"""
    SELECT
        ride_id,
        CASE rideable_type WHEN 'electric_bike' THEN 'electrica' ELSE 'clasica' END AS tipo_vehiculo,
        CASE member_casual WHEN 'member' THEN 'miembro' ELSE 'casual' END AS tipo_usuario,
        inicio, fin,
        nullif(trim(start_station_id), '') AS estacion_origen_id,
        nullif(trim(start_station_name), '') AS estacion_origen_nombre,
        nullif(trim(end_station_id), '') AS estacion_destino_id,
        nullif(trim(end_station_name), '') AS estacion_destino_nombre,
        lat_origen, lng_origen, lat_destino, lng_destino,
        date_diff('millisecond', inicio, fin) / 60000.0 AS duracion_min,
        CASE WHEN lat_destino IS NULL OR lat_destino = 0 THEN NULL ELSE {hav} END AS distancia_km,
        coalesce(start_station_id = end_station_id, false) AS es_ida_vuelta,
        strftime(inicio, '%Y%m') AS mes,
        CAST(inicio AS DATE) AS fecha,
        hour(inicio) AS hora,
        isodow(inicio) AS dia_semana,
        isodow(inicio) >= 6 AS es_fin_de_semana,
        CAST(inicio AS DATE) IN ({feriados}) AS es_feriado,
        -- banderas de calidad (R4-R7): se marca, no se borra
        nullif(trim(start_station_id), '') IS NULL AS es_sin_estacion_origen,
        (nullif(trim(end_station_id), '') IS NULL AND lat_destino IS NOT NULL AND lat_destino <> 0) AS es_sin_estacion_destino,
        (lat_destino IS NULL OR lat_destino = 0) AS es_destino_desconocido,
        date_diff('second', inicio, fin) < {dmin} AS es_falso_inicio,
        date_diff('second', inicio, fin) > {dmax_h * 3600} AS es_duracion_extrema,
        NOT (lat_origen BETWEEN {bb['lat_min']} AND {bb['lat_max']} AND lng_origen BETWEEN {bb['lng_min']} AND {bb['lng_max']}
             AND (lat_destino IS NULL OR lat_destino = 0 OR
                  (lat_destino BETWEEN {bb['lat_min']} AND {bb['lat_max']} AND lng_destino BETWEEN {bb['lng_min']} AND {bb['lng_max']})))
            AS es_coord_fuera_area,
        _archivo_origen, _fecha_ingesta
    FROM clasificado_t WHERE motivo_cuarentena IS NULL
    """


def construir_silver() -> dict:
    """Construye silver.viajes y silver.cuarentena desde bronze.viajes. Devuelve conteos."""
    q = CFG["calidad"]
    sql_clas, sql_silver = _sql_silver(q["bbox"], q["duracion_min_seg"], q["duracion_max_horas"])
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = false")
    a_duckdb(con, "bronze", "bronze", "viajes")
    con.execute(f"CREATE TEMP TABLE clasificado_t AS {sql_clas}")
    silver = con.sql(sql_silver).to_arrow_table()
    cuarentena = con.sql(
        "SELECT ride_id, rideable_type, started_at, ended_at, start_station_name, start_station_id, "
        "end_station_name, end_station_id, start_lat, start_lng, end_lat, end_lng, member_casual, "
        "_archivo_origen, _fecha_ingesta, motivo_cuarentena FROM clasificado_t WHERE motivo_cuarentena IS NOT NULL"
    ).to_arrow_table()
    for nombre, t, part in [("viajes", silver, ["mes"]), ("cuarentena", cuarentena, None)]:
        p = Path(tabla("silver", nombre))
        if p.exists():
            shutil.rmtree(p)
        write_deltalake(str(p), t, mode="overwrite", partition_by=part)
    n_bronze = con.sql("SELECT count(*) FROM bronze").fetchall()[0][0]
    return {"filas_bronze": n_bronze, "filas_silver": silver.num_rows, "filas_cuarentena": cuarentena.num_rows}


def reporte_calidad() -> pd.DataFrame:
    """Filas afectadas por cada regla (sobre bronze), con su tratamiento y responsable."""
    con = duckdb.connect()
    a_duckdb(con, "s", "silver", "viajes")
    a_duckdb(con, "c", "silver", "cuarentena")
    a_duckdb(con, "b", "bronze", "viajes")
    total = con.sql("SELECT count(*) FROM b").fetchall()[0][0]
    cuar = con.sql("SELECT left(motivo_cuarentena, 2) r, count(*) n FROM c GROUP BY 1").df()
    marc = con.sql("""SELECT sum(es_sin_estacion_destino::INT) R4, sum(es_destino_desconocido::INT) R5,
                                 sum((es_falso_inicio OR es_duracion_extrema)::INT) R6, sum(es_coord_fuera_area::INT) R7
                          FROM s""").df().T.reset_index()
    marc.columns = ["r", "n"]
    conteo = pd.concat([cuar, marc]).groupby("r")["n"].sum()
    rep = REGLAS_CALIDAD.copy()
    rep["filas_afectadas"] = rep["id"].map(conteo).fillna(0).astype(int)
    rep["pct_sobre_bronze"] = (100 * rep["filas_afectadas"] / total).round(3)
    return rep
