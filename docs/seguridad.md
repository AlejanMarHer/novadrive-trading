# Seguridad

Revisión del 2026-12-22 (Fase 5). La hizo el mismo asistente que escribió el código, con pruebas automáticas y una revisión manual. **No es una auditoría de un tercero.**

## Qué se protege y de quién

| Riesgo | Qué lo frena |
|---|---|
| Alguien consigue tu contraseña | Segundo paso obligatorio (TOTP). La API lo exige en cada petición, no solo la pantalla |
| Otra persona crea una cuenta | Solo entra el correo de `ALLOWED_EMAILS`; los demás reciben 403. Además se puede cerrar el registro en Supabase (Ajustes → Seguridad muestra si está abierto) |
| Alguien usa tu celular o computador | La sesión se cierra sola tras 8 horas sin uso (en Ajustes se puede elegir 30 minutos, 8 horas o 7 días) y se puede cerrar en todos los dispositivos |
| Un script malicioso en la página | El navegador solo ejecuta scripts con un código de un solo uso, distinto en cada visita, y solo puede hablar con la API y con Supabase |
| Alguien consulta la base sin pasar por la API | RLS en todas las tablas y ningún permiso para los roles públicos de Supabase |
| Una falla en la API | Su usuario de base no es administrador: no puede crear ni borrar tablas, ni cambiar la auditoría, los diagnósticos o las señales ya guardadas |
| Datos personales en los registros | Se ocultan claves y correos; un error inesperado registra solo el tipo y el lugar, nunca los valores |
| Se pierde la base de datos | Copia semanal cifrada fuera de la base, y una prueba mensual de que se puede restaurar |
| Roban el archivo de una copia | Está cifrado (AES-256-GCM). Sin `BACKUP_ENCRYPTION_KEY` no se abre |
| Una librería con una falla conocida | Revisión semanal automática (`.github/workflows/vigilancia.yml`) |

La app no guarda claves de bancos, comisionistas ni plataformas de criptomonedas, y no tiene ninguna ruta para mover dinero.

## Resultado de la revisión

| Qué se encontró | Qué se hizo |
|---|---|
| La página permitía scripts en línea (`'unsafe-inline'`) | Código de un solo uso por visita. Comprobado con un script inyectado: el navegador lo bloqueó |
| La sesión no vencía por falta de uso | Cierre por inactividad |
| Si fallaba una consulta, el error podía llevar tus montos a los registros | Los valores ya no se incluyen, y tampoco se registran los mensajes de los errores inesperados |
| Los errores inesperados salían sin explicación en el navegador | Mensaje claro, sin detalles internos |
| La API no limitaba el tamaño de una petición | Máximo 2 MB |
| El límite de peticiones guardaba direcciones sin fin | Memoria acotada |
| Las respuestas de la API no prohibían guardarse en caché | `Cache-Control: no-store` en todas |
| La prueba «no hay rutas para mover dinero» solo revisaba una parte de las rutas, por un cambio interno de FastAPI | Ahora recorre todas y falla si alguna queda por fuera. No apareció ninguna prohibida |
| No había una prueba de que **todas** las rutas exigen sesión | Se agregó. Solo son públicas `/health` y `/health/tasks`, que no muestran datos |
| Librerías | Sin fallas conocidas el 2026-12-22 (`pip-audit` y `npm audit`) |

## Riesgos aceptados

- **La sesión vive en el navegador** (así funciona Supabase sin un servidor propio de sesiones). Por eso importan el control de scripts y el cierre por inactividad.
- **El límite de peticiones se cuenta por instancia** y se puede superar si Vercel abre varias (ADR 0007). Detrás siguen la sesión, el segundo paso y la lista de correos.
- **Los estilos en línea están permitidos**: los usan las barras y las gráficas. No permiten ejecutar código.
- **Las acciones de GitHub se fijan por versión y no por huella.** Corren con permisos de solo lectura, salvo la vigilancia, que puede escribir avisos.

## Lo que debes hacer tú

La app no puede cambiar estos ajustes:

1. **Supabase → Authentication → Sign In / Providers:** apaga *Allow new users to sign up*.
2. **Supabase → Authentication:** si tu plan lo ofrece, activa la protección contra contraseñas filtradas.
3. **Gestor de contraseñas:** guarda `BACKUP_ENCRYPTION_KEY`. Si se pierde, las copias no se pueden abrir.
4. **GitHub, Vercel y Supabase:** activa la verificación en dos pasos. Quien entre ahí controla la app.
5. **GitHub → Settings:** pon el repositorio en privado si no quieres que se vea el código. No contiene claves ni datos tuyos.
6. **Supabase:** cambia la contraseña de la base (usuario `postgres`) si alguna vez la compartiste. La app no la usa.

## Si crees que alguien entró

1. Ajustes → Seguridad → **Cerrar sesión en todos los dispositivos** y cambia tu contraseña en Supabase.
2. Revisa **Ver actividad reciente**.
3. Cambia las claves del servidor ([docs/operacion.md](operacion.md), «Cambiar una clave»).
