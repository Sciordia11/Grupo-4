# eda_report — EDA automático e interactivo en HTML

Pipeline en Python que toma **cualquier CSV** y genera un reporte de Análisis
Exploratorio de Datos (EDA) avanzado, exportado como **un único archivo HTML
autocontenido** (Plotly.js embebido inline: funciona sin conexión a internet,
se puede compartir por email o abrir con doble clic).

## Instalación

```bash
pip install -r requirements.txt
```

## Uso

```bash
# Básico
python run_eda.py datos.csv

# Con opciones
python run_eda.py datos.csv -o reportes/reporte.html \
    --titulo "EDA Ventas 2026" --color-by region -v
```

Probar con datos sintéticos incluidos:

```bash
python sample_data_generator.py   # genera sample_data.csv
python run_eda.py sample_data.csv --color-by region -v
```

## Uso programático

```python
from eda_report import generate_report
from eda_report.config import EDAConfig

cfg = EDAConfig(title="EDA — Ventas", missing_warning_pct=3.0)
generate_report("datos.csv", "reporte.html", config=cfg, color_by="region")
```

## Qué incluye el reporte

- **Resumen general**: KPIs (filas, columnas, % nulos, duplicados, memoria) e
  insights automáticos en texto plano.
- **Calidad de datos**: nulos por columna (severidad por color), duplicados,
  perfil completo por columna (tipo, cardinalidad, estadísticos).
- **Univariado**: histograma + boxplot con selector desplegable (escala a
  cualquier número de columnas sin saturar la página) y frecuencias de
  variables categóricas.
- **Correlaciones**: heatmap de Pearson, ranking de pares más correlacionados,
  asociación entre categóricas (V de Cramér).
- **Multivariado**: PCA (scree plot, proyección PC1×PC2, círculo de cargas),
  matriz de dispersión y coordenadas paralelas. Los identificadores (columnas
  numéricas casi 100% únicas, p. ej. un ID) se excluyen automáticamente de
  estos análisis para no distorsionarlos.

## Arquitectura

```
eda_report/
  config.py             # Parámetros del pipeline + paleta de colores (única fuente de verdad del diseño)
  data_loader.py         # CSV -> DataFrame (encoding/separador autodetectados)
  profiling.py            # Estadística descriptiva, calidad de datos, outliers (IQR/Z-score)
  stats_multivariate.py   # Correlación, V de Cramér, PCA, selección de variables
  plots.py                 # Figuras Plotly (una función por gráfico)
  insights.py              # Texto ejecutivo generado a partir del perfilado
  assets.py                # CSS + JS del reporte (tema claro/oscuro, animaciones, scroll-spy)
  report_builder.py        # Ensambla todo -> Jinja2 -> HTML final
  pipeline.py              # Orquestador: generate_report()
  templates/report.html.j2 # Estructura de la página
run_eda.py                 # CLI
```

Cada módulo es independiente y testeable por separado (recibe/devuelve
DataFrames o dataclasses simples, sin dependencias cruzadas de HTML/Plotly
salvo `plots.py` y `report_builder.py`).

## Notas de rendimiento

- La matriz de dispersión se limita a `max_columns_scatter_matrix` (por
  defecto 6) columnas de mayor varianza para no saturar el navegador.
- Para datasets muy grandes (varios cientos de miles de filas), el renderizado
  de las ~13 figuras Plotly en el navegador puede tardar unos segundos; el
  cálculo en Python (pandas/scikit-learn) sigue siendo rápido.
