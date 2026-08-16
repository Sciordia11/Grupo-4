"""
Planes de análisis a medida.

Cuando un dataset no encaja con confianza en ningún playbook prearmado
(``domains/``), la Skill de EDA (ver `.claude/skills/eda-contextual/`) le
pide a Claude que razone desde cero sobre qué preguntas tiene sentido
responder con ESE dataset puntual, y que las exprese como un
``AnalysisPlan``: una lista de bloques declarativos que referencian las
mismas primitivas de gráfico reutilizables que usan los playbooks
prearmados (``plots.py``), con la interpretación de 2-4 líneas escrita por
Claude a partir de los datos reales -- no un texto enlatado.

Este módulo NO decide qué graficar ni escribe interpretaciones: solo
valida y ejecuta el plan que Claude produjo, con el mismo motor de
renderizado (y por lo tanto la misma estética) que el resto del reporte.
Ver `.claude/skills/eda-contextual/references/schema_plan.md` para el
formato exacto y ejemplos.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import pandas as pd

from eda_report import plots
from eda_report.config import EDAConfig
from eda_report.domains.base import RenderedBlock

logger = logging.getLogger(__name__)


@dataclass
class PlanBlock:
    id: str
    title: str
    question: str
    chart: str
    args: dict = field(default_factory=dict)
    interpretation: str = ""
    group: str = "Análisis específico del dataset"


@dataclass
class AnalysisPlan:
    context_note: str                        # razonamiento de Claude sobre de qué trata el dataset
    domain_label: str                         # etiqueta libre (p. ej. "Catálogo bibliotecario")
    blocks: list[PlanBlock] = field(default_factory=list)
    key_findings: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)


def _adapt_grouped_bar(df, cfg, args):
    return plots.grouped_bar_by_category(
        df, args["cat_col"], args["value_col"], cfg, agg=args.get("agg", "mean"),
        title=args.get("title", ""), top_n=args.get("top_n", 12), value_label=args.get("value_label"))


def _adapt_boxplot(df, cfg, args):
    return plots.boxplot_by_category(
        df, args["cat_col"], args["value_col"], cfg, title=args.get("title", ""), top_n=args.get("top_n", 10))


def _adapt_scatter_trend(df, cfg, args):
    return plots.scatter_with_trend(
        df, args["x_col"], args["y_col"], cfg, color_by=args.get("color_by"), title=args.get("title", ""),
        show_trend=args.get("show_trend", True), x_label=args.get("x_label"), y_label=args.get("y_label"))


def _adapt_bubble(df, cfg, args):
    return plots.bubble_scatter(
        df, args["x_col"], args["y_col"], args["size_col"], cfg, color_by=args.get("color_by"),
        title=args.get("title", ""), x_label=args.get("x_label"), y_label=args.get("y_label"))


def _adapt_ranked_bar(df, cfg, args):
    return plots.ranked_bar(
        df, args["label_col"], args["value_col"], cfg, top_n=args.get("top_n", 15),
        ascending=args.get("ascending", False), title=args.get("title", ""),
        value_label=args.get("value_label"), show_percentile=args.get("show_percentile", False))


def _adapt_time_series(df, cfg, args):
    return plots.time_series_line(
        df, args["date_col"], args["value_col"], cfg, group_by=args.get("group_by"),
        agg=args.get("agg", "sum"), freq=args.get("freq", "ME"), title=args.get("title", ""),
        value_label=args.get("value_label"), max_groups=args.get("max_groups", 6))


def _adapt_distribution(df, cfg, args):
    return plots.distribution_figure(
        df[args["column"]], cfg, title=args.get("title", ""), x_label=args.get("x_label"),
        color_index=args.get("color_index", 0))


def _adapt_donut(df, cfg, args):
    label_col, value_col = args["label_col"], args.get("value_col")
    s = df.groupby(label_col)[value_col].sum().sort_values(ascending=False) if value_col else df[label_col].value_counts()
    return plots.donut_share_figure(list(s.index), list(s.values), cfg, title=args.get("title", ""),
                                     center_label=args.get("center_label"))


# Nombre de bloque de plan -> (función que lo construye, columnas que debe
# tener el dataset para que el bloque sea válido). El segundo elemento se
# usa en validate_plan() para dar un error claro ANTES de renderizar, en
# vez de fallar a mitad de la generación del HTML.
CHART_REGISTRY: dict[str, tuple[Callable[[pd.DataFrame, EDAConfig, dict], object], list[str]]] = {
    "grouped_bar_by_category": (_adapt_grouped_bar, ["cat_col", "value_col"]),
    "boxplot_by_category": (_adapt_boxplot, ["cat_col", "value_col"]),
    "scatter_with_trend": (_adapt_scatter_trend, ["x_col", "y_col"]),
    "bubble_scatter": (_adapt_bubble, ["x_col", "y_col", "size_col"]),
    "ranked_bar": (_adapt_ranked_bar, ["label_col", "value_col"]),
    "time_series_line": (_adapt_time_series, ["date_col", "value_col"]),
    "distribution": (_adapt_distribution, ["column"]),
    "donut_share": (_adapt_donut, ["label_col"]),
}


def validate_plan(df: pd.DataFrame, plan: AnalysisPlan) -> list[str]:
    """Devuelve la lista de problemas encontrados (vacía si el plan es
    válido): charts desconocidos y columnas referenciadas que no existen
    en el dataset. Pensado para correrse ANTES de generar el reporte, para
    que quien autoró el plan (Claude) pueda corregirlo de inmediato."""
    problems = []
    for block in plan.blocks:
        if block.chart not in CHART_REGISTRY:
            problems.append(f"Bloque '{block.id}': chart desconocido '{block.chart}'. "
                             f"Opciones: {list(CHART_REGISTRY)}")
            continue
        _, required_arg_keys = CHART_REGISTRY[block.chart]
        for key in required_arg_keys:
            col = block.args.get(key)
            if col is None:
                problems.append(f"Bloque '{block.id}': falta el argumento requerido '{key}' para chart '{block.chart}'.")
            elif col not in df.columns:
                problems.append(f"Bloque '{block.id}': la columna '{col}' (argumento '{key}') no existe en el dataset.")
        if not block.interpretation or len(block.interpretation.strip()) < 10:
            problems.append(f"Bloque '{block.id}': falta interpretación (2-4 líneas) o es demasiado corta.")
    return problems


def render_plan(df: pd.DataFrame, profile, cfg: EDAConfig, plan: AnalysisPlan) -> list[RenderedBlock]:
    rendered: list[RenderedBlock] = []
    for block in plan.blocks:
        adapter = CHART_REGISTRY.get(block.chart)
        if adapter is None:
            logger.warning("Bloque '%s' con chart desconocido '%s', se omite.", block.id, block.chart)
            continue
        build_fn, _ = adapter
        try:
            fig = build_fn(df, cfg, block.args)
        except Exception:
            logger.exception("Bloque '%s' del plan falló al renderizarse, se omite.", block.id)
            continue
        if fig is None:
            continue
        rendered.append(RenderedBlock(id=block.id, title=block.title, question=block.question,
                                       group=block.group, fig=fig, interpretation=block.interpretation))
    return rendered


def load_plan(path: str | Path) -> AnalysisPlan:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    blocks = [PlanBlock(**b) for b in data.get("blocks", [])]
    return AnalysisPlan(
        context_note=data.get("context_note", ""),
        domain_label=data.get("domain_label", "Análisis a medida"),
        blocks=blocks,
        key_findings=data.get("key_findings", []),
        next_steps=data.get("next_steps", []),
    )
