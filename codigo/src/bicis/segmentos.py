"""Reglas de nombres de segmentos (compartidas por el modelado y el modelo dimensional)."""
from __future__ import annotations

import pandas as pd

SQL_PERFIL = """
SELECT seg.segmento_id, count(*) AS viajes,
       avg((s.tipo_usuario = 'casual')::INT) AS pct_casual,
       avg((s.tipo_vehiculo = 'electrica')::INT) AS pct_electrica,
       avg((s.es_fin_de_semana OR s.es_feriado)::INT) AS pct_no_laborable,
       avg(s.es_ida_vuelta::INT) AS pct_ida_vuelta,
       avg(s.es_sin_estacion_destino::INT) AS pct_sin_estacion_destino,
       median(s.duracion_min) AS duracion_mediana_min,
       median(s.distancia_km) AS distancia_mediana_km,
       median(s.hora) AS hora_mediana,
       avg((s.hora BETWEEN 7 AND 9)::INT) AS pct_punta_am,
       avg((s.hora BETWEEN 16 AND 19)::INT) AS pct_punta_pm
FROM {asignacion} seg JOIN {silver} s USING (ride_id)
GROUP BY 1 ORDER BY 1
"""


def nombrar(r) -> str:
    """Nombre simple a partir del perfil (reglas transparentes, revisables por negocio)."""
    if r.pct_ida_vuelta > 0.5:
        return "Paseo circular"
    if r.pct_casual > 0.5:
        return "Turista de fin de semana" if r.pct_no_laborable > 0.5 else "Cliente casual (ocio y visitas)"
    if r.pct_no_laborable > 0.5:
        return "Recado corto de fin de semana" if r.duracion_mediana_min < 10 else "Paseo largo de fin de semana"
    if r.duracion_mediana_min >= 12 or r.distancia_mediana_km >= 2.5:
        return "Trayecto largo mixto (miembros y casuales)" if r.pct_casual >= 0.3 else "Miembro de trayecto largo"
    if abs(r.pct_punta_am - r.pct_punta_pm) < 0.15 or min(r.pct_punta_am, r.pct_punta_pm) > 0.1:
        return "Miembro de trayecto corto (pendular)"
    return "Pendular de mañana" if r.pct_punta_am > r.pct_punta_pm else "Pendular de tarde"


def nombrar_todos(perfil: pd.DataFrame) -> pd.Series:
    nombres = perfil.apply(nombrar, axis=1)
    dups = nombres.duplicated(keep=False)
    def sufijo(r):
        h = r.hora_mediana
        return "nocturno" if h >= 20 or h <= 5 else "tarde" if h >= 15 else "mañana"
    nombres[dups] = [f"{n} ({sufijo(r)})" for n, (_, r) in zip(nombres[dups], perfil[dups].iterrows())]
    # si aún hay duplicados, se numeran
    dups = nombres.duplicated(keep=False)
    nombres[dups] = [f"{n} {i + 1}" for i, n in enumerate(nombres[dups])]
    return nombres
