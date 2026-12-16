# ADR 0005 — Glosario, cuestionario, mensajes y límites sugeridos en YAML versionado

Fecha: 2026-12-15 · Estado: aceptada

## Contexto
El encargo menciona una tabla de glosario. El glosario, los textos y el cuestionario cambian junto con la lógica (un mensaje nuevo del motor necesita su texto), y la persona usuaria no los edita.

## Decisión
`backend/app/content/*.yaml`, revisados en cada cambio de código y probados (por ejemplo, la prueba de lenguaje de urgencia también los lee). Lo que sí debe editar la persona (tasas de referencia, límites, parámetros) vive en la base de datos con fuente y fecha.

## Consecuencias
- Si en el futuro se quiere editar el glosario desde la app, se migra a una tabla con una migración nueva.
