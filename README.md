# Inteligencia de movilidad para bicicletas compartidas

Proyecto integrador con datos públicos reales de **Capital Bikeshare (Washington D. C.)**: todos los viajes de **2025 (6.662.647)**
y el feed en tiempo real **GBFS**.

| Hito | Pregunta de negocio | Dónde verlo |
|---|---|---|
| 1. Segmentación | ¿Qué tipos de usuarios y qué zonas de la ciudad tienen comportamientos distintos? | Cuadernos 02–07 · `codigo/analisis/` |
| 2. Almacenamiento analítico | ¿Cómo consume la gerencia estos segmentos y datos de forma confiable? | Cuadernos 01, 08, 09 · `codigo/sql/olap/` · `codigo/panel/` |
| 3. Arquitectura y gobierno | ¿Cómo se convierte esto en una plataforma que la empresa pueda sostener? | Cuadernos 10, 11 · informe (sección 4) |

**Documentación:** [`docs/Informe_Final_Movilidad_Bicicletas.docx`](docs/Informe_Final_Movilidad_Bicicletas.docx) y
[`docs/Presentacion_Final.pptx`](docs/Presentacion_Final.pptx).

Los cuadernos de `codigo/notebooks/` están **ejecutados**: GitHub muestra su código, tablas y gráficos sin instalar nada.

## Contenido

| Cuaderno | Qué hace |
|---|---|
| 01 Lakehouse medallion | Bronze (copia fiel) → silver (7 reglas de calidad) en Delta Lake; OPTIMIZE y RESTORE |
| 02 Exploración | Perfil de la demanda y maestro de estaciones |
| 03 Clustering espacial | DBSCAN y OPTICS frente a K-Means: zonas, ruido y sensibilidad |
| 04 Spark MLlib | Bisecting K-Means y GMM sobre los 6,5 M de viajes; elección de k y escalado |
| 05 ACM | Perfiles de viaje, validados con los datos completos |
| 06 AFM | Tipos de estación con tres grupos de variables y coeficientes RV |
| 07 Segmentos y acciones | Nombre, acción e impacto estimado de cada segmento |
| 08 Modelo dimensional | Estrella (`fact_viajes` + 4 dimensiones) con SCD tipo 2 |
| 09 OLAP | Roll-up, drill-down, slice y dice para una pregunta de negocio |
| 10 Streaming GBFS | Ingesta en micro-lotes del feed en tiempo real |
| 11 Gobierno de datos | Catálogo, linaje, responsables y reglas de calidad |

```
codigo/
├── config/      configuración (rutas, periodo, semilla 42, reglas)
├── src/bicis/   módulos: lakehouse, ACM/AFM, segmentos, indicadores, Spark
├── pipelines/   descarga de viajes (batch) e ingesta GBFS (tiempo real)
├── notebooks/   11 cuadernos ejecutados
├── analisis/    distribución de miembros y casuales por estación
├── sql/olap/    consultas OLAP
├── panel/       panel Streamlit (gerencial + vista en vivo)
├── tests/       pruebas de conciliación del panel
└── entorno/     requirements.txt (versiones fijas) y setup.ps1
```

## Cómo reproducir (Windows, PowerShell)

```powershell
powershell -ExecutionPolicy Bypass -File codigo\entorno\setup.ps1   # Python 3.12, Java 17 portátil y librerías
.\codigo\run_all.ps1                                                 # descarga los datos y ejecuta todo (~1–2 h por Spark)
powershell -ExecutionPolicy Bypass -File codigo\iniciar_demo.ps1     # panel en http://localhost:8501 (+ ingesta en vivo)
```

Los datos no se incluyen en el repositorio (≈ 4 GB con el lakehouse): `p01_descarga.py` los obtiene de
https://s3.amazonaws.com/capitalbikeshare-data y verifica cada archivo con SHA-256.

## Fuente de datos

Datos de viajes: [Capital Bikeshare System Data](https://capitalbikeshare.com/system-data), usados según su
[licencia de datos](https://capitalbikeshare.com/data-license-agreement). Feed en tiempo real: GBFS público de Capital Bikeshare.
