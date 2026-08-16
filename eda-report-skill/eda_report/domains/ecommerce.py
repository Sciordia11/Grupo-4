"""
Playbook e-commerce/ventas: transacciones de clientes.

Preguntas específicas del dominio: ¿qué categorías/regiones generan más
ventas? ¿hay estacionalidad? ¿cuál es el ticket promedio? ¿se pueden
segmentar los clientes por recencia/frecuencia/monto (RFM) para priorizar
a quién retener?
"""

from __future__ import annotations

from eda_report import plots
from eda_report.domains.base import AnalysisBlock, RoleSpec, fmt, resolve_roles

DOMAIN = "ecommerce"
LABEL = "E-commerce / Ventas"

ROLE_SPECS: dict[str, RoleSpec] = {
    "category": RoleSpec("category", ["category", "categoria", "product_category", "rubro", "tipo_producto",
                                       "segmento", "segment"], dtype="categorical"),
    "region": RoleSpec("region", ["region", "zona", "pais", "country", "ciudad", "city", "store", "tienda"],
                        dtype="categorical"),
    "amount": RoleSpec("amount", ["amount", "revenue", "monto", "total", "venta", "ventas", "sales",
                                   "gasto_mensual", "spend", "ingreso", "importe"], dtype="numeric", required=True),
    "date": RoleSpec("date", ["date", "fecha", "order_date", "fecha_alta", "fecha_compra", "fecha_pedido"],
                      dtype="datetime"),
    "customer_id": RoleSpec("customer_id", ["customer_id", "cliente_id", "user_id", "client_id", "id_cliente"],
                             dtype="any"),
}


def _resolve(df, profile):
    return resolve_roles(df, profile, ROLE_SPECS)


