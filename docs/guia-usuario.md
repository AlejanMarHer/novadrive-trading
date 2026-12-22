# Guía para empezar (sin saber de finanzas)

**Tu primera semana, en cinco pasos:** haz el diagnóstico (sección 2) → confirma tus límites (4) → registra lo que ya tienes (5) → completa las dos primeras lecciones (11) → mira cada tanto «¿Qué hago hoy?» (3). No hace falta invertir nada para sacarle provecho.

Esta app te ayuda a ordenar tu dinero antes de invertir y a entender cada paso. No compra ni vende nada: las decisiones y las operaciones las haces tú, con tu banco o tu comisionista.

## 1. Entrar

Entras con tu correo, tu contraseña y un código de 6 dígitos de una app de autenticación (Google Authenticator, Authy, 1Password…). La primera vez la app te muestra un código QR para registrarla. Si pierdes el celular: en Supabase → SQL Editor borra tu factor con `DELETE FROM auth.mfa_factors WHERE user_id = '<tu id de usuario>';` y vuelve a registrarlo al entrar.

Si pasas 8 horas sin usar la app, la sesión se cierra sola en ese dispositivo. En **Ajustes → Seguridad** puedes cambiar ese tiempo, cerrar la sesión en todos los dispositivos y ver tu actividad reciente.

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

- En **Portafolio** registras a mano lo que ya tienes (CDT, cuentas, fondos, acciones…). La app suma en pesos (los dólares se convierten con la TRM oficial), avisa si pasas la cobertura de Fogafín en una entidad y te recuerda los vencimientos.
- En el **Diario de decisiones** anotas qué decidiste y por qué. A los 3, 6 y 12 meses la app te invita a revisar cómo salió. Así aprendes de tus propias decisiones.

## 6. Renta fija: comparar CDT

1. Consulta la tasa en la app o página de 2 o 3 entidades.
2. En **Renta fija → Registrar una oferta** escribe entidad, plazo, tasa y dónde la viste. Si te la dieron «nominal», la app la convierte a EA.
3. La app te muestra **cuántos pesos recibirías** después de impuestos, si le ganas a la inflación, cómo se compara con el promedio oficial y si la entidad está vigilada y tiene Fogafín.

Hay dos clases de tasa y no se mezclan: el **promedio oficial** (lo que se pagó en días pasados, no es una oferta) y la **oferta registrada por ti**. Una oferta de más de 7 días se marca como desactualizada.

En **Fondos** ves fondos de liquidez con datos oficiales. En **Entidades** puedes revisar una inversión que te ofrecieron: la app busca señales típicas de fraude. Es una ayuda, no una garantía.

La **inflación** se registra una vez al mes en *Datos y CSV*, con el dato del DANE.

## 7. La guía de 10 pasos

Pulsa **Ver guía paso a paso** en una oferta. Te explica qué es, si encaja contigo, los números en tres escenarios, los riesgos y las verificaciones. Hay tres preguntas para comprobar que quedó claro y un **período de reflexión** (24 horas, lo cambias en Ajustes). Luego tú inviertes por tu cuenta y registras lo que pactaste.

Si la guía se detiene, te dice por qué: falta tu diagnóstico, no has confirmado tus límites, el dato está viejo, el monto no cabe o la entidad no aparece en las listas oficiales.

## 8. Explorar ETF y acciones

En **Explorar** ves opciones ordenadas dentro de su propia clase. Un **ETF** es una canasta de muchas empresas o bonos que se negocia en la bolsa.

- **Puntos (0 a 100).** Resumen lo que se pudo medir: resultados pasados, riesgo, costos, facilidad para vender y calidad del dato. Sirven para comparar opciones parecidas. **No son una probabilidad de ganar.**
- **Tres casos.** «Si va mal», «Lo normal» y «Si va bien» cuentan lo que ya pasó en períodos de 5 años, en pesos y con impuestos estimados. No son un pronóstico.
- **Su peor momento.** Es la pregunta clave: si vieras esa caída en tu cuenta, ¿podrías esperar?
- **Los precios son cierres del día anterior**, no del momento. La primera carga tarda unas horas porque la fuente gratuita permite pocas consultas al día.

