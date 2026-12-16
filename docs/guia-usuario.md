# Guía para empezar (sin saber de finanzas)

Esta app te ayuda a ordenar tu dinero antes de invertir y a entender cada paso. No compra ni vende nada: las decisiones y las operaciones las haces tú, con tu banco o tu comisionista.

## 1. Entrar

Entras con tu correo, tu contraseña y un código de 6 dígitos de una app de autenticación (Google Authenticator, Authy, 1Password…). La primera vez la app te muestra un código QR para registrarla. Si pierdes el celular: en Supabase → SQL Editor borra tu factor con `DELETE FROM auth.mfa_factors WHERE user_id = '<tu id de usuario>';` y vuelve a registrarlo al entrar.

## 2. Hacer tu diagnóstico (unos 10 minutos)

En **Diagnóstico** responde 9 pasos: ingresos, gastos, ahorros, deudas, gastos grandes que vienen, objetivos y un cuestionario de 8 preguntas sobre cómo reaccionas al riesgo. Si te sales, lo que llevas queda guardado en ese navegador.

Al final ves:

- **Semáforo.** 🔴 Rojo: primero la base (fondo de emergencia, deudas caras). 🟡 Amarillo: vas bien, falta algo o falta un dato. 🟢 Verde: tu base está lista y puedes revisar una propuesta por plazos.
- **Capital realmente invertible.** De tu dinero disponible, la app resta en orden: lo que falta para tu fondo de emergencia, los gastos grandes de los próximos 12 meses y las deudas caras. Lo que queda es lo que podrías invertir. Que dé **$0** es una respuesta normal y sana: **«No invertir todavía»** también es una decisión.
- **Deudas frente a invertir.** Una deuda es «cara» si su tasa supera la de un CDT de referencia más un margen. Pagarla es como una inversión segura que rinde esa tasa.
- **Propuesta por horizontes.** Corto plazo (menos de 1 año), mediano (1 a 5) y largo (más de 5). Es para revisarla con calma, no una orden.

## 3. «¿Qué hago hoy?»

La pantalla de **Inicio** te muestra una sola acción, la más importante ahora: completar el diagnóstico, pagar una deuda cara, completar el fondo, revisar un vencimiento, confirmar tus límites… Cuando todo está en orden, te lo dice.

## 4. Datos que debes revisar tú

En **Ajustes → Parámetros** hay tasas y tarifas. Cada una muestra su fuente, su fecha y su estado:

- **Verificado:** con fuente oficial y fecha.
- **Pendiente de verificar:** hay un valor, pero puede haber cambiado. Confírmalo.
- **Sin valor:** falta. La app no lo inventa; por ejemplo, sin la tasa de referencia de CDT no puede decir si una deuda es cara.
- **Valor inicial sugerido – revísalo:** un punto de partida que debes aceptar o cambiar.

Cuando registres una tasa (por ejemplo, la de CDT a 360 días que publica tu banco o el Banco de la República), pon de dónde la sacaste y la fecha.

En **Ajustes → Límites** confirma tus topes: cuánto como máximo en un solo activo, en una sola entidad (la cobertura de Fogafín es de $50.000.000 por persona y por entidad), en dólares, en especulación y la pérdida máxima que aceptas.

## 5. Portafolio y diario

- En **Portafolio** registras a mano lo que ya tienes (CDT, cuentas, fondos, acciones…). La app suma en pesos, muestra los dólares aparte, avisa si pasas la cobertura de Fogafín en una entidad y te recuerda los vencimientos.
- En el **Diario de decisiones** anotas qué decidiste y por qué. A los 3, 6 y 12 meses la app te invita a revisar cómo salió. Así aprendes de tus propias decisiones.

## 6. Aprender

En **Aprender** está el glosario (EA, CDT, GMF, Fogafín, ETF, inflación…). En toda la app, el símbolo **?** junto a una palabra abre su explicación.

## Lo que la app nunca hará

- Ejecutar compras, ventas o transferencias.
- Apurarte: no hay «última oportunidad» ni cuentas regresivas.
- Inventar una tasa, un precio o un límite.
- Prometer rentabilidades. Las rentabilidades pasadas no garantizan rentabilidades futuras.
