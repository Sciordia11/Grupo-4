"""
Playbook deportivo: rendimiento de jugadores/equipos.

Preguntas que intenta responder (no estadística genérica, sino específica
del dominio): ¿el rendimiento varía por posición/rol? ¿quién rinde más en
relación a los minutos que jugó (no solo en total)? ¿quiénes lideran el
ranking? ¿hay un patrón de rendimiento según la edad?
"""

from __future__ import annotations

from eda_report import plots
from eda_report.domains.base import AnalysisBlock, RoleMatch, RoleSpec, best_numeric_role, fmt, resolve_roles

DOMAIN = "sports"
LABEL = "Deportivo"

ROLE_SPECS: dict[str, RoleSpec] = {
    # OJO: "name" a secas queda deliberadamente afuera de los alias -- en
    # datasets con muchas columnas "*_name" (equipo, estadio, árbitro...)
    # matcheaba cualquiera de ellas como si fuera el jugador.
    "player": RoleSpec("player", ["player", "player_name", "jugador", "nombre_jugador", "athlete"],
                        dtype="any", required=True),
    "team": RoleSpec("team", ["team", "team_name", "equipo", "club"], dtype="categorical"),
    "position": RoleSpec("position", ["position", "position_name", "posicion", "pos", "role"], dtype="categorical",
                          value_hints=("gk", "df", "mf", "fw", "forward", "midfielder", "defender", "goalkeeper",
                                       "delantero", "defensor", "mediocampista", "arquero", "portero")),
    "minutes": RoleSpec("minutes", ["minutes", "minutes_played", "minutos", "min_jugados", "mins", "minute"],
                         dtype="numeric"),
    "age": RoleSpec("age", ["age", "edad"], dtype="numeric"),
}

_PERFORMANCE_ALIASES = [
    "goals", "gls", "goles", "assists", "asistencias", "points", "puntos", "rating", "score",
    "xg", "xa", "shots", "tiros", "passes", "pases", "tackles", "wins", "victorias",
]


def _resolve(df, profile):
    roles = resolve_roles(df, profile, ROLE_SPECS)
    used_cols = {m.column for m in roles.values() if m.column}
    perf_col = best_numeric_role(df, profile, _PERFORMANCE_ALIASES, used_cols)
    is_guess = perf_col is None
    if is_guess:
        # Sin alias reconocible (goles/asistencias/puntos/...): última
        # opción, la numérica de mayor varianza que no sea minutos/edad/ID.
        # Se marca explícitamente como "adivinada" para que las
        # interpretaciones lo digan en vez de sonar tan seguras como
        # cuando sí hubo un alias de rendimiento reconocible.
        candidates = [c for c in profile.numeric_cols
                      if c not in used_cols and profile.columns[c].pct_unique < 95]
        if candidates:
            perf_col = max(candidates, key=lambda c: profile.columns[c].stats.get("std", 0))
    reason = "sin candidato" if perf_col is None else ("adivinada sin alias reconocible" if is_guess else "alias de rendimiento reconocido")
    roles["performance"] = RoleMatch("performance", perf_col, 1.0 if perf_col else 0.0, reason)
    return roles


def _guess_caveat(roles) -> str:
    perf = roles.get("performance")
    if perf and perf.reason == "adivinada sin alias reconocible":
        return (f" (Nota: no se encontró una columna de rendimiento deportivo reconocible por nombre -- "
                f"se usó '{perf.column}' por ser la numérica de mayor varianza disponible; revisar si es la "
                f"métrica correcta para este análisis.)")
    return ""


