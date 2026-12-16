# ADR 0006 — Los parámetros financieros guardan fuente, fecha y estado de verificación

Fecha: 2026-12-15 · Estado: aceptada

## Contexto
Las tasas, tarifas e impuestos cambian (por ejemplo, la retención en la fuente de los CDT cambió por decreto en 2025 y parte de ese decreto quedó suspendida). Un número sin fuente es una invitación a decidir con un dato viejo.

## Decisión
`app_parameters` guarda valor, unidad, descripción, fuente, URL (https), fecha de verificación y estado: `verificado`, `pendiente_verificar`, `sugerido` o `sin_valor`. La app muestra el estado junto al número y avisa en Inicio cuántos faltan por verificar. Cuando un dato no existe, el motor no lo reemplaza por un supuesto: lo dice.

## Consecuencias
- Al principio varios parámetros quedan «pendiente_verificar» o «sin_valor» y la persona debe completarlos. Es intencional.
