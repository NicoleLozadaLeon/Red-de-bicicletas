# Detiene el ingestor GBFS y el panel iniciados por iniciar_demo.ps1
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like "*p10_streaming_gbfs.py*" -or $_.CommandLine -like "*streamlit*app.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host "Detenido proceso $($_.ProcessId)" }
