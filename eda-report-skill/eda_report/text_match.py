"""
Utilidades de emparejamiento difuso de texto, compartidas por la detección
de dominio (``domain_detection.py``) y la resolución de roles de columna
(``domains/base.py``). Ambas necesitan el mismo criterio para decidir si un
nombre de columna real (p. ej. "Gls", "fecha_alta", "PositionName")
corresponde a un alias esperado (p. ej. "goals", "date", "position") — vive
acá una sola vez para no tener dos heurísticas que puedan desincronizarse.
"""

from __future__ import annotations

import re

# Mapeo mínimo de acentos/eñes en español (suficiente para nombres de
# columna reales; no pretende ser una normalización Unicode completa).
_ACCENTS = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")

def normalize(text: str) -> str:
    """'Position_Name' -> 'position name'; 'Año_Ingreso' -> 'ano ingreso'."""
    text = str(text).translate(_ACCENTS).lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return text.strip()


# Palabras que, como palabra completa dentro de un nombre de columna,
# sugieren que la columna identifica una entidad/registro (p. ej.
# 'competition_id', 'order_code') en vez de ser una magnitud real -- una
# columna así puede tener baja cardinalidad (pocas competiciones, muchos
# partidos) y por eso no la detecta un umbral de % de valores únicos.
# Se comparte entre la detección de grano (domain_detection.py) y la
# exclusión de identificadores del análisis estadístico
# (stats_multivariate.exclude_identifier_columns).
ID_NAME_TOKENS = frozenset({"id", "code", "codigo", "key", "clave", "folio", "pk"})


def looks_like_identifier_name(column_name: str) -> bool:
    """True si el NOMBRE de la columna (no sus valores) sugiere que es un
    identificador -- ej. 'competition_id', 'order_code'. Independiente de
    la cardinalidad real: un ID de una tabla chica (pocas competiciones)
    puede tener pocos valores únicos y aun así no ser una magnitud."""
    return bool(ID_NAME_TOKENS & set(normalize(column_name).split()))


def alias_match_score(column_name: str, alias: str) -> float:
    """
    Compara un nombre de columna normalizado contra un alias esperado y
    devuelve una fuerza de coincidencia en [0, 1]:

    - 1.0  -> coincidencia exacta ("goals" == "goals")
    - 0.75 -> coincidencia de palabra completa dentro del nombre
              ("total_goals" contiene la palabra "goals")
    - 0.4  -> el alias es prefijo o sufijo de una palabra del nombre (o
              viceversa) -- ej. alias "position" vs. columna "positions"
              (plural). Restringido a *prefijo/sufijo*, nunca a mitad de
              palabra: un substring "en cualquier posición" haría que un
              alias corto como "age" matchee dentro de "manAGErs", que no
              tiene ninguna relación semántica con "edad".
    - 0.0  -> sin coincidencia
    """
    col_norm = normalize(column_name)
    alias_norm = normalize(alias)
    if not col_norm or not alias_norm:
        return 0.0
    if col_norm == alias_norm:
        return 1.0
    col_words = col_norm.split()
    alias_words = alias_norm.split()
    if len(alias_words) == 1 and alias_words[0] in col_words:
        return 0.75
    # El nivel de prefijo/sufijo solo aplica a alias de UNA palabra
    # ("position" vs. columna "positions"). Un alias compuesto como
    # "player_name" NO debe entrar acá: si lo hiciera, matchearía
    # cualquier columna "*_name" (equipo, estadio, árbitro...) por
    # compartir la palabra genérica final "name", que es exactamente el
    # falso positivo que este nivel existe para evitar, no para causar.
    # Un alias corto (< 4 caracteres, ej. "id", "age") tampoco entra: a esa
    # longitud, un match de prefijo/sufijo ya es demasiado permisivo
    # (ej. "id" sería prefijo de "idea").
    if len(alias_words) == 1 and len(alias_norm) >= 4:
        for w in col_words:
            if len(w) >= 3 and (w.startswith(alias_norm) or w.endswith(alias_norm)
                                 or alias_norm.startswith(w) or alias_norm.endswith(w)):
                return 0.4
    return 0.0


def best_alias_match(column_name: str, aliases: list[str]) -> float:
    """Máximo score de ``column_name`` contra cualquier alias de la lista."""
    if not aliases:
        return 0.0
    return max((alias_match_score(column_name, a) for a in aliases), default=0.0)
