"""
Detección de dominio: reúne EVIDENCIA sobre de qué podría tratarse el
dataset (nombres de columna, tipos, valores de muestra, forma de las
filas). Deliberadamente NO es quien toma la decisión final.

Este pipeline se usa como una Skill de Claude Code (ver
`.claude/skills/eda-contextual/SKILL.md`): la heurística de este módulo le
da a Claude un punto de partida rápido y transparente -- qué dominio parece
más probable y por qué, columna por columna -- pero es Claude quien lee esa
evidencia, la contrasta con lo que ve en los datos, y decide el dominio
final (confirmando el top de la heurística, corrigiéndolo, o declarando un
dominio no catalogado y razonando desde cero). Si el pipeline se corre
fuera de una sesión de Claude Code (script suelto, sin --domain ni --plan),
se usa el top de esta heurística como mejor esfuerzo, dejándolo explícito
en el reporte como una detección automática sin revisión.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from eda_report.domains.base import dtype_matches, value_hint_bonus
from eda_report.text_match import best_alias_match, looks_like_identifier_name

# Umbral mínimo de score normalizado para considerar un dominio "detectado
# con confianza", y margen mínimo que debe sacarle al segundo puesto para
# no quedar en un empate ambiguo entre dos dominios plausibles.
_CONFIDENCE_THRESHOLD = 0.35
_MARGIN_OVER_RUNNER_UP = 1.3


@dataclass
class ColumnMatch:
    column: str
    role: str
    score: float


@dataclass
class DomainScore:
    domain: str
    label: str
    score: float
    matched: list[ColumnMatch] = field(default_factory=list)


@dataclass
class GrainHint:
    description: str
    basis: str


@dataclass
class DetectionResult:
    scores: list[DomainScore]           # ordenados de mayor a menor score
    best_effort_domain: str | None      # top domain si supera el umbral de confianza; si no, None
    confidence: str                     # "alta" | "media" | "baja" | "sin dominio claro"
    grain: GrainHint | None = None


def _score_domain(df: pd.DataFrame, profile, module) -> DomainScore:
    role_specs = getattr(module, "ROLE_SPECS", {})
    if not role_specs:
        return DomainScore(module.DOMAIN, module.LABEL, 0.0, [])

    total_weight = 0.0
    gained = 0.0
    matched: list[ColumnMatch] = []
    for role, spec in role_specs.items():
        weight = 1.0 if spec.required else 0.6
        total_weight += weight
        best_col, best_score = None, 0.0
        for col in df.columns:
            col_profile = profile.columns.get(col)
            if col_profile is None or not dtype_matches(spec.dtype, col_profile.semantic_type):
                continue
            score = best_alias_match(col, spec.aliases)
            if score <= 0:
                continue
            if col_profile.semantic_type == "categorical":
                score += value_hint_bonus(df[col], spec.value_hints)
            if score > best_score:
                best_col, best_score = col, score
        if best_col and best_score >= spec.min_score:
            gained += weight * min(1.0, best_score)
            matched.append(ColumnMatch(best_col, role, round(min(1.0, best_score), 2)))

    norm_score = gained / total_weight if total_weight else 0.0
    return DomainScore(module.DOMAIN, module.LABEL, round(norm_score, 3), matched)


def _grain_hint(df: pd.DataFrame, profile) -> GrainHint | None:
    """
    Estima si el dataset es 'granular' (una fila por evento/registro, con un
    identificador de entidad muy repetido -- p. ej. datos de eventos
    deportivos con varias filas por jugador) o 'de entidad' (una fila por
    entidad única -- p. ej. un ranking de jugadores con una fila por
    jugador). Esto importa porque el mismo dominio requiere análisis
    distintos según el grano (agregados vs. mapas de eventos), y se lo
    entrega a Claude como contexto adicional, no como una decisión cerrada.

    Solo se apoya en columnas cuyo NOMBRE sugiere que identifican una
    entidad (contienen la palabra 'id', o alias equivalentes como 'code'/
    'codigo'/'key'): una categórica de baja cardinalidad (p. ej. 'region'
    con 5 valores) también se repite mucho por fila, pero repetirse no la
    convierte en un identificador -- por eso NO se usa como señal de grano.
    Si no hay ninguna columna así, se prefiere no afirmar nada a adivinar.
    """
    if profile.n_rows == 0:
        return None
    id_like = [
        c for c in profile.columns.values()
        if 0 < c.n_unique < profile.n_rows
        and c.semantic_type in ("numeric", "text", "categorical")
        and looks_like_identifier_name(c.name)
    ]
    if not id_like:
        return None

    # Entre varias columnas "*_id" (común en datos ya desnormalizados: un
    # dataset de eventos tiene 'match_id', 'player_id', 'type_id',
    # 'outcome_id'...), la que MENOS valores únicos tiene suele ser en
    # realidad un código de categoría (ej. 'pass_height_id' con 3 valores),
    # no un identificador de entidad real -- citarla como evidencia de
    # "grano" es técnicamente cierto pero poco informativo. Se prefiere la
    # de MAYOR cardinalidad entre las que igual califican como repetidas
    # (>=5 veces en promedio): es la que mejor representa la entidad real
    # del dataset (ej. 'player_id' antes que 'pass_height_id').
    repeated = [c for c in id_like if profile.n_rows / c.n_unique >= 5]
    if repeated:
        chosen = max(repeated, key=lambda c: c.n_unique)
        avg_repeats = profile.n_rows / chosen.n_unique
        return GrainHint(
            f"Probablemente granular: el identificador '{chosen.name}' se repite en promedio "
            f"{avg_repeats:.1f} veces -> cada fila parece ser un evento/registro, no una entidad resumida.",
            f"'{chosen.name}' tiene {chosen.n_unique} valores únicos en {profile.n_rows} filas",
        )
    chosen = max(id_like, key=lambda c: c.n_unique)
    avg_repeats = profile.n_rows / chosen.n_unique if chosen.n_unique else 1
    return GrainHint(
        f"Probablemente una fila por entidad (el identificador '{chosen.name}' casi no se repite).",
        f"'{chosen.name}' se repite en promedio ~{avg_repeats:.1f} veces",
    )


def detect_domain(df: pd.DataFrame, profile) -> DetectionResult:
    from eda_report.domains.registry import REGISTRY  # import diferido: evita ciclo de import

    scores = sorted((_score_domain(df, profile, module) for module in REGISTRY.values()),
                     key=lambda s: s.score, reverse=True)

    best_effort = None
    confidence = "sin dominio claro"
    if scores:
        top, runner_up = scores[0], (scores[1].score if len(scores) > 1 else 0.0)
        clears_margin = runner_up == 0 or top.score >= runner_up * _MARGIN_OVER_RUNNER_UP
        if top.score >= _CONFIDENCE_THRESHOLD and clears_margin:
            best_effort = top.domain
            confidence = "alta" if top.score >= 0.6 else "media"
        elif top.score >= _CONFIDENCE_THRESHOLD * 0.7:
            confidence = "baja"

    return DetectionResult(scores=scores, best_effort_domain=best_effort, confidence=confidence,
                            grain=_grain_hint(df, profile))


def evidence_lines(result: DetectionResult) -> list[str]:
    """Texto legible de la evidencia, para --inspect y para la sección
    'Contexto del dataset' del reporte cuando no interviene un plan de
    Claude con su propio razonamiento."""
    lines = []
    for s in result.scores[:5]:
        if s.score <= 0:
            continue
        cols = ", ".join(f"'{m.column}'→{m.role}" for m in s.matched[:5])
        lines.append(f"{s.label} (score={s.score:.2f}): {cols or 'sin columnas reconocidas'}")
    if result.grain:
        lines.append(f"Grano de los datos: {result.grain.description}")
    return lines
