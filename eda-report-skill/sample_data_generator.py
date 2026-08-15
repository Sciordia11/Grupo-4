"""
Genera un CSV sintético (estilo "clientes / ventas") con nulos, duplicados,
outliers, variables categóricas, numéricas y de fecha, para probar el
pipeline `eda_report` de punta a punta.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
N = 2000

regiones = rng.choice(["Norte", "Sur", "Este", "Oeste", "Centro"], size=N, p=[0.3, 0.25, 0.2, 0.15, 0.1])
segmento = rng.choice(["Retail", "Corporativo", "PyME"], size=N, p=[0.5, 0.2, 0.3])

edad = rng.normal(38, 12, N).clip(18, 85).round(0)
ingresos = np.exp(rng.normal(9.8, 0.5, N))  # asimétrico (log-normal) a propósito
antiguedad_meses = rng.gamma(4, 6, N).clip(0, 240)

gasto_base = ingresos * 0.02 + antiguedad_meses * 3 + rng.normal(0, 200, N)
gasto_mensual = gasto_base.clip(0)

satisfaccion = rng.integers(1, 6, N)  # 1-5

fecha_alta = pd.to_datetime("2020-01-01") + pd.to_timedelta(rng.integers(0, 2000, N), unit="D")

df = pd.DataFrame({
    "cliente_id": np.arange(1, N + 1),
    "region": regiones,
    "segmento": segmento,
    "edad": edad,
    "ingresos_anuales": ingresos.round(2),
    "antiguedad_meses": antiguedad_meses.round(1),
    "gasto_mensual": gasto_mensual.round(2),
    "satisfaccion_1_5": satisfaccion,
    "fecha_alta": fecha_alta,
})

# Outliers intencionales
outlier_idx = rng.choice(N, size=15, replace=False)
df.loc[outlier_idx, "gasto_mensual"] *= rng.uniform(5, 12, 15)

# Nulos intencionales (distintos patrones por columna)
for col, frac in [("ingresos_anuales", 0.04), ("satisfaccion_1_5", 0.12), ("region", 0.02)]:
    null_idx = rng.choice(N, size=int(N * frac), replace=False)
    df.loc[null_idx, col] = np.nan

# Duplicados intencionales
dup_rows = df.sample(25, random_state=1)
df = pd.concat([df, dup_rows], ignore_index=True)

df.to_csv("sample_data.csv", index=False, encoding="utf-8")
print(f"sample_data.csv generado: {df.shape[0]} filas x {df.shape[1]} columnas")
