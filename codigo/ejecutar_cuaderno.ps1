# Ejecuta un cuaderno de punta a punta (en el mismo archivo .ipynb) y registra el resultado.
# Uso: .\codigo\ejecutar_cuaderno.ps1 01_lakehouse_medallion
param([Parameter(Mandatory = $true)][string]$Nombre, [int]$TimeoutSeg = 7200)
$ErrorActionPreference = "Continue"  # nbconvert escribe progreso en stderr
$raiz = Split-Path $PSScriptRoot -Parent
$py = Join-Path $raiz ".venv\Scripts\python.exe"
$nb = Join-Path $PSScriptRoot "notebooks"
$log = Join-Path $raiz "reportes\registros\ejecuciones"
New-Item -ItemType Directory -Force $log | Out-Null
$env:PYTHONIOENCODING = "utf-8"
Push-Location $nb
try {
    $t0 = Get-Date
    $proc = Start-Process -FilePath $py -NoNewWindow -Wait -PassThru `
        -ArgumentList @("-m", "nbconvert", "--to", "notebook", "--execute", "--inplace",
                        "--ExecutePreprocessor.timeout=$TimeoutSeg", "--ExecutePreprocessor.kernel_name=bicis", "$Nombre.ipynb") `
        -RedirectStandardError (Join-Path $log "$Nombre.log") -RedirectStandardOutput (Join-Path $log "$Nombre.out.log")
    $ok = $proc.ExitCode -eq 0
    $seg = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    "{0};{1};{2};{3}" -f (Get-Date -Format s), $Nombre, $ok, $seg | Add-Content (Join-Path $log "resumen_ejecuciones.csv")
    if (-not $ok) { throw "Fallo $Nombre (ver $log\$Nombre.log)" }
    "OK $Nombre en $seg s"
} finally { Pop-Location }
