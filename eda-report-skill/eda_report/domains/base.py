"""
Piezas compartidas por todos los "playbooks" de dominio (deportivo,
financiero, e-commerce, salud, RRHH...): la especificación de qué columnas
necesita cada uno (``RoleSpec``), el resolutor que mapea esas necesidades a
columnas reales del CSV (``resolve_roles``) y la estructura común en la que
cada bloque de análisis entrega su gráfico + interpretación
(``RenderedBlock``).

Un playbook de dominio NUNCA dibuja un gráfico "porque sí": cada bloque
declara qué roles necesita, y si ``resolve_roles`` no logra mapearlos a
columnas reales del dataset, el bloque se omite en silencio (ver
``AnalysisBlock.try_build``). Esto es lo que evita forzar el mismo combo de
gráficos en datasets que no tienen las columnas para sustentarlo.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

import pandas as pd
import plotly.graph_objects as go

from eda_report.config import EDAConfig
from eda_report.text_match import alias_match_score, best_alias_match

logger = logging.getLogger(__name__)

# Tipos semánticos aceptados como restricción de un rol (ver
# profiling.ColumnProfile.semantic_type); "any" no filtra por tipo.
RoleDType = str  # "numeric" | "categorical" | "datetime" | "boolean" | "text" | "any"


@dataclass(frozen=True)
class RoleSpec:
    """Un 'concepto' que un playbook necesita encontrar en el dataset,
    p. ej. 'qué columna hace de posición del jugador'."""

    role: str
    aliases: list[str]
    dtype: RoleDType = "any"
    required: bool = False
    # Valores de muestra esperados (en minúscula) que refuerzan la confianza
    # de que una columna categórica cumple este rol, p. ej. position ~
    # {"gk", "df", "mf", "fw", "forward", "midfielder"...}. No es excluyente:
    # solo suma evidencia, no descarta un match por nombre.
    value_hints: tuple[str, ...] = ()
    # Umbral mínimo de score de alias para aceptar la columna candidata.
    min_score: float = 0.4


@dataclass
class RoleMatch:
    role: str
    column: str | None
    score: float
    reason: str


def dtype_matches(dtype: RoleDType, semantic_type: str) -> bool:
    if dtype == "any":
        return True
    if dtype == "numeric":
        return semantic_type in ("numeric", "boolean")
    return semantic_type == dtype


def value_hint_bonus(series: pd.Series, hints: tuple[str, ...]) -> float:
    if not hints:
        return 0.0
    sample = series.dropna().astype(str).str.lower().str.strip()
    if sample.empty:
        return 0.0
    top_values = set(sample.value_counts().head(20).index)
    overlap = sum(1 for v in top_values if any(h in v or v in h for h in hints))
    return min(0.3, 0.15 * overlap)


def resolve_roles(
    df: pd.DataFrame, profile, role_specs: dict[str, RoleSpec]
) -> dict[str, RoleMatch]:
    """
    Mapea cada ``RoleSpec`` a la mejor columna candidata del dataset.

    Cada columna se asigna como máximo a un rol (la de mayor score se queda
    con ella) para no reutilizar, p. ej., la misma columna categórica como
    'posición' y 'equipo' a la vez.
    """
    candidates: list[RoleMatch] = []
    for role, spec in role_specs.items():
        best: RoleMatch | None = None
        for col in df.columns:
            col_profile = profile.columns.get(col)
            if col_profile is None or not dtype_matches(spec.dtype, col_profile.semantic_type):
                continue
            score = best_alias_match(col, spec.aliases)
            if score <= 0:
                continue
            if spec.dtype == "categorical" or col_profile.semantic_type == "categorical":
                score += value_hint_bonus(df[col], spec.value_hints)
            if score < spec.min_score:
                continue
            if best is None or score > best.score:
                best = RoleMatch(role=role, column=col, score=score,
                                  reason=f"'{col}' coincide con alias de '{role}'")
        candidates.append(best or RoleMatch(role=role, column=None, score=0.0, reason="sin columna candidata"))

    # Resuelve conflictos: si dos roles reclaman la misma columna, se la
    # queda el de mayor score y el otro rol queda sin resolver.
    claimed: dict[str, RoleMatch] = {}
    for match in sorted(candidates, key=lambda m: m.score, reverse=True):
        if match.column is None:
            claimed.setdefault(match.role, match)
            continue
        if match.column in {m.column for m in claimed.values() if m.column}:
            claimed[match.role] = RoleMatch(match.role, None, 0.0, f"'{match.column}' ya asignada a otro rol")
        else:
            claimed[match.role] = match

    return {role: claimed[role] for role in role_specs}


@dataclass
class RenderedBlock:
    """Un bloque ya construido: gráfico + interpretación lista para el
    informe. Es el formato común que consumen tanto los playbooks
    prearmados como los planes de análisis a medida (``analysis_plan.py``)."""

    id: str
    title: str
    question: str
    group: str
    fig: go.Figure
    interpretation: str


@dataclass
class AnalysisBlock:
    """Especificación de un bloque de análisis de dominio: qué roles
    necesita, cómo construir el gráfico y cómo interpretarlo."""

    id: str
    title: str
    question: str
    required_roles: list[str]
    build_figure: Callable[[pd.DataFrame, object, dict[str, RoleMatch], EDAConfig], go.Figure]
    interpret: Callable[[pd.DataFrame, object, dict[str, RoleMatch]], str]
    group: str = "Análisis de dominio"

    def try_build(self, df: pd.DataFrame, profile, roles: dict[str, RoleMatch], cfg: EDAConfig) -> RenderedBlock | None:
        missing = [r for r in self.required_roles if roles.get(r) is None or roles[r].column is None]
        if missing:
            logger.info("Bloque '%s' omitido: faltan roles %s", self.id, missing)
            return None
        try:
            fig = self.build_figure(df, profile, roles, cfg)
            if fig is None:
                return None
            text = self.interpret(df, profile, roles)
        except Exception:
            logger.exception("Bloque '%s' falló al construirse, se omite.", self.id)
            return None
        return RenderedBlock(id=self.id, title=self.title, question=self.question,
                              group=self.group, fig=fig, interpretation=text)


def fmt(x: float, decimals: int = 1) -> str:
    """Formatea un número para texto de interpretación ('1234.5' -> '1.234,5'
    no se aplica -- se mantiene formato simple en punto, consistente con el
    resto del reporte)."""
    try:
        return f"{x:,.{decimals}f}"
    except (TypeError, ValueError):
        return str(x)


def best_numeric_role(
    df: pd.DataFrame, profile, aliases: list[str], exclude: set[str], min_score: float = 0.3
) -> str | None:
    """
    Busca la mejor columna numérica candidata a partir de una lista de
    alias (p. ej. ["goals", "gls", "points"] para 'métrica de rendimiento'),
    excluyendo columnas ya usadas por otros roles. Si ninguna columna matchea
    por nombre, no inventa nada: devuelve None (el bloque que la necesite se
    omite en vez de graficar una columna arbitraria).

    Cuando dos columnas empatan en score (p. ej. un dataset con 'goals' Y
    'shots', cada una matcheando EXACTO con su propio alias), el desempate
    es por la posición del alias en la lista, no por el orden de columnas
    del DataFrame -- ese orden es accidental y no debería decidir cuál es
    "la" métrica de rendimiento. El orden de `aliases` sí es intencional
    (quien arma el playbook lo ordena por prioridad semántica, p. ej.
    goles antes que remates).
    """
    best_col, best_score, best_rank = None, 0.0, None
    for col in profile.numeric_cols:
        if col in exclude:
            continue
        col_score, col_rank = 0.0, None
        for rank, alias in enumerate(aliases):
            s = alias_match_score(col, alias)
            if s > col_score:
                col_score, col_rank = s, rank
        if col_score < min_score:
            continue
        if best_col is None or col_score > best_score or (col_score == best_score and col_rank < best_rank):
            best_col, best_score, best_rank = col, col_score, col_rank
    return best_col
