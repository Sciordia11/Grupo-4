"""
Construcción de figuras Plotly.

Principios de diseño aplicados (ver skill de dataviz del proyecto):
  - Colores categóricos en orden FIJO, nunca ciclados arbitrariamente.
  - Secuencial = una tonalidad clara->oscura (magnitud). Divergente = dos
    tonos + gris neutro en el punto medio (polaridad, p. ej. correlación).
  - Colores de estado (good/warning/serious/critical) reservados para
    severidad de calidad de datos, nunca reutilizados como color de serie.
  - Trazos finos, líneas de 2px, grid recesivo, leyenda solo cuando hay
    >= 2 series.
  - Fondos transparentes: el tema (claro/oscuro) lo pinta el HTML/CSS por
    detrás; el toggle de tema actualiza en runtime el color de fuente/grid
    vía Plotly.relayout (ver report.html.j2).

Todas las figuras se devuelven como objetos `go.Figure` listos para
`fig.to_html(full_html=False, include_plotlyjs=False)`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from eda_report.config import EDAConfig, Palette

# Fuente y layout base compartidos por todas las figuras (tema oscuro por
# defecto; el toggle claro/oscuro del HTML re-pinta estos mismos campos en
# el cliente sin tener que regenerar el gráfico).
_FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", sans-serif'


def _base_layout(cfg: EDAConfig, title: str = "", height: int = 420, show_legend: bool = False) -> dict:
    pal = cfg.palette
    return dict(
        # Evita que Plotly incruste su tema claro por defecto ("plotly") y
        # lo aplique a cualquier eje/elemento que no estilicemos explícitamente.
        template="none",
        title=dict(text=title, font=dict(size=16, color=pal.ink_primary_dark, family=_FONT_FAMILY), x=0.02, xanchor="left"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=_FONT_FAMILY, color=pal.ink_secondary_dark, size=12),
        height=height,
        margin=dict(l=56, r=24, t=56, b=48),
        showlegend=show_legend,
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1,
            font=dict(color=pal.ink_secondary_dark, size=11), bgcolor="rgba(0,0,0,0)",
        ),
        hoverlabel=dict(
            bgcolor=pal.surface_dark, font=dict(family=_FONT_FAMILY, color=pal.ink_primary_dark, size=12),
            bordercolor=pal.baseline_dark,
        ),
        hovermode="closest",
        transition=dict(duration=350, easing="cubic-in-out"),
    )


def _axis(cfg: EDAConfig, title: str = "", zeroline: bool = False) -> dict:
    pal = cfg.palette
    return dict(
        title=dict(text=title, font=dict(size=12, color=pal.ink_muted)),
        gridcolor=pal.gridline_dark,
        linecolor=pal.baseline_dark,
        zerolinecolor=pal.baseline_dark,
        zeroline=zeroline,
        tickfont=dict(color=pal.ink_muted, size=11),
        showgrid=True,
        # Deja que Plotly agrande el margen automáticamente cuando las
        # etiquetas (nombres de columna/categoría largos) no entran en el
        # espacio por defecto, en vez de recortarlas.
        automargin=True,
    )


def empty_figure(cfg: EDAConfig, message: str) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(**_base_layout(cfg, height=220))
    fig.add_annotation(
        text=message, showarrow=False, font=dict(size=13, color=cfg.palette.ink_muted),
        xref="paper", yref="paper", x=0.5, y=0.5,
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


# ---------------------------------------------------------------------------
# Calidad de datos
# ---------------------------------------------------------------------------

def missing_values_figure(profile, cfg: EDAConfig) -> go.Figure:
    from eda_report.profiling import missing_value_severity

    rows = [(c.name, c.pct_missing) for c in profile.columns.values() if c.pct_missing > 0]
    if not rows:
        return empty_figure(cfg, "No se detectaron valores nulos. ✔")

    rows.sort(key=lambda r: r[1])
    names = [r[0] for r in rows]
    pcts = [r[1] for r in rows]
    severity_colors = {
        "good": cfg.palette.status_good,
        "warning": cfg.palette.status_warning,
        "serious": cfg.palette.status_serious,
        "critical": cfg.palette.status_critical,
    }
    colors = [severity_colors[missing_value_severity(p, cfg)] for p in pcts]

    fig = go.Figure(
        go.Bar(
            x=pcts, y=names, orientation="h",
            marker=dict(color=colors, line=dict(width=0)),
            text=[f"{p:.1f}%" for p in pcts], textposition="outside",
            textfont=dict(size=11, color=cfg.palette.ink_secondary_dark),
            hovertemplate="<b>%{y}</b><br>Valores nulos: %{x:.2f}%<extra></extra>",
        )
    )
    fig.update_layout(**_base_layout(cfg, height=max(260, 34 * len(names))))
    fig.update_xaxes(**_axis(cfg, "% de valores nulos"), range=[0, max(pcts) * 1.2 + 1])
    fig.update_yaxes(**_axis(cfg))
    return fig


def duplicates_donut(profile, cfg: EDAConfig) -> go.Figure:
    pal = cfg.palette
    unique = profile.n_rows - profile.n_duplicates
    fig = go.Figure(
        go.Pie(
            labels=["Filas únicas", "Filas duplicadas"],
            values=[unique, profile.n_duplicates],
            hole=0.68,
            marker=dict(colors=[pal.categorical_dark[0], pal.status_critical], line=dict(color=pal.surface_dark, width=2)),
            textinfo="percent",
            textfont=dict(color=pal.ink_primary_dark, size=12),
            hovertemplate="<b>%{label}</b><br>%{value} filas (%{percent})<extra></extra>",
        )
    )
    fig.update_layout(**_base_layout(cfg, height=260, show_legend=True))
    fig.add_annotation(
        text=f"<b>{profile.pct_duplicates:.1f}%</b><br><span style='font-size:11px'>duplicadas</span>",
        showarrow=False, font=dict(size=20, color=pal.ink_primary_dark), xref="paper", yref="paper", x=0.5, y=0.5,
    )
    return fig


# ---------------------------------------------------------------------------
# Univariado (con selector desplegable -> escala a cualquier N de columnas)
# ---------------------------------------------------------------------------

def _stats_caption(stats_: dict) -> str:
    if not stats_:
        return "—"
    mean_txt = f"{stats_.get('mean', float('nan')):.3g}"
    median_txt = f"{stats_.get('median', float('nan')):.3g}"
    std_txt = f"{stats_.get('std', float('nan')):.3g}"
    skew_txt = f"{stats_.get('skewness', float('nan')):.2f}"
    return f"media={mean_txt}   mediana={median_txt}   desv. est.={std_txt}   asimetría={skew_txt}"


def _caption_annotation(cfg: EDAConfig, text: str) -> dict:
    """Anotación de texto bajo el gráfico (nunca compite por espacio con el
    título ni con el menú desplegable, que viven arriba)."""
    return dict(
        text=text, showarrow=False, xref="paper", yref="paper", x=0, xanchor="left", y=-0.18, yanchor="top",
        font=dict(size=11.5, color=cfg.palette.ink_muted), align="left",
    )


def numeric_distribution_figure(df: pd.DataFrame, numeric_cols: list[str], profile, cfg: EDAConfig) -> go.Figure:
    if not numeric_cols:
        return empty_figure(cfg, "No hay columnas numéricas en el dataset.")

    pal = cfg.palette
    color = pal.categorical_dark[0]
    fig = go.Figure()
    buttons = []

    for i, col in enumerate(numeric_cols):
        series = df[col].dropna()
        stats_ = profile.columns[col].stats
        fig.add_trace(go.Histogram(
            x=series, name=col, marker=dict(color=color, line=dict(color=pal.surface_dark, width=1)),
            opacity=0.9, visible=(i == 0), nbinsx=40, yaxis="y",
            hovertemplate="Rango: %{x}<br>Frecuencia: %{y}<extra></extra>",
        ))
        visibility = [j == i for j in range(len(numeric_cols))]
        # El título se mantiene corto (solo el nombre de columna) para que
        # nunca choque con el menú desplegable; las estadísticas van en una
        # anotación separada, debajo del gráfico.
        buttons.append(dict(
            label=col, method="update",
            args=[{"visible": visibility},
                  {"title.text": f"Distribución de <b>{col}</b>",
                   "annotations": [_caption_annotation(cfg, _stats_caption(stats_))]}],
        ))

    first_col = numeric_cols[0]
    stats0 = profile.columns[first_col].stats
    layout = _base_layout(cfg, height=440, title=f"Distribución de <b>{first_col}</b>")
    layout["margin"]["b"] = 64
    layout["annotations"] = [_caption_annotation(cfg, _stats_caption(stats0))]
    layout["updatemenus"] = [dict(
        buttons=buttons, direction="down", showactive=True, x=1.0, xanchor="right", y=1.18, yanchor="top",
        bgcolor=pal.surface_dark, bordercolor=pal.baseline_dark, font=dict(color=pal.ink_primary_dark, size=12),
    )]
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg, "Valor"))
    fig.update_yaxes(**_axis(cfg, "Frecuencia"))
    fig.update_layout(bargap=0.05)
    return fig


def numeric_boxplot_figure(df: pd.DataFrame, numeric_cols: list[str], profile, cfg: EDAConfig) -> go.Figure:
    if not numeric_cols:
        return empty_figure(cfg, "No hay columnas numéricas en el dataset.")
    pal = cfg.palette
    fig = go.Figure()
    for i, col in enumerate(numeric_cols):
        fig.add_trace(go.Box(
            y=df[col].dropna(), name=col, boxpoints="outliers",
            marker=dict(color=pal.categorical_dark[1], size=4, outliercolor=pal.status_critical),
            line=dict(color=pal.categorical_dark[0], width=2), fillcolor="rgba(57,135,229,0.15)",
            visible=(i == 0),
        ))

    def outlier_caption(col: str) -> str:
        iqr = profile.columns[col].outliers.get("iqr", {})
        return f"{iqr.get('count', 0)} valores atípicos (IQR)  ·  {iqr.get('pct', 0):.1f}% del total"

    buttons = [
        dict(label=col, method="update",
             args=[{"visible": [j == i for j in range(len(numeric_cols))]},
                   {"title.text": f"Valores atípicos de <b>{col}</b>",
                    "annotations": [_caption_annotation(cfg, outlier_caption(col))]}])
        for i, col in enumerate(numeric_cols)
    ]
    layout = _base_layout(cfg, height=440, title=f"Valores atípicos de <b>{numeric_cols[0]}</b>")
    layout["margin"]["b"] = 64
    layout["annotations"] = [_caption_annotation(cfg, outlier_caption(numeric_cols[0]))]
    layout["updatemenus"] = [dict(
        buttons=buttons, direction="down", showactive=True, x=1.0, xanchor="right", y=1.18, yanchor="top",
        bgcolor=pal.surface_dark, bordercolor=pal.baseline_dark, font=dict(color=pal.ink_primary_dark, size=12),
    )]
    fig.update_layout(**layout)
    fig.update_yaxes(**_axis(cfg, "Valor"))
    fig.update_xaxes(**_axis(cfg))
    return fig


def categorical_bar_figure(df: pd.DataFrame, categorical_cols: list[str], profile, cfg: EDAConfig) -> go.Figure:
    if not categorical_cols:
        return empty_figure(cfg, "No hay columnas categóricas en el dataset.")
    pal = cfg.palette
    fig = go.Figure()
    for i, col in enumerate(categorical_cols):
        vc = profile.columns[col].stats.get("value_counts", {})
        labels = list(vc.keys())
        values = list(vc.values())
        colors = [pal.categorical_dark[k % len(pal.categorical_dark)] for k in range(len(labels))]
        fig.add_trace(go.Bar(
            x=labels, y=values, marker=dict(color=colors, line=dict(width=0)),
            visible=(i == 0), hovertemplate="<b>%{x}</b><br>Frecuencia: %{y}<extra></extra>",
        ))
    def cat_caption(col: str) -> str:
        s = profile.columns[col].stats
        return f"{s.get('n_categories', 0)} categorías  ·  moda='{s.get('mode')}' ({s.get('mode_freq_pct', 0):.1f}%)"

    buttons = [
        dict(label=col, method="update",
             args=[{"visible": [j == i for j in range(len(categorical_cols))]},
                   {"title.text": f"Frecuencias de <b>{col}</b>",
                    "annotations": [_caption_annotation(cfg, cat_caption(col))]}])
        for i, col in enumerate(categorical_cols)
    ]
    layout = _base_layout(cfg, height=440, title=f"Frecuencias de <b>{categorical_cols[0]}</b>")
    layout["margin"]["b"] = 64
    layout["annotations"] = [_caption_annotation(cfg, cat_caption(categorical_cols[0]))]
    layout["updatemenus"] = [dict(
        buttons=buttons, direction="down", showactive=True, x=1.0, xanchor="right", y=1.18, yanchor="top",
        bgcolor=pal.surface_dark, bordercolor=pal.baseline_dark, font=dict(color=pal.ink_primary_dark, size=12),
    )]
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg), tickangle=-30)
    fig.update_yaxes(**_axis(cfg, "Frecuencia"))
    return fig


# ---------------------------------------------------------------------------
# Correlación / asociación
# ---------------------------------------------------------------------------

def _heatmap_from_matrix(matrix: pd.DataFrame, cfg: EDAConfig, colorscale: list, zmid, zmin, zmax,
                          colorbar_title: str, title: str, hover_label: str) -> go.Figure:
    pal = cfg.palette
    n = len(matrix.columns)
    # Con muchas variables, los números dentro de cada celda se amontonan y
    # se vuelven ilegibles -> se ocultan a partir de cierto tamaño (el color
    # y el hover siguen comunicando el valor exacto).
    show_text = n <= 14
    # El margen izquierdo/inferior se calcula a partir del nombre de columna
    # más largo para que las etiquetas no queden cortadas (además del
    # automargin de cada eje, que ya se encarga de esto en el navegador).
    longest_label = max((len(str(c)) for c in matrix.columns), default=8)

    fig = go.Figure(go.Heatmap(
        z=matrix.values, x=list(matrix.columns), y=list(matrix.index),
        colorscale=colorscale, zmid=zmid, zmin=zmin, zmax=zmax,
        colorbar=dict(title=colorbar_title, tickfont=dict(color=pal.ink_muted), outlinewidth=0),
        text=np.round(matrix.values, 2) if show_text else None,
        texttemplate="%{text}" if show_text else None,
        textfont=dict(size=10, color=pal.ink_primary_dark),
        hovertemplate=f"<b>%{{x}}</b> vs <b>%{{y}}</b><br>{hover_label} = %{{z:.3f}}<extra></extra>",
        xgap=2, ygap=2,
    ))
    layout = _base_layout(cfg, height=max(380, 42 * n), title=title)
    layout["margin"]["l"] = min(180, max(70, longest_label * 6))
    layout["margin"]["b"] = min(160, max(60, longest_label * 5))
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg), tickangle=-40)
    fig.update_yaxes(**_axis(cfg), autorange="reversed")
    return fig


def correlation_heatmap_figure(corr_result, cfg: EDAConfig) -> go.Figure:
    if corr_result is None:
        return empty_figure(cfg, "Se requieren al menos 2 columnas numéricas para calcular correlaciones.")
    return _heatmap_from_matrix(
        corr_result.matrix, cfg, colorscale=cfg.palette.diverging_colorscale(dark=True), zmid=0, zmin=-1, zmax=1,
        colorbar_title="r", title=f"Matriz de correlación ({corr_result.method.capitalize()})", hover_label="r",
    )


def categorical_association_heatmap_figure(matrix: pd.DataFrame | None, cfg: EDAConfig) -> go.Figure:
    if matrix is None:
        return empty_figure(cfg, "Se requieren al menos 2 columnas categóricas para calcular asociación.")
    return _heatmap_from_matrix(
        matrix, cfg, colorscale=cfg.palette.sequential_colorscale(), zmid=None, zmin=0, zmax=1,
        colorbar_title="V", title="Asociación entre variables categóricas (V de Cramér)", hover_label="V de Cramér",
    )


def top_correlation_pairs_figure(corr_result, cfg: EDAConfig) -> go.Figure:
    if corr_result is None or not corr_result.top_pairs:
        return empty_figure(cfg, "Sin pares de variables suficientes.")
    pal = cfg.palette
    pairs = corr_result.top_pairs[:10][::-1]
    labels = [f"{p['a']} · {p['b']}" for p in pairs]
    values = [p["corr"] for p in pairs]
    colors = [pal.categorical_dark[0] if v >= 0 else pal.categorical_dark[7] for v in values]
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h", marker=dict(color=colors),
        text=[f"{v:+.2f}" for v in values], textposition="outside",
        textfont=dict(color=pal.ink_secondary_dark, size=11),
        hovertemplate="<b>%{y}</b><br>r = %{x:.3f}<extra></extra>",
    ))
    fig.update_layout(**_base_layout(cfg, height=max(280, 32 * len(labels)), title="Pares con mayor correlación (|r|)"))
    fig.update_xaxes(**_axis(cfg, "Coeficiente de correlación", zeroline=True), range=[-1.05, 1.05])
    fig.update_yaxes(**_axis(cfg))
    return fig


# ---------------------------------------------------------------------------
# Multivariado: PCA y scatter matrix
# ---------------------------------------------------------------------------

def pca_scree_figure(pca_result, cfg: EDAConfig) -> go.Figure:
    if not pca_result.available:
        return empty_figure(cfg, pca_result.reason_unavailable or "PCA no disponible.")
    pal = cfg.palette
    n = len(pca_result.explained_variance_ratio)
    x = [f"PC{i+1}" for i in range(n)]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=x, y=[v * 100 for v in pca_result.explained_variance_ratio], name="Varianza explicada",
        marker=dict(color=pal.categorical_dark[0]),
        hovertemplate="%{x}<br>Varianza: %{y:.1f}%<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=x, y=[v * 100 for v in pca_result.cumulative_variance], name="Varianza acumulada",
        mode="lines+markers", line=dict(color=pal.categorical_dark[7], width=2),
        marker=dict(size=8), yaxis="y",
        hovertemplate="%{x}<br>Acumulada: %{y:.1f}%<extra></extra>",
    ))
    fig.update_layout(**_base_layout(cfg, height=380, title="Varianza explicada por componente (Scree Plot)", show_legend=True))
    fig.update_xaxes(**_axis(cfg))
    fig.update_yaxes(**_axis(cfg, "% de varianza"), range=[0, 105])
    return fig


def pca_scatter_figure(pca_result, cfg: EDAConfig, color_by: str | None) -> go.Figure:
    if not pca_result.available or pca_result.scores is None or pca_result.scores.shape[1] < 2:
        return empty_figure(cfg, pca_result.reason_unavailable or "PCA no disponible (se requieren >= 2 componentes).")
    pal = cfg.palette
    scores = pca_result.scores
    var = pca_result.explained_variance_ratio

    if color_by and color_by in scores.columns:
        categories = scores[color_by].astype(str)
        uniques = categories.unique()[:8]
        fig = go.Figure()
        for i, cat in enumerate(uniques):
            mask = categories == cat
            fig.add_trace(go.Scatter(
                x=scores.loc[mask, "PC1"], y=scores.loc[mask, "PC2"], mode="markers", name=str(cat),
                marker=dict(size=7, color=pal.categorical_dark[i % len(pal.categorical_dark)],
                             line=dict(width=1, color=pal.surface_dark), opacity=0.85),
                hovertemplate=f"<b>{cat}</b><br>PC1: %{{x:.2f}}<br>PC2: %{{y:.2f}}<extra></extra>",
            ))
        show_legend = True
    else:
        fig = go.Figure(go.Scatter(
            x=scores["PC1"], y=scores["PC2"], mode="markers",
            marker=dict(size=7, color=pal.categorical_dark[0], opacity=0.75, line=dict(width=1, color=pal.surface_dark)),
            hovertemplate="PC1: %{x:.2f}<br>PC2: %{y:.2f}<extra></extra>",
        ))
        show_legend = False

    fig.update_layout(**_base_layout(cfg, height=460, title="Proyección PCA (PC1 vs PC2)", show_legend=show_legend))
    fig.update_xaxes(**_axis(cfg, f"PC1 ({var[0]*100:.1f}% var.)", zeroline=True))
    fig.update_yaxes(**_axis(cfg, f"PC2 ({var[1]*100:.1f}% var.)", zeroline=True))
    return fig


def pca_loadings_figure(pca_result, cfg: EDAConfig, max_labels: int = 15) -> go.Figure:
    if not pca_result.available or pca_result.loadings is None or pca_result.loadings.shape[1] < 2:
        return empty_figure(cfg, pca_result.reason_unavailable or "PCA no disponible.")
    pal = cfg.palette
    loadings = pca_result.loadings

    # Con muchas variables, dibujar todas las flechas amontona las etiquetas
    # en el centro y lo vuelve ilegible -> se muestran solo las de mayor
    # peso (vector más largo = la variable pesa más en PC1/PC2).
    magnitude = (loadings["PC1"] ** 2 + loadings["PC2"] ** 2) ** 0.5
    shown = magnitude.sort_values(ascending=False).head(max_labels).index
    truncated = len(loadings) > len(shown)

    fig = go.Figure()
    for name, row in loadings.iterrows():
        is_shown = name in shown
        fig.add_trace(go.Scatter(
            x=[0, row["PC1"]], y=[0, row["PC2"]], mode="lines+text" if is_shown else "lines", showlegend=False,
            line=dict(color=pal.categorical_dark[2], width=2 if is_shown else 1,
                       ),
            opacity=1.0 if is_shown else 0.25,
            text=["", name] if is_shown else None,
            textposition="top center", textfont=dict(color=pal.ink_secondary_dark, size=10),
            hoverinfo="skip",
        ))

    title = "Círculo de correlación (cargas de las variables)"
    layout = _base_layout(cfg, height=460, title=title)
    if truncated:
        layout["margin"]["b"] = 64
        layout["annotations"] = [_caption_annotation(
            cfg, f"Se etiquetan las {max_labels} variables de mayor peso en PC1/PC2 (de {len(loadings)} totales); "
                 f"el resto se muestra atenuado.")]
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg, "PC1", zeroline=True), range=[-1.1, 1.1])
    fig.update_yaxes(**_axis(cfg, "PC2", zeroline=True), range=[-1.1, 1.1], scaleanchor="x", scaleratio=1)
    return fig


def scatter_matrix_figure(df: pd.DataFrame, cols: list[str], cfg: EDAConfig, color_by: str | None = None) -> go.Figure:
    if len(cols) < 2:
        return empty_figure(cfg, "Se requieren al menos 2 columnas numéricas.")
    pal = cfg.palette
    dims = [dict(label=c, values=df[c]) for c in cols]

    if color_by and color_by in df.columns and df[color_by].nunique() <= 8:
        categories = df[color_by].astype(str)
        uniques = sorted(categories.unique())
        color_map = {cat: pal.categorical_dark[i % len(pal.categorical_dark)] for i, cat in enumerate(uniques)}
        marker_colors = categories.map(color_map)
        fig = go.Figure(go.Splom(
            dimensions=dims, marker=dict(color=marker_colors, size=4, opacity=0.7,
                                          line=dict(width=0.5, color=pal.surface_dark)),
            diagonal=dict(visible=False), showupperhalf=False,
        ))
    else:
        fig = go.Figure(go.Splom(
            dimensions=dims, marker=dict(color=pal.categorical_dark[0], size=4, opacity=0.6,
                                          line=dict(width=0.5, color=pal.surface_dark)),
            diagonal=dict(visible=False), showupperhalf=False,
        ))

    fig.update_layout(**_base_layout(cfg, height=180 * len(cols) + 80, title="Matriz de dispersión (variables numéricas)"))
    fig.update_traces(hoverlabel=dict(bgcolor=pal.surface_dark))

    # Splom genera sus propios ejes numerados (xaxis, xaxis2, xaxis3...) en
    # tiempo de render que `update_xaxes()` no alcanza a estilizar porque no
    # existen todavía en el objeto Python -> se estilizan explícitamente,
    # o de lo contrario Plotly.js los pinta con su tema claro por defecto
    # (grid blanco) sin importar el tema del reporte.
    axis_updates = {}
    for i in range(1, len(cols) + 1):
        suffix = "" if i == 1 else str(i)
        axis_updates[f"xaxis{suffix}"] = dict(**_axis(cfg), tickangle=-30)
        axis_updates[f"yaxis{suffix}"] = dict(**_axis(cfg))
    fig.update_layout(**axis_updates)
    return fig


def parallel_coordinates_figure(df: pd.DataFrame, numeric_cols: list[str], cfg: EDAConfig, color_by: str | None = None) -> go.Figure:
    if len(numeric_cols) < 2:
        return empty_figure(cfg, "Se requieren al menos 2 columnas numéricas.")
    pal = cfg.palette
    subset = df[numeric_cols].dropna()
    if subset.empty:
        return empty_figure(cfg, "No hay filas completas para graficar.")

    line_color = None
    colorscale = None
    colorbar = None
    if color_by and color_by in df.columns and pd.api.types.is_numeric_dtype(df[color_by]):
        line_color = df.loc[subset.index, color_by]
        colorscale = pal.sequential_colorscale()
        colorbar = dict(title=color_by, tickfont=dict(color=pal.ink_muted))
    else:
        line_color = pal.categorical_dark[0]

    dimensions = [dict(label=c, values=subset[c]) for c in numeric_cols]
    line_kwargs = dict(color=line_color)
    if colorscale:
        line_kwargs.update(colorscale=colorscale, showscale=True, colorbar=colorbar)

    fig = go.Figure(go.Parcoords(
        dimensions=dimensions,
        line=line_kwargs,
        labelfont=dict(color=pal.ink_secondary_dark, size=11),
        tickfont=dict(color=pal.ink_muted, size=10),
    ))
    layout = _base_layout(cfg, height=480, title="Coordenadas paralelas (patrones multivariados)")
    # A diferencia de otros gráficos, Parcoords dibuja las etiquetas de sus
    # ejes pegadas al borde superior del área de trazado (no en el margen) ->
    # con el margen por defecto chocan contra el título. Se empuja el área
    # de trazado hacia abajo dándole más margen superior.
    layout["margin"]["t"] = 100
    fig.update_layout(**layout)
    return fig


# ---------------------------------------------------------------------------
# Primitivas reutilizables para análisis de dominio (deportivo, financiero,
# e-commerce, salud, RRHH...) y para planes de análisis a medida
# (ver analysis_plan.py). Todas comparten estética con las figuras de
# arriba: mismo _base_layout/_axis, mismo orden fijo de colores categóricos,
# mismo criterio secuencial/divergente reservado para magnitud/polaridad.
# ---------------------------------------------------------------------------

def grouped_bar_by_category(
    df: pd.DataFrame, cat_col: str, value_col: str, cfg: EDAConfig,
    agg: str = "mean", title: str = "", top_n: int = 12, value_label: str | None = None,
) -> go.Figure:
    """Agrega ``value_col`` por categoría de ``cat_col`` (media/suma/mediana/
    conteo) y la grafica como barras ordenadas de mayor a menor. Es la
    primitiva base de comparaciones tipo 'rendimiento por posición',
    'ventas por región' o 'salario por departamento'."""
    pal = cfg.palette
    clean = df[[cat_col, value_col]].dropna()
    if clean.empty:
        return empty_figure(cfg, f"Sin datos suficientes para agrupar '{value_col}' por '{cat_col}'.")
    grouped = clean.groupby(cat_col)[value_col].agg(agg).sort_values(ascending=False)
    truncated = len(grouped) > top_n
    grouped = grouped.head(top_n)

    colors = [pal.categorical_dark[i % len(pal.categorical_dark)] for i in range(len(grouped))]
    fig = go.Figure(go.Bar(
        x=[str(i) for i in grouped.index], y=grouped.values,
        marker=dict(color=colors, line=dict(width=0)),
        text=[f"{v:,.2f}" for v in grouped.values], textposition="outside",
        textfont=dict(size=11, color=pal.ink_secondary_dark),
        hovertemplate="<b>%{x}</b><br>" + (value_label or value_col) + ": %{y:,.2f}<extra></extra>",
    ))
    layout = _base_layout(cfg, height=420, title=title or f"{value_col} ({agg}) por {cat_col}")
    if truncated:
        layout["margin"]["b"] = 64
        layout["annotations"] = [_caption_annotation(
            cfg, f"Se muestran las {top_n} categorías con mayor '{value_label or value_col}' "
                 f"(de {clean[cat_col].nunique()} totales).")]
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg, cat_col), tickangle=-30)
    fig.update_yaxes(**_axis(cfg, value_label or value_col))
    return fig


def boxplot_by_category(
    df: pd.DataFrame, cat_col: str, value_col: str, cfg: EDAConfig,
    title: str = "", top_n: int = 10,
) -> go.Figure:
    """Distribución de ``value_col`` desagregada por categoría de ``cat_col``
    (un boxplot por grupo). Muestra dispersión y atípicos por grupo, no solo
    el promedio -> más honesto que una barra sola cuando lo que importa es
    la variabilidad dentro de cada grupo (p. ej. equidad salarial por rol)."""
    pal = cfg.palette
    clean = df[[cat_col, value_col]].dropna()
    if clean.empty:
        return empty_figure(cfg, f"Sin datos suficientes para comparar '{value_col}' por '{cat_col}'.")
    order = clean.groupby(cat_col)[value_col].median().sort_values(ascending=False)
    truncated = len(order) > top_n
    categories = list(order.head(top_n).index)

    fig = go.Figure()
    for i, cat in enumerate(categories):
        vals = clean.loc[clean[cat_col] == cat, value_col]
        color = pal.categorical_dark[i % len(pal.categorical_dark)]
        fig.add_trace(go.Box(
            y=vals, name=str(cat), boxpoints="outliers",
            marker=dict(color=color, size=4, outliercolor=pal.status_critical),
            line=dict(color=color, width=2),
        ))
    layout = _base_layout(cfg, height=440, title=title or f"{value_col} por {cat_col}")
    if truncated:
        layout["margin"]["b"] = 64
        layout["annotations"] = [_caption_annotation(
            cfg, f"Se muestran las {top_n} categorías con mediana más alta (de {clean[cat_col].nunique()} totales).")]
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg, cat_col), tickangle=-30)
    fig.update_yaxes(**_axis(cfg, value_col))
    return fig


def scatter_with_trend(
    df: pd.DataFrame, x_col: str, y_col: str, cfg: EDAConfig, color_by: str | None = None,
    title: str = "", show_trend: bool = True, x_label: str | None = None, y_label: str | None = None,
) -> go.Figure:
    """Dispersión entre dos numéricas, con línea de tendencia OLS opcional y
    coloreo por categoría opcional. Cubre relaciones tipo 'minutos jugados
    vs. rendimiento', 'edad vs. desempeño' o 'antigüedad vs. evaluación'."""
    pal = cfg.palette
    clean = df[[x_col, y_col] + ([color_by] if color_by and color_by in df.columns else [])].dropna(subset=[x_col, y_col])
    if len(clean) < 2:
        return empty_figure(cfg, f"Sin datos suficientes para relacionar '{x_col}' y '{y_col}'.")

    fig = go.Figure()
    show_legend = False
    if color_by and color_by in clean.columns and clean[color_by].nunique() <= 8:
        categories = clean[color_by].astype(str)
        for i, cat in enumerate(sorted(categories.unique())):
            mask = categories == cat
            fig.add_trace(go.Scatter(
                x=clean.loc[mask, x_col], y=clean.loc[mask, y_col], mode="markers", name=str(cat),
                marker=dict(size=7, color=pal.categorical_dark[i % len(pal.categorical_dark)],
                            line=dict(width=1, color=pal.surface_dark), opacity=0.85),
                hovertemplate=f"<b>{cat}</b><br>{x_col}: %{{x}}<br>{y_col}: %{{y}}<extra></extra>",
            ))
        show_legend = True
    else:
        fig.add_trace(go.Scatter(
            x=clean[x_col], y=clean[y_col], mode="markers",
            marker=dict(size=7, color=pal.categorical_dark[0], opacity=0.75, line=dict(width=1, color=pal.surface_dark)),
            hovertemplate=f"{x_col}: %{{x}}<br>{y_col}: %{{y}}<extra></extra>",
        ))

    corr_txt = ""
    if show_trend and len(clean) >= 3 and clean[x_col].std() > 0:
        coeffs = np.polyfit(clean[x_col], clean[y_col], deg=1)
        x_line = np.linspace(clean[x_col].min(), clean[x_col].max(), 50)
        y_line = np.polyval(coeffs, x_line)
        fig.add_trace(go.Scatter(
            x=x_line, y=y_line, mode="lines", name="Tendencia",
            line=dict(color=pal.categorical_dark[7], width=2, dash="dash"), hoverinfo="skip",
        ))
        r = float(np.corrcoef(clean[x_col], clean[y_col])[0, 1])
        corr_txt = f"r = {r:+.2f}"

    layout = _base_layout(cfg, height=440, title=title or f"{y_col} vs. {x_col}", show_legend=show_legend)
    if corr_txt:
        layout["margin"]["b"] = 64
        layout["annotations"] = [_caption_annotation(cfg, f"Correlación lineal: {corr_txt}")]
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg, x_label or x_col))
    fig.update_yaxes(**_axis(cfg, y_label or y_col))
    return fig