def _blocks() -> list[AnalysisBlock]:
    def fig_by_category(df, profile, roles, cfg):
        return plots.grouped_bar_by_category(df, roles["category"].column, roles["amount"].column, cfg, agg="sum",
                                              title=f"{roles['amount'].column} total por {roles['category'].column}")

    def interp_by_category(df, profile, roles):
        cat, amt = roles["category"].column, roles["amount"].column
        totals = df.groupby(cat)[amt].sum().sort_values(ascending=False)
        share = totals.iloc[0] / totals.sum() * 100 if totals.sum() else 0
        return (f"'{totals.index[0]}' concentra el {fmt(share)}% de '{amt}'. Identificar qué categorías generan "
                f"la mayor parte del negocio ayuda a priorizar dónde poner foco comercial o de inventario.")

    def fig_by_region(df, profile, roles, cfg):
        return plots.grouped_bar_by_category(df, roles["region"].column, roles["amount"].column, cfg, agg="sum",
                                              title=f"{roles['amount'].column} total por {roles['region'].column}")

    def interp_by_region(df, profile, roles):
        reg, amt = roles["region"].column, roles["amount"].column
        totals = df.groupby(reg)[amt].sum().sort_values(ascending=False)
        return (f"'{totals.index[0]}' es la región/zona con mayor '{amt}' acumulado. Comparar por región ayuda a "
                f"detectar mercados desatendidos o con potencial de crecimiento frente a los ya consolidados.")

    def fig_seasonality(df, profile, roles, cfg):
        return plots.time_series_line(df, roles["date"].column, roles["amount"].column, cfg, agg="sum", freq="ME",
                                       title=f"{roles['amount'].column} mensual (estacionalidad)")

    def interp_seasonality(df, profile, roles):
        clean = df[[roles["date"].column, roles["amount"].column]].dropna()
        monthly = clean.set_index(roles["date"].column)[roles["amount"].column].resample("ME").sum()
        if monthly.empty:
            return "No hay suficiente rango de fechas para evaluar estacionalidad."
        peak = monthly.idxmax()
        return (f"El pico de '{roles['amount'].column}' se da en {peak.strftime('%b %Y')}. Si este patrón se "
                f"repite entre años, es una señal de estacionalidad útil para planificar inventario y campañas "
                f"con anticipación en vez de reaccionar mes a mes.")

    def fig_ticket(df, profile, roles, cfg):
        return plots.distribution_figure(df[roles["amount"].column], cfg,
                                          title=f"Distribución de {roles['amount'].column} (ticket)", color_index=3)

    def interp_ticket(df, profile, roles):
        s = df[roles["amount"].column].dropna()
        return (f"El ticket promedio es {fmt(s.mean())} (mediana {fmt(s.median())}). La diferencia entre media y "
                f"mediana da una primera pista de qué tan asimétrica es la distribución del gasto: una media muy "
                f"por encima de la mediana sugiere que pocos tickets grandes están tirando el promedio hacia arriba.")

    def fig_rfm(df, profile, roles, cfg):
        cust, date, amt = roles["customer_id"].column, roles["date"].column, roles["amount"].column
        clean = df[[cust, date, amt]].dropna()
        if clean.empty:
            return None
        max_date = clean[date].max()
        rfm = clean.groupby(cust).agg(
            recencia=(date, lambda s: (max_date - s.max()).days),
            frecuencia=(cust, "count"),
            monetario=(amt, "sum"),
        )
        return plots.bubble_scatter(rfm.reset_index(), "recencia", "frecuencia", "monetario", cfg,
                                     title="Segmentación RFM (recencia x frecuencia, tamaño = monto)",
                                     x_label="Días desde la última compra (recencia)", y_label="N° de compras (frecuencia)")

    def interp_rfm(df, profile, roles):
        cust, date, amt = roles["customer_id"].column, roles["date"].column, roles["amount"].column
        clean = df[[cust, date, amt]].dropna()
        max_date = clean[date].max()
        rfm = clean.groupby(cust).agg(recencia=(date, lambda s: (max_date - s.max()).days),
                                       frecuencia=(cust, "count"), monetario=(amt, "sum"))
        at_risk = ((rfm["recencia"] > rfm["recencia"].median()) & (rfm["frecuencia"] >= rfm["frecuencia"].median())).sum()
        return (f"Hay {at_risk} cliente(s) con frecuencia de compra en la mitad superior pero sin comprar hace más "
                f"tiempo que la mediana — clientes valiosos que podrían estar alejándose y son buenos candidatos "
                f"para una acción de retención antes que los de bajo valor.")

    return [
        AnalysisBlock("ventas_por_categoria", "Ventas por categoría", "¿Qué categorías generan más ventas?",
                       ["category", "amount"], fig_by_category, interp_by_category),
        AnalysisBlock("ventas_por_region", "Ventas por región", "¿Qué regiones/zonas concentran más ventas?",
                       ["region", "amount"], fig_by_region, interp_by_region),
        AnalysisBlock("estacionalidad", "Estacionalidad de ventas", "¿Hay patrones estacionales en las ventas?",
                       ["date", "amount"], fig_seasonality, interp_seasonality),
        AnalysisBlock("ticket_promedio", "Ticket promedio", "¿Cuál es el monto típico por transacción?",
                       ["amount"], fig_ticket, interp_ticket),
        AnalysisBlock("rfm", "Segmentación RFM", "¿Qué clientes son más valiosos o están en riesgo de irse?",
                       ["customer_id", "date", "amount"], fig_rfm, interp_rfm),
    ]


def build_blocks(df, profile, cfg):
    roles = _resolve(df, profile)
    rendered = [b.try_build(df, profile, roles, cfg) for b in _blocks()]
    return [r for r in rendered if r is not None], roles


def key_findings(df, profile, roles) -> list[dict]:
    findings = []
    amt = roles.get("amount")
    if amt and amt.column:
        findings.append({"icon": "💰", "level": "info",
                          "text": f"Ticket promedio: {fmt(df[amt.column].mean())} (mediana {fmt(df[amt.column].median())})."})
    return findings


def next_steps(df, profile, roles) -> list[str]:
    steps = []
    if roles.get("customer_id") and roles["customer_id"].column:
        steps.append("Formalizar la segmentación RFM en cuantiles (ej. 1-5 por dimensión) para poder priorizar "
                      "campañas de retención por segmento en vez de solo observar el gráfico.")
    if roles.get("category") and roles["category"].column:
        steps.append("Cruzar categoría con región para detectar combinaciones categoría-mercado desatendidas.")
    steps.append("Si hay columna de costo o margen, calcular rentabilidad además de venta bruta: la categoría con "
                  "más ingresos no siempre es la más rentable.")
    return steps
