# ADR 0011 — La IA solo redacta y cada cifra se valida

Fecha: 2026-12-22 · Estado: aceptada

## Contexto
Una explicación en palabras sencillas ayuda, pero un modelo de lenguaje puede inventar cifras, dar consejos o sonar más seguro de lo debido. Además, se le enviarían datos financieros personales.

## Decisión
- **La IA no calcula ni decide.** Recibe una lista corta de datos ya calculados y devuelve un resumen, puntos y una advertencia.
- **Validador** (`ai/validator.py`): se rechaza el texto si trae una cifra que no esté en los datos con la misma unidad, una cantidad escrita con palabras, una recomendación, un pronóstico, una promesa, lenguaje de presión o un enlace. Se reintenta una vez; si vuelve a fallar, se usa una explicación fija.
- **Siempre se muestran los datos usados** junto al texto y quién lo redactó.
- **Privacidad:** apagada por defecto. Exige aceptar en Ajustes y declarar que la clave es de un proyecto con facturación (en el nivel gratuito Google puede usar lo enviado). No se envían nombre, correo ni entidades, y se pide no guardar la conversación.
- **Gasto:** antes de cada consulta se reserva el costo máximo posible; al llegar al tope mensual se usa la explicación fija. Una consulta fallida cuenta como cobrada.
- Las respuestas válidas se guardan y se reutilizan mientras los datos no cambien.

## Límite conocido
El validador comprueba que la cifra exista, no que la frase la interprete bien. Por eso los datos originales quedan a la vista.
