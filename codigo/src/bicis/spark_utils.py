"""Sesión de Spark local con Java 17 portátil del proyecto."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from .config import CFG, RAIZ, SEMILLA


def _configurar_java() -> None:
    if os.environ.get("JAVA_HOME") and Path(os.environ["JAVA_HOME"], "bin", "java.exe").exists():
        return
    herramientas = RAIZ / ".herramientas"
    jdks = sorted(herramientas.glob("jdk-17*"))
    if not jdks:
        raise RuntimeError("No se encontró JDK 17. Ejecute codigo/entorno/setup.ps1")
    os.environ["JAVA_HOME"] = str(jdks[-1])
    os.environ["PATH"] = str(jdks[-1] / "bin") + os.pathsep + os.environ["PATH"]


def obtener_spark(nucleos: str | int = "*", memoria: str | None = None, app: str = "bicis"):
    """Crea (o reutiliza) una SparkSession local[nucleos]."""
    _configurar_java()
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
    from pyspark.sql import SparkSession

    tmp = RAIZ / "datos" / "spark_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    spark = (
        SparkSession.builder.master(f"local[{nucleos}]")
        .appName(app)
        .config("spark.driver.memory", memoria or CFG["spark"]["driver_memory"])
        .config("spark.sql.shuffle.partitions", CFG["spark"]["shuffle_partitions"])
        .config("spark.local.dir", str(tmp))
        .config("spark.sql.session.timeZone", "America/New_York")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def detener_spark() -> None:
    from pyspark.sql import SparkSession

    s = SparkSession.getActiveSession()
    if s is not None:
        s.stop()


__all__ = ["obtener_spark", "detener_spark", "SEMILLA"]
