"""
Generación de insights textuales automáticos a partir del perfilado y el
análisis multivariado. Convierte números en observaciones legibles para
que el reporte no sea solo gráficos, sino también lectura ejecutiva.
"""

from __future__ import annotations

from eda_report.config import EDAConfig
from eda_report.profiling import DatasetProfile, missing_value_severity
from eda_report.stats_multivariate import CorrelationResult, PCAResult


def build_insights(profile: DatasetProfile, corr: CorrelationResult | None, pca: PCAResult, cfg: EDAConfig) -> list[dict]:
    insights: list[dict] = []

    # --- Calidad de datos -----------------------------------------------
    if profile.pct_missing_cells == 0:
        insights.append({"icon": "✔", "level": "good",
                          "text": "El dataset no contiene valores nulos."})
    else:
        worst = max(profile.columns.values(), key=lambda c: c.pct_missing)
        sev = missing_value_severity(worst.pct_missing, cfg)
        insights.append({
            "icon": "⚠" if sev != "good" else "•", "level": sev,
            "text": (f"'{worst.name}' es la columna con más nulos "
                     f"({worst.pct_missing:.1f}%). En total, {profile.pct_missing_cells:.1f}% "
                     f"de las celdas del dataset están vacías."),
        })

    if profile.pct_duplicates > cfg.duplicate_warning_pct:
        insights.append({
            "icon": "⚠", "level": "warning",
            "text": f"Se detectaron {profile.n_duplicates} filas duplicadas ({profile.pct_duplicates:.1f}% del total).",
        })
    else:
        insights.append({"icon": "✔", "level": "good", "text": "No hay un volumen relevante de filas duplicadas."})

    # --- Outliers ----------------------------------------------------------
    outlier_cols = []
    for c in profile.columns.values():
        if c.semantic_type == "numeric" and c.outliers.get("iqr", {}).get("pct", 0) > 5:
            outlier_cols.append((c.name, c.outliers["iqr"]["pct"]))
    if outlier_cols:
        outlier_cols.sort(key=lambda t: t[1], reverse=True)
        top = outlier_cols[0]
        insights.append({
            "icon": "⚠", "level": "warning",
            "text": (f"'{top[0]}' concentra la mayor proporción de valores atípicos (método IQR): "
                     f"{top[1]:.1f}% de sus valores. Revisar antes de modelar."),
        })

    # --- Asimetría -----------------------------------------------------------
    skewed = [(c.name, c.stats.get("skewness", 0)) for c in profile.columns.values()
              if c.semantic_type == "numeric" and abs(c.stats.get("skewness", 0)) > 1]
    if skewed:
        skewed.sort(key=lambda t: abs(t[1]), reverse=True)
        insights.append({
            "icon": "•", "level": "info",
            "text": (f"{len(skewed)} variable(s) numérica(s) muestran distribución muy asimétrica "
                     f"(destaca '{skewed[0][0]}', asimetría={skewed[0][1]:.2f}); una transformación "
                     f"logarítmica o Box-Cox podría normalizarlas."),
        })

    # --- Correlaciones -------------------------------------------------------
    if corr is not None and corr.top_pairs:
        top = corr.top_pairs[0]
        strength = "fuerte" if abs(top["corr"]) >= 0.7 else "moderada"
        direction = "positiva" if top["corr"] > 0 else "negativa"
        insights.append({
            "icon": "•", "level": "info",
            "text": (f"La correlación más {strength} es entre '{top['a']}' y '{top['b']}' "
                     f"({direction}, r={top['corr']:.2f})."),
        })

    # --- PCA -----------------------------------------------------------------
    if pca.available and pca.cumulative_variance:
        insights.append({
            "icon": "•", "level": "info",
            "text": (f"Se necesitan {pca.n_components_target} componente(s) principal(es) para explicar "
                     f"~{cfg.pca_variance_target*100:.0f}% de la varianza total "
                     f"(PC1 explica {pca.explained_variance_ratio[0]*100:.1f}%)."),
        })

    # --- Cardinalidad / tipos --------------------------------------------
    high_card = [c.name for c in profile.columns.values()
                 if c.semantic_type == "text" and c.pct_unique > 90]
    if high_card:
        insights.append({
            "icon": "•", "level": "info",
            "text": (f"{len(high_card)} columna(s) parecen identificadores únicos "
                     f"({', '.join(high_card[:3])}{'…' if len(high_card) > 3 else ''}): "
                     f"considera excluirlas del modelado predictivo."),
        })

    return insights
