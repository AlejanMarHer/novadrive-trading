# ADR 0012 — Datos del laboratorio: velas de Binance por consultas, no por WebSocket

Fecha: 2026-12-22 · Estado: aceptada · Completa a las ADR 0003, 0008 y 0009

## Contexto
El plan pedía precios en vivo de Binance por WebSocket, desde Frankfurt. La API vive en funciones de Vercel en Estocolmo, que no mantienen una conexión abierta, y las tareas corren cada 30 minutos.

## Decisión
- **Consultas REST a `data-api.binance.vision`**, el dominio que Binance ofrece solo para datos públicos. No usa cuenta ni clave, así que la app no puede operar aunque quisiera.
- Se piden datos al abrir la pantalla, al pulsar «Actualizar» y en la tarea de cada 30 minutos. La vela más corta es la de 5 minutos: el precio se muestra como «Casi en vivo» solo si tiene menos de 15 minutos, y siempre con su hora.
- Solo se guardan velas **cerradas**. Una vela abierta cambia y daría señales que luego desaparecen.
- **CoinGecko** es la segunda fuente, cada 2 horas. Si se aparta más de 2 % de Binance, no se emiten señales. Si no responde, la señal lo dice.
- Se guardan 30 días de velas de 5 minutos, 60 de 15 minutos, unos 3 años de 1 hora y toda la historia desde 2017 de 4 horas y 1 día.
- Sin activar el laboratorio no se consulta ni se guarda nada.
- Solo BTC y ETH.

## Consecuencias
- Costo cero y unos 11 MB en la base (medido con datos reales).
- No sirve para operar en minutos, y es intencional: es la zona donde más se pierde.
- Entre dos tareas puede tocarse una salida o un objetivo. No se pierde: el seguimiento recorre todas las velas de ese lapso. Si una misma vela toca los dos, se cuenta la pérdida.
- Comprobado el 22 de diciembre de 2026: Binance y CoinGecko responden desde la región `arn1` (Estocolmo) de Vercel. Si algún día rechazan las conexiones, el laboratorio avisa y el resto de la app sigue igual.
