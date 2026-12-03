# Ejecuta el proyecto completo de punta a punta y deja registro en reportes\registros\ejecuciones.
# Uso (desde la raíz del proyecto):   .\codigo\run_all.ps1
#   -SinStreaming  omite la ingesta en vivo del feed GBFS (requiere internet, ~5 min)
param([switch]$SinStreaming)
$ErrorActionPreference = "Continue"  # un cuaderno con error detiene el proceso (ejecutar_cuaderno.ps1)
$raiz = Split-Path $PSScriptRoot -Parent
Set-Location $raiz
$py = Join-Path $raiz ".venv\Scripts\python.exe"
$dirLog = Join-Path $raiz "reportes\registros\ejecuciones"
New-Item -ItemType Directory -Force $dirLog | Out-Null
$log = Join-Path $dirLog "run_all_$(Get-Date -Format yyyyMMdd_HHmm).log"
function Paso($texto) { $m = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $texto; Write-Host $m; Add-Content $log $m }

Paso "0. Entorno"
& $py codigo\entorno\registrar_entorno.py | Out-Null
Paso "1. Descarga de la fuente batch (idempotente, con SHA-256)"
& $py codigo\pipelines\p01_descarga.py | Add-Content $log
$cuadernos = @("01_lakehouse_medallion", "02_exploracion_estaciones", "03_clustering_espacial", "04_spark_mllib_segmentos",
               "05_acm_perfiles", "06_afm_estaciones", "07_segmentos_acciones", "08_gold_modelo_dimensional",
               "09_olap", "11_gobierno_datos")
if (-not $SinStreaming) { $cuadernos += "10_streaming_gbfs" }
foreach ($c in $cuadernos) {
    Paso "Cuaderno $c"
    & (Join-Path $PSScriptRoot "ejecutar_cuaderno.ps1") $c -TimeoutSeg 21600 | Select-Object -Last 1 | Add-Content $log
}
Paso "Distribución de miembros y casuales por estación"
& $py codigo\analisis\distribucion_usuarios_estaciones.py | Out-Null
Paso "Pruebas de conciliación del panel"
& $py -m pytest codigo\tests -q 2>&1 | Add-Content $log
Paso "Fin. Registro: $log"