def bubble_scatter(
    df: pd.DataFrame, x_col: str, y_col: str, size_col: str, cfg: EDAConfig,
    color_by: str | None = None, title: str = "", x_label: str | None = None, y_label: str | None = None,
) -> go.Figure:
    """Dispersión con tamaño de punto como tercera dimensión (p. ej. RFM:
    recencia x frecuencia, tamaño = monto gastado)."""
    pal = cfg.palette
    cols = [x_col, y_col, size_col] + ([color_by] if color_by and color_by in df.columns else [])
    clean = df[cols].dropna()
    if len(clean) < 2:
        return empty_figure(cfg, f"Sin datos suficientes para '{x_col}' x '{y_col}' x '{size_col}'.")

    size_vals = clean[size_col].astype(float)
    span = size_vals.max() - size_vals.min()
    sizes = 8 + (size_vals - size_vals.min()) / span * 32 if span > 0 else pd.Series(16, index=clean.index)

    if color_by and color_by in clean.columns and clean[color_by].nunique() <= 8:
        marker_color = clean[color_by].astype(str).map(
            {cat: pal.categorical_dark[i % len(pal.categorical_dark)]
             for i, cat in enumerate(sorted(clean[color_by].astype(str).unique()))}
        )
    else:
        marker_color = pal.categorical_dark[0]

    fig = go.Figure(go.Scatter(
        x=clean[x_col], y=clean[y_col], mode="markers",
        marker=dict(size=sizes, color=marker_color, opacity=0.7, line=dict(width=1, color=pal.surface_dark)),
        text=[f"{size_col}: {v:,.2f}" for v in size_vals],
        hovertemplate=f"{x_col}: %{{x}}<br>{y_col}: %{{y}}<br>%{{text}}<extra></extra>",
    ))
    fig.update_layout(**_base_layout(cfg, height=460, title=title or f"{y_col} vs. {x_col} (tamaño = {size_col})"))
    fig.update_xaxes(**_axis(cfg, x_label or x_col))
    fig.update_yaxes(**_axis(cfg, y_label or y_col))
    return fig


