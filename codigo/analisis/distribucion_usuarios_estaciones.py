"""Distribución de viajes de miembros y casuales por estación, zona y tipo de estación (2025).

La fuente trae en cada viaje la columna member_casual ("member" | "casual"). No hay ID de persona:
se cuentan VIAJES de cada tipo de cliente, por estación de origen.

Salidas: reportes/registros/distribucion_usuarios_*.csv y figuras en reportes/01_hito1_segmentacion/figuras.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bicis import lakehouse as lh  # noqa: E402
from bicis.config import ruta  # noqa: E402
from bicis.viz import CATEG, RUIDO, guardar  # noqa: E402

REG, FIG = ruta("registros"), ruta("figuras_h1")
MIN_SALIDAS = 1000  # estaciones con poca demanda dan porcentajes inestables

con = duckdb.connect()
lh.a_duckdb(con, "s", "silver", "viajes")
lh.a_duckdb(con, "z", "silver", "estaciones_zonas")
lh.a_duckdb(con, "t", "silver", "estaciones_tipo")
con.sql("""CREATE VIEW v AS SELECT * FROM s WHERE inicio >= TIMESTAMP '2025-01-01' AND estacion_origen_id IS NOT NULL""")

total = con.sql("""SELECT count(*) AS viajes, sum((tipo_usuario='miembro')::INT) AS miembro, sum((tipo_usuario='casual')::INT) AS casual
                   FROM s WHERE inicio >= TIMESTAMP '2025-01-01'""").df().iloc[0]

est = con.sql(f"""
    SELECT v.estacion_origen_id AS estacion_id, any_value(z.nombre) AS estacion, any_value(z.zona_nombre) AS zona,
           any_value(t.tipo_estacion) AS tipo_estacion, any_value(z.lat) AS lat, any_value(z.lng) AS lng,
           count(*) AS salidas, sum((tipo_usuario='miembro')::INT) AS salidas_miembro,
           sum((tipo_usuario='casual')::INT) AS salidas_casual,
           100.0 * avg((tipo_usuario='casual')::INT) AS pct_casual
    FROM v JOIN z ON v.estacion_origen_id = z.estacion_id LEFT JOIN t ON v.estacion_origen_id = t.estacion_id
    GROUP BY 1 HAVING count(*) >= {MIN_SALIDAS}""").df()
est["pct_miembro"] = 100 - est.pct_casual
est.round(2).sort_values("salidas", ascending=False).to_csv(REG / "distribucion_usuarios_estaciones.csv", index=False)

zonas = con.sql("""
    SELECT z.zona_nombre AS zona, count(*) AS salidas, 100.0 * avg((tipo_usuario='casual')::INT) AS pct_casual
    FROM v JOIN z ON v.estacion_origen_id = z.estacion_id GROUP BY 1 ORDER BY salidas DESC""").df()
zonas.round(2).to_csv(REG / "distribucion_usuarios_zonas.csv", index=False)
tipos = con.sql("""
    SELECT t.tipo_estacion, count(*) AS salidas, 100.0 * avg((tipo_usuario='casual')::INT) AS pct_casual
    FROM v JOIN t ON v.estacion_origen_id = t.estacion_id GROUP BY 1 ORDER BY pct_casual DESC""").df()
tipos.round(2).to_csv(REG / "distribucion_usuarios_tipos_estacion.csv", index=False)

# Demanda vs. mezcla: ¿las estaciones con más salidas son de miembros?
est["decil_demanda"] = (est.salidas.rank(pct=True) * 10).clip(upper=9.999).astype(int) + 1
por_decil = est.groupby("decil_demanda").apply(lambda g: 100 * g.salidas_casual.sum() / g.salidas.sum()).rename("pct_casual")
top20 = est.nlargest(20, "salidas")
resumen = {
    "viajes": int(total.viajes), "pct_miembro": 100 * total.miembro / total.viajes, "pct_casual": 100 * total.casual / total.viajes,
    "estaciones": int(len(est)), "min_salidas": MIN_SALIDAS,
    "mediana_pct_casual_estacion": float(est.pct_casual.median()),
    "p10_pct_casual": float(est.pct_casual.quantile(0.1)), "p90_pct_casual": float(est.pct_casual.quantile(0.9)),
    "estaciones_mayoria_casual": int((est.pct_casual > 50).sum()),
    "pct_casual_top20_demanda": float(100 * top20.salidas_casual.sum() / top20.salidas.sum()),
    "corr_salidas_pct_casual": float(np.corrcoef(np.log(est.salidas), est.pct_casual)[0, 1]),
    "pct_casual_por_decil": {int(k): round(float(v), 1) for k, v in por_decil.items()},
    "top_casual": est.nlargest(5, "pct_casual")[["estacion", "zona", "salidas", "pct_casual"]].round(1).to_dict("records"),
    "top_miembro": est[est.salidas >= 10000].nsmallest(5, "pct_casual")[["estacion", "zona", "salidas", "pct_casual"]].round(1).to_dict("records"),
    "top_demanda": top20.head(5)[["estacion", "zona", "salidas", "pct_casual"]].round(1).to_dict("records"),
    "zonas": zonas.head(10).round(1).to_dict("records"),
    "tipos": tipos.round(1).to_dict("records"),
    "puntos": est[["salidas", "pct_casual"]].round(2).to_dict("records"),
}
(REG / "distribucion_usuarios_resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")

# Mapa: % de viajes casuales por estación (tamaño = salidas). Escala secuencial de un solo tono (naranja).
from matplotlib.colors import LinearSegmentedColormap
cmap = LinearSegmentedColormap.from_list("casual", ["#e7ecef", "#f6c3a4", "#eb6834", "#a63b12"])
fig, ax = plt.subplots(figsize=(8, 7.2))
e = est.sort_values("pct_casual")
sc = ax.scatter(e.lng, e.lat, c=e.pct_casual, s=np.sqrt(e.salidas) / 3.2, cmap=cmap, vmin=0, vmax=80,
                edgecolor="white", linewidth=0.3)
ax.set_xlim(-77.20, -76.92); ax.set_ylim(38.80, 38.99)
ax.set_aspect(1 / np.cos(np.radians(38.9))); ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
for sp in ax.spines.values():
    sp.set_visible(False)
cb = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.01)
cb.set_label("% de viajes hechos por casuales", fontsize=11)
mon = e[e.estacion.str.contains("Lincoln Memorial|Jefferson Memorial")]
ax.annotate("Monumentos del National Mall:\n75–80 % de viajes casuales", (mon.lng.mean(), mon.lat.mean()), xytext=(-77.19, 38.82),
            fontsize=10, color="#0b0b0b", arrowprops=dict(arrowstyle="-", color="#52514e", lw=0.8))
centro = e[e.zona == "Centro DC"]
ax.annotate("Centro: estaciones más grandes,\n≈ 25 % casuales", (centro.lng.median(), centro.lat.median() + 0.012), xytext=(-77.02, 38.975),
            fontsize=10, color="#0b0b0b", arrowprops=dict(arrowstyle="-", color="#52514e", lw=0.8))
ax.set_title("Cada punto es una estación: tamaño = salidas en 2025, color = % casual", fontsize=11)
guardar(fig, FIG, "h1_mapa_pct_casual_estaciones")
plt.close(fig)
print(json.dumps({k: v for k, v in resumen.items() if k not in ("puntos",)}, ensure_ascii=False, indent=1)[:2500])
