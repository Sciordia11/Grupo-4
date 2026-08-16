"""
Playbook salud/clínico: indicadores de pacientes.

Preguntas específicas del dominio: ¿un indicador clínico difiere entre
grupos (diagnóstico, tratamiento, sexo...)? ¿cómo se relacionan dos
indicadores entre sí? ¿los valores atípicos son ruido de captura o
podrían ser clínicamente relevantes (y por eso NO deberían descartarse
sin revisión)?
"""

from __future__ import annotations

from eda_report import plots
from eda_report.domains.base import AnalysisBlock, RoleMatch, RoleSpec, best_numeric_role, fmt, resolve_roles

DOMAIN = "health"
LABEL = "Salud / Clínico"

ROLE_SPECS: dict[str, RoleSpec] = {
    # "status"/"gender" a secas quedan afuera a propósito: son demasiado
    # genéricos (cualquier dataset con un 'match_status' o 'order_status'
    # los matchea) y no son, por sí solos, evidencia real de datos clínicos.
    "group": RoleSpec("group", ["diagnosis", "diagnostico", "condition", "condicion", "treatment", "tratamiento",
                                 "grupo", "estado_clinico", "smoker", "fumador"],
                       dtype="categorical"),
    "patient_id": RoleSpec("patient_id", ["patient_id", "paciente_id", "id_paciente", "patient"], dtype="any"),
}

_CLINICAL_ALIASES = [
    "blood_pressure", "presion", "presion_arterial", "glucose", "glucosa", "cholesterol", "colesterol",
    "bmi", "imc", "heart_rate", "frecuencia_cardiaca", "weight", "peso", "height", "altura", "age", "edad",
    "temperature", "temperatura", "oxygen", "oxigeno",
]


def _resolve(df, profile):
    roles = resolve_roles(df, profile, ROLE_SPECS)
    used = {m.column for m in roles.values() if m.column}
    ind_a = best_numeric_role(df, profile, _CLINICAL_ALIASES, used)
    used2 = used | ({ind_a} if ind_a else set())
    ind_b = best_numeric_role(df, profile, _CLINICAL_ALIASES, used2)
    roles["indicator_a"] = RoleMatch("indicator_a", ind_a, 1.0 if ind_a else 0.0, "indicador clínico principal")
    roles["indicator_b"] = RoleMatch("indicator_b", ind_b, 1.0 if ind_b else 0.0, "indicador clínico secundario")
    return roles


def _blocks() -> list[AnalysisBlock]:
    def fig_by_group(df, profile, roles, cfg):
        return plots.boxplot_by_category(df, roles["group"].column, roles["indicator_a"].column, cfg,
                                          title=f"{roles['indicator_a'].column} por {roles['group'].column}")

    def interp_by_group(df, profile, roles):
        grp, ind = roles["group"].column, roles["indicator_a"].column
        meds = df.groupby(grp)[ind].median().sort_values(ascending=False)
        spread = meds.iloc[0] - meds.iloc[-1] if len(meds) > 1 else 0
        return (f"La mediana de '{ind}' varía {fmt(spread)} unidades entre grupos de '{grp}' (de {fmt(meds.iloc[-1])} "
                f"a {fmt(meds.iloc[0])}). Comparar por grupo en vez de mirar el indicador de forma agregada es lo "
                f"que permite detectar si una condición o tratamiento se asocia a valores distintos.")

    def fig_relation(df, profile, roles, cfg):
        return plots.scatter_with_trend(df, roles["indicator_a"].column, roles["indicator_b"].column, cfg,
                                         color_by=roles["group"].column if roles["group"].column else None)

    def interp_relation(df, profile, roles):
        a, b = roles["indicator_a"].column, roles["indicator_b"].column
        clean = df[[a, b]].dropna()
        r = clean[a].corr(clean[b]) if len(clean) > 2 else float("nan")
        rel = "una relación lineal relevante" if r == r and abs(r) > 0.4 else "poca relación lineal directa"
        return (f"'{a}' y '{b}' muestran {rel} (r={fmt(r, 2)}). Conocer cómo se mueven juntos dos indicadores "
                f"clínicos ayuda a decidir si aportan información redundante o complementaria para un análisis "
                f"o modelo posterior.")

    def fig_outliers(df, profile, roles, cfg):
        col = roles["indicator_a"].column
        if roles["group"].column:
            return plots.boxplot_by_category(df, roles["group"].column, col, cfg,
                                              title=f"Valores atípicos de {col} por {roles['group'].column}")
        return plots.distribution_figure(df[col], cfg, title=f"Distribución de {col} (atípicos)", color_index=4)

    def interp_outliers(df, profile, roles):
        col = roles["indicator_a"].column
        out = profile.columns[col].outliers.get("iqr", {})
        n, pct = out.get("count", 0), out.get("pct", 0.0)
        if n == 0:
            return f"No se detectaron valores atípicos relevantes en '{col}' (método IQR)."
        return (f"'{col}' tiene {n} valor(es) atípico(s) ({fmt(pct)}% del total, método IQR, fuera de "
                f"[{fmt(out.get('lower_bound', 0))}, {fmt(out.get('upper_bound', 0))}]). En un dataset clínico "
                f"estos puntos NO deberían descartarse automáticamente como error: pueden ser casos extremos "
                f"clínicamente relevantes y merecen revisión caso por caso antes de excluirlos.")

    return [
        AnalysisBlock("distribucion_por_grupo", "Distribución por grupo", "¿El indicador difiere entre grupos?",
                       ["group", "indicator_a"], fig_by_group, interp_by_group),
        AnalysisBlock("relacion_indicadores", "Relación entre indicadores", "¿Cómo se relacionan dos indicadores clínicos?",
                       ["indicator_a", "indicator_b"], fig_relation, interp_relation),
        AnalysisBlock("outliers_clinicos", "Valores atípicos relevantes", "¿Hay valores extremos que merezcan revisión?",
                       ["indicator_a"], fig_outliers, interp_outliers),
    ]


def build_blocks(df, profile, cfg):
    roles = _resolve(df, profile)
    rendered = [b.try_build(df, profile, roles, cfg) for b in _blocks()]
    return [r for r in rendered if r is not None], roles


def key_findings(df, profile, roles) -> list[dict]:
    findings = []
    ind = roles.get("indicator_a")
    if ind and ind.column:
        out = profile.columns[ind.column].outliers.get("iqr", {})
        if out.get("count", 0) > 0:
            findings.append({"icon": "⚠", "level": "warning",
                              "text": f"'{ind.column}' tiene {out['count']} valores atípicos que ameritan revisión clínica, no descarte automático."})
    return findings


def next_steps(df, profile, roles) -> list[str]:
    steps = ["Revisar con criterio clínico (no solo estadístico) los valores atípicos antes de excluirlos: en "
             "salud, un extremo puede ser el caso más informativo del dataset."]
    if roles.get("group") and roles["group"].column:
        steps.append("Si el tamaño de cada grupo lo permite, validar las diferencias observadas con una prueba "
                      "estadística formal (ej. Mann-Whitney/ANOVA) en vez de comparar solo medianas visualmente.")
    return steps
