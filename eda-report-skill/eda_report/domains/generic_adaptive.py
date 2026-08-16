"""
Playbook de respaldo cuando ningún dominio prearmado encaja con confianza
(ver ``domain_detection.py``) y no se dispone de un plan de análisis a
medida (``analysis_plan.py``) para ese dataset puntual.

A diferencia del resto de los playbooks, este no busca columnas por alias
de dominio: razona por TIPO SEMÁNTICO de columna (numérica/categórica/
fecha) y arma preguntas genéricas pero dirigidas -- tendencia en el tiempo
si hay fecha, comparación entre grupos si hay categóricas de cardinalidad
razonable, relación entre las dos numéricas más correlacionadas -- en vez
de repetir histograma+boxplot para cada columna sin distinción. Solo si
nada de eso aplica cae a una versión reducida (no exhaustiva) del análisis
univariado clásico, limitada a las columnas más informativas.
"""

from __future__ import annotations

from eda_report import plots
from eda_report.domains.base import RenderedBlock, fmt
from eda_report.stats_multivariate import compute_correlation, exclude_identifier_columns

DOMAIN = "generic"
LABEL = "Exploración adaptativa"
ROLE_SPECS: dict = {}


def _top_variance_numeric(df, profile, cols, exclude: set[str] = frozenset()) -> list[str]:
    usable = [c for c in cols if c not in exclude]
    return sorted(usable, key=lambda c: profile.columns[c].stats.get("std", 0), reverse=True)


def build_blocks(df, profile, cfg):
    blocks: list[RenderedBlock] = []
    used: set[str] = set()
    numeric_cols = exclude_identifier_columns(profile.numeric_cols, profile)
    ranked_numeric = _top_variance_numeric(df, profile, numeric_cols)
    reasonable_cats = [c for c in profile.categorical_cols if 2 <= profile.columns[c].n_unique <= 8]

    # 1) Tendencia temporal: si hay fecha + numérica, es casi siempre la
    #    pregunta más informativa disponible (¿esto sube, baja, es estable?).
    if profile.datetime_cols and ranked_numeric:
        date_col = profile.datetime_cols[0]
        val_col = ranked_numeric[0]
        fig = plots.time_series_line(df, date_col, val_col, cfg, agg="mean", freq="ME")
        clean = df[[date_col, val_col]].dropna().sort_values(date_col)
        if len(clean) > 1:
            delta = clean[val_col].iloc[-1] - clean[val_col].iloc[0]
            trend = "creció" if delta > 0 else ("decreció" if delta < 0 else "se mantuvo estable")
            text = (f"'{val_col}' {trend} a lo largo del período cubierto por '{date_col}' "
                    f"({fmt(clean[val_col].iloc[0])} -> {fmt(clean[val_col].iloc[-1])}). Se eligió esta variable "
                    f"por ser la numérica de mayor varianza del dataset; conviene repetir el gráfico con otras "
                    f"columnas relevantes al negocio si esta no es la métrica de interés principal.")
            blocks.append(RenderedBlock("tendencia_temporal", f"Tendencia de {val_col} en el tiempo",
                                         "¿Esta variable sube, baja o se mantiene estable en el tiempo?",
                                         "Exploración adaptativa", fig, text))
            used.add(val_col)

    # 2) Comparación entre grupos: categóricas de cardinalidad manejable
    #    (ni binaria trivial ni texto libre) cruzadas con la numérica más
    #    variable que no se haya usado ya arriba.
    remaining_numeric = _top_variance_numeric(df, profile, numeric_cols, exclude=used)
    for cat_col in reasonable_cats[:2]:
        if not remaining_numeric:
            break
        val_col = remaining_numeric[0]
        fig = plots.grouped_bar_by_category(df, cat_col, val_col, cfg, agg="mean")
        means = df.groupby(cat_col)[val_col].mean().sort_values(ascending=False)
        text = (f"'{means.index[0]}' es la categoría de '{cat_col}' con mayor '{val_col}' promedio "
                f"({fmt(means.iloc[0])} vs. {fmt(means.mean())} de media general). Se comparan estas dos columnas "
                f"por ser, respectivamente, la categórica de cardinalidad más manejable y la numérica más variable "
                f"del dataset -- revisar si son las más relevantes para la pregunta de negocio real.")
        blocks.append(RenderedBlock(f"comparacion_{cat_col}", f"{val_col} por {cat_col}",
                                     f"¿'{val_col}' varía según '{cat_col}'?", "Exploración adaptativa", fig, text))
        used.add(val_col)
        remaining_numeric = _top_variance_numeric(df, profile, numeric_cols, exclude=used)

    # 3) Relación numérica más fuerte disponible (si la hay), en vez de
    #    mostrar la matriz de correlación completa como único análisis.
    corr = compute_correlation(df, numeric_cols) if len(numeric_cols) >= 2 else None
    if corr and corr.top_pairs and abs(corr.top_pairs[0]["corr"]) > 0.5:
        top = corr.top_pairs[0]
        fig = plots.scatter_with_trend(df, top["a"], top["b"], cfg)
        strength = "fuerte" if abs(top["corr"]) >= 0.7 else "moderada"
        text = (f"'{top['a']}' y '{top['b']}' tienen la relación lineal más {strength} del dataset "
                f"(r={fmt(top['corr'], 2)}). Vale la pena entender si esta relación es esperable por cómo se "
                f"definen ambas variables o si revela algo nuevo sobre los datos.")
        blocks.append(RenderedBlock("relacion_numerica", f"{top['a']} vs. {top['b']}",
                                     "¿Cuál es la relación numérica más fuerte del dataset?",
                                     "Exploración adaptativa", fig, text))

    # 4) Red de seguridad: si nada de lo anterior aplicó (dataset sin fechas,
    #    sin categóricas de cardinalidad razonable y sin correlaciones
    #    fuertes), se muestra un univariado reducido -- las 3 numéricas de
    #    mayor varianza, no todas -- para no dejar el informe vacío.
    if not blocks:
        for col in ranked_numeric[:3]:
            fig = plots.distribution_figure(df[col], cfg, title=f"Distribución de {col}")
            text = (f"No se detectó una fecha, una categoría de cardinalidad manejable ni una correlación fuerte "
                    f"para dirigir el análisis, así que se muestra la distribución de '{col}' (una de las "
                    f"numéricas de mayor varianza) como punto de partida exploratorio.")
            blocks.append(RenderedBlock(f"distribucion_{col}", f"Distribución de {col}",
                                         f"¿Cómo se distribuyen los valores de '{col}'?",
                                         "Exploración adaptativa", fig, text))

    return blocks, {}


def key_findings(df, profile, roles) -> list[dict]:
    return []


def next_steps(df, profile, roles) -> list[str]:
    return [
        "Este dataset no encajó con confianza en ningún dominio prearmado (deportivo/financiero/e-commerce/"
        "salud/RRHH): si conocés su contexto real, indicá el dominio manualmente o describí de qué se trata "
        "para poder construir un análisis más dirigido.",
        "Revisar si alguna de las columnas categóricas o de fecha excluidas del análisis automático (por "
        "cardinalidad muy alta/baja) es en realidad la clave para segmentar el negocio.",
    ]
