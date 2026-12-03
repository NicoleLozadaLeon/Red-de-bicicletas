SELECT s.segmento_nombre, SUM(f.viajes) AS viajes_casual, ROUND(AVG(f.duracion_min), 1) AS duracion_media_min
FROM fact_viajes f
JOIN dim_tiempo t ON f.sk_tiempo_inicio = t.sk_tiempo
JOIN dim_usuario u ON f.sk_usuario = u.sk_usuario
JOIN dim_segmento s ON f.sk_segmento = s.sk_segmento
JOIN dim_estacion_origen o ON f.sk_estacion_origen = o.sk_estacion_origen
WHERE u.tipo_usuario = 'casual' AND t.temporada IN ('primavera', 'verano')
  AND (o.zona_origen = 'Centro DC' OR o.zona_origen LIKE '%Mall%')
GROUP BY s.segmento_nombre ORDER BY viajes_casual DESC
