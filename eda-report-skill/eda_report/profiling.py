"""
Perfilado de datos: tipado semántico, estadística descriptiva, calidad de
datos (nulos, duplicados) y detección de valores atípicos.

Todas las funciones son puras (DataFrame in -> estructura de datos out) y no
dependen de Plotly ni de Jinja2, para poder testearse o reutilizarse fuera
del reporte HTML.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from eda_report.config import EDAConfig


@dataclass
class ColumnProfile:
    name: str
    semantic_type: str          # 'numeric' | 'categorical' | 'datetime' | 'boolean' | 'text'
    dtype: str
    n_missing: int
    pct_missing: float
    n_unique: int
    pct_unique: float
    stats: dict = field(default_factory=dict)
    outliers: dict = field(default_factory=dict)


@dataclass
class DatasetProfile:
    n_rows: int
    n_cols: int
    n_duplicates: int
    pct_duplicates: float
    memory_mb: float
    total_missing_cells: int
    pct_missing_cells: float
    columns: dict[str, ColumnProfile]
    numeric_cols: list[str]
    categorical_cols: list[str]
    datetime_cols: list[str]
    boolean_cols: list[str]
    text_cols: list[str]


def infer_semantic_type(series: pd.Series, cfg: EDAConfig) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_numeric_dtype(series):
        unique_vals = series.dropna().unique()
        if set(np.unique(unique_vals)).issubset({0, 1}) and len(unique_vals) <= 2:
            return "boolean"
        return "numeric"
    n_unique = series.nunique(dropna=True)
    if n_unique <= cfg.high_cardinality_threshold or n_unique <= max(1, int(len(series) * 0.05)):
        return "categorical"
    return "text"


def _numeric_stats(series: pd.Series) -> dict:
    clean = series.dropna().astype(float)
    if clean.empty:
        return {}
    q1, median, q3 = clean.quantile([0.25, 0.5, 0.75])
    std = float(clean.std()) if len(clean) > 1 else 0.0
    # Una columna constante (varianza cero, p. ej. 'gender' siempre 'male' en
    # un dataset de un solo jugador) no tiene asimetría/curtosis definidas;
    # scipy las calcula igual pero emite RuntimeWarning por cancelación
    # catastrófica -> se evita directamente en ese caso degenerado.
    is_constant = std == 0
    result = {
        "mean": float(clean.mean()),
        "std": std,
        "min": float(clean.min()),
        "max": float(clean.max()),
        "q1": float(q1),
        "median": float(median),
        "q3": float(q3),
        "iqr": float(q3 - q1),
        "skewness": 0.0 if is_constant or len(clean) <= 2 else float(stats.skew(clean)),
        "kurtosis": 0.0 if is_constant or len(clean) <= 2 else float(stats.kurtosis(clean)),
        "cv": float(clean.std() / clean.mean()) if clean.mean() != 0 else float("nan"),
    }
    # Test de normalidad (Shapiro solo es fiable hasta ~5000 obs; no aplica
    # a columnas constantes, que por definición no siguen una distribución).
    if not is_constant:
        try:
            sample = clean if len(clean) <= 5000 else clean.sample(5000, random_state=42)
            if len(sample) >= 3:
                _, p_value = stats.shapiro(sample)
                result["normality_p_value"] = float(p_value)
                result["is_normal"] = bool(p_value > 0.05)
        except Exception:
            pass
    return result


def _categorical_stats(series: pd.Series, cfg: EDAConfig) -> dict:
    counts = series.value_counts(dropna=True)
    top = counts.head(cfg.max_categorical_levels_shown)
    other_count = counts.iloc[cfg.max_categorical_levels_shown:].sum()
    value_counts = {str(k): int(v) for k, v in top.items()}
    if other_count > 0:
        value_counts["Otros"] = int(other_count)
    total = counts.sum()
    probs = counts / total
    entropy = float(-(probs * np.log2(probs)).sum()) if total > 0 else 0.0
    return {
        "value_counts": value_counts,
        "n_categories": int(series.nunique(dropna=True)),
        "mode": str(counts.index[0]) if len(counts) else None,
        "mode_freq_pct": float(counts.iloc[0] / total * 100) if total else 0.0,
        "entropy": entropy,
    }


def _iqr_outliers(series: pd.Series, multiplier: float) -> dict:
    clean = series.dropna().astype(float)
    if len(clean) < 4:
        return {"method": "iqr", "count": 0, "pct": 0.0, "lower_bound": None, "upper_bound": None}
    q1, q3 = clean.quantile([0.25, 0.75])
    iqr = q3 - q1
    lower = q1 - multiplier * iqr
    upper = q3 + multiplier * iqr
    mask = (clean < lower) | (clean > upper)
    return {
        "method": "iqr",
        "count": int(mask.sum()),
        "pct": float(mask.mean() * 100),
        "lower_bound": float(lower),
        "upper_bound": float(upper),
    }


def _zscore_outliers(series: pd.Series, threshold: float = 3.0) -> dict:
    clean = series.dropna().astype(float)
    if len(clean) < 4 or clean.std() == 0:
        return {"method": "zscore", "count": 0, "pct": 0.0}
    z = np.abs(stats.zscore(clean))
    mask = z > threshold
    return {"method": "zscore", "count": int(mask.sum()), "pct": float(mask.mean() * 100)}


def profile_dataset(df: pd.DataFrame, cfg: EDAConfig) -> DatasetProfile:
    n_rows, n_cols = df.shape
    n_duplicates = int(df.duplicated().sum())
    total_cells = n_rows * n_cols
    total_missing = int(df.isna().sum().sum())

    columns: dict[str, ColumnProfile] = {}
    numeric_cols, categorical_cols, datetime_cols, boolean_cols, text_cols = [], [], [], [], []

    for col in df.columns:
        series = df[col]
        semantic_type = infer_semantic_type(series, cfg)
        n_missing = int(series.isna().sum())
        n_unique = int(series.nunique(dropna=True))

        col_profile = ColumnProfile(
            name=col,
            semantic_type=semantic_type,
            dtype=str(series.dtype),
            n_missing=n_missing,
            pct_missing=float(n_missing / n_rows * 100) if n_rows else 0.0,
            n_unique=n_unique,
            pct_unique=float(n_unique / n_rows * 100) if n_rows else 0.0,
        )

        if semantic_type == "numeric":
            numeric_cols.append(col)
            col_profile.stats = _numeric_stats(series)
            col_profile.outliers = {
                "iqr": _iqr_outliers(series, cfg.outlier_iqr_multiplier),
                "zscore": _zscore_outliers(series),
            }
        elif semantic_type == "categorical":
            categorical_cols.append(col)
            col_profile.stats = _categorical_stats(series, cfg)
        elif semantic_type == "datetime":
            datetime_cols.append(col)
            clean = series.dropna()
            col_profile.stats = {
                "min": clean.min().isoformat() if len(clean) else None,
                "max": clean.max().isoformat() if len(clean) else None,
                "range_days": int((clean.max() - clean.min()).days) if len(clean) > 1 else 0,
            }
        elif semantic_type == "boolean":
            boolean_cols.append(col)
            col_profile.stats = _categorical_stats(series, cfg)
        else:
            text_cols.append(col)
            lengths = series.dropna().astype(str).str.len()
            col_profile.stats = {
                "avg_length": float(lengths.mean()) if len(lengths) else 0.0,
                "max_length": int(lengths.max()) if len(lengths) else 0,
            }

        columns[col] = col_profile

    return DatasetProfile(
        n_rows=n_rows,
        n_cols=n_cols,
        n_duplicates=n_duplicates,
        pct_duplicates=float(n_duplicates / n_rows * 100) if n_rows else 0.0,
        memory_mb=float(df.memory_usage(deep=True).sum() / (1024 ** 2)),
        total_missing_cells=total_missing,
        pct_missing_cells=float(total_missing / total_cells * 100) if total_cells else 0.0,
        columns=columns,
        numeric_cols=numeric_cols,
        categorical_cols=categorical_cols,
        datetime_cols=datetime_cols,
        boolean_cols=boolean_cols,
        text_cols=text_cols,
    )


def missing_value_severity(pct: float, cfg: EDAConfig) -> str:
    if pct >= cfg.missing_critical_pct:
        return "critical"
    if pct >= cfg.missing_serious_pct:
        return "serious"
    if pct >= cfg.missing_warning_pct:
        return "warning"
    return "good"
