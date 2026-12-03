# Recrea el entorno del proyecto desde cero (Windows, PowerShell). Ejecutar desde la raíz del proyecto:
#   powershell -ExecutionPolicy Bypass -File codigo\entorno\setup.ps1
# Requisitos: Python 3.12 instalado (el lanzador "py" debe encontrarlo) e internet.
$ErrorActionPreference = "Stop"
$raiz = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $raiz

# 1) Entorno virtual con Python 3.12 (PySpark 3.5 no soporta 3.14)
if (-not (Test-Path ".venv")) { py -3.12 -m venv .venv }
$py = Join-Path $raiz ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
& $py -m pip install -r codigo\entorno\requirements.txt

# 2) Java 17 portátil (Eclipse Temurin, sitio oficial adoptium.net) dentro de .herramientas (no toca el sistema)
$h = Join-Path $raiz ".herramientas"
if (-not (Get-ChildItem $h -Directory -Filter "jdk-17*" -ErrorAction SilentlyContinue)) {
    New-Item -ItemType Directory -Force $h | Out-Null
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest "https://api.adoptium.net/v3/binary/latest/17/ga/windows/x64/jdk/hotspot/normal/eclipse?project=jdk" -OutFile "$h\jdk17.zip"
    Expand-Archive "$h\jdk17.zip" -DestinationPath $h -Force
    Remove-Item "$h\jdk17.zip"
}

# 3) Kernel de Jupyter del proyecto (dentro del .venv)
& $py -m ipykernel install --sys-prefix --name bicis --display-name "Python 3.12 (bicis)"

# 4) Registro de versiones
& $py codigo\entorno\registrar_entorno.py
Write-Host "Entorno listo. Siguiente paso: .\codigo\run_all.ps1"
