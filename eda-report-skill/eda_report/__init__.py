"""
eda_report
==========

Pipeline modular para generar un reporte EDA (Análisis Exploratorio de Datos)
avanzado e interactivo a partir de cualquier archivo CSV, exportado como un
único archivo HTML autocontenido (sin dependencias externas / CDN).

Uso rápido (CLI):
    python run_eda.py ruta/al/archivo.csv -o reporte.html

Uso programático:
    from eda_report.pipeline import generate_report
    generate_report("datos.csv", "reporte.html")
"""

from eda_report._version import __version__
from eda_report.pipeline import generate_report

__all__ = ["generate_report", "__version__"]
