# Ronda V121 (04-dic-2026): lo fumigado en Stock, asignación de picking por cliente y «MUCHOS» en la programación

Observaciones de la marcha blanca del 04-dic-2026. Solo datos ficticios en pruebas (`tests/test_v121.py`). Parte de
`4373ec0`; el punto de recuperación local es la etiqueta `recuperacion/antes-v121`.

## 1. Stock: «¿por qué sale pendiente de revisión?» y la cantidad fumigada
- **Por qué «Pendiente de revisión»:** al terminar una fumigación, el lote pasa a ese estado hasta que Calidad lo libera
  (vuelve a «Disponible»). Es la regla de liberación que ya existía.
- **Por qué el filtro «En fumigación» no traía nada:** ese producto no tenía ningún lote en fumigación en ese momento.
  Lo ya fumigado estaba en «Pendiente de revisión» o «Disponible».
- **Ahora, en Stock y reservas:**
  - el filtro de estado tiene **«Fumigado (fumigación terminada)»**: lotes ya fumigados que siguen en almacén, en
    cualquier estado;
  - el resumen por artículo tiene la columna **«Fumigado»**, y una nota explica «Pendiente de revisión»;
  - cada lote fumigado lleva la etiqueta «Fumigado dd/mm». Si espera a Calidad, al pasar el cursor dice «falta la
    liberación de Calidad».

## 2. Asignar picking: mejor vista
Observación: la lista de selección múltiple de personas «está horrible».
- **Nueva vista:** en cada cliente, el botón **«Asignar las N OV · (quién está asignado)»** abre un panel con tarjetas
  de casillas: nombre y cargo de cada persona del almacén. Se marcan una o varias y se pulsa «Guardar asignación».
- **Color del cliente:** **verde y «Picado»** si todas sus OV están picadas; **ámbar y «Por picar»** si falta alguna.
  Así se ve, por ejemplo, una OV que entró tarde para un cliente que ya estaba picado.
- **Pendientes de días anteriores:** en la vista de hoy salen también los picking que quedaron sin terminar de días
  anteriores (por ejemplo, un despacho de hoy que ayer no se terminó de picar), hasta que se piquen.
- **Lo de mañana:** se sigue adelantando desde «Adelantar picking de otro día» (V115).

## 3. Programación: «MUCHOS» en la columna OV
- **Ahora:** «MUCHOS», «MUCHAS», «VARIOS» o «VARIAS» en la columna OV toma las OV de ese cliente con despacho en la fecha
  de la programación (que se hace un día antes) y que no estén en otra ruta del archivo. Se agregan como paradas de la
  ruta, con un aviso que las lista para revisarlas.
- **Si no hay ninguna OV así:** va como entrega sin OV, como antes.

## 4. Programación del 04/12: OV que no aparecen (en revisión)
- **El caso:** en la captura, GIAMEN tiene 2 OV (1637072 y 1637073) y en el módulo aparece una sola. CAFÉ SALUDABLE
  muestra 1637070, pero no 1637071. En BJH917 solo aparece el traslado.
- **Prueba con el archivo del 03/12** (fuera del repositorio), con OV ficticias de los mismos números: todas las OV
  quedan en su ruta y su viaje, sin faltar ninguna.
- **Conclusión:** la diferencia depende del archivo del 04/12 o del estado de esas OV en el módulo. Por ejemplo, OV que
  aún no se trajeron de SAP, que ya están despachadas o que están en otra ruta. Se pidió al usuario el Excel del 04/12
  para reproducirlo; el .xlsx se lee directamente y no hace falta CSV.

## Otros
- `tests/test_v72.py::test_horario_extendido_cuando_supera_la_capacidad`: fallaba solo cuando «hoy + 2 días» caía
  domingo (sin jornada de las líneas). Ahora usa el siguiente día hábil. Fallaba igual sin los cambios de esta ronda.

**Dónde:**
- `services/stock.product_stock_summary`;
- `views/almacen` (`stock`, `picking_schedule`);
- plantillas `stock.html`, `picking_schedule.html`, `style.css` (versión 1.3.9);
- `services/rutas_excel` (`VARIAS_OV`, `_agrupar`).

**Sin cambios de base de datos ni de catálogo.**

## Pruebas
- `tests/test_v121.py`: 3 pruebas.
  - Stock muestra lo fumigado (filtro, resumen, etiqueta y explicación).
  - Asignación con casillas; lo de ayer sin picar sale hoy; colores «Por picar» y «Picado».
  - «MUCHOS» toma las OV del cliente.
- Pruebas relacionadas (59 archivos de picking, stock, fumigación y programación): 615 aprobadas y 1 omitida, más la
  de `test_v72` corregida.
- Suite completa: **1004 passed, 1 skipped** (16 min; línea base 1001 + 3 nuevas, sin regresiones).
