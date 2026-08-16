"""
Análisis multivariado: correlaciones (numéricas y categóricas), PCA y
selección de variables representativas para el scatter matrix.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from eda_report.config import EDAConfig
from eda_report.text_match import looks_like_identifier_name


@dataclass
class CorrelationResult:
    method: str
    matrix: pd.DataFrame
    top_pairs: list[dict] = field(default_factory=list)


@dataclass
class PCAResult:
    available: bool
    explained_variance_ratio: list[float] = field(default_factory=list)
    cumulative_variance: list[float] = field(default_factory=list)
    n_components_target: int = 0
    components: np.ndarray | None = None
    scores: pd.DataFrame | None = None
    loadings: pd.DataFrame | None = None
    used_columns: list[str] = field(default_factory=list)
    reason_unavailable: str = ""


def compute_correlation(df: pd.DataFrame, numeric_cols: list[str], method: str = "pearson") -> CorrelationResult | None:
    if len(numeric_cols) < 2:
        return None
    matrix = df[numeric_cols].corr(method=method)

    pairs = []
    for a, b in combinations(numeric_cols, 2):
        val = matrix.loc[a, b]
        if pd.notna(val):
            pairs.append({"a": a, "b": b, "corr": float(val)})
    pairs.sort(key=lambda d: abs(d["corr"]), reverse=True)

    return CorrelationResult(method=method, matrix=matrix, top_pairs=pairs[:15])


def cramers_v(x: pd.Series, y: pd.Series) -> float:
    """Asociación entre dos variables categóricas (0 = ninguna, 1 = perfecta)."""
    confusion = pd.crosstab(x, y)
    if confusion.size == 0 or confusion.shape[0] < 2 or confusion.shape[1] < 2:
        return 0.0
    chi2 = chi2_contingency(confusion, correction=False)[0]
    n = confusion.sum().sum()
    if n == 0:
        return 0.0
    phi2 = chi2 / n
    r, k = confusion.shape
    phi2_corr = max(0.0, phi2 - ((k - 1) * (r - 1)) / (n - 1)) if n > 1 else 0.0
    r_corr = r - ((r - 1) ** 2) / (n - 1) if n > 1 else r
    k_corr = k - ((k - 1) ** 2) / (n - 1) if n > 1 else k
    denom = min(k_corr - 1, r_corr - 1)
    if denom <= 0:
        return 0.0
    return float(np.sqrt(phi2_corr / denom))


def compute_categorical_association(df: pd.DataFrame, categorical_cols: list[str], max_cols: int = 10) -> pd.DataFrame | None:
    cols = categorical_cols[:max_cols]
    if len(cols) < 2:
        return None
    matrix = pd.DataFrame(np.eye(len(cols)), index=cols, columns=cols)
    for a, b in combinations(cols, 2):
        try:
            v = cramers_v(df[a], df[b])
        except Exception:
            v = 0.0
        matrix.loc[a, b] = v
        matrix.loc[b, a] = v
    return matrix


def compute_pca(df: pd.DataFrame, numeric_cols: list[str], cfg: EDAConfig, color_by: str | None = None) -> PCAResult:
    if len(numeric_cols) < 2:
        return PCAResult(available=False, reason_unavailable="Se requieren al menos 2 columnas numéricas.")

    usable_cols = [c for c in numeric_cols if df[c].notna().sum() > 1]
    if len(usable_cols) < 2:
        return PCAResult(available=False, reason_unavailable="Insuficientes datos numéricos no nulos.")

    subset = df[usable_cols].copy()
    imputer = SimpleImputer(strategy="median")
    imputed = imputer.fit_transform(subset)

    # Descarta columnas con varianza cero tras imputar (PCA no las tolera)
    variances = imputed.var(axis=0)
    keep_mask = variances > 1e-12
    if keep_mask.sum() < 2:
        return PCAResult(available=False, reason_unavailable="Varianza insuficiente entre las columnas numéricas.")
    imputed = imputed[:, keep_mask]
    usable_cols = [c for c, keep in zip(usable_cols, keep_mask) if keep]

    scaled = StandardScaler().fit_transform(imputed)

    n_components = min(len(usable_cols), scaled.shape[0], 10)
    pca = PCA(n_components=n_components, random_state=42)
    scores = pca.fit_transform(scaled)

    cumulative = np.cumsum(pca.explained_variance_ratio_)
    n_target = int(np.searchsorted(cumulative, cfg.pca_variance_target) + 1)
    n_target = min(n_target, n_components)

    scores_df = pd.DataFrame(
        scores[:, : min(3, n_components)],
        columns=[f"PC{i+1}" for i in range(min(3, n_components))],
        index=subset.index,
    )
    if color_by and color_by in df.columns:
        scores_df[color_by] = df.loc[subset.index, color_by].values

    # "Cargas de correlación": el autovector (components_) es unitario a
    # través de TODAS las componentes combinadas, así que con muchas
    # variables cualquier loading individual es diminuto (~1/sqrt(n_vars))
    # aunque la variable esté perfectamente explicada por PC1/PC2. Reescalar
    # por sqrt(varianza explicada) de cada componente da la convención
    # estándar del "círculo de correlación": el vector llega al borde del
    # círculo unitario cuando la variable queda 100% explicada por esas dos
    # componentes, y esto es lo que hace que las longitudes reflejen peso real.
    n_loading_pcs = min(2, n_components)
    sqrt_eigenvalues = np.sqrt(pca.explained_variance_[:n_loading_pcs])
    loadings = pd.DataFrame(
        pca.components_.T[:, :n_loading_pcs] * sqrt_eigenvalues,
        columns=[f"PC{i+1}" for i in range(n_loading_pcs)],
        index=usable_cols,
    )

    return PCAResult(
        available=True,
        explained_variance_ratio=[float(v) for v in pca.explained_variance_ratio_],
        cumulative_variance=[float(v) for v in cumulative],
        n_components_target=n_target,
        components=pca.components_,
        scores=scores_df,
        loadings=loadings,
        used_columns=usable_cols,
    )


def exclude_identifier_columns(numeric_cols: list[str], profile, id_uniqueness_pct: float = 95.0) -> list[str]:
    """
    Filtra columnas numéricas que en realidad son identificadores (p. ej.
    'cliente_id', un índice, un folio) antes de correlación / PCA / scatter
    matrix / coordenadas paralelas. Una columna casi 100% única no aporta
    señal estadística real y solo diluye o distorsiona estos análisis
    (p. ej. una columna ID puede "ganar" varianza en PCA sin significar nada).

    También se excluye por NOMBRE (contiene 'id'/'code'/'codigo'/...) aunque
    la columna no sea casi-única: un identificador de una tabla chica (p. ej.
    'competition_id' con solo 5 valores en 23 filas) tiene baja cardinalidad
    y el umbral de % de valores únicos no lo detectaría, pero sigue sin ser
    una magnitud real -- promediarlo o correlacionarlo no significa nada,
    aunque aritméticamente se pueda calcular.

    Se conserva intacta para el resto del reporte (univariado, tabla de perfil).
    """
    return [c for c in numeric_cols
            if profile.columns[c].pct_unique < id_uniqueness_pct and not looks_like_identifier_name(c)]


def select_top_variance_columns(numeric_cols: list[str], df: pd.DataFrame, max_cols: int) -> list[str]:
    """Elige las columnas numéricas de mayor varianza (normalizada), evitando
    saturar gráficos (scatter matrix, matriz de correlación) cuando el
    dataset tiene muchas variables numéricas."""
    if len(numeric_cols) <= max_cols:
        return numeric_cols
    variances = {}
    for col in numeric_cols:
        s = df[col].dropna()
        if len(s) > 1 and s.mean() != 0:
            variances[col] = float(s.std() / abs(s.mean()))
        elif len(s) > 1:
            variances[col] = float(s.std())
        else:
            variances[col] = 0.0
    ranked = sorted(variances, key=variances.get, reverse=True)
    return ranked[:max_cols]


# Alias retrocompatible (nombre anterior, específico del scatter matrix).
select_scatter_matrix_columns = select_top_variance_columns
