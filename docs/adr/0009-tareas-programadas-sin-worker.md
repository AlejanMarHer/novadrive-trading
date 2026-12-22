# ADR 0009 — Tareas programadas con Vercel Schedules en lugar de un worker

Fecha: 2026-12-22 · Estado: aceptada · Reemplaza en parte a la ADR 0002

## Contexto
La Fase 2 necesita actualizar fuentes, revisar avisos, enviar Telegram y guardar copias. Un worker encendido todo el día exige un plan pago. El uso es de una persona, con pocas tareas al día.

## Decisión
- Vercel llama a `GET /api/v1/internal/tick` cada 30 minutos con `Authorization: Bearer <CRON_SECRET>`.
- Cada llamada encola lo que toca (con clave única, así no se repite) y procesa la cola `job_queue` con `FOR UPDATE SKIP LOCKED` durante un máximo de 35 segundos. Lo que no alcanza sigue en la siguiente llamada.
- Los fallos se reintentan con espera creciente. Lo que quedó a medias por un corte se recupera.
- **Excepción de autenticación:** es la única ruta de `/api/v1` que no usa la sesión con MFA. Compara el secreto en tiempo constante, responde 503 si no está configurado, y solo devuelve contadores, nunca datos.

## Copias de seguridad
- Una por semana, cifrada con AES-256-GCM antes de salir del servidor, en un almacén Blob **privado**. Después de subirla se descarga y se descifra para comprobarla.
- Incluye todo lo que registraste y tu historial. No incluye lo que se puede volver a descargar (tasas y fondos) ni lo temporal (cola, historial de tareas, estado de las fuentes).
- No se borran solas: pesan pocos KB. El historial de tareas sí se limpia a los 30 días.
- Quien pierda `BACKUP_ENCRYPTION_KEY` pierde las copias: debe guardarse también fuera de Vercel.

## Consecuencias
- Costo cero y nada que mantener encendido.
- En el plan gratuito, Vercel reparte cada ejecución dentro de una ventana de 15 minutos: entre una y otra pueden pasar hasta unos 45, y ese es el retraso máximo normal de un aviso.
- Un mensaje de Telegram se envía como máximo una vez: ante la duda queda «sin confirmar», no se repite.
