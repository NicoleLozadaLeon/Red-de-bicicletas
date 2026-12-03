"""Vista "En vivo" del panel: lee los micro-lotes que el ingestor GBFS escribe en bronze (Delta) cada minuto.

Flujo demostrado:  feed GBFS → p10_streaming_gbfs.py (cada 60 s) → bronze.gbfs_* (Delta, append) → esta vista.
"""
from __future__ import annotations

import datetime as dt
import json

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from bicis import lakehouse as lh
from bicis.config import ruta

AZUL, NARANJA, ROJO, GRIS = "#2a78d6", "#eb6834", "#e34948", "#a8a7a2"


@st.cache_data
def info_estaciones() -> pd.DataFrame:
    js = json.loads((ruta("raw_zip").parent / "gbfs" / "station_information.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(js["data"]["stations"])[["station_id", "short_name", "name", "capacity", "lat", "lon"]]
    return df


@st.cache_data
def demanda_historica() -> pd.DataFrame:
    c = duckdb.connect()
    lh.a_duckdb(c, "agg", "gold", "agg_estacion_mes")
    lh.a_duckdb(c, "d", "gold", "dim_estacion")
    return c.sql("""SELECT d.estacion_id AS short_name, d.zona_nombre, sum(a.salidas) AS salidas_2025
                    FROM agg a JOIN d USING (sk_estacion) WHERE d.tipo_miembro = 'estación' GROUP BY 1, 2""").df()


def leer_bronze():
    """Lee el snapshot vigente de las tablas Delta del streaming (cada llamada ve los lotes nuevos)."""
    c = duckdb.connect()
    lh.a_duckdb(c, "st", "bronze", "gbfs_estado_estaciones")
    lh.a_duckdb(c, "bl", "bronze", "gbfs_bicis_libres")
    lotes = c.sql("""SELECT _lote, any_value(_ingesta_utc) AS ingesta_utc, any_value(_last_updated_feed) AS feed_ts,
                            sum(num_bikes_available) FILTER (WHERE is_renting = 1) AS bicis_en_estaciones,
                            count(*) FILTER (WHERE is_renting = 1 AND num_bikes_available = 0) AS estaciones_vacias
                     FROM st GROUP BY 1 ORDER BY 1""").df()
    libres = c.sql("SELECT _lote, count(*) FILTER (WHERE is_disabled = 0) AS bicis_libres FROM bl GROUP BY 1").df()
    lotes = lotes.merge(libres, on="_lote", how="left")
    ult = lotes._lote.max()
    estado = c.sql(f"SELECT * FROM st WHERE _lote = '{ult}'").df()
    bicis = c.sql(f"SELECT lat, lon, current_range_meters FROM bl WHERE _lote = (SELECT max(_lote) FROM bl) AND is_disabled = 0").df()
    version = lh.delta("bronze", "gbfs_estado_estaciones").version()
    return lotes, estado, bicis, version


def mostrar():
    st.title("🔴 En vivo · Capital Bikeshare ahora mismo")
    st.caption("Fuente en tiempo real (GBFS) → ingestor en micro-lotes cada 60 s → bronze Delta → esta vista. "
               "Se actualiza sola cada 60 segundos.")

    @st.fragment(run_every="60s")
    def bloque():
        try:
            lotes, estado, bicis, version = leer_bronze()
        except Exception as e:  # aún no hay lotes
            st.warning(f"Todavía no hay micro-lotes en bronze ({e}). Inicie el ingestor: codigo\\iniciar_demo.ps1")
            return
        info = info_estaciones()
        e = estado.merge(info, on="station_id", how="left").merge(demanda_historica(), on="short_name", how="left")
        activas = e[(e.is_installed == 1) & (e.is_renting == 1)]
        vacias = activas[activas.num_bikes_available == 0]
        llenas = activas[(activas.num_docks_available == 0) & (activas.is_returning == 1)]
        ult = lotes.iloc[-1]
        ahora = dt.datetime.now(dt.timezone.utc)
        antig = int(ahora.timestamp() - ult.feed_ts)
        hoy = lotes[lotes._lote.str[:8] == ahora.strftime("%Y%m%d")]

        prev = None
        if len(lotes) > 1:
            t_ult = pd.to_datetime(ult._lote, format="%Y%m%dT%H%M%S")
            t_prev = pd.to_datetime(lotes.iloc[-2]._lote, format="%Y%m%dT%H%M%S")
            prev = lotes.iloc[-2] if (t_ult - t_prev) <= pd.Timedelta(minutes=5) else None  # solo compara lotes recientes
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Estaciones activas", f"{len(activas):,}".replace(",", "."))
        c2.metric("Bicis disponibles en estaciones", f"{int(activas.num_bikes_available.sum()):,}".replace(",", "."),
                  delta=(int(ult.bicis_en_estaciones - prev.bicis_en_estaciones) if prev is not None else None))
        c3.metric("Estaciones vacías ahora", len(vacias),
                  delta=(int(ult.estaciones_vacias - prev.estaciones_vacias) if prev is not None else None),
                  delta_color="inverse")
        c4.metric("Bicis eléctricas fuera de estación (GPS)", f"{len(bicis):,}".replace(",", "."))
        c5.metric("Antigüedad del dato", f"{antig} s")
        st.caption(f"Último micro-lote: {ult._lote} UTC · lotes ingeridos hoy: {len(hoy)} · "
                   f"versión Delta de bronze.gbfs_estado_estaciones: {version} · leído {dt.datetime.now():%H:%M:%S}")

        izq, der = st.columns([1.3, 1])
        with izq:
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=activas.lon, y=activas.lat, mode="markers", name="estación",
                                     marker=dict(size=4, color=GRIS), hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=bicis.lon, y=bicis.lat, mode="markers", name="bici eléctrica fuera de estación (GPS)",
                                     marker=dict(size=4, color=AZUL, opacity=0.6), hoverinfo="skip"))
            fig.add_trace(go.Scatter(x=vacias.lon, y=vacias.lat, mode="markers", name="estación vacía", text=vacias.name,
                                     marker=dict(size=10, color=ROJO, symbol="x")))
            fig.add_trace(go.Scatter(x=llenas.lon, y=llenas.lat, mode="markers", name="estación llena", text=llenas.name,
                                     marker=dict(size=9, color=NARANJA, symbol="square")))
            fig.update_xaxes(visible=False, range=[-77.22, -76.88])
            fig.update_yaxes(visible=False, range=[38.80, 39.00], scaleanchor="x", scaleratio=1.29)
            fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0),
                              legend=dict(orientation="h", y=-0.02), plot_bgcolor="white")
            st.plotly_chart(fig, use_container_width=True)
        with der:
            st.markdown("**Alerta de rebalanceo:** estaciones vacías ahora, ordenadas por su demanda en 2025")
            alerta = vacias.sort_values("salidas_2025", ascending=False)[["name", "zona_nombre", "salidas_2025", "capacity"]]
            alerta.columns = ["estación", "zona", "salidas 2025", "capacidad"]
            st.dataframe(alerta.head(10), hide_index=True, use_container_width=True)
            if len(lotes) > 1:
                serie = lotes.tail(120).copy()
                serie["hora"] = pd.to_datetime(serie._lote, format="%Y%m%dT%H%M%S", utc=True).dt.tz_convert("America/New_York")
                fig2 = px.line(serie, x="hora", y="estaciones_vacias", markers=True, height=220,
                               labels={"hora": "hora de Washington", "estaciones_vacias": "estaciones vacías"})
                fig2.update_traces(line_color=ROJO)
                fig2.update_layout(margin=dict(l=0, r=0, t=30, b=0), title="Estaciones vacías por micro-lote ingerido")
                st.plotly_chart(fig2, use_container_width=True)

    bloque()
