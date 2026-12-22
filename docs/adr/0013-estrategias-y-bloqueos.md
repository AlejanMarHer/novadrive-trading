# ADR 0013 — Estrategias, validación y bloqueos del laboratorio

Fecha: 2026-12-22 · Estado: aceptada

## Decisión: las reglas
- Tres estrategias conocidas y fijas: seguir la tendencia, ruptura y retroceso. Solo a favor de la subida: sin apostar a la baja, sin deuda ni apalancamiento.
- Cada señal trae zona de entrada, salida, dos objetivos, vigencia y riesgos. No se emite si los costos se comen más de la cuarta parte de lo que se arriesga.
- La señal queda guardada al emitirse. El rol de la base solo puede escribir su **resultado**: ni la app puede cambiar o borrar una señal que salió mal.
- Los indicadores se comparan en las pruebas con valores de TA-Lib 0.8.4.

## Decisión: cómo se validan
- **Walk-forward:** se escogen parámetros con un tramo del pasado y se prueban en el siguiente, que no se vio. Solo cuentan los tramos de prueba.

| Vela | Escoge con | Prueba en |
|---|---|---|
| 1 hora | 365 días | 90 días |
| 4 horas | 730 días | 180 días |
| 1 día | 1.095 días | 180 días |

- Se entra en la apertura de la vela siguiente y se cobran 0,1 % de comisión y 0,05 % de deslizamiento al entrar y al salir. Son supuestos editables, no la tarifa de una plataforma.
- Se compara con comprar una vez y esperar, y con un CDT a la tasa de hoy (una aproximación, y así se dice).
- Con menos de 30 operaciones no se concluye nada. Se dice cuántas combinaciones se probaron, porque alguna puede verse bien por azar.
- Las velas de 5 y 15 minutos no tienen prueba con historia, y la señal lo dice.

## Lo que mostraron los datos reales (22 de diciembre de 2026)
De 18 pruebas (2 monedas, 3 velas, 3 estrategias):

| Resultado | Pruebas |
|---|---|
| Perdió dinero | 7 |
| Muy pocos casos | 5 |
| Ganó menos que esperar, sin compensarlo | 4 |
| Ganó menos, con caídas menores | 1 |
| Ganó más que esperar | 1 (ETH, 1 día, ruptura, apenas 32 operaciones) |

No se ajustaron las reglas para mejorar estos números: hacerlo daría un resultado bonito y falso.

## Decisión: los bloqueos
- **Guía de criptomonedas con dinero real:** lección «Criptoactivos y fraudes», 30 días de práctica y 5 prácticas terminadas. Además exige lo mismo que las otras guías y semáforo verde, cabe en el límite especulativo, no puede financiar un objetivo y tiene 72 horas de reflexión.
- **Nivel intermedio:** lo anterior, más 90 días de historial y 30 señales terminadas.
- Los números son sugeridos y se cambian en Ajustes → Parámetros.
- Practicar no depende del semáforo: el dinero es ficticio y no aparece en el portafolio.
- Si una inversión real en cripto cae 25 %, la app muestra lo que escribiste al empezar y no propone poner más.
