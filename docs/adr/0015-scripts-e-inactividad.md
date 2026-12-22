# ADR 0015 — Control de scripts y cierre por inactividad

Fecha: 2026-12-22 · Estado: aceptada

## Contexto
La sesión de Supabase vive en el navegador (ADR 0004). Un script ajeno que corriera en la página podría leerla.

## Decisión
- Cada visita recibe un código de un solo uso (`src/middleware.ts`) y el navegador solo ejecuta los scripts que lo llevan. Se quita `'unsafe-inline'` de los scripts.
- Costo: las páginas se arman en cada visita en lugar de servirse ya hechas. Para una persona, la diferencia no se nota.
- `style-src` conserva `'unsafe-inline'`: las barras y gráficas usan anchos calculados y los estilos no ejecutan código.
- La sesión se cierra en el dispositivo tras 8 horas sin uso. Se puede elegir 30 minutos, 8 horas o 7 días. Es una comodidad del navegador, no una barrera del servidor: el token de acceso vence por su cuenta en poco tiempo.

## Descartado
- **Sesión en cookies del servidor:** protege mejor el token, pero agrega un servidor de sesiones y protección contra peticiones falsificadas. No se justifica para un solo usuario con scripts controlados.
