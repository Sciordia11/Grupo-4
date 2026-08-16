"""
Playbook de RRHH: personal, salarios, rotación.

Preguntas específicas del dominio: ¿cómo se distribuyen los salarios por
rol/departamento (y hay señales de inequidad)? ¿el desempeño se relaciona
con la antigüedad? ¿qué tasa de rotación hay y varía por área? ¿cómo
evolucionó la dotación (altas) en el tiempo?
"""

from __future__ import annotations

import pandas as pd

from eda_report import plots
from eda_report.domains.base import AnalysisBlock, RoleSpec, fmt, resolve_roles

DOMAIN = "hr"
LABEL = "RRHH"

ROLE_SPECS: dict[str, RoleSpec] = {
    "department": RoleSpec("department", ["department", "departamento", "area", "division", "sector"],
                            dtype="categorical"),
    "role_title": RoleSpec("role_title", ["role", "puesto", "position", "job_title", "cargo", "titulo"],
                            dtype="categorical"),
    "salary": RoleSpec("salary", ["salary", "salario", "sueldo", "compensation", "remuneracion", "pay"],
                        dtype="numeric", required=True),
    "tenure": RoleSpec("tenure", ["tenure", "antiguedad", "antiguedad_meses", "years_at_company", "seniority",
                                   "years_experience"], dtype="numeric"),
    "performance": RoleSpec("performance", ["performance", "desempeno", "rating", "evaluacion", "score",
                                             "satisfaccion", "satisfaction"], dtype="numeric"),
    "attrition": RoleSpec("attrition", ["attrition", "rotacion", "churn", "left_company", "turnover", "activo",
                                         "left"], dtype="categorical"),
    "hire_date": RoleSpec("hire_date", ["hire_date", "fecha_contratacion", "fecha_ingreso", "start_date",
                                         "fecha_alta"], dtype="datetime"),
}


def _resolve(df, profile):
    return resolve_roles(df, profile, ROLE_SPECS)


def _group_col(roles) -> str | None:
    return roles["department"].column or roles["role_title"].column


_ATTRITION_POSITIVE_HINTS = {"yes", "si", "sí", "true", "1", "left", "rotado", "rotada", "renuncio",
                              "renuncio", "churned", "terminated", "baja", "inactivo"}


def _attrition_positive_value(series: pd.Series) -> str:
    """Elige qué valor de la columna de rotación representa 'se fue' (no
    'se quedó'). Si ningún valor matchea un vocabulario conocido (yes/si/
    true/left/baja...), se asume que la categoría MINORITARIA es la que
    rotó -- en la mayoría de las empresas, quienes se van son la minoría,
    así que es una suposición más segura que tomar la categoría más
    frecuente (que casi siempre es 'se quedó')."""
    counts = series.astype(str).value_counts()
    for val in counts.index:
        if val.strip().lower() in _ATTRITION_POSITIVE_HINTS:
            return val
    return counts.index[-1]