def _blocks() -> list[AnalysisBlock]:
    def fig_by_position(df, profile, roles, cfg):
        return plots.grouped_bar_by_category(
            df, roles["position"].column, roles["performance"].column, cfg, agg="mean",
            title=f"{roles['performance'].column} promedio por {roles['position'].column}")

    def interp_by_position(df, profile, roles):
        col, metric = roles["position"].column, roles["performance"].column
        means = df.groupby(col)[metric].mean().sort_values(ascending=False)
        top = means.index[0]
        return (f"'{top}' es la posición con mayor promedio de {metric} ({fmt(means.iloc[0])} vs. "
                f"{fmt(means.mean())} de media general). Como el rol de cada posición condiciona qué se espera "
                f"de un jugador, comparar sin segmentar por posición mezclaría perfiles muy distintos y "
                f"distorsionaría cualquier lectura de rendimiento.") + _guess_caveat(roles)

    def fig_efficiency(df, profile, roles, cfg):
        return plots.scatter_with_trend(
            df, roles["minutes"].column, roles["performance"].column, cfg,
            color_by=roles["position"].column if roles["position"].column else None,
            title=f"{roles['performance'].column} vs. {roles['minutes'].column} jugados")

    def interp_efficiency(df, profile, roles):
        mins, metric = roles["minutes"].column, roles["performance"].column
        clean = df[[mins, metric]].dropna()
        r = clean[mins].corr(clean[metric]) if len(clean) > 2 else float("nan")
        rel = "más minutos tienden a acompañarse de más producción" if r == r and r > 0.3 else \
              ("no hay una relación lineal clara entre minutos y producción" if r == r else "no hay datos suficientes")
        return (f"{rel.capitalize()} (r={fmt(r, 2)}). Mirar {metric} en función de los minutos jugados, y no en "
                f"valor absoluto, es clave para no confundir 'jugó mucho' con 'rindió mucho': permite detectar "
                f"jugadores eficientes con pocos minutos frente a otros que solo acumulan volumen.") + _guess_caveat(roles)

    def fig_ranking(df, profile, roles, cfg):
        return plots.ranked_bar(df, roles["player"].column, roles["performance"].column, cfg,
                                 top_n=15, show_percentile=True,
                                 title=f"Ranking por {roles['performance'].column}")

    def interp_ranking(df, profile, roles):
        col, metric = roles["player"].column, roles["performance"].column
        clean = df[[col, metric]].dropna()
        if clean.empty:
            return "Sin datos suficientes para rankear jugadores."
        agg = clean.groupby(col)[metric].max().sort_values(ascending=False)
        leader = agg.index[0]
        gap = (agg.iloc[0] - agg.iloc[1]) if len(agg) > 1 else 0
        # La referencia al gráfico de eficiencia solo tiene sentido si ESE
        # bloque efectivamente se generó (requiere la columna 'minutes',
        # que no siempre está disponible -- referenciar un gráfico que no
        # existe en el informe sería peor que no decir nada).
        caveat = (" Un ranking simple, sin embargo, no controla por minutos jugados ni por posición -- "
                  "conviene leerlo junto al gráfico de eficiencia de arriba.") if roles["minutes"].column else ""
        return f"'{leader}' lidera el ranking de {metric} con {fmt(agg.iloc[0])}, {fmt(gap)} por encima del " \
               f"segundo puesto.{caveat}" + _guess_caveat(roles)

    def fig_age(df, profile, roles, cfg):
        return plots.scatter_with_trend(df, roles["age"].column, roles["performance"].column, cfg,
                                         title=f"{roles['performance'].column} vs. {roles['age'].column}")

    def interp_age(df, profile, roles):
        age, metric = roles["age"].column, roles["performance"].column
        clean = df[[age, metric]].dropna()
        r = clean[age].corr(clean[metric]) if len(clean) > 2 else float("nan")
        if r == r and abs(r) > 0.3:
            direction = "mejora" if r > 0 else "declina"
            txt = f"el rendimiento tiende a {direction} con la edad (r={fmt(r, 2)})"
        else:
            txt = "no se observa una relación edad-rendimiento fuerte"
        return (f"En este dataset, {txt}. Este tipo de curva suele usarse para estimar el rango de edad de "
                f"mayor productividad de un plantel y para poner en contexto a jugadores jóvenes o veteranos "
                f"que se desvían del patrón general.") + _guess_caveat(roles)

    return [
        AnalysisBlock("rendimiento_por_posicion", "Rendimiento por posición",
                       "¿El rendimiento varía según el rol/posición del jugador?",
                       ["position", "performance"], fig_by_position, interp_by_position),
        AnalysisBlock("eficiencia_vs_minutos", "Rendimiento vs. minutos jugados",
                       "¿El rendimiento es proporcional al tiempo en cancha, o hay jugadores más eficientes?",
                       ["minutes", "performance"], fig_efficiency, interp_efficiency),
        AnalysisBlock("ranking_jugadores", "Ranking de jugadores",
                       "¿Quiénes lideran el dataset en la métrica de rendimiento disponible?",
                       ["player", "performance"], fig_ranking, interp_ranking),
        AnalysisBlock("edad_vs_rendimiento", "Edad vs. rendimiento",
                       "¿Existe un patrón de rendimiento asociado a la edad del jugador?",
                       ["age", "performance"], fig_age, interp_age),
    ]


def build_blocks(df, profile, cfg):
    roles = _resolve(df, profile)
    rendered = [b.try_build(df, profile, roles, cfg) for b in _blocks()]
    return [r for r in rendered if r is not None], roles


def key_findings(df, profile, roles) -> list[dict]:
    findings = []
    metric = roles.get("performance").column if roles.get("performance") else None
    if metric and roles.get("player") and roles["player"].column:
        clean = df[[roles["player"].column, metric]].dropna()
        if not clean.empty:
            agg = clean.groupby(roles["player"].column)[metric].max().sort_values(ascending=False)
            findings.append({"icon": "⚽", "level": "info",
                              "text": f"'{agg.index[0]}' lidera el dataset en '{metric}' con {fmt(agg.iloc[0])}."})
    if roles.get("position") and roles["position"].column and metric:
        means = df.groupby(roles["position"].column)[metric].mean().sort_values(ascending=False)
        if len(means):
            findings.append({"icon": "•", "level": "info",
                              "text": f"La posición '{means.index[0]}' promedia el {metric} más alto ({fmt(means.iloc[0])})."})
    return findings


def next_steps(df, profile, roles) -> list[str]:
    steps = []
    if roles.get("minutes") and roles["minutes"].column and roles.get("performance") and roles["performance"].column:
        steps.append(f"Normalizar '{roles['performance'].column}' por 90 minutos jugados para comparar jugadores "
                      f"con distinta carga de minutos en igualdad de condiciones.")
    if roles.get("position") and roles["position"].column:
        steps.append("Repetir el análisis de rendimiento segmentando también por equipo/temporada, si el dataset "
                      "abarca más de una, para descartar que el efecto observado sea solo de una posición puntual.")
    steps.append("Si el dataset incluye eventos crudos (una fila por acción, con coordenadas x/y), vale la pena un "
                  "análisis adicional de mapas de calor/zonas de acción, no cubierto por este informe agregado.")
    return steps
