#!/usr/bin/env python
"""
CLI del pipeline de EDA contextual.

Flujo recomendado (como Skill de Claude Code -- ver
`.claude/skills/eda-contextual/SKILL.md`):
  1. python run_eda.py datos.csv --inspect        # solo evidencia, sin HTML
  2. (Claude razona sobre el dominio a partir de esa evidencia)
  3a. python run_eda.py datos.csv --domain sports  # dominio prearmado confirmado, o
  3b. python run_eda.py datos.csv --plan plan.json # dominio no catalogado, plan a medida

Ejemplos:
    python run_eda.py datos.csv --inspect
    python run_eda.py datos.csv --domain ecommerce -o reporte.html --titulo "EDA Ventas 2026"
    python run_eda.py datos.csv --plan mi_plan.json
    python run_eda.py datos.csv --color-by region --sep ";"
"""

from __future__ import annotations

import argparse
import logging
import sys

from eda_report.config import EDAConfig
from eda_report.domains.registry import ALL_DOMAIN_NAMES
from eda_report.pipeline import generate_report, inspect_dataset


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Genera un reporte EDA interactivo y contextual a partir de un CSV.")
    parser.add_argument("csv_path", help="Ruta al archivo CSV de entrada.")
    parser.add_argument("-o", "--output", default="reporte_eda.html", help="Ruta del HTML de salida.")
    parser.add_argument("--titulo", default="Reporte de Análisis Exploratorio de Datos", help="Título del reporte.")
    parser.add_argument("--color-by", default=None, help="Columna categórica para colorear PCA / multivariado.")
    parser.add_argument("--sep", default=None, help="Forzar separador del CSV (por defecto: autodetección).")
    parser.add_argument("--domain", default=None, choices=ALL_DOMAIN_NAMES,
                         help="Fuerza un dominio prearmado en vez de la detección automática.")
    parser.add_argument("--plan", default=None, dest="plan_path",
                         help="Ruta a un plan de análisis a medida en JSON (tiene prioridad sobre --domain).")
    parser.add_argument("--inspect", action="store_true",
                         help="Solo perfila y detecta dominio (imprime evidencia); no genera el HTML. "
                              "Pensado para revisar el dominio antes de decidir --domain/--plan.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Salida detallada (logging INFO).")
    return parser


def main(argv: list[str] | None = None) -> int:
    # --inspect imprime texto con acentos y símbolos (flechas, viñetas...);
    # la consola de Windows suele quedar en cp1252 y reemplaza esos
    # caracteres por '?' sin avisar (no siempre lanza UnicodeEncodeError,
    # así que _safe_print por sí solo no alcanza). Se reconfigura stdout a
    # UTF-8 de entrada; si el entorno no lo permite, se sigue sin romper.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    parser = build_arg_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    try:
        if args.inspect:
            _safe_print(inspect_dataset(args.csv_path))
            return 0

        cfg = EDAConfig(title=args.titulo)
        output = generate_report(
            args.csv_path, args.output, config=cfg, color_by=args.color_by,
            domain=args.domain, plan_path=args.plan_path,
        )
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
