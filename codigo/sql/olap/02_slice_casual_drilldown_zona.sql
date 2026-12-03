SELECT o.zona_tipo_origen, o.zona_origen,
       SUM(f.viajes) AS viajes_casual,
       ROUND(100 * SUM(f.viajes) / SUM(SUM(f.viajes)) OVER (), 1) AS pct_del_total_casual
FROM fact_viajes f
JOIN dim_usuario u ON f.sk_usuario = u.sk_usuario
JOIN dim_estacion_origen o ON f.sk_estacion_origen = o.sk_estacion_origen
WHERE u.tipo_usuario = 'casual'                       -- SLICE
GROUP BY o.zona_tipo_origen, o.zona_origen            -- DRILL-DOWN nivel zona
ORDER BY viajes_casual DESC