def ranked_bar(
    df: pd.DataFrame, label_col: str, value_col: str, cfg: EDAConfig,
    top_n: int = 15, ascending: bool = False, title: str = "",
    value_label: str | None = None, show_percentile: bool = False,
) -> go.Figure:
    """Ranking horizontal top-N (goleadores, productos más vendidos, roles
    mejor pagos...). Si ``show_percentile``, agrega el percentil de cada
    valor respecto de TODA la distribución (no solo del top-N) al hover."""
    pal = cfg.palette
    clean = df[[label_col, value_col]].dropna()
    if clean.empty:
        return empty_figure(cfg, f"Sin datos suficientes para rankear '{value_col}'.")
    if clean[label_col].duplicated().any():
        clean = clean.groupby(label_col, as_index=False)[value_col].max()

    full = clean[value_col]
    ranked = clean.sort_values(value_col, ascending=ascending).head(top_n).iloc[::-1]
    percentiles = full.rank(pct=True) * 100

    color = pal.categorical_dark[0] if not ascending else pal.categorical_dark[7]
    hover = f"<b>%{{y}}</b><br>{value_label or value_col}: %{{x:,.2f}}"
    custom = None
    if show_percentile:
        custom = [percentiles.loc[i] for i in ranked.index]
        hover += "<br>Percentil: %{customdata:.0f}"
    hover += "<extra></extra>"

    fig = go.Figure(go.Bar(
        x=ranked[value_col], y=ranked[label_col].astype(str), orientation="h",
        marker=dict(color=color), customdata=custom,
        text=[f"{v:,.2f}" for v in ranked[value_col]], textposition="outside",
        textfont=dict(size=11, color=pal.ink_secondary_dark),
        hovertemplate=hover,
    ))
    fig.update_layout(**_base_layout(cfg, height=max(300, 30 * len(ranked)),
                                      title=title or f"Ranking por {value_label or value_col}"))
    fig.update_xaxes(**_axis(cfg, value_label or value_col))
    fig.update_yaxes(**_axis(cfg))
    return fig


