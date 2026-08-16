# eda_report — EDA contextual e interactivo en HTML

Pipeline en Python que toma **cualquier CSV** y genera un reporte de Análisis
Exploratorio de Datos (EDA), exportado como **un único archivo HTML
autocontenido** (Plotly.js embebido inline: funciona sin conexión a internet,
se puede compartir por email o abrir con doble clic).

A diferencia de un EDA genérico (histograma + boxplot + correlación para
cualquier columna, sin importar de qué trata el dataset), este pipeline
**detecta de qué tipo de dataset se trata** (deportivo, financiero,
e-commerce, salud, RRHH, o uno no catalogado) y elige qué gráficos y
métricas tienen sentido para ESE dataset en particular. Cada gráfico va
acompañado de una interpretación de 2-4 líneas sobre lo que se observa, y el
resultado es un mini-informe (contexto → calidad de datos → análisis de
dominio → estadística complementaria → hallazgos → próximos pasos), no una
sucesión de gráficos sueltos.

La estética (paleta, tipografía, tema claro/oscuro) es siempre la misma sin
importar el dominio -- lo que cambia es el contenido, no el estilo.

## Instalación

```bash
pip install -r requirements.txt
```

## Uso recomendado: como Skill de Claude Code

Este repo incluye la Skill `eda-contextual`
(`.claude/skills/eda-contextual/SKILL.md`). Dentro de una sesión de Claude
Code en esta carpeta, pedí algo como *"hacé un EDA de datos.csv"* y la Skill
guía el flujo completo: inspección del dataset, razonamiento sobre su
dominio (confirmando o corrigiendo la detección automática, o armando un
plan de análisis a medida si el dataset no encaja en ningún dominio
prearmado), generación del reporte y revisión de la narrativa final. Ver el
`SKILL.md` para el detalle del flujo y `references/schema_plan.md` para el
formato de los planes a medida.

## Uso por línea de comandos (sin Claude Code)

```bash
# 1) Inspeccionar antes de decidir (recomendado): imprime columnas, tipos,
#    muestras y evidencia heurística de dominio -- no genera HTML todavía.
python run_eda.py datos.csv --inspect

# 2a) Dominio prearmado confirmado
python run_eda.py datos.csv --domain ecommerce -o reporte.html --titulo "EDA Ventas 2026"

# 2b) Dominio no catalogado: plan de análisis a medida (ver schema_plan.md)
python run_eda.py datos.csv --plan mi_plan.json -o reporte.html

# Sin --domain ni --plan: detección automática (heurística, mejor esfuerzo,
# queda marcada en el reporte como "sin revisión manual")
python run_eda.py datos.csv --color-by region -v
```

Probar con datos sintéticos incluidos:

```bash
python sample_data_generator.py   # genera sample_data.csv
python run_eda.py sample_data.csv --inspect
```

## Uso programático

```python
from eda_report import generate_report
from eda_report.config import EDAConfig

cfg = EDAConfig(title="EDA — Ventas", missing_warning_pct=3.0)
generate_report("datos.csv", "reporte.html", config=cfg, color_by="region",
                 domain="ecommerce")  # o plan_path="mi_plan.json", o ninguno (auto)
```

## Qué incluye el reporte

- **Contexto del dataset**: dominio detectado (o definido manualmente / por
  plan a medida) con su evidencia, forma del dataset, vista previa.
- **Calidad de datos**: nulos por columna (severidad por color), duplicados,
  perfil completo por columna (tipo, cardinalidad, estadísticos).
- **Análisis de dominio**: los gráficos y métricas específicos del dominio
  detectado (ver tabla abajo), cada uno con su interpretación.
- **Estadística complementaria**: correlación de Pearson, V de Cramér entre
  categóricas y PCA (scree plot, proyección, círculo de cargas, matriz de
  dispersión, coordenadas paralelas) -- como capa exploratoria adicional,
  no como el análisis principal.
- **Hallazgos clave** y **Próximos pasos**: síntesis accionable, combinando
  lo específico del dominio con lo derivado de calidad de datos.

### Dominios prearmados

| Dominio (`--domain`) | Preguntas que responde |
|---|---|
| `sports` (deportivo) | Rendimiento por posición, rendimiento vs. minutos jugados, ranking de jugadores, edad vs. rendimiento. |
| `finance` (financiero) | Serie temporal de precio, distribución de retornos, correlación entre activos, movimientos atípicos en el tiempo. |
| `ecommerce` (ventas) | Ventas por categoría/región, estacionalidad, ticket promedio, segmentación RFM. |
| `health` (salud/clínico) | Distribución de indicadores por grupo, relación entre indicadores, valores atípicos clínicamente relevantes. |
| `hr` (RRHH) | Salario por departamento/rol, desempeño vs. antigüedad, rotación, altas en el tiempo. |
| `generic` | Fallback adaptativo: razona por tipo semántico de columna (tendencia temporal, comparación entre grupos, relación numérica más fuerte) en vez de forzar un dominio que no corresponde. |

Si ninguno encaja, un plan de análisis a medida (JSON, ver
`.claude/skills/eda-contextual/references/schema_plan.md`) permite razonar
el análisis desde cero para ese dataset puntual, reusando las mismas
primitivas de gráfico (y por lo tanto la misma estética).

## Arquitectura

```
eda_report/
  config.py                # Parámetros del pipeline + paleta de colores (única fuente de verdad del diseño)
  data_loader.py            # CSV -> DataFrame (encoding/separador autodetectados)
  text_match.py             # Emparejamiento difuso de nombres de columna (usado por detección y roles)
  profiling.py               # Estadística descriptiva, calidad de datos, outliers (IQR/Z-score)
  domain_detection.py        # Heurística de evidencia de dominio (NO decide -- ver Skill)
  domains/                   # Playbooks de dominio (sports/finance/ecommerce/health/hr/generic_adaptive)
    base.py                    # RoleSpec, resolución de roles, AnalysisBlock/RenderedBlock
    registry.py                 # Mapa domain_name -> playbook
  analysis_plan.py            # Planes de análisis a medida (JSON) para dominios no catalogados
  stats_multivariate.py       # Correlación, V de Cramér, PCA, selección de variables
  plots.py                     # Figuras Plotly (primitivas genéricas + reutilizables por dominio)
  insights.py                  # Texto ejecutivo generado a partir del perfilado
  assets.py                    # CSS + JS del reporte (tema claro/oscuro, animaciones, scroll-spy)
  report_builder.py            # Ensambla todo -> Jinja2 -> HTML final (mini-informe)
  pipeline.py                  # Orquestador: generate_report() / inspect_dataset()
  templates/report.html.j2     # Estructura de la página
.claude/skills/eda-contextual/  # Skill de Claude Code: flujo inspección -> razonamiento -> reporte
run_eda.py                     # CLI (--inspect / --domain / --plan)
```

Cada módulo es independiente y testeable por separado (recibe/devuelve
DataFrames o dataclasses simples, sin dependencias cruzadas de HTML/Plotly
salvo `plots.py` y `report_builder.py`).

## Notas de rendimiento

- La matriz de dispersión se limita a `max_columns_scatter_matrix` (por
  defecto 6) columnas de mayor varianza para no saturar el navegador.
- Para datasets muy grandes (varios cientos de miles de filas), el renderizado
  de las figuras Plotly en el navegador puede tardar unos segundos; el
  cálculo en Python (pandas/scikit-learn) sigue siendo rápido. Los gráficos
  de puntos se dibujan sobre una muestra; estadísticas y correlación usan
  siempre el dataset completo.
