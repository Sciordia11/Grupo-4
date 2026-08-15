"""
Orquestador del pipeline: CSV -> carga -> perfilado -> reporte HTML.

Este es el único punto de entrada que un usuario o script externo necesita
importar. Mantiene la lógica de "pegar las piezas" separada de cada módulo
de análisis, para que cada uno se pueda testear / reutilizar de forma
aislada (carga, perfilado, stats, gráficos, plantilla).
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from eda_report.config import EDAConfig
from eda_report.data_loader import load_csv
from eda_report.profiling import profile_dataset
from eda_report.report_builder import build_report, save_report

logger = logging.getLogger(__name__)


def generate_report(
    csv_path: str | Path,
    output_path: str | Path = "reporte_eda.html",
    config: EDAConfig | None = None,
    color_by: str | None = None,
) -> Path:
    """
    Genera un reporte EDA HTML interactivo a partir de un CSV.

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
    profile = profile_dataset(df, cfg)

    logger.info("Generando visualizaciones y ensamblando reporte...")
    html = build_report(df, profile, cfg, color_by=color_by)

    out = save_report(html, output_path)
    logger.info("Reporte guardado en %s", out.resolve())
    return out
