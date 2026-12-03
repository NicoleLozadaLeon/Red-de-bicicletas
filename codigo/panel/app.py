"""Panel gerencial de movilidad (Streamlit).

Ejecutar desde la raíz del proyecto:
    .venv\\Scripts\\python.exe -m streamlit run codigo\\panel\\app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
import plotly.express as px
import streamlit as st

from bicis import indicadores as ind

AZUL, NARANJA, GRIS = "#2a78d6", "#eb6834", "#a8a7a2"
st.set_page_config(page_title="Panel de movilidad", page_icon="🚲", layout="wide")
st.markdown("""
<style>
.kpi {border:1px solid #e4e3df; border-radius:10px; padding:12px 14px; background:#fcfcfb; height:100%;}
.kpi .n {font-size:0.85rem; color:#52514e; font-weight:600; margin-bottom:2px;}
.kpi .v {font-size:1.7rem; font-weight:700; color:#0b0b0b; line-height:1.2;}
.kpi .v.texto {font-size:1.05rem;}
.kpi .d {font-size:0.74rem; color:#52514e; margin-top:6px;}
.kpi .f {font-size:0.68rem; color:#7a7974; margin-top:6px; border-top:1px dashed #e4e3df; padding-top:4px;}
</style>""", unsafe_allow_html=True)


vista = st.sidebar.radio("Vista", ["Panel gerencial 2025", "🔴 En vivo (tiempo real)"])
if vista.startswith("🔴"):
    from en_vivo import mostrar
    mostrar()
    st.stop()


@st.cache_resource
def con():
    return ind.conexion()


@st.cache_data
def opciones():
    c = con()
    meses = c.sql("SELECT DISTINCT anio_mes FROM v WHERE fecha >= DATE '2025-01-01' ORDER BY 1").df().anio_mes.tolist()
    zonas = c.sql("SELECT zona_origen, sum(viajes) n FROM v GROUP BY 1 ORDER BY n DESC").df().zona_origen.tolist()
    segs = c.sql("SELECT segmento_nombre, sum(viajes) n FROM v GROUP BY 1 ORDER BY n DESC").df().segmento_nombre.tolist()
    return meses, zonas, segs


@st.cache_data
def actualizacion():
    return ind.fechas_actualizacion()


meses, zonas, segs = opciones()
act = actualizacion()
ultima = act.actualizado.max()

# ---------------------------------------------------------------- Filtros
st.sidebar.header("Filtros")
rango = st.sidebar.select_slider("Periodo (tiempo)", options=meses, value=(meses[0], meses[-1]))
f_zonas = st.sidebar.multiselect("Zona de origen", zonas, placeholder="Todas las zonas")
f_segs = st.sidebar.multiselect("Segmento de viaje", segs, placeholder="Todos los segmentos")
f_usu = st.sidebar.multiselect("Tipo de cliente", ["miembro", "casual"], placeholder="Todos")
filtros = dict(meses=rango, zonas=f_zonas or None, segmentos=f_segs or None, tipos_usuario=f_usu or None)
st.sidebar.caption("Las cifras salen del modelo estrella gold (Delta Lake) y se recalculan con cada filtro.")

# ---------------------------------------------------------------- Encabezado
st.title("🚲 Movilidad en bicicleta compartida · Washington D. C.")
st.caption(f"Fuente: Capital Bikeshare (datos públicos 2025, 6,66 M viajes) → lakehouse bronze/silver/gold · "
           f"**Última actualización de datos: {ultima:%Y-%m-%d %H:%M}** · Periodo: {rango[0]} a {rango[1]}")

k = ind.calcular(con(), **filtros)
cols = st.columns(6)
for col, i in zip(cols, ind.INDICADORES):
    valor = i.formato.format(k[i.codigo]).replace(",", "X").replace(".", ",").replace("X", ".")  # formato español
    tabla_principal = i.fuente.split(" ")[0]
    fecha = act.set_index("tabla").actualizado.get(tabla_principal, ultima)
    col.markdown(f"""<div class="kpi"><div class="n">{i.nombre}</div><div class="v{' texto' if isinstance(k[i.codigo], str) else ''}">{valor}</div>
        <div class="d">{i.definicion}</div>
        <div class="f">Fuente: {i.fuente}<br>Actualizado: {fecha:%Y-%m-%d %H:%M} · Dueño: {i.owner}</div></div>""",
                 unsafe_allow_html=True)

# ---------------------------------------------------------------- Decisiones
st.subheader("1 · Operación: ¿dónde rebalancear?")
bal = ind.balance_estaciones(con(), **filtros)
criticas = bal[bal.desbalanceada].head(10)
c1, c2 = st.columns([1.1, 1])
with c1:
    st.markdown(f"**{int(bal.desbalanceada.sum())} estaciones** se vacían o se llenan de forma sistemática. "
                "Las 10 con mayor desbalance (prioridad para el camión de rebalanceo):")
    st.dataframe(criticas[["estacion", "zona", "salidas", "llegadas", "balance", "diagnostico"]],
                 hide_index=True, use_container_width=True)
with c2:
    b = bal[bal.movimientos >= 500].copy()
    b["estado"] = b.diagnostico
    fig = px.scatter(b, x="lng", y="lat", color="estado", size="movimientos", size_max=14, hover_name="estacion",
                     color_discrete_map={"se vacía (reponer bicis)": NARANJA, "se llena (retirar bicis)": AZUL, "equilibrada": GRIS},
                     height=330)
    fig.update_yaxes(scaleanchor="x", scaleratio=1.29, visible=False)
    fig.update_xaxes(visible=False)
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=-0.05, title=None))
    st.plotly_chart(fig, use_container_width=True)

st.subheader("2 · Comercial: ¿dónde convertir casuales en miembros?")
w = ind.filtro_sql(meses=rango, segmentos=f_segs or None, tipos_usuario=None)
pz = con().sql(f"""SELECT zona_origen AS zona, sum(viajes) AS viajes,
                          100.0 * sum(CASE WHEN tipo_usuario = 'casual' THEN viajes END) / sum(viajes) AS pct_casual
                   FROM v WHERE {w} GROUP BY 1 HAVING sum(viajes) >= 5000 ORDER BY pct_casual DESC LIMIT 12""").df()
prom = k["KPI2"] if not f_usu else None
c3, c4 = st.columns([1, 1])
with c3:
    fig = px.bar(pz.sort_values("pct_casual"), x="pct_casual", y="zona", orientation="h", height=360,
                 labels={"pct_casual": "% de viajes casuales", "zona": ""}, hover_data={"viajes": ":,"})
    fig.update_traces(marker_color=NARANJA)
    if prom:
        fig.add_vline(x=prom, line_dash="dot", line_color=GRIS, annotation_text="promedio de la selección")
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)
with c4:
    tm = con().sql(f"""SELECT anio_mes, tipo_usuario, sum(viajes) AS viajes FROM v
                       WHERE {ind.filtro_sql(**filtros)} GROUP BY ALL ORDER BY 1""").df()
    fig = px.line(tm, x="anio_mes", y="viajes", color="tipo_usuario", markers=True, height=360,
                  color_discrete_map={"miembro": AZUL, "casual": NARANJA}, labels={"anio_mes": "", "viajes": "viajes"})
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=1.08, title=None))
    st.plotly_chart(fig, use_container_width=True)
st.info("**Acción sugerida (prioridad 1):** campaña de conversión casual → miembro de abril a octubre en las zonas "
        "con más casuales (barras de arriba), con piloto A/B por estación para medir la conversión real.")

st.subheader("3 · Segmentos de viaje")
sg = con().sql(f"""SELECT segmento_nombre AS segmento, sum(viajes) AS viajes, median(duracion_min) AS duracion_mediana
                   FROM v WHERE {ind.filtro_sql(**filtros)} GROUP BY 1 ORDER BY viajes DESC""").df()
fig = px.bar(sg, x="viajes", y="segmento", orientation="h", height=300, labels={"segmento": ""},
             hover_data={"duracion_mediana": ":.1f"})
fig.update_traces(marker_color=AZUL)
fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), yaxis=dict(autorange="reversed"))
st.plotly_chart(fig, use_container_width=True)

with st.expander("Diccionario de indicadores, linaje y actualización de las tablas"):
    st.dataframe(pd.DataFrame([vars(i) for i in ind.INDICADORES]).drop(columns="formato"), hide_index=True, use_container_width=True)
    st.markdown("**Linaje (ej. % viajes casuales):** CSV público → `bronze.viajes` (copia fiel) → `silver.viajes` "
                "(tipado, reglas R1–R7) → `gold.fact_viajes` + `gold.dim_usuario` → este panel. "
                "Detalle en `reportes/03_hito3_arquitectura_gobierno/linaje_indicadores.md`.")
    st.dataframe(act, hide_index=True)
