---
name: eda-contextual
description: Genera un reporte de Análisis Exploratorio de Datos (EDA) contextual a partir de un CSV -- detecta de qué trata el dataset (deportivo, financiero, e-commerce, salud, RRHH, u otro) y elige qué gráficos/métricas tienen sentido para ESE dataset en particular, en vez de aplicar siempre el mismo combo genérico de histogramas/boxplots/correlación. Usar cuando el usuario pida "hacé un EDA", "analizá este CSV/dataset", "generá un reporte exploratorio" o pegue la ruta de un archivo de datos pidiendo que se lo explore.
---

# EDA contextual

Este pipeline (`eda_report/`, CLI en `run_eda.py`) hace la parte determinística
del análisis -- carga, perfilado, gráficos, HTML -- pero **el dominio del
dataset lo decidís vos, no un script**. La heurística de
`domain_detection.py` es evidencia de partida, no la decisión final: siempre
tenés que leerla y razonar antes de generar el reporte final. No generes el
reporte con la detección automática sin haber mirado la evidencia primero.

## Paso 1 -- Inspeccionar (obligatorio, siempre primero)

```
python run_eda.py <ruta_al_csv> --inspect
```

Esto NO genera HTML. Imprime: forma del dataset, cada columna con su tipo
semántico/dtype/% de nulos/cardinalidad/valores de muestra, el score
heurístico de cada dominio prearmado con qué columnas matchearon y por qué,
una pista sobre el "grano" del dataset (una fila por evento vs. una fila por
entidad), y el mejor esfuerzo automático con su nivel de confianza.

## Paso 2 -- Razonar sobre el dominio

Con esa evidencia (y mirando `df.head()` si hace falta más contexto),
decidí:

- **¿El top de la heurística tiene sentido?** Confirmalo. No lo aceptes solo
  porque el score es alto -- mirá qué columnas matcheó y si esa lectura es
  razonable para ESTE dataset. Un score alto con columnas ambiguas (p. ej.
  'date' + 'amount' sin más contexto) puede ser financiero O e-commerce;
  desempatá mirando el resto de las columnas.
- **¿Hay un dominio catalogado pero mal rankeado?** Podés forzarlo igual
  (ver Paso 3a) -- la heurística no es perfecta, en particular con nombres
  de columna en otro idioma o abreviados de forma poco común.
- **¿Ningún dominio catalogado encaja de verdad?** No fuerces un dominio
  prearmado solo porque "es lo más parecido". Es preferible razonar desde
  cero (Paso 3b) que forzar un dominio deportivo sobre un dataset de
  logística, por ejemplo.
- **Grano de los datos**: si la pista dice que el dataset es granular (una
  fila por evento, p. ej. eventos de un partido con coordenadas x/y), tenelo
  en cuenta -- los playbooks prearmados asumen datos ya agregados por
  entidad (un jugador, un cliente, un empleado); con datos evento-a-evento
  puede convenir agregar primero (`df.groupby(...)`) o mencionar en el plan
  a medida que un análisis de eventos crudos queda fuera de este informe.

Dominios prearmados disponibles: `sports` (deportivo), `finance`
(financiero), `ecommerce` (e-commerce/ventas), `health` (salud/clínico),
`hr` (RRHH). Cualquier otra cosa (catálogos, logística, educación,
encuestas, IoT, lo que sea) no tiene playbook prearmado -- va por el Paso 3b.

## Paso 3a -- Dominio catalogado: generar directamente

```
python run_eda.py <csv> --domain sports -o reporte.html --titulo "EDA <nombre>"
```

Mirá el HTML generado (podés abrirlo o grepear los `block-question`/
`block-interpretation` para revisar rápido). Si algún bloque se omitió por
falta de columnas (queda logueado como `Bloque 'x' omitido: faltan roles
[...]` con `-v`), o si una interpretación quedó marcada con la nota de
"métrica adivinada sin alias reconocible", evaluá si conviene en cambio armar
un plan a medida (Paso 3b) apuntando esa columna explícitamente.

## Paso 3b -- Dominio no catalogado (o playbook prearmado insuficiente): plan a medida

Armá un `AnalysisPlan` en JSON -- ver `references/schema_plan.md` para el
formato completo, las primitivas de gráfico disponibles y ejemplos. En
resumen:

1. `context_note`: 2-4 líneas explicando de qué trata el dataset y qué
   preguntas tiene sentido responder con él. Esto se muestra tal cual en la
   sección "Contexto del dataset" del informe -- es tu razonamiento, no un
   resumen genérico.
2. `domain_label`: un nombre corto para lo que es este dataset (p. ej.
   "Catálogo editorial", "Sensores IoT de planta").
3. `blocks`: 3-6 bloques, cada uno con una pregunta concreta, la primitiva
   de gráfico que la responde (de la lista fija en `schema_plan.md`; no
   inventes nombres de chart nuevos) y una interpretación de 2-4 líneas
   escrita por vos a partir de lo que realmente ves en los datos (corré
   pandas si hace falta para chequear números antes de escribirla -- no
   inventes cifras).
4. `key_findings` / `next_steps`: opcionales, texto libre.

Guardá el JSON y generá el reporte:

```
python run_eda.py <csv> --plan mi_plan.json -o reporte.html
```

Si el plan tiene un problema (columna inexistente, chart desconocido,
interpretación vacía), el comando falla ANTES de generar HTML con un mensaje
por bloque -- corregí el JSON y volvé a correr.

## Paso 4 -- Revisar el resultado

No des el reporte por terminado solo porque el comando no falló. Repasá:

- ¿Cada bloque de "Análisis de dominio" tiene una interpretación que dice
  algo real sobre ESTE dataset (no una frase que serviría para cualquier
  CSV)?
- ¿La sección "Contexto del dataset" describe correctamente de qué se
  trata? Si el dominio quedó marcado como detección automática sin
  revisar y en realidad ya lo revisaste vos, generá de nuevo con
  `--domain`/`--plan` explícito para que quede reflejado como decisión
  manual, no como "sin revisión".
- ¿"Próximos pasos" tiene sentido para el dataset real, o son genéricos
  de relleno? Si un plan a medida quedó pobre, sumá `next_steps` propios.

## Notas de estilo del reporte (no tocar sin que lo pidan)

La estética (paleta, tipografía, layout, tema claro/oscuro) vive en
`eda_report/config.py` (`Palette`) y `eda_report/assets.py`, y es la misma
para cualquier dominio o plan -- los playbooks y los planes a medida solo
deciden QUÉ se grafica, nunca CÓMO se ve. No agregues colores nuevos ni
estilos inline en un plan; usá las primitivas de `plots.py` tal cual están
documentadas en `references/schema_plan.md`.
