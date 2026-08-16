# Formato de `AnalysisPlan` (plan de análisis a medida)

Un plan es un archivo JSON con esta forma:

```json
{
  "context_note": "2-4 líneas: de qué trata el dataset y qué preguntas tiene sentido responder con él.",
  "domain_label": "Nombre corto y libre para este dataset, ej. 'Catálogo editorial'.",
  "blocks": [
    {
      "id": "identificador_corto_unico",
      "title": "Título del gráfico",
      "question": "¿Qué pregunta responde este bloque?",
      "chart": "nombre_de_primitiva",
      "args": { "...": "..." },
      "interpretation": "2-4 líneas escritas a partir de los datos reales, no un texto genérico.",
      "group": "Subtítulo opcional para agrupar bloques relacionados (default: 'Análisis específico del dataset')"
    }
  ],
  "key_findings": ["Bullet opcional para la sección 'Hallazgos clave'."],
  "next_steps": ["Bullet opcional para la sección 'Próximos pasos'."]
}
```

Reglas duras (si no se cumplen, `run_eda.py --plan` falla ANTES de generar
HTML, con un mensaje por bloque):

- `chart` tiene que ser uno de los nombres de la tabla de abajo -- no
  inventes nombres nuevos.
- Los argumentos marcados como **requeridos** en la tabla tienen que estar
  en `args` y ser nombres de columna que existen en el dataset (comparación
  exacta, case-sensitive).
- `interpretation` no puede estar vacía ni ser un texto trivial (mínimo
  ~10 caracteres; en la práctica, escribí 2-4 líneas reales).

Todos los gráficos comparten la estética del resto del reporte (paleta fija,
tema claro/oscuro, mismo estilo de ejes/leyenda) -- no hay forma de
cambiarla desde un plan, ni hace falta.

## Primitivas disponibles

| `chart` | Para qué sirve | Argumentos requeridos | Argumentos opcionales |
|---|---|---|---|
| `grouped_bar_by_category` | Comparar un valor numérico agregado (media/suma/mediana) entre categorías. Ej. ventas por región, rendimiento por posición. | `cat_col`, `value_col` | `agg` ("mean"\|"sum"\|"median"\|"count", default "mean"), `title`, `top_n` (default 12), `value_label` |
| `boxplot_by_category` | Igual que arriba pero mostrando la distribución completa (dispersión, atípicos) por grupo, no solo el promedio. Mejor cuando la variabilidad dentro del grupo importa (ej. equidad salarial). | `cat_col`, `value_col` | `title`, `top_n` (default 10) |
| `scatter_with_trend` | Relación entre dos numéricas, con línea de tendencia y r de Pearson. Ej. edad vs. rendimiento, antigüedad vs. desempeño. | `x_col`, `y_col` | `color_by` (columna categórica, ≤8 valores), `title`, `show_trend` (bool, default true), `x_label`, `y_label` |
| `bubble_scatter` | Relación entre dos numéricas con una tercera dimensión como tamaño de punto. Ej. RFM (recencia x frecuencia, tamaño = monto). | `x_col`, `y_col`, `size_col` | `color_by`, `title`, `x_label`, `y_label` |
| `ranked_bar` | Ranking horizontal top-N. Ej. top vendedores, jugadores con más goles, productos más vendidos. | `label_col`, `value_col` | `top_n` (default 15), `ascending` (bool), `title`, `value_label`, `show_percentile` (bool) |
| `time_series_line` | Evolución de un valor en el tiempo, opcionalmente desagregado por categoría. Ej. ventas mensuales, precio de un activo. | `date_col`, `value_col` | `group_by`, `agg` (default "sum"), `freq` ("D"\|"W"\|"ME"\|"YE", default "ME"), `title`, `value_label`, `max_groups` (default 6) |
| `distribution` | Histograma simple de una sola columna numérica, con media/mediana/desv. estándar. Ej. distribución de retornos, de ticket promedio. | `column` | `title`, `x_label`, `color_index` (0-7, para variar el color respecto de otros bloques) |
| `donut_share` | Participación por categoría (dona). Ej. share de ventas por categoría, headcount por departamento. | `label_col` | `value_col` (si se omite, cuenta filas por categoría en vez de sumar una columna), `title`, `center_label` |

Si ninguna primitiva encaja con la pregunta que querés responder, no la
fuerces -- omití ese bloque. Es preferible un plan de 3 bloques bien
elegidos que uno de 6 con un gráfico forzado sin buena interpretación.

## Ejemplo completo

```json
{
  "context_note": "Catálogo de libros: cada fila es un título publicado, con género, año, extensión, calificación de lectores y copias vendidas. Las preguntas relevantes son editoriales: qué géneros venden más, si los libros más extensos venden menos, y si hay relación entre calificación y ventas.",
  "domain_label": "Catálogo editorial",
  "blocks": [
    {
      "id": "ventas_por_genero",
      "title": "Copias vendidas por género",
      "question": "¿Qué género literario vende más copias en promedio?",
      "chart": "grouped_bar_by_category",
      "args": {"cat_col": "genero_literario", "value_col": "copias_vendidas", "agg": "mean"},
      "interpretation": "El género con mayor venta promedio se destaca claramente sobre el resto, lo que sugiere una preferencia de mercado consistente y no un efecto de pocos títulos extremos."
    },
    {
      "id": "paginas_vs_ventas",
      "title": "Extensión vs. copias vendidas",
      "question": "¿Los libros más extensos venden menos?",
      "chart": "scatter_with_trend",
      "args": {"x_col": "paginas", "y_col": "copias_vendidas"},
      "interpretation": "No se observa una relación lineal fuerte entre extensión y ventas, lo que sugiere que la cantidad de páginas no es, por sí sola, un factor determinante del éxito comercial de un título."
    }
  ],
  "key_findings": ["El género y la calificación no muestran señales fuertes de correlación directa con las ventas en este catálogo."],
  "next_steps": ["Incorporar variables de marketing/promoción, que probablemente expliquen más la variación en ventas que los atributos intrínsecos del libro."]
}
```

## Si necesitás una pregunta que ninguna primitiva cubre

Las primitivas cubren los patrones más comunes (comparación por grupo,
relación entre dos variables, ranking, serie temporal, distribución,
participación), pero no todo. Si una pregunta relevante del dataset no
encaja en ninguna, decilo en `context_note` o en `next_steps` en vez de
forzar una primitiva que no responde bien la pregunta -- un hallazgo
mencionado en texto es preferible a un gráfico engañoso.
