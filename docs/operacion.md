# Operación: vigilar, reparar y restaurar

## Quién vigila

| Vigilante | Qué mira | Cómo avisa |
|---|---|---|
| La app, cada 30 minutos | Tareas, fuentes, copias, prueba de restauración, espacio y Telegram | Ajustes → Estado del sistema. Si algo deja de funcionar, una alerta por semana en la app (y en Telegram si está conectado) |
| GitHub, cada 6 horas | Que respondan la página y la API, y que las tareas hayan corrido hace menos de 2 horas | Abre un aviso (*issue*) en el repositorio y te lo asigna; GitHub te escribe. Lo cierra solo al arreglarse |
| GitHub, los lunes | Fallas de seguridad conocidas en las librerías | Igual |

El de GitHub existe porque una app caída no puede avisar que se cayó. Dos límites: los horarios de GitHub pueden atrasarse, y en un repositorio público GitHub los apaga tras 60 días sin cambios ([documentación](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)). Se reactivan en **Actions → Vigilancia → Enable workflow**.

## Si algo falla

| Qué ves | Qué hacer |
|---|---|
| La app no carga nada o dice «No se pudo completar» | Entra a Supabase. Si el proyecto está **pausado**, pulsa *Restore*. Si no, mira en Vercel los registros de `investment-intelligence-api` |
| «Hace más de 2 horas que no corren» | Vercel → `investment-intelligence-api` → revisa que el último despliegue esté listo y que exista `CRON_SECRET`. Vuelve a desplegar |
| Una fuente sin respuesta | Espera un día: suelen volver solas. La app sigue con el último dato y su fecha. En renta fija puedes cargar el dato por CSV |
| Tareas con error | Ajustes → Ver últimas tareas muestra el motivo. Se reintentan solas |
| Copias viejas o con error | Ajustes → Copias → *Hacer una copia ahora* y lee el mensaje. Lo más común es que falte `BACKUP_ENCRYPTION_KEY` o el almacén Blob |
| Falló la prueba de restauración | Haz una copia nueva y pruébala. Si también falla, descarga tus datos (*Descargar mis datos*) antes de cualquier otra cosa |
| Poco espacio | Lo que más ocupa es el laboratorio. Apágalo o pasa a un plan mayor |
| Un cambio nuevo dañó la app | Vercel → Deployments → el anterior que funcionaba → *Promote to Production* |
| Perdiste el celular de los códigos | [Guía para principiantes](guia-usuario.md), «Entrar» |

## Copias y restauración

- **Cada semana** se guarda una copia cifrada en un almacén privado, se vuelve a descargar y se comprueba que abre.
- **Cada mes** la app ensaya la restauración completa: carga la copia en tablas temporales con las mismas reglas que las reales, compara cada registro, revisa las relaciones y lo deshace todo. No toca tus datos. También se puede pedir con el botón **Probar**.
- **En cada cambio del código**, las pruebas restauran una copia en una base nueva y comprueban que la app sigue funcionando.

Qué **no** va en la copia: precios, velas, promedios oficiales y demás datos públicos, porque se vuelven a pedir a su fuente. Tampoco las claves de los servicios ni tu usuario de Supabase: si pierdes el proyecto completo, hay que crearlos otra vez.

### Restaurar de verdad

Hace falta una base **vacía**: la herramienta se niega si ya hay datos.

1. Descarga la copia en Ajustes → Copias, o en Vercel → Storage si la app no abre.
2. Crea un proyecto nuevo en Supabase y sigue los pasos 1 y 2 de [docs/despliegue.md](despliegue.md).
3. Restaura:

```bash
cd backend && BACKUP_ENCRYPTION_KEY='<tu clave>' MIGRATIONS_DATABASE_URL='<base nueva>' python -m app.tools.restore_backup copia.iia
```

4. En Vercel, cambia `DATABASE_URL` y `SUPABASE_URL` en la API, y `NEXT_PUBLIC_SUPABASE_URL` y `NEXT_PUBLIC_SUPABASE_ANON_KEY` en la página. Vuelve a desplegar ambos.
5. Tus registros guardan el identificador de tu usuario anterior. Con el usuario nuevo ya creado, corre esto en el SQL Editor **antes de entrar a la app**, para pasarlos al nuevo:

```sql
DO $$
DECLARE viejo uuid; nuevo uuid; t text;
BEGIN
  SELECT user_id INTO STRICT viejo FROM public.investor_profiles;
  SELECT id INTO STRICT nuevo FROM auth.users;
  FOR t IN SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' AND column_name = 'user_id' LOOP
    EXECUTE format('UPDATE public.%I SET user_id = $1 WHERE user_id = $2', t) USING nuevo, viejo;
  END LOOP;
END $$;
```

## Cambiar una clave

| Clave | Cómo |
|---|---|
| `CRON_SECRET` | Pon un valor aleatorio largo en Vercel y vuelve a desplegar |
| Contraseña de `app_api` | En Supabase: `ALTER ROLE app_api PASSWORD '<nueva>';`. Cámbiala también en `DATABASE_URL` y vuelve a desplegar |
| Telegram, Alpha Vantage, Gemini, CoinGecko | Genera otra en el sitio del proveedor, cámbiala en Vercel y vuelve a desplegar |
| `BACKUP_ENCRYPTION_KEY` | **Guarda también la anterior:** las copias viejas solo abren con ella. Después del cambio, haz una copia nueva y pruébala |

## Cuánto se guarda

| Datos | Tiempo |
|---|---|
| Lo tuyo: diagnósticos, portafolio, diario, guías, prácticas, alertas y auditoría | Sin límite |
| Señales y sus resultados | Sin límite: no se pueden borrar |
| Historial de tareas y de uso de servicios, velas cortas y cotizaciones | Se recortan solas cada día (`KEEP_*` en `services/jobs.py`, `RETENTION` en `services/lab_data.py`) |
| Copias cifradas | No se borran solas. Pesan unos pocos KB |

## Al cambiar el código

1. Aplica la migración nueva en Supabase **antes** de subir el código que la necesita.
2. Espera a que las pruebas de GitHub terminen bien.
3. Abre `/health` y `/health/tasks`, y mira Ajustes → Estado del sistema.
