"""
Registro central de playbooks de dominio.

Cada módulo de ``eda_report.domains`` expone la misma interfaz:

    DOMAIN: str                  identificador corto (para --domain)
    LABEL: str                   nombre legible en español
    ROLE_SPECS: dict[str, RoleSpec]   qué columnas necesita (vacío en el genérico)
    build_blocks(df, profile, cfg) -> (list[RenderedBlock], roles)
    key_findings(df, profile, roles) -> list[dict]   (icon/level/text)
    next_steps(df, profile, roles) -> list[str]

``domain_detection.py`` reutiliza los mismos ``ROLE_SPECS`` (sus alias y
value_hints) como vocabulario para puntuar cada dominio candidato, así la
lista de palabras clave vive en un solo lugar por dominio.
"""

from __future__ import annotations

from eda_report.domains import ecommerce, finance, generic_adaptive, health, hr, sports

REGISTRY = {
    sports.DOMAIN: sports,
    finance.DOMAIN: finance,
    ecommerce.DOMAIN: ecommerce,
    health.DOMAIN: health,
    hr.DOMAIN: hr,
}

GENERIC = generic_adaptive

ALL_DOMAIN_NAMES = list(REGISTRY.keys()) + [GENERIC.DOMAIN]


def get_playbook(domain: str):
    if domain == GENERIC.DOMAIN:
        return GENERIC
    if domain not in REGISTRY:
        raise ValueError(f"Dominio desconocido: '{domain}'. Opciones: {ALL_DOMAIN_NAMES}")
    return REGISTRY[domain]
