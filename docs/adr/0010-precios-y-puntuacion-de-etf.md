# ADR 0010 — Precios de ETF con Alpha Vantage y puntuación por criterios

Fecha: 2026-12-22 · Estado: aceptada

## Contexto
El plan preveía Twelve Data. Al revisar sus términos, el plan gratuito es solo para pruebas y no permite mostrar los datos; el que sí lo permite cuesta USD 99 al mes. Tiingo gratuito prohíbe guardar datos y resultados.

## Decisión: la fuente
- **Alpha Vantage**, clave gratuita, para uso personal y no comercial. Son 25 consultas al día: la app se limita a 22 y reserva cada consulta en la base **antes** de hacerla, para que dos tareas simultáneas no pasen el tope.
- Una sola consulta semanal por activo trae toda la historia y el último cierre. Los días siguientes solo se pide el cierre. Sin cupo, la tarea se aplaza sin contar como fallo.
- Se mide con cierres **semanales**: la historia diaria completa es de pago. Una caída que ocurra y se recupere en la misma semana no se ve.
- Las respuestas de error de la fuente no se copian en registros ni en pantalla, porque pueden incluir la clave.

## Decisión: las medidas
- Todo se convierte a pesos con la TRM que regía ese día, con dividendos reinvertidos.
- Los tres casos son el percentil 5, el 50 y el 95 de **todas** las ventanas de 5 años. Se piden al menos 8 años de historia sin huecos; si no, no hay medida.
- Si el precio salta (menos de 0,7 o más de 1,4 veces), no se acepta hasta confirmar una división de acciones. Si la hubo, se ajustan las unidades registradas.

## Decisión: los puntos
- De 0 a 100, sumando criterios con pesos fijos y visibles. Lo que no se pudo medir no suma ni resta: baja la confianza.
- Antes de puntuar hay filtros: diagnóstico, semáforo verde, datos vigentes. Si alguno falla, se muestra el motivo en lugar de los puntos.
- Las clases no se comparan entre sí. Los avisos de oportunidad vienen apagados.
- Solo los ETF amplios tienen guía. Las acciones y los ETF de un solo sector son material para aprender.

## Decisión: comparar en los mismos años (22 de diciembre de 2026)
Con los primeros datos reales, VOO (desde 2010) parecía mucho más seguro que IVV (desde 2000), aunque siguen el mismo índice: 0 % contra 23 % de períodos con pérdida. Los puntos premiaban haber nacido después de la crisis.

- **Rentabilidad:** se mide desde que existe el ETF más joven de la lista, igual para todos.
- **Riesgo:** ese período no incluye 2008 y haría ver seguros a todos. Por eso se mide desde que existe el más joven de los que sí vivieron la crisis (con datos desde octubre de 2007 o antes). Quien no la vivió completa toma las cifras del ETF amplio de su misma categoría que más cayó; si no hay, las del que más cayó entre todos los amplios.
- Sin ningún ETF amplio que la haya vivido, no se puntúa ni hay guía.
- La misma caída de referencia se usa para el límite de pérdida de la guía y para la etiqueta de riesgo. La confianza no pasa de «media».
- La ficha sigue mostrando la historia completa de cada uno, con el año en que empieza y un aviso si no incluye la crisis.
- Se calcula con los puntos mensuales ya guardados: no gasta consultas. Una caída que se recupere dentro del mismo mes no se ve en los puntos, pero sí en la ficha, que usa cierres semanales.
- Las acciones no se comparan entre sí de esta forma: conservan su propia historia, con el aviso.

## Consecuencias
- Costo cero. Los precios son del cierre anterior.
- Si Alpha Vantage cambia sus términos, basta con reemplazar un adaptador.
