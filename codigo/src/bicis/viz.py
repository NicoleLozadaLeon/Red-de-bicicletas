"""Estilo gráfico común (paleta categórica validada, ejes discretos, guardado)."""
from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt

# Paleta categórica (orden fijo, nunca ciclado) y rampa secuencial azul
CATEG = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
RUIDO = "#a8a7a2"
SECUENCIAL = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
TEXTO, TEXTO2, GRILLA, FONDO = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"

COLOR_USUARIO = {"miembro": CATEG[0], "casual": CATEG[1]}
COLOR_VEHICULO = {"clasica": CATEG[2], "electrica": CATEG[6]}


def aplicar_estilo() -> None:
    mpl.rcParams.update({
        "figure.facecolor": FONDO, "axes.facecolor": FONDO, "savefig.facecolor": FONDO,
        "axes.edgecolor": GRILLA, "axes.labelcolor": TEXTO2, "axes.titlecolor": TEXTO,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.labelsize": 10,
        "axes.grid": True, "grid.color": GRILLA, "grid.linewidth": 0.6,
        "axes.spines.top": False, "axes.spines.right": False,
        "xtick.color": TEXTO2, "ytick.color": TEXTO2, "font.size": 10,
        "legend.frameon": False, "lines.linewidth": 2, "figure.dpi": 110,
        "axes.prop_cycle": mpl.cycler(color=CATEG),
    })


def guardar(fig, carpeta: Path, nombre: str) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    p = carpeta / f"{nombre}.png"
    fig.savefig(p, dpi=150, bbox_inches="tight")
    return p


def color_cluster(etiqueta: int, orden: dict | None = None) -> str:
    """Color fijo por zona: -1 (ruido) en gris; el resto por orden de la paleta."""
    if etiqueta == -1:
        return RUIDO
    i = orden.get(etiqueta, etiqueta) if orden else etiqueta
    return CATEG[i % len(CATEG)]


aplicar_estilo()
