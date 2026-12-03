SELECT t.anio, t.trimestre, t.mes,
       SUM(f.viajes) AS viajes,
       SUM(CASE WHEN u.tipo_usuario = 'casual' THEN f.viajes END) AS viajes_casual,
       ROUND(100 * SUM(CASE WHEN u.tipo_usuario = 'casual' THEN f.viajes END) / SUM(f.viajes), 1) AS pct_casual
FROM fact_viajes f
JOIN dim_tiempo t ON f.sk_tiempo_inicio = t.sk_tiempo
JOIN dim_usuario u ON f.sk_usuario = u.sk_usuario
WHERE t.anio = 2025
GROUP BY ROLLUP (t.anio, t.trimestre, t.mes)
ORDER BY t.anio, t.trimestre NULLS LAST, t.mes NULLS LAST