def time_series_line(
    df: pd.DataFrame, date_col: str, value_col: str, cfg: EDAConfig,
    group_by: str | None = None, agg: str = "sum", freq: str = "ME", title: str = "",
    value_label: str | None = None, max_groups: int = 6,
) -> go.Figure:
    """Serie temporal de ``value_col`` agregada por período (``freq``:
    'D' diario, 'W' semanal, 'ME' mensual, 'YE' anual), opcionalmente
    desagregada por una columna categórica (p. ej. una línea por región)."""
    pal = cfg.palette
    clean = df[[date_col, value_col] + ([group_by] if group_by and group_by in df.columns else [])].dropna(subset=[date_col, value_col])
    if clean.empty or clean[date_col].nunique() < 2:
        return empty_figure(cfg, f"Sin suficientes fechas distintas para graficar '{value_col}' en el tiempo.")
    clean = clean.set_index(pd.DatetimeIndex(clean[date_col]))

    fig = go.Figure()
    if group_by and group_by in clean.columns:
        top_groups = clean[group_by].value_counts().head(max_groups).index
        for i, grp in enumerate(top_groups):
            series = clean.loc[clean[group_by] == grp, value_col].resample(freq).agg(agg)
            fig.add_trace(go.Scatter(
                x=series.index, y=series.values, mode="lines+markers", name=str(grp),
                line=dict(color=pal.categorical_dark[i % len(pal.categorical_dark)], width=2), marker=dict(size=5),
                hovertemplate=f"<b>{grp}</b><br>%{{x|%b %Y}}<br>{value_label or value_col}: %{{y:,.2f}}<extra></extra>",
            ))
        show_legend = True
    else:
        series = clean[value_col].resample(freq).agg(agg)
        fig.add_trace(go.Scatter(
            x=series.index, y=series.values, mode="lines+markers",
            line=dict(color=pal.categorical_dark[0], width=2), marker=dict(size=5),
            fill="tozeroy", fillcolor="rgba(57,135,229,0.10)",
            hovertemplate=f"%{{x|%b %Y}}<br>{value_label or value_col}: %{{y:,.2f}}<extra></extra>",
        ))
        show_legend = False

    fig.update_layout(**_base_layout(cfg, height=420, title=title or f"{value_col} en el tiempo", show_legend=show_legend))
    fig.update_xaxes(**_axis(cfg, "Fecha"))
    fig.update_yaxes(**_axis(cfg, value_label or value_col))
    return fig


