"""
Playbook financiero: precios/activos a lo largo del tiempo.

Preguntas específicas del dominio: ¿cómo evolucionó el precio en el tiempo?
¿qué tan volátiles son los retornos (no el precio en sí, que no es
estacionario)? ¿los activos se mueven juntos o de forma independiente
(diversificación)? ¿hay movimientos atípicos puntuales en el tiempo que
merezcan revisión?
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from eda_report import plots
from eda_report.domains.base import AnalysisBlock, RoleSpec, fmt, resolve_roles
from eda_report.stats_multivariate import compute_correlation

DOMAIN = "finance"
LABEL = "Financiero"

ROLE_SPECS: dict[str, RoleSpec] = {
    "date": RoleSpec("date", ["date", "fecha", "datetime", "timestamp", "trade_date"], dtype="datetime", required=True),
    "asset": RoleSpec("asset", ["ticker", "symbol", "asset", "activo", "instrumento", "simbolo", "stock"],
                       dtype="categorical"),
    "price": RoleSpec("price", ["close", "price", "precio", "adj_close", "adjclose", "valor", "cierre",
                                 "close_price"], dtype="numeric", required=True),
    "volume": RoleSpec("volume", ["volume", "volumen"], dtype="numeric"),
}


def _resolve(df, profile):
    return resolve_roles(df, profile, ROLE_SPECS)


def _returns(df: pd.DataFrame, date_col: str, price_col: str, asset_col: str | None) -> pd.DataFrame:
    """Retornos porcentuales día-a-día, calculados por activo si hay más de
    uno (mezclar retornos de activos distintos sin separar los desordenaría)."""
    sub = df[[date_col, price_col] + ([asset_col] if asset_col else [])].dropna().sort_values(date_col)
    if asset_col:
        sub["return"] = sub.groupby(asset_col)[price_col].pct_change()
    else:
        sub["return"] = sub[price_col].pct_change()
    return sub.dropna(subset=["return"])


def _blocks() -> list[AnalysisBlock]:
    def fig_price(df, profile, roles, cfg):
        return plots.time_series_line(
            df, roles["date"].column, roles["price"].column, cfg,
            group_by=roles["asset"].column if roles["asset"].column else None, agg="mean", freq="D",
            title=f"Evolución de {roles['price'].column} en el tiempo")

    def interp_price(df, profile, roles):
        price = roles["price"].column
        clean = df[[roles["date"].column, price]].dropna().sort_values(roles["date"].column)
        change = clean[price].iloc[-1] - clean[price].iloc[0]
        pct = (change / clean[price].iloc[0] * 100) if clean[price].iloc[0] else float("nan")
        direction = "subió" if change > 0 else "bajó"
        return (f"Entre el primer y el último registro, '{price}' {direction} {fmt(abs(pct))}%. El precio en sí no "
                f"es estacionario (tiene tendencia), por eso el análisis de volatilidad de abajo se hace sobre "
                f"retornos porcentuales y no sobre el precio directamente.")

    def fig_returns(df, profile, roles, cfg):
        ret = _returns(df, roles["date"].column, roles["price"].column, roles["asset"].column)
        return plots.distribution_figure(ret["return"] * 100, cfg, title="Distribución de retornos diarios (%)",
                                          x_label="Retorno diario (%)", color_index=2)

    def interp_returns(df, profile, roles):
        ret = _returns(df, roles["date"].column, roles["price"].column, roles["asset"].column)
        if ret.empty:
            return "No hay suficientes observaciones consecutivas para calcular retornos."
        vol = ret["return"].std() * 100
        skew = ret["return"].skew()
        tail = "con cola pesada (movimientos extremos más frecuentes que en una normal)" if abs(skew) > 1 else \
               "razonablemente simétrica"
        return (f"La volatilidad diaria (desv. est. de retornos) es {fmt(vol, 2)}%, con una distribución {tail}. "
                f"Este es el indicador de riesgo más directo del dataset: dice cuánto varía el precio de un día "
                f"a otro, más allá de la tendencia general.")

    def fig_corr(df, profile, roles, cfg):
        if df[roles["asset"].column].nunique() < 2:
            return None
        wide = df.pivot_table(index=roles["date"].column, columns=roles["asset"].column, values=roles["price"].column)
        corr = compute_correlation(wide.reset_index(drop=True), list(wide.columns))
        return plots.correlation_heatmap_figure(corr, cfg)

    def interp_corr(df, profile, roles):
        wide = df.pivot_table(index=roles["date"].column, columns=roles["asset"].column, values=roles["price"].column)
        corr = compute_correlation(wide.reset_index(drop=True), list(wide.columns))
        if corr is None or not corr.top_pairs:
            return "No hay suficientes activos con series superpuestas para calcular correlación entre ellos."
        top = corr.top_pairs[0]
        strength = "fuerte" if abs(top["corr"]) >= 0.7 else "moderada"
        return (f"'{top['a']}' y '{top['b']}' son el par de activos con la correlación más {strength} del "
                f"dataset (r={fmt(top['corr'], 2)}). Los activos muy correlacionados aportan poca diversificación "
                f"entre sí: si uno cae, el otro tiende a acompañarlo.")

    def fig_outliers(df, profile, roles, cfg):
        ret = _returns(df, roles["date"].column, roles["price"].column, roles["asset"].column)
        if ret.empty or ret["return"].std() == 0:
            return plots.empty_figure(cfg, "Sin variación suficiente para detectar movimientos atípicos.")
        z = (ret["return"] - ret["return"].mean()) / ret["return"].std()
        ret = ret.assign(atipico=np.where(z.abs() > 2.5, "Atípico", "Normal"))
        return plots.scatter_with_trend(ret, roles["date"].column, "return", cfg, color_by="atipico",
                                         show_trend=False, title="Retornos diarios en el tiempo (atípicos resaltados)",
                                         y_label="Retorno diario")

    def interp_outliers(df, profile, roles):
        ret = _returns(df, roles["date"].column, roles["price"].column, roles["asset"].column)
        if ret.empty or ret["return"].std() == 0:
            return "Sin variación suficiente para identificar movimientos atípicos."
        z = (ret["return"] - ret["return"].mean()) / ret["return"].std()
        n_out = int((z.abs() > 2.5).sum())
        return (f"Se detectaron {n_out} día(s) con retorno atípico (más de 2.5 desviaciones estándar de la media), "
                f"de {len(ret)} observaciones ({fmt(n_out / len(ret) * 100, 1)}%). Estos puntos suelen coincidir "
                f"con eventos puntuales (noticias, resultados, shocks de mercado) y conviene revisarlos "
                f"individualmente antes de usarlos en un modelo.")

    return [
        AnalysisBlock("serie_precio", "Serie temporal de precio", "¿Cómo evolucionó el precio en el tiempo?",
                       ["date", "price"], fig_price, interp_price),
        AnalysisBlock("distribucion_retornos", "Distribución de retornos",
                       "¿Qué tan volátiles son los movimientos diarios?",
                       ["date", "price"], fig_returns, interp_returns),
        AnalysisBlock("correlacion_activos", "Correlación entre activos",
                       "¿Los activos se mueven juntos o de forma independiente?",
                       ["date", "price", "asset"], fig_corr, interp_corr),
        AnalysisBlock("outliers_temporales", "Movimientos atípicos en el tiempo",
                       "¿Hubo días con retornos anormalmente grandes?",
                       ["date", "price"], fig_outliers, interp_outliers),
    ]


def build_blocks(df, profile, cfg):
    roles = _resolve(df, profile)
    rendered = [b.try_build(df, profile, roles, cfg) for b in _blocks()]
    return [r for r in rendered if r is not None], roles


def key_findings(df, profile, roles) -> list[dict]:
    findings = []
    date_r, price_r = roles.get("date"), roles.get("price")
    if date_r and price_r and date_r.column and price_r.column:
        ret = _returns(df, date_r.column, price_r.column, roles["asset"].column if roles.get("asset") else None)
        if not ret.empty:
            vol = ret["return"].std() * 100
            findings.append({"icon": "📈", "level": "info",
                              "text": f"Volatilidad diaria de '{price_r.column}': {fmt(vol, 2)}% (desv. est. de retornos)."})
    return findings


def next_steps(df, profile, roles) -> list[str]:
    steps = ["Evaluar volatilidad móvil (rolling std) en vez de un único valor global, para detectar períodos de "
             "mayor/menor riesgo dentro de la serie."]
    if roles.get("asset") and roles["asset"].column:
        steps.append("Si el objetivo es armar un portafolio, complementar la correlación con un análisis de "
                      "riesgo-retorno por activo (media y desv. est. de retornos individuales).")
    steps.append("Antes de modelar, decidir explícitamente cómo tratar los días atípicos detectados: excluirlos, "
                  "winsorizarlos o dejarlos si son información legítima del mercado.")
    return steps
