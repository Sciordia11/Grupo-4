"""
Carga robusta de archivos CSV arbitrarios.

Objetivo: que "cualquier CSV" funcione sin que el usuario tenga que indicar
encoding, separador o tipos de dato manualmente. Se intenta primero con
detección automática de pandas (motor 'python' con sep=None) y se cae a una
lista de encodings comunes si falla.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

_CANDIDATE_ENCODINGS = ("utf-8", "utf-8-sig", "latin-1", "cp1252")


def _sniff_separator(sample: str) -> str | None:
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        return None


def load_csv(path: str | Path, **read_csv_kwargs) -> pd.DataFrame:
    """
    Lee un CSV detectando automáticamente encoding y separador.

    Parameters
    ----------
    path : str | Path
        Ruta al archivo CSV.
    **read_csv_kwargs
        Argumentos adicionales pasados a ``pandas.read_csv`` (tienen
        prioridad sobre la autodetección, p. ej. sep=";" fuerza el separador).

    Returns
    -------
    pd.DataFrame
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"No se encontró el archivo: {path}")
    if path.stat().st_size == 0:
        raise ValueError(f"El archivo está vacío: {path}")

    last_error: Exception | None = None
    forced_sep = read_csv_kwargs.pop("sep", None)

    for encoding in _CANDIDATE_ENCODINGS:
        try:
            with open(path, "r", encoding=encoding, errors="strict") as f:
                sample = f.read(65536)
            sep = forced_sep or _sniff_separator(sample) or ","

            try:
                # El motor C es varias veces más rápido que el 'python' y es
                # el único viable en archivos grandes (cientos de MB /
                # millones de filas, como datasets de eventos deportivos).
                df = pd.read_csv(
                    path, sep=sep, encoding=encoding, engine="c",
                    on_bad_lines="warn", low_memory=False, **read_csv_kwargs,
                )
            except (pd.errors.ParserError, ValueError):
                # El motor C no tolera algunas combinaciones (regex como
                # separador, comillas irregulares, etc.) -> se cae al motor
                # 'python', más tolerante aunque más lento.
                df = pd.read_csv(
                    path, sep=sep, encoding=encoding, engine="python",
                    on_bad_lines="warn", **read_csv_kwargs,
                )
            if df.shape[1] == 0:
                raise ValueError("El CSV no produjo columnas; separador incorrecto.")

            df = _post_process(df)
            logger.info(
                "CSV cargado: %s filas x %s columnas (encoding=%s, sep=%r)",
                df.shape[0], df.shape[1], encoding, sep,
            )
            return df
        except (UnicodeDecodeError, ValueError, pd.errors.ParserError) as exc:
            last_error = exc
            continue

    raise ValueError(f"No se pudo leer el CSV con ningún encoding probado: {last_error}")


def _post_process(df: pd.DataFrame) -> pd.DataFrame:
    """Limpieza mínima no destructiva post-lectura."""
    # Normaliza nombres de columnas: quita espacios sobrantes
    df.columns = [str(c).strip() for c in df.columns]

    # Descarta filas y columnas completamente vacías
    df = df.dropna(axis=0, how="all").dropna(axis=1, how="all")

    # Intenta convertir columnas tipo texto que en realidad son fechas o números
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = _try_convert_column(df[col])

    df = df.reset_index(drop=True)
    return df


def _try_convert_column(series: pd.Series) -> pd.Series:
    non_null = series.dropna()
    if non_null.empty:
        return series

    # 1) ¿Es numérica? (soporta comas decimales tipo "1.234,56" -> se deja tal cual
    #    si falla; solo se convierte cuando pandas puede parsearla de forma segura)
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() / max(len(non_null), 1) > 0.95:
        return numeric

    # 2) ¿Es fecha? Solo si el nombre o el contenido lo sugiere fuertemente,
    #    para evitar falsos positivos sobre texto libre.
    sample = non_null.astype(str).head(50)
    date_like = sample.str.match(
        r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}"
        r"|^\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    ).mean()
    if date_like > 0.8:
        parsed = pd.to_datetime(series, errors="coerce", format="mixed")
        if parsed.notna().sum() / max(len(non_null), 1) > 0.9:
            return parsed

    return series