def distribution_figure(
    series: pd.Series, cfg: EDAConfig, title: str = "", x_label: str | None = None, color_index: int = 0,
) -> go.Figure:
    """Histograma simple de una sola serie (sin selector desplegable), con
    media/mediana/desv. estándar como anotación. Útil para distribuciones
    puntuales que un playbook quiere destacar por sí solas (p. ej.
    distribución de retornos diarios, distribución de ticket promedio)."""
    pal = cfg.palette
    clean = series.dropna().astype(float)
    if clean.empty:
        return empty_figure(cfg, "No hay datos numéricos para graficar.")
    color = pal.categorical_dark[color_index % len(pal.categorical_dark)]
    fig = go.Figure(go.Histogram(
        x=clean, marker=dict(color=color, line=dict(color=pal.surface_dark, width=1)),
        opacity=0.9, nbinsx=40, hovertemplate="Rango: %{x}<br>Frecuencia: %{y}<extra></extra>",
    ))
    caption = f"media={clean.mean():.3g}   mediana={clean.median():.3g}   desv. est.={clean.std():.3g}"
    layout = _base_layout(cfg, height=380, title=title or (x_label or series.name or "Distribución"))
    layout["margin"]["b"] = 64
    layout["annotations"] = [_caption_annotation(cfg, caption)]
    fig.update_layout(**layout)
    fig.update_xaxes(**_axis(cfg, x_label or series.name or "Valor"))
    fig.update_yaxes(**_axis(cfg, "Frecuencia"))
    fig.update_layout(bargap=0.05)
    return fig


