"""
Orquestador del pipeline: CSV -> carga -> perfilado -> detección de dominio
-> selección de playbook/plan -> reporte HTML.

Este es el único punto de entrada que un usuario o script externo necesita
importar. Mantiene la lógica de "pegar las piezas" separada de cada módulo
de análisis, para que cada uno se pueda testear / reutilizar de forma
aislada (carga, perfilado, detección de dominio, playbooks, gráficos,
plantilla).

El análisis de dominio se resuelve en este orden de prioridad:
  1. ``plan_path`` explícito -> plan de análisis a medida (JSON), pensado
     para cuando Claude, dentro de la Skill de EDA, razonó sobre un
     dataset que no encaja en ningún dominio prearmado.
  2. ``domain`` explícito -> fuerza un playbook prearmado puntual,
     saltando la detección automática (por si la heurística se equivoca).
  3. Detección automática (``domain_detection.detect_domain``) -> si un
     dominio supera el umbral de confianza, se usa su playbook; si no, se
     usa el playbook genérico adaptativo. Esto es un mejor esfuerzo
     pensado para cuando el pipeline corre SIN supervisión (fuera de una
     sesión de Claude Code); el reporte deja explícito que la selección
     de dominio no fue revisada.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from eda_report.analysis_plan import AnalysisPlan, load_plan, render_plan, validate_plan
from eda_report.config import EDAConfig
from eda_report.data_loader import load_csv
from eda_report.domain_detection import DetectionResult, detect_domain, evidence_lines
from eda_report.domains.registry import GENERIC, get_playbook
from eda_report.profiling import DatasetProfile, profile_dataset
from eda_report.report_builder import build_report, save_report

logger = logging.getLogger(__name__)


def generate_report(
    csv_path: str | Path,
    output_path: str | Path = "reporte_eda.html",
    config: EDAConfig | None = None,
    color_by: str | None = None,
    domain: str | None = None,
    plan_path: str | Path | None = None,
) -> Path:
    """
    Genera un reporte EDA HTML interactivo y contextual a partir de un CSV.

    Parameters
    ----------
    csv_path : str | Path
        Ruta al archivo CSV de entrada.
    output_path : str | Path
        Ruta del archivo HTML de salida.
    config : EDAConfig, opcional
        Configuración del pipeline (umbrales, título, paleta...). Si se omite
        se usa la configuración por defecto.
    color_by : str, opcional
        Columna categórica para colorear PCA / scatter matrix / coordenadas
        paralelas. Si se omite, se elige automáticamente una columna
        categórica de baja cardinalidad si existe.
    domain : str, opcional
        Fuerza un dominio prearmado ('sports', 'finance', 'ecommerce',
        'health', 'hr', 'generic') en vez de usar la detección automática.
        Ver ``domains.registry.ALL_DOMAIN_NAMES``.
    plan_path : str | Path, opcional
        Ruta a un plan de análisis a medida en JSON (ver
        ``analysis_plan.py`` y `.claude/skills/eda-contextual/references/
        schema_plan.md`). Tiene prioridad sobre ``domain`` si se especifica.

    Returns
    -------
    Path
        Ruta del archivo HTML generado.
    """
    csv_path = Path(csv_path)
    cfg = config or EDAConfig()
    if not cfg.dataset_name:
        cfg.dataset_name = csv_path.name

    logger.info("Cargando %s...", csv_path)
    df: pd.DataFrame = load_csv(csv_path)

    logger.info("Perfilando dataset (%s filas x %s columnas)...", *df.shape)
    profile: DatasetProfile = profile_dataset(df, cfg)

    detection: DetectionResult = detect_domain(df, profile)

    plan: AnalysisPlan | None = None
    if plan_path is not None:
        logger.info("Usando plan de análisis a medida: %s", plan_path)
        plan = load_plan(plan_path)
        problems = validate_plan(df, plan)
        if problems:
            raise ValueError("El plan de análisis tiene problemas:\n- " + "\n- ".join(problems))
        domain_blocks = render_plan(df, profile, cfg, plan)
        roles: dict = {}
        domain_label = plan.domain_label
        used_domain = "plan_a_medida"
        selection_source = "plan"
        domain_findings = [{"icon": "•", "level": "info", "text": t} for t in plan.key_findings]
        domain_next_steps = list(plan.next_steps)
    else:
        if domain is not None:
            used_domain = domain
            selection_source = "manual"
        elif detection.best_effort_domain is not None:
            used_domain = detection.best_effort_domain
            selection_source = "auto"
        else:
            used_domain = GENERIC.DOMAIN
            selection_source = "auto"
        playbook = get_playbook(used_domain)
        logger.info("Playbook de dominio: %s (selección: %s)", playbook.LABEL, selection_source)
        domain_blocks, roles = playbook.build_blocks(df, profile, cfg)
        domain_label = playbook.LABEL
        domain_findings = playbook.key_findings(df, profile, roles)
        domain_next_steps = playbook.next_steps(df, profile, roles)

    logger.info("Generando visualizaciones y ensamblando reporte...")
    html = build_report(
        df, profile, cfg, color_by=color_by, detection=detection, domain_label=domain_label,
        used_domain=used_domain, selection_source=selection_source, domain_blocks=domain_blocks,
        domain_findings=domain_findings, domain_next_steps=domain_next_steps,
        plan_context_note=(plan.context_note if plan else None),
    )

    out = save_report(html, output_path)
    logger.info("Reporte guardado en %s", out.resolve())
    return out


def inspect_dataset(csv_path: str | Path, config: EDAConfig | None = None) -> str:
    """
    Corre SOLO la carga + el perfilado + la detección de dominio, y
    devuelve un resumen de texto legible -- sin generar el HTML. Es el
    paso de inspección de la Skill de EDA: antes de decidir qué playbook
    usar (o si hace falta un plan a medida), Claude corre esto para ver
    columnas, tipos, muestras y evidencia heurística de dominio.
    """
    csv_path = Path(csv_path)
    cfg = config or EDAConfig()
    df = load_csv(csv_path)
    profile = profile_dataset(df, cfg)
    detection = detect_domain(df, profile)

    lines = [
        f"Dataset: {csv_path.name}",
        f"Forma: {profile.n_rows:,} filas x {profile.n_cols} columnas · "
        f"{profile.pct_missing_cells:.1f}% celdas nulas · {profile.pct_duplicates:.1f}% filas duplicadas",
        "",
        "Columnas (nombre : tipo semántico : dtype : nulos% : únicos : muestra):",
    ]
    for c in profile.columns.values():
        sample_vals = df[c.name].dropna().astype(str).unique()[:4]
        sample_txt = ", ".join(sample_vals)
        lines.append(f"  - {c.name} : {c.semantic_type} : {c.dtype} : {c.pct_missing:.1f}% : "
                      f"{c.n_unique} únicos : [{sample_txt}]")

    lines += ["", "Evidencia heurística de dominio (NO es la decisión final -- para eso está esta Skill):"]
    lines += [f"  - {l}" for l in evidence_lines(detection)] or ["  (sin señales claras)"]
    lines += [f"Mejor esfuerzo automático: {detection.best_effort_domain or 'ninguno (fallback genérico)'} "
              f"(confianza: {detection.confidence})"]

    return "\n".join(lines)
