# Investment Intelligence AI

Aplicación web **privada y de un solo usuario** que ayuda a una persona en Colombia, sin formación financiera, a tomar decisiones de inversión informadas. **Nunca ejecuta operaciones**: no compra, no vende, no transfiere. Solo diagnostica, explica, propone y registra.

> Esta herramienta es de apoyo personal para tomar decisiones informadas. No es asesoría financiera profesional ni reemplaza a un asesor certificado. La decisión final y su ejecución son del usuario. Las rentabilidades pasadas no garantizan rentabilidades futuras.

## Estado

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Arquitectura, ADR, verificación de proveedores | Hecha ([docs/arquitectura.md](docs/arquitectura.md), [docs/adr](docs/adr), [docs/proveedores.md](docs/proveedores.md)) |
| 1 | «Mi base financiera»: acceso con MFA, diagnóstico, semáforo, capital invertible, objetivos, «¿Qué hago hoy?», glosario, portafolio manual, diario de decisiones | Hecha y desplegada: frontend y API en Vercel, base de datos y acceso en Supabase ([docs/despliegue.md](docs/despliegue.md)) |
| 2 | «Renta fija guiada»: comparador de CDT y fondos de liquidez con datos oficiales, revisión de entidades y señales de fraude, guía de 10 pasos, alertas (Telegram opcional), tareas automáticas y copias cifradas | Hecha |
| 3 | ETF y acciones con historia en pesos, puntuación explicada, guía de 10 pasos para ETF amplios, ruta de 8 lecciones y «Explícamelo simple» (IA opcional con validador de cifras) | Hecha |
| 4 | Laboratorio especulativo: BTC y ETH con datos públicos de Binance y CoinGecko, señales en simulación, práctica con dinero ficticio, pruebas con historia y guía de cripto bloqueada hasta completar la preparación | Hecha |
| 5 | Vigilancia de salud, prueba mensual de restauración de copias, revisión de seguridad y documentación completa | Hecha ([docs/seguridad.md](docs/seguridad.md), [docs/operacion.md](docs/operacion.md)) |
| 6 | Alternativas (opcional) | Pendiente |

## Estructura

```
backend/    API FastAPI (Python 3.13), motor de diagnóstico, migraciones Alembic (única fuente del esquema y del RLS)
frontend/   Next.js 15 + TypeScript + Tailwind, móvil primero. Solo habla con la API y con Supabase Auth
docs/       Arquitectura, ADR, proveedores, costos, instalación, despliegue, operación, seguridad, guía de usuario
.github/    Pruebas en cada cambio y vigilante externo
backend/vercel.json  Despliegue de la API en Vercel (Estocolmo)
render.yaml Alternativa: blueprint de la API en Render
.env.example Todas las variables, vacías
```

## Probarlo en tu computador

Resumen (detalle en [docs/instalacion.md](docs/instalacion.md)):

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
TEST_ADMIN_DATABASE_URL=postgresql://postgres:<clave>@127.0.0.1:5432/postgres pytest -q
```

```bash
cd frontend && npm ci && npm run typecheck && npm test && npm run build
```

## Reglas que el código hace cumplir con pruebas

- No existe ningún endpoint de ejecución financiera (comprar, vender, transferir, retirar, ordenar…): `backend/tests/test_policies.py` falla si aparece uno.
- Ningún texto usa lenguaje de urgencia («compra ya», «última oportunidad», «no te lo pierdas»…), ni en la API ni en el frontend.
- No hay secretos en el código.
- Todas las tablas tienen RLS activo y los roles públicos de Supabase (`anon`, `authenticated`) no pueden leer ni escribir nada.
- Las tareas automáticas solo responden con el secreto del servidor; las copias se cifran antes de salir y se comprueba que se pueden abrir.
- Todas las rutas exigen sesión, salvo `/health` y `/health/tasks`, que no muestran datos. Una prueba las recorre todas.
- Una copia dañada, incompleta o con relaciones rotas no pasa el ensayo de restauración.
- La API rechaza tokens sin MFA (`aal2`), vencidos, con firma ajena o de correos fuera de la lista permitida.
- Un texto de la IA solo se muestra si todas sus cifras salen del motor de cálculo y no recomienda, promete ni presiona; si falla, se usa una explicación fija.
- Ningún dato financiero se inventa: tasas, tarifas y límites guardan fuente y fecha; los valores sugeridos dicen «Valor inicial sugerido – revísalo» y exigen confirmación.

## Lo que no incluye

- **Precios en vivo.** Los ETF y acciones usan cierres diarios: las fuentes gratuitas no permiten más.
- **Noticias.** Se dejaron por fuera: no se revisó todavía ninguna fuente oficial que permita usarlas de forma automática.
- **Historia del valor del portafolio.** Se ve el estado actual y los vencimientos, no una gráfica de su evolución.
- **Tasas de cada banco.** Sus términos no permiten extraerlas; las ofertas las registras tú.
- **Asesoría tributaria.** Los impuestos son estimados y varios están por confirmar con un contador.

## Documentación

- **Para usar la app:** [Guía para principiantes](docs/guia-usuario.md) · [Si algo falla](docs/operacion.md)
- [Arquitectura](docs/arquitectura.md) · [Decisiones (ADR)](docs/adr) · [Proveedores verificados](docs/proveedores.md) · [Costos](docs/costos.md)
- [Instalación local](docs/instalacion.md) · [Despliegue](docs/despliegue.md) · [Operación](docs/operacion.md) · [Seguridad](docs/seguridad.md)
