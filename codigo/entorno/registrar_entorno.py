"""Registra versiones exactas del entorno (Python, Java, Spark, librerías, SO, hardware) y la semilla."""
import importlib.metadata as md
import os
import platform
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bicis.config import CFG, RAIZ, ruta  # noqa: E402

CLAVE = ["pyspark", "deltalake", "duckdb", "pandas", "pyarrow", "numpy", "scipy", "scikit-learn", "prince",
         "matplotlib", "plotly", "streamlit", "jupytext", "nbconvert", "python-docx", "pytest"]
lineas = [f"Python: {sys.version.split()[0]} ({sys.executable})", f"SO: {platform.platform()}",
          f"CPU lógicas: {os.cpu_count()}", f"Semilla global: {CFG['semilla']}"]
jdk = sorted((RAIZ / ".herramientas").glob("jdk-17*"))
if jdk:
    r = subprocess.run([str(jdk[-1] / "bin" / "java.exe"), "-version"], capture_output=True, text=True)
    lineas.append("Java: " + r.stderr.splitlines()[0])
try:
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("t", ctypes.c_ulonglong)] + [(f"x{i}", ctypes.c_ulonglong) for i in range(6)]
    m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    lineas.append(f"RAM: {m.t / 2**30:.1f} GB")
except Exception:
    pass
lineas.append("Librerías clave:")
for p in CLAVE:
    try:
        lineas.append(f"  {p}=={md.version(p)}")
    except md.PackageNotFoundError:
        lineas.append(f"  {p}: no instalado")
out = ruta("registros") / "entorno.txt"
out.write_text("\n".join(lineas) + "\n", encoding="utf-8")
print(out.read_text(encoding="utf-8"))
