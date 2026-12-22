# ADR 0002 — Cola de trabajos en PostgreSQL con APScheduler, sin Redis

Fecha: 2026-12-15 · Estado: aceptada (la cola se mantiene; el worker con APScheduler fue reemplazado por la ADR 0009)

## Contexto
La Fase 2 necesita tareas programadas (descargar tasas del BanRep, recordar vencimientos, enviar avisos por Telegram). Es un solo usuario con pocas decenas de trabajos al día.

## Decisión
Tabla `job_queue` en el mismo PostgreSQL, tomada con `SELECT … FOR UPDATE SKIP LOCKED`, y APScheduler en un proceso worker separado de la API.

## Consecuencias
- Un servicio menos que pagar, asegurar y respaldar.
- Los trabajos quedan en la misma copia de seguridad que los datos.
- Si algún día el volumen creciera mucho, se podría cambiar; no es el caso previsto.
