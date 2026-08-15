"""
Ensamblado del reporte HTML final: toma los resultados de perfilado,
estadística multivariada e insights, genera todas las figuras Plotly y
renderiza la plantilla Jinja2 en un único archivo HTML autocontenido
(Plotly.js embebido inline -> funciona sin conexión a internet).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.offline import get_plotlyjs

from eda_report import plots
from eda_report._version import __version__
from eda_report.assets import build_css, build_script
from eda_report.config import EDAConfig
from eda_report.insights import build_insights
from eda_report.profiling import DatasetProfile, missing_value_severity
from eda_report.stats_multivariate import (
    compute_categorical_association,
    compute_correlation,
    compute_pca,
    exclude_identifier_columns,
    select_top_variance_columns,
)

_TEMPLATE_DIR = Path(__file__).parent / "templates"

_SECTIONS = [
    {"id": "resumen", "label": "Resumen general", "icon": "◆"},
    {"id": "calidad", "label": "Calidad de datos", "icon": "✓"},
    {"id": "univariado", "label": "Univariado", "icon": "▤"},
    {"id": "correlaciones", "label": "Correlaciones", "icon": "▦"},
    {"id": "multivariado", "label": "Multivariado (PCA)", "icon": "◈"},
]


def _fig_html(fig, div_id: str) -> str:
    return fig.to_html(full_html=False, include_plotlyjs=False, div_id=div_id, config={
        "displaylogo": False,
        "responsive": True,
        "modeBarButtonsToRemove": ["lasso2d", "select2d"],
    })


def _build_kpis(profile: DatasetProfile, cfg: EDAConfig) -> list[dict]:
    missing_sev = missing_value_severity(profile.pct_missing_cells, cfg)
    dup_sev = "critical" if profile.pct_duplicates > 10 else ("warning" if profile.pct_duplicates > cfg.duplicate_warning_pct else "good")
    return [
        {"icon": "▤", "value": f"{profile.n_rows:,}", "label": "Filas", "sublabel": None, "severity": "info"},
        {"icon": "▥", "value": f"{profile.n_cols:,}", "label": "Columnas", "sublabel": None, "severity": "info"},
        {"icon": "◔", "value": f"{profile.pct_missing_cells:.1f}%", "label": "Celdas con nulos",
         "sublabel": f"{profile.total_missing_cells:,} celdas", "severity": missing_sev},
        {"icon": "⧉", "value": f"{profile.n_duplicates:,}", "label": "Filas duplicadas",
         "sublabel": f"{profile.pct_duplicates:.1f}% del total", "severity": dup_sev},
        {"icon": "#", "value": f"{len(profile.numeric_cols)}", "label": "Numéricas", "sublabel": None, "severity": "info"},
        {"icon": "◐", "value": f"{len(profile.categorical_cols)}", "label": "Categóricas", "sublabel": None, "severity": "info"},
        {"icon": "▧", "value": f"{profile.memory_mb:.2f} MB", "label": "Memoria en RAM", "sublabel": None, "severity": "info"},
    ]


def _columns_table_html(profile: DatasetProfile) -> str:
    rows = []
    for c in profile.columns.values():
        extra = ""
        if c.semantic_type == "numeric" and c.stats:
            extra = f"media={c.stats.get('mean', 0):.3g} · std={c.stats.get('std', 0):.3g}"
        elif c.semantic_type in ("categorical", "boolean") and c.stats:
            extra = f"moda='{c.stats.get('mode')}' ({c.stats.get('mode_freq_pct', 0):.1f}%)"
        rows.append({
            "Columna": c.name, "Tipo": c.semantic_type, "Dtype": c.dtype,
            "Nulos %": f"{c.pct_missing:.1f}%", "Únicos": c.n_unique,
            "Únicos %": f"{c.pct_unique:.1f}%", "Detalle": extra,
        })
    df_summary = pd.DataFrame(rows)
    return df_summary.to_html(index=False, classes="summary-table", border=0, escape=True)


def build_report(
    df: pd.DataFrame,
    profile: DatasetProfile,
    cfg: EDAConfig,
    color_by: str | None = None,
) -> str:
    """Genera el HTML final (string) del reporte a partir del DataFrame y su perfil."""

    # Con datasets grandes (cientos de miles de filas o más, p. ej. datos de
    # eventos deportivos), incrustar cada punto en los gráficos interactivos
    # produciría un HTML de cientos de MB e inutilizaría el navegador. Los
    # gráficos de puntos (histograma, boxplot, PCA, scatter matrix,
    # coordenadas paralelas) se dibujan sobre una muestra aleatoria; las
    # estadísticas descriptivas y la correlación siguen usando TODO el dataset.
    sampled_for_plots = len(df) > cfg.max_rows_for_plotting
    df_plot = df.sample(n=cfg.max_rows_for_plotting, random_state=42) if sampled_for_plots else df

    # Excluye identificadores (columnas numéricas casi 100% únicas, p. ej.
    # un ID de cliente) del análisis multivariado: no aportan señal y
    # distorsionan correlación / PCA. Se mantienen en el resto del reporte.
    analysis_cols = exclude_identifier_columns(profile.numeric_cols, profile)

    # Con muchas columnas numéricas (p. ej. datasets de eventos con
    # coordenadas, xG, etc.) la matriz de correlación completa se vuelve
    # ilegible -> se limita a las de mayor varianza para el heatmap y el PCA,
    # mismo criterio que ya se usaba para el scatter matrix.
    corr_cols = select_top_variance_columns(analysis_cols, df, cfg.max_columns_correlation)

    corr = compute_correlation(df, corr_cols, method="pearson")
    cat_assoc = compute_categorical_association(df, profile.categorical_cols)

    # Elige automáticamente una columna categórica de baja cardinalidad para
    # colorear PCA/scatter-matrix si el usuario no especificó `color_by`.
    if color_by is None:
        low_card = [c for c in profile.categorical_cols if profile.columns[c].n_unique <= 8]
        color_by = low_card[0] if low_card else None

    pca = compute_pca(df_plot, corr_cols, cfg, color_by=color_by)
    insights = build_insights(profile, corr, pca, cfg)
    if sampled_for_plots:
        insights.insert(0, {
            "icon": "ℹ", "level": "info",
            "text": (f"Dataset grande ({profile.n_rows:,} filas): los gráficos de puntos (histogramas, boxplot, "
                     f"PCA, matriz de dispersión, coordenadas paralelas) se dibujan sobre una muestra aleatoria "
                     f"de {cfg.max_rows_for_plotting:,} filas por rendimiento. Las estadísticas, nulos, duplicados "
                     f"y correlaciones usan el dataset completo."),
        })

    scatter_cols = select_top_variance_columns(analysis_cols, df, cfg.max_columns_scatter_matrix)
    parallel_cols = select_top_variance_columns(analysis_cols, df, cfg.max_columns_parallel)

    charts = {
        "missing": _fig_html(plots.missing_values_figure(profile, cfg), "chart-missing"),
        "duplicates": _fig_html(plots.duplicates_donut(profile, cfg), "chart-duplicates"),
        "distribution": _fig_html(plots.numeric_distribution_figure(df_plot, profile.numeric_cols, profile, cfg), "chart-dist"),
        "boxplot": _fig_html(plots.numeric_boxplot_figure(df_plot, profile.numeric_cols, profile, cfg), "chart-box"),
        "categorical_bar": _fig_html(plots.categorical_bar_figure(df, profile.categorical_cols, profile, cfg), "chart-cat"),
        "correlation_heatmap": _fig_html(plots.correlation_heatmap_figure(corr, cfg), "chart-corr"),
        "top_pairs": _fig_html(plots.top_correlation_pairs_figure(corr, cfg), "chart-toppairs"),
        "categorical_association": _fig_html(plots.categorical_association_heatmap_figure(cat_assoc, cfg), "chart-catassoc"),
        "pca_scree": _fig_html(plots.pca_scree_figure(pca, cfg), "chart-scree"),
        "pca_scatter": _fig_html(plots.pca_scatter_figure(pca, cfg, color_by), "chart-pcascatter"),
        "pca_loadings": _fig_html(plots.pca_loadings_figure(pca, cfg), "chart-loadings"),
        "parallel_coords": _fig_html(plots.parallel_coordinates_figure(df_plot, parallel_cols, cfg, color_by), "chart-parcoords"),
        "scatter_matrix": _fig_html(plots.scatter_matrix_figure(df_plot, scatter_cols, cfg, color_by), "chart-splom"),
    }

    preview = df.head(cfg.sample_rows_preview)
    data_preview_html = preview.to_html(index=False, classes="preview-table", border=0, na_rep="—")

    env = Environment(
        loader=FileSystemLoader(str(_TEMPLATE_DIR)),
        autoescape=select_autoescape(disabled_extensions=("j2",)),
    )
    template = env.get_template("report.html.j2")

    html = template.render(
        title=cfg.title,
        subtitle=cfg.subtitle or f"{profile.n_rows:,} filas · {profile.n_cols} columnas",
        dataset_name=cfg.dataset_name,
        generated_at=dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
        version=__version__,
        sections=_SECTIONS,
        kpis=_build_kpis(profile, cfg),
        insights=insights,
        data_preview_html=data_preview_html,
        columns_table_html=_columns_table_html(profile),
        charts=charts,
        css=build_css(cfg.palette),
        script_js=build_script(cfg.palette),
        plotly_js=get_plotlyjs(),
    )
    return html


def save_report(html: str, output_path: str | Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path