def donut_share_figure(
    labels: list, values: list, cfg: EDAConfig, title: str = "", center_label: str | None = None,
) -> go.Figure:
    """Dona de participación por categoría (share de ventas por categoría,
    headcount por departamento, segmentos RFM...). Generaliza
    ``duplicates_donut`` a N categorías con la misma paleta fija."""
    pal = cfg.palette
    if not values or sum(values) == 0:
        return empty_figure(cfg, "Sin datos suficientes para calcular participación.")
    colors = [pal.categorical_dark[i % len(pal.categorical_dark)] for i in range(len(labels))]
    fig = go.Figure(go.Pie(
        labels=[str(l) for l in labels], values=values, hole=0.68,
        marker=dict(colors=colors, line=dict(color=pal.surface_dark, width=2)),
        textinfo="percent", textfont=dict(color=pal.ink_primary_dark, size=12),
        hovertemplate="<b>%{label}</b><br>%{value:,.0f} (%{percent})<extra></extra>",
    ))
    fig.update_layout(**_base_layout(cfg, height=320, title=title, show_legend=True))
    if center_label:
        fig.add_annotation(
            text=center_label, showarrow=False, font=dict(size=15, color=pal.ink_primary_dark),
            xref="paper", yref="paper", x=0.5, y=0.5,
        )
    return fig
