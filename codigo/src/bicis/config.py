"""Carga de configuración, rutas del proyecto y semillas."""
from __future__ import annotations

import os
import random
from pathlib import Path

import numpy as np
import yaml

RAIZ = Path(__file__).resolve().parents[3]  # .../Proyecto_Final_Bicicletas
CONFIG_PATH = RAIZ / "codigo" / "config" / "config.yaml"

with open(CONFIG_PATH, encoding="utf-8") as f:
    CFG = yaml.safe_load(f)

SEMILLA: int = CFG["semilla"]


def ruta(clave: str) -> Path:
    """Devuelve la ruta absoluta de una clave de `rutas` y la crea si no existe."""
    p = RAIZ / CFG["rutas"][clave]
    p.mkdir(parents=True, exist_ok=True)
    return p


def tabla(capa: str, nombre: str) -> str:
    """Ruta (str) de una tabla Delta del lakehouse: capa = bronze | silver | gold."""
    p = ruta("lakehouse") / capa / nombre
    p.parent.mkdir(parents=True, exist_ok=True)
    return str(p)


def fijar_semillas(semilla: int = SEMILLA) -> None:
    random.seed(semilla)
    np.random.seed(semilla)
    os.environ["PYTHONHASHSEED"] = str(semilla)
