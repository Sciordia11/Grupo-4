#!/usr/bin/env python
"""
CLI del pipeline de EDA automático.

Ejemplos:
    python run_eda.py datos.csv
    python run_eda.py datos.csv -o reportes/reporte.html --titulo "EDA Ventas 2026"
    python run_eda.py datos.csv --color-by region --sep ";"
"""

from __future__ import annotations

import argparse
import logging
import sys

from eda_report.config import EDAConfig
from eda_report.pipeline import generate_report


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Genera un reporte EDA interactivo en HTML a partir de un CSV.")
    parser.add_argument("csv_path", help="Ruta al archivo CSV de entrada.")
    parser.add_argument("-o", "--output", default="reporte_eda.html", help="Ruta del HTML de salida.")
    parser.add_argument("--titulo", default="Reporte de Análisis Exploratorio de Datos", help="Título del reporte.")
    parser.add_argument("--color-by", default=None, help="Columna categórica para colorear PCA / multivariado.")
    parser.add_argument("--sep", default=None, help="Forzar separador del CSV (por defecto: autodetección).")
    parser.add_argument("-v", "--verbose", action="store_true", help="Salida detallada (logging INFO).")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    cfg = EDAConfig(title=args.titulo)

    try:
        output = generate_report(args.csv_path, args.output, config=cfg, color_by=args.color_by)
    except Exception as exc:  # noqa: BLE001 - reporte claro en CLI
        _safe_print(f"[ERROR] Error generando el reporte: {exc}", file=sys.stderr)
        return 1

    _safe_print(f"[OK] Reporte generado: {output.resolve()}")
    return 0


def _safe_print(msg: str, file=sys.stdout) -> None:
    """Evita UnicodeEncodeError en consolas Windows con codificación heredada
    (cp1252) si en el futuro se agregan símbolos no ASCII al mensaje."""
    try:
        print(msg, file=file)
    except UnicodeEncodeError:
        print(msg.encode("ascii", errors="replace").decode("ascii"), file=file)


if __name__ == "__main__":
    raise SystemExit(main())
