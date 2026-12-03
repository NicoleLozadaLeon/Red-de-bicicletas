# Arranca la demo en vivo: ingestor GBFS (cada 60 s -> bronze Delta) + panel Streamlit, y abre el navegador.
# Uso (desde la raiz del proyecto):   powershell -ExecutionPolicy Bypass -File codigo\iniciar_demo.ps1
# Detener:                             powershell -ExecutionPolicy Bypass -File codigo\detener_demo.ps1
param([int]$Horas = 8)
$raiz = Split-Path $PSScriptRoot -Parent
Set-Location $raiz
$py = Join-Path $raiz ".venv\Scripts\python.exe"
$logs = Join-Path $raiz "reportes\registros\ejecuciones"
New-Item -ItemType Directory -Force $logs | Out-Null
$env:PYTHONIOENCODING = "utf-8"

# 1) Ingestor en micro-lotes (1 lectura por minuto, respeta el ttl del feed)
$ya = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*p10_streaming_gbfs.py*" }
if (-not $ya) {
    Start-Process -FilePath $py -ArgumentList @("-u", "codigo\pipelines\p10_streaming_gbfs.py", "--ciclos", "$($Horas * 60)", "--intervalo", "60") `
        -WorkingDirectory $raiz -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "demo_ingestor.log") -RedirectStandardError (Join-Path $logs "demo_ingestor.err.log")
    Write-Host "Ingestor GBFS iniciado (log: reportes\registros\ejecuciones\demo_ingestor.log)"
} else { Write-Host "El ingestor GBFS ya estaba corriendo" }

# 2) Panel
$ya = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*streamlit*app.py*" }
if (-not $ya) {
    Start-Process -FilePath $py -ArgumentList @("-m", "streamlit", "run", "codigo\panel\app.py", "--server.port", "8501", "--server.headless", "true") `
        -WorkingDirectory $raiz -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logs "demo_panel.log") -RedirectStandardError (Join-Path $logs "demo_panel.err.log")
    Write-Host "Panel iniciado en http://localhost:8501"
} else { Write-Host "El panel ya estaba corriendo" }

# 3) Esperar a que el panel responda y abrir el navegador
for ($i = 0; $i -lt 30; $i++) {
    try { if ((Invoke-WebRequest -UseBasicParsing http://localhost:8501 -TimeoutSec 2).StatusCode -eq 200) { break } } catch { Start-Sleep 1 }
}
Start-Process "http://localhost:8501"
Write-Host "Listo. En el panel elija la vista 'En vivo (tiempo real)' en la barra lateral."