def _blocks() -> list[AnalysisBlock]:
    def fig_salary(df, profile, roles, cfg):
        grp = _group_col(roles)
        return plots.boxplot_by_category(df, grp, roles["salary"].column, cfg,
                                          title=f"{roles['salary'].column} por {grp}")

    def interp_salary(df, profile, roles):
        grp, sal = _group_col(roles), roles["salary"].column
        meds = df.groupby(grp)[sal].median().sort_values(ascending=False)
        ratio = meds.iloc[0] / meds.iloc[-1] if len(meds) > 1 and meds.iloc[-1] else float("nan")
        return (f"La mediana de '{sal}' en '{meds.index[0]}' es {fmt(ratio, 1)}x la de '{meds.index[-1]}'. Ver la "
                f"distribución completa (no solo el promedio) por grupo ayuda a detectar dispersión salarial "
                f"interna, no solo diferencias entre grupos.")

    def fig_performance(df, profile, roles, cfg):
        return plots.scatter_with_trend(df, roles["tenure"].column, roles["performance"].column, cfg)

    def interp_performance(df, profile, roles):
        ten, perf = roles["tenure"].column, roles["performance"].column
        clean = df[[ten, perf]].dropna()
        r = clean[ten].corr(clean[perf]) if len(clean) > 2 else float("nan")
        rel = "una relación clara" if r == r and abs(r) > 0.3 else "poca relación directa"
        return (f"Antigüedad y desempeño muestran {rel} en este dataset (r={fmt(r, 2)}). Esto informa si conviene "
                f"tratar la antigüedad como un factor relevante de desempeño o si el desempeño depende más de "
                f"otras variables no capturadas aquí.")

    def fig_attrition(df, profile, roles, cfg):
        grp = roles["department"].column
        left_val = _attrition_positive_value(df[roles["attrition"].column])
        if grp:
            flag = df[roles["attrition"].column].astype(str)
            df = df.assign(_attrition_flag=(flag == left_val).astype(float))
            return plots.grouped_bar_by_category(df, grp, "_attrition_flag", cfg, agg="mean",
                                                  title=f"Tasa de rotación ('{left_val}') por {grp}", value_label="Tasa")
        counts = df[roles["attrition"].column].value_counts()
        return plots.donut_share_figure(list(counts.index), list(counts.values), cfg, title="Rotación de personal")

    def interp_attrition(df, profile, roles):
        grp = roles["department"].column
        col = roles["attrition"].column
        left_val = _attrition_positive_value(df[col])
        if grp:
            flag = df[col].astype(str)
            rates = df.assign(_f=(flag == left_val).astype(float)).groupby(grp)["_f"].mean().sort_values(ascending=False)
            return (f"'{rates.index[0]}' tiene la mayor tasa de rotación (valor '{left_val}' en '{col}'): "
                    f"{fmt(rates.iloc[0] * 100)}%, frente a {fmt(rates.mean() * 100)}% de media general. "
                    f"Focalizar la retención en el/los departamentos con tasa más alta suele ser más eficiente "
                    f"que una política uniforme.")
        counts = df[col].value_counts()
        pct = counts.loc[left_val] / counts.sum() * 100
        return f"La tasa de rotación general ('{left_val}' en '{col}') es {fmt(pct)}% de los registros."

    def fig_hires(df, profile, roles, cfg):
        clean = df[[roles["hire_date"].column]].dropna()
        counts = clean.assign(_c=1)
        return plots.time_series_line(counts, roles["hire_date"].column, "_c", cfg, agg="sum", freq="ME",
                                       title="Altas de personal en el tiempo", value_label="Altas")

    def interp_hires(df, profile, roles):
        clean = df[[roles["hire_date"].column]].dropna()
        monthly = clean.assign(_c=1).set_index(pd.DatetimeIndex(clean[roles["hire_date"].column]))["_c"].resample("ME").sum()
        if monthly.empty:
            return "No hay suficientes fechas de ingreso para evaluar la evolución de la dotación."
        peak = monthly.idxmax()
        return (f"El mes con más altas fue {peak.strftime('%b %Y')} ({int(monthly.max())} ingresos). Picos "
                f"marcados de contratación suelen coincidir con expansión del equipo o reemplazo de rotación "
                f"y vale la pena cruzarlos con el resto del contexto del negocio.")

    return [
        # required_roles queda vacío acá: 'salary' + (department U role_title)
        # es una condición OR que no se puede expresar como lista de roles
        # obligatorios -> se valida aparte en build_blocks().
        AnalysisBlock("salario_por_grupo", "Salario por departamento/rol", "¿Cómo se distribuyen los salarios entre grupos?",
                       [], fig_salary, interp_salary),
        AnalysisBlock("desempeno_vs_antiguedad", "Desempeño vs. antigüedad", "¿El desempeño se relaciona con el tiempo en la empresa?",
                       ["tenure", "performance"], fig_performance, interp_performance),
        AnalysisBlock("rotacion", "Rotación de personal", "¿Qué tan alta es la rotación y dónde se concentra?",
                       ["attrition"], fig_attrition, interp_attrition),
        AnalysisBlock("altas_en_el_tiempo", "Altas de personal en el tiempo", "¿Cómo evolucionó la dotación?",
                       ["hire_date"], fig_hires, interp_hires),
    ]


def build_blocks(df, profile, cfg):
    roles = _resolve(df, profile)
    blocks = _blocks()
    # El bloque de salario requiere 'salary' + (department U role_title), una
    # condición OR que RoleSpec no expresa directamente -> se valida acá.
    if not (roles["salary"].column and _group_col(roles)):
        blocks = [b for b in blocks if b.id != "salario_por_grupo"]
    else:
        for b in blocks:
            if b.id == "salario_por_grupo":
                b.required_roles = ["salary"]
    rendered = [b.try_build(df, profile, roles, cfg) for b in blocks]
    return [r for r in rendered if r is not None], roles


def key_findings(df, profile, roles) -> list[dict]:
    findings = []
    sal = roles.get("salary")
    grp = _group_col(roles)
    if sal and sal.column and grp:
        meds = df.groupby(grp)[sal.column].median().sort_values(ascending=False)
        findings.append({"icon": "💼", "level": "info",
                          "text": f"'{meds.index[0]}' tiene la mediana salarial más alta ({fmt(meds.iloc[0])})."})
    return findings


def next_steps(df, profile, roles) -> list[str]:
    steps = []
    if roles.get("salary") and roles["salary"].column:
        steps.append("Si hay columna de género o antigüedad, cruzarla con salario para descartar brechas de "
                      "equidad no explicadas por rol/departamento.")
    if roles.get("attrition") and roles["attrition"].column:
        steps.append("Modelar la rotación como variable objetivo (ej. regresión logística) usando antigüedad, "
                      "desempeño y salario como predictores, para ir más allá de la comparación descriptiva.")
    steps.append("Validar con RRHH si las categorías de departamento/puesto detectadas están completas y "
                  "actualizadas antes de usar este informe para decisiones de compensación.")
    return steps
