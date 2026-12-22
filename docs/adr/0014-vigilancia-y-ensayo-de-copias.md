# ADR 0014 — Vigilancia y ensayo de restauración

Fecha: 2026-12-22 · Estado: aceptada

## Contexto
Una copia que nunca se ha restaurado no es una garantía. Y una app que se cae no puede avisar que se cayó.

## Decisión: ensayo mensual dentro de la misma base
- La copia se descarga del almacén, se compara su huella, se descifra y se carga en **tablas temporales** con las mismas restricciones que las reales. Se compara cada registro y se revisan las relaciones. Todo ocurre en una transacción que siempre se deshace.
- No hace falta pagar otra base ni dar más permisos: el rol de la app no puede crear tablas permanentes, pero sí temporales.
- Límite: no prueba crear un proyecto desde cero. Eso lo cubren las pruebas automáticas (base nueva + restauración) y los pasos de `docs/operacion.md`.
- Toda la copia se lee en una sola foto de la base, para que ninguna relación quede a medias.

## Decisión: dos vigilantes
- **Interno:** `health_service` reúne el estado y qué hacer en cada caso. Solo lo que dejó de funcionar genera alerta, una por semana, para no cansar.
- **Externo:** un flujo de GitHub consulta cada 6 horas `/health/tasks`, que responde 503 si las tareas llevan más de 2 horas sin correr. No muestra ningún otro dato. Si falla, abre un aviso en el repositorio, sin datos personales.

## Descartado
- **Servicio de monitoreo aparte:** otra cuenta y otra clave para una app de una persona.
- **Depender del correo de GitHub cuando falla un flujo:** le llega a quien creó el flujo, que puede no ser el dueño. El aviso asignado sí le llega.
- **Restaurar cada mes en un proyecto nuevo de Supabase:** más real, pero exige guardar credenciales de administrador en el servidor.
