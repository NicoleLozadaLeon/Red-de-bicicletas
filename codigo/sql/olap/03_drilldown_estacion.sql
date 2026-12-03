SELECT o.estacion_origen, o.zona_origen, o.tipo_estacion_origen,
       SUM(f.viajes) AS viajes_casual,
       ROUND(AVG(f.duracion_min), 1) AS duracion_media_min
FROM fact_viajes f
JOIN dim_usuario u ON f.sk_usuario = u.sk_usuario
JOIN dim_estacion_origen o ON f.sk_estacion_origen = o.sk_estacion_origen
WHERE u.tipo_usuario = 'casual'
  AND (o.zona_origen = 'Centro DC' OR o.zona_origen LIKE '%Mall%')  -- DRILL-DOWN dentro de las zonas líderes
GROUP BY o.estacion_origen, o.zona_origen, o.tipo_estacion_origen
ORDER BY viajes_casual DESC
LIMIT 15