La guía para ETF se abre solo con **semáforo verde**, un **objetivo a 5 años o más** y las lecciones de *ETF* y de *Riesgo* completas. Con semáforo rojo o amarillo puedes mirar y aprender, sin puntuación. Las acciones individuales son solo para aprender: no tienen guía.

Unos ETF nacieron antes que otros. Para que la comparación sea justa, los puntos usan los mismos años para todos e incluyen la crisis de 2008; si un ETF aún no existía, se toma la caída de uno parecido y más antiguo. En la ficha verás desde qué año hay datos y un aviso cuando no incluyen esa crisis.

**Explícamelo simple** resume los números en palabras sencillas. Si activas la IA, ella solo redacta: los cálculos los hace la app, revisa cada cifra y te muestra los datos usados.

## 9. Laboratorio especulativo

Está en **Explorar → Entrar al laboratorio**. Es un lugar aparte para aprender cómo se mueven Bitcoin y Ethereum **con dinero ficticio**. Viene apagado: lo activas tú.

- **Mercado:** el precio, la gráfica y una lectura en palabras simples. Describe lo que ya pasó, no lo que viene.
- **Señales:** reglas fijas que la app anota para ver si funcionan. No son recomendaciones. Una vez anotadas no se pueden cambiar, así que las que fallan también quedan.
- **Práctica:** empiezas con $1.000.000 ficticio. Escribes por qué entrarías y cuándo saldrías, y al terminar anotas qué aprendiste.
- **Pruebas:** qué habría pasado en años anteriores, comparado con comprar una vez y esperar y con un CDT. En la mayoría de las pruebas la estrategia perdió dinero, tuvo muy pocos casos para concluir algo o ganó menos que esperar.

**La guía con dinero real está bloqueada** hasta que completes la lección «Criptoactivos y fraudes», practiques 30 días y termines 5 prácticas. Después pide semáforo verde, que el monto quepa en tu límite especulativo y 72 horas para pensarlo.

## 10. Alertas y copias

- **Alertas:** vencimientos, guías listas, revisiones del diario y riesgos. Con Telegram (opcional, pasos en Ajustes) llegan también al celular, sin montos.
- **Copias:** una cifrada por semana. Cada mes la app comprueba que la última se puede restaurar completa. En Ajustes puedes hacer otra, probarla o descargar tus datos.
- **¿Está todo funcionando?** Mira **Ajustes → Estado del sistema**. Cada línea dice «Bien», «Revisar» o «Problema», y qué hacer. Si algo deja de funcionar, te llega una alerta. Más ayuda en [Si algo falla](operacion.md).

## 11. Aprender

En **Aprender** hay una ruta de 8 lecciones de unos 5 minutos, con ejemplos hechos con tus propios montos y preguntas para comprobar que quedó claro. También está el glosario (EA, CDT, GMF, Fogafín, ETF, inflación…). En toda la app, el símbolo **?** junto a una palabra abre su explicación.

## Preguntas frecuentes

- **¿Por qué me dice que no invierta todavía?** Porque primero conviene tener el fondo de emergencia o pagar una deuda cara. No es un castigo: suele ser lo que más te rinde hoy.
- **¿Por qué un dato aparece «desactualizado»?** La fuente no ha publicado uno nuevo o no respondió. La app muestra el último con su fecha y no lo disfraza de actual.
- **¿Puedo confiar en los impuestos que calcula?** Son estimados. Los marcados «pendiente de verificar» confírmalos con un contador.
- **¿Qué pasa si dejo de usar la app varias semanas?** Supabase puede pausar la base gratuita. Entra a su panel y pulsa *Restore*: no se pierde nada.
- **¿Alguien más puede ver mis datos?** Nadie puede entrar sin tu correo, tu contraseña y tu código. Las cuentas de Vercel y Supabase son tuyas: protégelas igual.

## Lo que la app nunca hará

- Ejecutar compras, ventas o transferencias.
- Apurarte: no hay «última oportunidad» ni cuentas regresivas.
- Inventar una tasa, un precio o un límite.
- Prometer rentabilidades. Las rentabilidades pasadas no garantizan rentabilidades futuras.
