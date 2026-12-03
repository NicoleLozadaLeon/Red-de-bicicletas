"""Análisis factoriales implementados con álgebra lineal explícita (transparentes y verificables).

* ACM (análisis de correspondencias múltiples) sobre la tabla disyuntiva completa.
* AFM (análisis factorial múltiple) para grupos de variables cuantitativas.
* Coeficiente RV entre grupos.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# ----------------------------------------------------------------------------- ACM
class ACM:
    def __init__(self, n_ejes: int = 5):
        self.n_ejes = n_ejes

    def fit(self, df: pd.DataFrame) -> "ACM":
        self.variables = list(df.columns)
        self.Q = len(self.variables)
        Z = pd.get_dummies(df.astype(str), prefix_sep="=").astype(float)
        self.categorias = list(Z.columns)
        n, J = Z.shape
        self.n, self.J = n, J
        P = Z.to_numpy() / (n * self.Q)
        r = np.full(n, 1 / n)
        c = P.sum(axis=0)
        S = (P - np.outer(r, c)) / np.sqrt(np.outer(r, c))
        U, s, Vt = np.linalg.svd(S, full_matrices=False)
        k = min(self.n_ejes, J - self.Q)
        self.valores_propios = s[: J - self.Q] ** 2
        self.masa = pd.Series(c, index=self.categorias)
        # Coordenadas principales
        self.coord_cat = pd.DataFrame((Vt[:k].T * s[:k]) / np.sqrt(c)[:, None], index=self.categorias,
                                      columns=[f"Eje {i + 1}" for i in range(k)])
        self.coord_ind = pd.DataFrame((U[:, :k] * s[:k]) / np.sqrt(r)[:, None], index=df.index,
                                      columns=self.coord_cat.columns)
        lam = self.valores_propios[:k]
        self.contrib = 100 * self.coord_cat.pow(2).mul(c, axis=0).div(lam, axis=1)
        d2 = 1 / c - 1  # distancia² de cada categoría al centro (suma sobre todos los ejes)
        self.cos2 = self.coord_cat.pow(2).div(d2, axis=0)
        self._Z = Z
        return self

    def inercia(self) -> pd.DataFrame:
        lam, Q, J = self.valores_propios, self.Q, self.J
        corr = np.where(lam > 1 / Q, (Q / (Q - 1)) ** 2 * (lam - 1 / Q) ** 2, 0.0)
        total_greenacre = (Q / (Q - 1)) * ((lam ** 2).sum() - (J - Q) / Q ** 2)
        return pd.DataFrame({
            "eje": np.arange(1, len(lam) + 1), "valor_propio": lam,
            "pct_inercia_bruta": 100 * lam / lam.sum(),
            "valor_propio_benzecri": corr,
            "pct_benzecri": 100 * corr / corr.sum(),
            "pct_greenacre": 100 * corr / total_greenacre,
        }).assign(pct_benzecri_acum=lambda d: d.pct_benzecri.cumsum(),
                  pct_greenacre_acum=lambda d: d.pct_greenacre.cumsum())

    def suplementarias(self, serie: pd.Series) -> pd.DataFrame:
        """Proyecta categorías suplementarias (relación baricéntrica: media de individuos / sqrt(λ))."""
        lam = self.valores_propios[: self.coord_ind.shape[1]]
        g = self.coord_ind.groupby(serie.astype(str).values).mean()
        return g / np.sqrt(lam)


# ----------------------------------------------------------------------------- AFM
def _estandarizar(X: np.ndarray) -> np.ndarray:
    return (X - X.mean(0)) / X.std(0, ddof=0)


class AFM:
    """AFM para grupos cuantitativos: cada grupo se estandariza y se pondera por 1/λ1 de su ACP."""

    def __init__(self, n_ejes: int = 5):
        self.n_ejes = n_ejes

    def fit(self, df: pd.DataFrame, grupos: dict[str, list[str]]) -> "AFM":
        self.grupos = grupos
        bloques, self.lambda1, self.pesos = [], {}, {}
        for g, cols in grupos.items():
            Xg = _estandarizar(df[cols].to_numpy(float))
            l1 = np.linalg.svd(Xg / np.sqrt(len(Xg)), compute_uv=False)[0] ** 2
            self.lambda1[g] = l1
            self.pesos[g] = 1 / l1
            bloques.append(Xg / np.sqrt(l1))
        self.columnas = [c for cols in grupos.values() for c in cols]
        self.grupo_de = {c: g for g, cols in grupos.items() for c in cols}
        X = np.hstack(bloques)
        n = len(X)
        U, s, Vt = np.linalg.svd(X / np.sqrt(n), full_matrices=False)
        k = self.n_ejes
        self.valores_propios = s ** 2
        ejes = [f"Eje {i + 1}" for i in range(k)]
        self.coord_ind = pd.DataFrame(U[:, :k] * s[:k] * np.sqrt(n), index=df.index, columns=ejes)
        # Correlación variable-eje (las variables están estandarizadas)
        F = self.coord_ind.to_numpy()
        Xs = np.hstack([_estandarizar(df[cols].to_numpy(float)) for cols in grupos.values()])
        self.correlaciones = pd.DataFrame(
            [[np.corrcoef(Xs[:, j], F[:, i])[0, 1] for i in range(k)] for j in range(Xs.shape[1])],
            index=self.columnas, columns=ejes)
        # Contribución de cada variable (ponderada) y de cada grupo a cada eje
        cargas = Vt[:k].T  # vectores propios (columnas de X ponderada)
        self.contrib_var = pd.DataFrame(100 * cargas ** 2, index=self.columnas, columns=ejes)
        self.contrib_grupo = self.contrib_var.groupby(self.grupo_de).sum()
        # Puntos parciales: proyección de cada grupo por separado (× número de grupos)
        G = len(grupos)
        self.parciales = {}
        inicio = 0
        for g, b in zip(grupos, bloques):
            fin = inicio + b.shape[1]
            Xp = np.zeros_like(X)
            Xp[:, inicio:fin] = b
            self.parciales[g] = pd.DataFrame(G * Xp @ cargas / 1, index=df.index, columns=ejes) * 1.0
            inicio = fin
        # Coeficientes Lg y RV entre grupos
        W = {g: (b @ b.T) / n for g, b in zip(grupos, bloques)}
        nombres = list(grupos)
        Lg = pd.DataFrame([[np.trace(W[a] @ W[b]) for b in nombres] for a in nombres], index=nombres, columns=nombres)
        self.Lg = Lg
        self.RV = Lg / np.sqrt(np.outer(np.diag(Lg), np.diag(Lg)))
        self._X = X
        return self

    def inercia(self) -> pd.DataFrame:
        lam = self.valores_propios
        return pd.DataFrame({"eje": np.arange(1, len(lam) + 1), "valor_propio": lam,
                             "pct_inercia": 100 * lam / lam.sum()}).assign(
            pct_acumulado=lambda d: d.pct_inercia.cumsum())


def rv(A: np.ndarray, B: np.ndarray) -> float:
    """Coeficiente RV de Escoufier entre dos tablas con las mismas filas (centradas)."""
    A = A - A.mean(0)
    B = B - B.mean(0)
    WA, WB = A @ A.T, B @ B.T
    return float(np.trace(WA @ WB) / np.sqrt(np.trace(WA @ WA) * np.trace(WB @ WB)))
