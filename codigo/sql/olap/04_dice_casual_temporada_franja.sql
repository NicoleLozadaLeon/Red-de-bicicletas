SELECT t.tipo_dia, t.franja,
       SUM(f.viajes) AS viajes_casual,
       ROUND(AVG(f.duracion_min), 1) AS duracion_media_min
FROM fact_viajes f
JOIN dim_tiempo t ON f.sk_tiempo_inicio = t.sk_tiempo
JOIN dim_usuario u ON f.sk_usuario = u.sk_usuario
JOIN dim_estacion_origen o ON f.sk_estacion_origen = o.sk_estacion_origen
WHERE u.tipo_usuario = 'casual'                                  -- dimensión usuario
  AND t.temporada IN ('primavera', 'verano')                     -- dimensión tiempo (temporada)
  AND (o.zona_origen = 'Centro DC' OR o.zona_origen LIKE '%Mall%')  -- dimensión estación (zona)
GROUP BY CUBE (t.tipo_dia, t.franja)
ORDER BY t.tipo_dia NULLS LAST, viajes_casual DESC
