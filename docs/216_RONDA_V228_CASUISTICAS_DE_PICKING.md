# Ronda V228: casuísticas del picking con el inventario sin sincerar (17-dic-2026)

## Pedido del usuario

> El inventario es un caos, no está sincerado: lo que está declarado en SAP, o falta declarar, o hay menos. Que les deje picar con normalidad, porque si no no vamos a poder avanzar, pero todo registrado como el historial.

Respuestas sobre los casos propuestos:
- se hacen todos;
- **3:** «picar normal, pero la alerta le llega al encargado que valida»;
- **5:** «solo avisa al escanear y me debe llegar a mí, al área de Sistemas; no debe dejar registrar ese EAN»;
- **10:** dejar de recomendar el lote a la 3.ª vez, mejorando esa lógica;
- además: «hay lotes sin FV y FP, ¿cómo lo manejaríamos?»;
- en Avance del picking por cliente: «que solo salga por el día actual, por mañana y próximos cercanos del mes».

## Qué cambia en esta ronda

- **Avance del picking por cliente:** muestra de **hoy** a los próximos **7 días** (parámetro `picking_avance_dias`), sin pasar del fin de mes. **Mañana siempre** aparece.
- **Caso 2, lote bloqueado por Calidad** (observado, en fumigación, por revisar, no verificado): **se pica con normalidad**.
  - Queda en el historial del picking con el aviso.
  - Llega la alerta **PICKING_LOTE_CON_AVISO** a quien valida (Líder, Asistente, Supervisión y Coordinación de Almacén, Jefatura de Operaciones).
  - Calidad recibe su alerta (V125).
  - La **guía espera que Calidad libere el lote**.
- **Caso 3, vida útil o plazo del cliente**: se pica con normalidad, con la misma alerta para quien valida, y en la validación final sale «Lote picado con aviso: …».
- **Se siguen bloqueando:**
  - un lote **vencido** a la fecha de despacho;
  - un almacén no habilitado;
  - un lote que Calidad **restringió para ese cliente**.
- La regla se puede apagar con el parámetro `picking_permitir_lote_observado`.
- **Caso 5, EAN no registrado:** al escanear un código que no está en la tabla GS1 ↔ SAP (o está sin código SAP):
  - **no se deja registrar**;
  - el escáner dice «Se avisó a Sistemas, use MANUAL mientras tanto»;
  - llega la alerta **PICKING_EAN_NO_REGISTRADO a Sistemas** (una por EAN), con la OV y lo que pide.
- **Caso 1 y lotes sin FP o FV:** en el registro MANUAL, cada fila tiene **«Fechas del sticker»**.
  - Se abre sola y en rojo si el lote **no tiene FP o FV en SAP**.
  - Se pica igual. Las fechas anotadas quedan en el registro del picking.
  - Llega la alerta **PICKING_FECHAS_STICKER** a Coordinación de Almacén (1560 y 1524), Calidad y Jefatura de Operaciones para corregir o completar las fechas en SAP. Avisa si el sticker difiere de SAP, si el lote no tiene fechas o si no se anotaron.
  - La guía no espera por esto.
- **Caso 9, dañado al picar:** ya existía: «Completar con otro lote» con motivo «Rotura o dañado» deja lo afectado como Producto observado.

## V229: casos 6, 7, 8 y 10 (`services/picking_casos.py`)

En el registro MANUAL, cada fila de lote tiene **«Otro caso con este lote…»**:
- **Caso 10, «No hay en físico»** (SAP tiene stock, pero en el almacén no está):
  - cada aviso queda en el historial y llega a Inventarios (alerta **PICKING_LOTE_SIN_FISICO**);
  - como no siempre es cierto lo que se reporta, el lote **deja de recomendarse recién al 3.er aviso** (parámetro `picking_no_hay_veces`), contando **pickings distintos** y mientras SAP tenga la misma cantidad;
  - **vuelve solo** si la actualización de stock de SAP trae **otra cantidad** de ese lote (se registró lo que faltaba) o cuando Inventarios lo **cuenta** (conteo físico);
  - si alguien lo encuentra, se puede seguir picando (V228).
- **Caso 6, sobrante:** «¿Picó de más? Registrar sobrante» deja el sobrante en el historial y la tarea **«Devolver a su ubicación»** al Líder, Asistente y Supervisión (alerta **PICKING_SOBRANTE**).
- **Caso 7, otra ubicación:** «Estaba en otra ubicación» actualiza la ubicación del lote, con su historial (de dónde a dónde, quién y en qué OV).
- **Caso 8, peso real del granel o los sacos en kg:**
  - si lo registrado pasa lo pedido **dentro de la tolerancia** (parámetro `picking_tolerancia_kg_pct`, 2 %), se registra lo pedido y el peso real queda en el historial;
  - si la pasa, se pide registrar lo pedido y el resto como sobrante.

## Prueba antigua actualizada

`tests/test_v170.py`: el lote fuera del plazo que acepta el cliente ya no se rechaza al escanearlo. Se pica y queda con aviso para quien valida (caso 3, regla del usuario).

## V230: caso 4, sticker ilegible

> En el caso de sticker ilegible no se pica: se separa para desmontaje. Hay varios en los que no se ve el lote ni la fecha. El Líder Operativo y el Asistente lo reportan, lo separan y lo derivan a desmontaje; se manda a reprocesar para ser granel o se vende como merma. Se separa a un costado.

- En «Otro caso con este lote…», **«Sticker ilegible: separar para desmontaje»** (unidades y una nota opcional):
  - **no cuenta como picado**: la OV se completa con otro lote;
  - queda en el historial y en la observación del picking;
  - avisa con **PICKING_STICKER_ILEGIBLE** a Líder, Asistente, Coordinación y Supervisión de Almacén y Jefatura de Operaciones, para que lo registren en **Desembalaje de PT**.
- Desembalaje tiene el **motivo nuevo «Sticker ilegible»**. Desde ahí se reprocesa a granel, con el flujo de V82 y la aprobación de Calidad, o se decide venderlo como merma.
- Prueba: `tests/test_v229.py::test_v230_sticker_ilegible_se_separa_para_desmontaje`.

Con esto quedan programados los 10 casos propuestos.

## Archivos

- `app/services/picking.py` (`tomar_lote`, `_avisar_validador`, `_avisar_fechas`), `picking_validacion.py`, `lote_por_liquidar.py` (`bloqueados_calidad`) y `picking_cliente.py`.
- `app/views/almacen.py`.
- Plantillas `picking_cliente.html`, `_v155_escaneo.html`, `picking_schedule.html` y `base.html`.
- `app/static/style.css` (versión 1.8.4).
- `app/catalogs.py`: alertas y parámetros.
- `tests/test_v228.py`: 4 pruebas; `tests/test_v229.py`: 2 pruebas.
- V229: `app/services/picking_casos.py` (nuevo), `lote_por_liquidar.py` (vuelve el lote al cargar stock) y la plantilla `_v229_casos.html`.

Sin migración.

## V231: lo que falta de un picking ya empezado no pide otra foto de inicio

> A esa OV le asignaron un auxiliar y, al querer picar por OV, sale primero «Inicie el picking (paso 1)» cuando ya habían comenzado ese picking. Hicieron una modificación de la OV y le volvieron a asignar la OV para picar lo que falta, o editar si es menos, pero le sale el error de volver a iniciar el picking con su foto antes de registrar. No debería aparecer si ya comenzó el picking: solo volver a tomar el tiempo cuando le reasignen y el auxiliar entre al picking, y terminar el tiempo cuando lo vuelve a enviar al validador.

- **Causa:** cuando la OV recibe otra tarea para lo que falta (faltante, cambio de la OV, «sin asignar» de V220), esa tarea nace «Programada» y pedía la foto de inicio de nuevo.
- **Ahora** (`picking.reanudar`): si la OV ya tiene una tarea iniciada con foto o algo ya picado, la tarea nueva **no pide otra foto**.
  - Cuando el auxiliar asignado **entra** al picking (o registra o escanea), la tarea pasa a **En proceso**.
  - Su **tiempo empieza en ese momento** y termina cuando la vuelve a enviar al validador («Todo listo»).
  - Usa la foto de inicio de la tarea anterior y queda en la bitácora («PICKING_REANUDADO»).
- Un picking nuevo, que nunca empezó, sigue pidiendo su foto de inicio.
- Prueba: `tests/test_v231.py`.

## V232: picking después de que SAP aumentó la OV (caso 2 reportado)

> Le sale el mensaje de que aumentó (está bien, para tenerlo en cuenta), pero el error es otro: al escanear no deja sumar lo que falta. En el escáner sale «picado» tanto, pero en «Pickeado» sale otra cantidad y dice Gabriel Astete, cuando el asignado es otra persona. Al intentar aumentar por manual ese lote sale «0 libre», cuando en el sistema sale 3 libre. Abajo, en «No está en ALM-001», salía «tiene 3 libres, regístrelos primero», pero al registrarlos arriba da error.

**Causas y arreglos:**
1. **«Se excede lo reservado para la línea (590)» al escanear.** Lo picado no podía pasar de lo **recomendado** a la línea, y tras el aumento en SAP (504 → 624) lo recomendado no había subido.
   - Ahora, salvo un despacho parcial aprobado, se puede picar **hasta lo pedido** (`orders.register_picking`).
   - La reserva sigue a lo picado, como en V169.
2. **«Pickeado» duplicado** (1 218 en vez de 609). Cuando la línea queda con **dos reservas del mismo lote** (pasa tras un aumento), lo picado de ese lote se sumaba en cada una.
   - Ahora se reparte entre ellas y se cuenta una sola vez, igual que «quién picó» (`picking_cliente.consolidado`).
   - Sale el nombre de **quien registró** cada cantidad: lo que picó Gabriel Astete antes de la reasignación sigue a su nombre, y lo nuevo sale a nombre del asignado actual.
3. **«El lote … solo tiene 0 libre» en manual, cuando el stock muestra 3 libres.**
   - «Completar con otro lote» y «Cambiar lote» miraban solo lo **sin ninguna reserva**.
   - La pantalla de stock cuenta como libre lo **solo recomendado** a otras OV (V188), y el escaneo ya lo podía tomar (V169).
   - Ahora el manual también: toma lo recomendado a otras OV (a esas se les recalcula otro lote) con `picking.liberar_blandas`.
   - Con esto, el aviso «tiene N disponibles, regístrelos primero» del formulario de abajo y el registro de arriba usan la misma cuenta.

Prueba: `tests/test_v232.py`.

## V234: mismo lote con fechas distintas en el sticker

> Tengo lenteja beluga, mismo lote pero diferentes fechas: 4 unidades del 09/11 y 20 del 02/09. En el módulo solo sale la primera fecha; al ingresar la otra en «¿El sticker dice otras fechas?» la registra con la del 11.

- Las fechas del sticker **sí se guardaban** en el registro del picking. Pero la lista del picking mostraba solo las del lote, y la pre-guía ponía una sola fecha por lote: la del último registro.
- **Ahora:**
  - la fila del lote muestra en rojo **«Del sticker: 02/09/2026 / 02/09/2027 × 20»**;
  - la **pre-guía lleva el mismo lote en filas separadas por fecha**, con su cantidad: 4 con FP/FV del 09/11 y 20 con las del 02/09.
- Prueba: `tests/test_v234.py`. Antes de subir se corrieron las pruebas de picking y guías (39), por la urgencia; la suite completa se corre después.

## V235: OV con estado cambiado por SAP, OV anuladas y «Por validar» simple

- **«La OV no está lista para preparar»** (NEWREST) y **«La OV ya salió o está cerrada»** al editar lo picado (AJILES):
  - un cambio de SAP puede dejar la OV en otro estado (registrada, bloqueada…) con su picking abierto;
  - ahora **se sigue picando y editando** mientras la OV tenga picking abierto y no esté cerrada, anulada o despachada (`orders.puede_picar`, `picking_correccion.puede_corregir`).
- **Las OV anuladas, cerradas o que ya salieron no aparecen** en el picking del cliente (`picking_cliente.tareas`).
- **«Por validar» simple** («como para un niño de primaria»):
  - por OV, **«✓ Todo picado»** o **«Falta picar N producto(s)»**;
  - una tabla de producto · pedido · picado · **FALTA**;
  - los cambios de lote y las correcciones van plegados en «Ver cambios de lote y correcciones».
- Prueba: `tests/test_v235.py`. Por la urgencia se subió tras correr las pruebas de picking (30); la suite completa se corre después.

Prueba antigua ajustada después de la suite completa (1 290 de 1 291 pasaron): `tests/test_v27.py::test_dia_no_laborable_replanifica` esperaba mover 1 picking al registrar un día no laborable. Con la regla de V216 (picking 2 o 3 días hábiles antes del despacho), según el día en que corre la prueba, la tarea propia de la OV cae en ese mismo día y se mueven 2. Ahora la prueba cuenta los pickings de ese día. Es solo la prueba; el programa no cambió.

## V236: estado del «Avance del picking por cliente» según el auxiliar y el validador

> En la Programación de picking, en «Avance del picking por cliente», para la vista del Líder Operativo el estado debería actualizarse si el auxiliar ya lo cerró y si el líder ya lo validó; también si lo validó incompleto («incompleto · validado»), etc. Recuerda que puede pasar por varias validaciones si se reabre el pedido.

Estados de cada despacho (la tarea más reciente de cada OV; `_tablero_picking`):

| Estado | Cuándo |
|---|---|
| **Por picar** | La tarea está programada |
| **En proceso** | El auxiliar está picando |
| **Cerrado · por validar** | El auxiliar marcó «Todo listo» y espera al líder |
| **Validado** | El líder validó y coincide, o lo validó completo |
| **Incompleto · validado** | El líder validó con faltante o con saldo |
| **Devuelto para corregir** | El líder lo devolvió al auxiliar |

- **«reabierto»:** la OV tiene otra tarea después de una validación (faltante, cambio de SAP o lo que falta) y se está picando otra vez.
- **«N validaciones»:** cuántas veces se validó el picking de esas OV, cuando pasó por más de una.
- Un despacho validado ya no se marca como atrasado.
- Prueba: `tests/test_v236.py`.

## V237 (18-dic-2026): alertas con el cliente; cambio de la OV en SAP → volver a picar lo cambiado

Pedido: «en alertas no debería salir el número de OV, debería salir el nombre del cliente del pedido con su conjunto de
OV… en ítem que se ha actualizado ya sea sumado o restado, que se borre todo el progreso y vuelva a hacer el picking…
siempre y cuando no haya pasado ya a pre-guía; en caso que esté en proceso de pre-guía debería salir alerta urgente si
es fecha y cambios de cantidad».

- **Alertas con el cliente** (`alerts.titulo_con_cliente`, parámetro `alertas_titulo_cliente`): toda alerta nueva de una
  OV (o de una tarea de picking) cambia «OV 123» por «CLIENTE · OV 123, 124» (las OV abiertas del mismo cliente con la
  misma fecha de despacho; la de la alerta primero). Las alertas ya creadas no cambian.
- **Cambio en SAP con el picking iniciado y sin pre-guía** (`ov_cambios_sap._borrar_picado`, parámetro
  `ov_cambio_sap_repicar`): SOLO de los productos cuya cantidad cambió (sumada, restada, agregada o quitada) se borra lo
  picado y la línea toma lo de SAP; lo demás de la OV no se toca. Cada registro borrado queda copiado en el historial de
  la tarea (motivo `CAMBIO_SAP`) y en la auditoría (`PICKING_BORRADO_CAMBIO_SAP`). Si la tarea ya estaba cerrada o
  esperando al validador, se reabre (sus validaciones anteriores quedan en `anteriores` y cuentan en «N validaciones»;
  el avance la muestra «reabierto»). Alerta urgente al Líder Operativo y demás perfiles de V205; el aviso rojo dice
  «SE BORRÓ LO PICADO: VUELVA A PICARLO DESDE CERO».
- **Con pre-guía** (por validar, observada o validada): no se borra nada (regla V205: no por debajo de lo picado) y sale
  la alerta URGENTE `OV_CAMBIO_SAP_PREGUIA` a Almacén y Distribución, por cantidades y también por fecha
  (`ov_sap._fecha_desde_sap`).
- Prueba: `tests/test_v237.py`. `tests/test_v205.py` se actualizó: su caso «no bajar de lo picado» ahora es con pre-guía
  (cambio de regla pedido por el usuario).

## V238 (18-dic-2026): Consolidado con el estado del pedido; error 500 en la Programación de picking

- **Error 500 «'dict object' has no attribute 'validaciones'»** en la Programación de picking (supervisores de 1560 y
  1524): la plantilla ya no exige ese dato (`|default`). Aparece cuando el servidor sirve plantillas nuevas con el código
  Python anterior (reinicio no completado tras el despliegue).
- **Consolidado del picking:** sobre el botón sale el estado del pedido en palabras simples (`picking.estado_pedido`):
  «Aún no se empieza a picar», «Se está picando», «Devuelto: hay que corregir», «Ya picado · falta que lo valide el
  líder», «Ya picado y validado ✓», «Validado incompleto ✓», con quién lo picó aunque ya haya terminado. Si ya está
  picado (por validar o validado), el botón «Asignar auxiliares» no sale.
- Una OV validada como incompleta (el líder ya decidió el faltante) o con despacho parcial aprobado ya no sale «sin
  asignar» (`picking.faltante_decidido`).
- «Adelantar picking de otro día»: una fila por cliente, con el botón alineado y una frase que explica qué hace.
- Prueba: `tests/test_v238.py`. `tests/test_v115.py` se actualizó por el título de alerta con el cliente (V237).

## V239 (18-dic-2026): las alertas ya creadas también muestran el cliente

Las alertas creadas antes de V237 tenían guardado «OV 1637415: …». Ahora se MUESTRAN como «CLIENTE · OV 1637415, …: …»
en la lista de alertas, el detalle, el inicio, la bandeja de Gerencia, la campanita y el Excel (filtro `titulo_alerta`).
El dato guardado no se modifica. Prueba: `tests/test_v238.py::test_alertas_antiguas_se_ven_con_el_cliente`.

## V240 (18-dic-2026): el mismo lote con otra FP y FV en SAP

Pedido: «hay productos registrados con el mismo lote pero con fecha de producción y vencimiento diferente… si trae SAP
debe mostrarse para que puedan picar con normalidad en el select de manual y escaneo… y dejar picar y reservar todo»
(p. ej. PT-0286 lote xx2x2: 50 con FP 12/12/2026 · FV 12/12/2027 y 20 con FP 20/12/2026 · FV 20/12/2026).

- **Carga del stock:** ya no es «Duplicado». El lote entra una sola vez con la cantidad sumada (70) y guarda sus fechas en
  `stock_lots.variantes` (migración `0092`, aditiva). Sigue siendo duplicado si dos filas repiten las mismas fechas o si
  una no trae fechas. El lote toma la FV más lejana, para que la parte por vencer no bloquee a las demás.
- **Reserva:** se reserva y se pica todo el lote (la cantidad es la suma).
- **Picking manual** (por cliente, sin lote recomendado y por OV): el lote con varias fechas muestra un select
  «¿Qué dice el sticker?» con cada FP/FV y su cantidad; es obligatorio elegir. También se pueden escribir otras fechas.
- **Escaneo:** el lote aparece una vez por cada FP/FV; el auxiliar toca la del sticker y cada escaneo se suma a esa fecha
  (un registro por lote y fecha).
- **Pre-guía:** sale una fila por fecha (regla V234). Las fechas de otra variante del lote no generan el aviso «corregir
  en SAP». La parte vencida de un lote no se puede picar.
- Prueba: `tests/test_v240.py`.

## V244 (18-dic-2026): todo el stock de SAP entra (ninguna fila «Duplicado»)
Pedido: «si es mismo lote con misma fecha normal se suma, pero si es mismo lote con diferentes fechas son separadas…
todo se debe traer de SAP».
- La carga del stock ya no rechaza filas repetidas. Mismo producto, lote y almacén con las **mismas** FP/FV (o ambas sin
  fechas): se suman en una sola y la carga avisa «Fila repetida… se sumó» por si fue una fila copiada por error.
- Con **otras** fechas (también si una trae fechas y otra no): quedan como variantes del lote, por separado (V240).
- **Stock y reservas** muestra en el lote «N fechas en SAP» con FP, FV y cantidad de cada una; **Lotes y variantes**
  muestra una fila por cada fecha. El lote toma la FV más lejana entre las que traen FV.
- `tests/test_controles.py` se actualizó (regla cambiada por el usuario): la fila repetida ya no es error.
- Prueba: `tests/test_v240.py`.

## V245 (18-dic-2026): estados claros en el avance del picking por cliente
Pedido: «si se cierra por parte del picker debería salir cerrado incompleto, ya no en proceso… si fue validado entonces
completo – validado o incompleto – validado, reabierto, etc.; en proceso solo es cuando están picando activamente».
- Causa: al marcar «Todo listo», la tarea queda abierta esperando al validador y el tablero la contaba como «En proceso».
- Estado por OV (`almacen._estado_tarea`) y del despacho: **Por picar**, **Picando ahora** (solo mientras pican),
  **Cerrado completo · por validar**, **Cerrado incompleto · por validar**, **Completo · validado**, **Incompleto ·
  validado**, **Devuelto para corregir**; con las etiquetas **reabierto**, **N validaciones** y **N OV por picar** (OV
  del mismo despacho que aún no empiezan).
- `tests/test_v236.py` se actualizó (nombre del estado cerrado). Prueba: `tests/test_v245.py`.

## V246 (18-dic-2026): informe del día del picking (PDF y Excel)
Pedido: «que pueda arrojar un informe de lo que se hizo en picking durante el día en PDF y Excel».
- En **Programación de picking**, junto a «Formato de control del día»: **Informe del día** → PDF o Excel (del día y
  almacén filtrados). Lo descargan quienes asignan, ven o validan el picking (no los auxiliares).
- Contenido (`app/services/picking_informe.py`, solo lectura): resumen (OV, clientes, registros, unidades, kg,
  auxiliares, cerradas por validar, picando, por picar, validadas, incompletas, devueltas, cambios); por cliente y OV
  (auxiliar, hora de inicio y cierre, estado con los nombres de V245, avance, quién validó o devolvió y a qué hora);
  por auxiliar (OV, registros, unidades, kg, primera y última hora); detalle de lo picado (hora, auxiliar, cliente, OV,
  producto, lote, FP, FV, cantidad, kg, cómo); cambios y correcciones del día. El Excel trae una hoja por sección.
- Ruta `/almacen/picking/informe-dia?fecha=&almacen=&formato=xlsx` (`alm.picking_day_report`). Prueba:
  `tests/test_v246.py`.

## V247 (18-dic-2026): mismo lote de SAP, pero el sticker trae otra FP/FV
Pedido: «no le deja registrar el lote que está en SAP y sistema pero con fecha distinta… estoy picando de ese mismo lote
pero con otra fecha que no está en SAP ni en el módulo… debe dejarlo ingresar la fecha».
- En «¿No encuentra el lote?», si el lote está en SAP: ya no se bloquea. Muestra las fechas de SAP y explica: con las
  mismas fechas, registrar en la lista; con **otras fechas**, escribirlas y «Anotar como picado».
- Ajuste del usuario: «no es corregir en SAP: en físico se tiene ese lote con la fecha de SAP y también otra cantidad con
  diferente fecha». Con otras fechas, esa parte se anota **aparte** (estado «Por liquidar», origen `OTRA_FECHA`) con su
  FP/FV: cuenta como picada, el registro y la pre-guía llevan esas fechas, la parte que SAP sí tiene no se toca y el
  aviso dice «Registrar en SAP: lote X con FP … · FV … (en físico, no está en SAP)». La guía espera ese registro.
  Cuando la carga de stock de SAP trae el lote con esas fechas (V240), se une sola y el aviso se cierra.
- `tests/test_v177.py` se actualizó (regla cambiada por el usuario). Prueba: `tests/test_v247.py`.

## V249 (18-dic-2026): una fila por OV en la Programación de picking (historial de la OV reabierta)
Pedido: «se está repitiendo la OV, puede que se reabrió, pero no es óptimo que salga ahí; arriba dice 2 OV pero es la
misma; es como un historial, piensa cómo ponerlo o dónde».
- En la tarjeta del cliente cada OV sale **una sola vez** (su picking más reciente) y el conteo «N OV» cuenta OV, no
  pickings (`picking_informe.ultimas_por_ov`). Los pickings anteriores de la OV reabierta van en **«Historial · N picking
  anterior (reabierto)»**, plegado dentro de la fila, con su fecha, su estado y quién validó (enlace a cada uno).
- El estado de la tarjeta y de cada OV usa los nombres del avance (V245): Por picar, Picando ahora, Cerrado completo /
  incompleto · por validar, Completo / Incompleto · validado, Devuelto para corregir.
- Picar por OV (tocar una OV en «OV incluidas»): lo escaneado y lo registrado a mano se queda solo en esa OV (ya probado
  en `tests/test_v180.py`).
- `tests/test_v121.py` se actualizó (nombre del estado). Prueba: `tests/test_v249.py`.

## V250 (18-dic-2026): más casuísticas de picking, probadas de punta a punta
Pedido: «sigue pensando más casuísticas para picking y resuélvelas todas, prueba las cosas, que puedan picar con
normalidad». Batería `tests/test_v250.py` (flujo completo de dos OV hasta la pre-guía, incompleto con faltante que se
vuelve a picar, devuelto que se corrige, picar cuando ya se cerró, quitar y volver a escanear, auxiliar no asignado, SAP
aumenta después de validado, nada picado → reprogramar). Lo que se encontró y se corrigió:
- **OV anulada o cerrada con el picking iniciado** (en el módulo o en SAP): alerta ALTA «Devolver al rack lo picado»
  (`PICKING_DEVOLVER_OV_ANULADA`) con producto, lote y cantidad a devolver (`picking_casos.ov_anulada`); la OV ya no
  sale en la Programación de picking.
- **«Todo listo» viendo una sola OV** cerraba todas las OV del cliente (y con «falta» podía dejar como «no sale» la
  OV que picaba otro compañero): ahora cierra la OV que se está viendo, y en «Total» solo las OV de esa persona.
- **OV del cliente repartidas entre auxiliares**: lo que registra, escanea o anota cada uno en «Total» se reparte solo
  entre sus OV (antes podía pasar a la OV del compañero y fallar).
- **Producto que cambió en SAP** (volvió a 0 por V237, o se agregó, aumentó o bajó): en el picking manual y en el
  escaneo sale **resaltado y parpadeando (rojo y verde)** con «⚠ CAMBIÓ EN SAP: VUELVA A PICARLO DESDE 0», hasta que
  quien valida marca el aviso como visto.

## V252 (18-dic-2026): revisión general de errores
Pedido: «revisa en todas partes que no haya errores». Análisis estático de todo `app/` y recorrido de pantallas:
- `alm.lot_label` (etiqueta del lote, V86): faltaba importar `flash`; un lote cuyo código de barras no se puede generar
  daba error 500 en vez del aviso.
- `sap_vigia` (vigilante de SAP, V62): tras «Actualizar con SAP» exitoso se marcaba «ERROR» con una variable inexistente,
  fallaba y se deshacía el «OK» del pedido. Ahora deja el «OK». No cambia lo que se lee ni se envía a SAP.

## V253 (19-dic-2026): correcciones de la revisión independiente de V237–V251
Se revisó todo lo cambiado (código, plantillas y migraciones). Lo que se corrigió (`tests/test_v253.py`):
- **Lote de SAP y su «otra parte» con otras fechas (V247)**: lo picado de una ya no cuenta para la otra
  (`picking.rec_de_lote`). Antes, al seguir escaneando el lote de SAP, se reservaba de más (40 para 30 pedidos) y SAP
  bajaba de más al despachar. En el picking salen como dos filas; registrar y escanear usan primero el lote de SAP.
- **Parpadeo** «VUELVA A PICARLO DESDE 0»: solo para lo que de verdad volvió a 0 (no con pre-guía ni lo que se quitó de la
  OV); lo quitado dice «SE QUITÓ DE LA OV: DEVUELVA AL RACK LO PICADO».
- **Despacho con una OV validada y otra sin empezar**: dice «Por picar» (antes «Completo · validado» y no salía
  atrasado).
- **Parte del lote que SAP trae sin fechas**: se puede elegir y picar (lista y escaneo).
- **Cambio de SAP que borra lo picado**: descuenta lo anotado del sticker por liquidar (al volver a anotarlo no se
  duplica) y se aplica todo o nada (si algo falla, lo picado no queda borrado).
- Menores: la variante con fechas de SAP se respeta al anotar; el aviso de la pre-guía dice «registrar en SAP la parte
  del lote» para la otra parte; el lote que deja de venir en la carga ya no guarda fechas viejas.

## V258 (19-dic-2026): el personal de 1524 solo ve GR, MP e insumos en el Consolidado del picking
Pedido: «¿por qué MQ apareció en la vista del supervisor de 1524 si solo manejan GR y MP?». En el Consolidado del picking
(y en su «Asignar automáticamente»), la Coordinación 1524 y los usuarios con el almacén 1524 (EXT-002, materia prima,
granel e insumos) ven solo productos GR, MP e insumos (`almacen_v66.tipos_de_usuario`). Prueba: `tests/test_v258.py`.

## V264 · Almacén 1524 (EXT-002): alertas, movimientos, picking por peso y lo que pide Producción

1. **Alertas** (`app/services/alerts.py`, `_fuera_de_su_almacen` y `_solo_lo_asignado`):
   - El personal del almacén de materia prima y granel (usuario con almacén de uso `MP_INSUMOS`, p. ej. EXT-002, o rol
     Coordinación 1524) ya no ve alertas de OV que no tienen GR, MP ni insumos (PT o MQ de 1560), ni las de otros
     almacenes. Si no se puede saber el almacén, se muestra (no se pierde un aviso).
   - Quien es **solo** Montacarguista ve únicamente lo que se le asigna por nombre (movimientos y picking) y los
     movimientos que aún no tienen a nadie de su almacén (para tomarlos).
     Las tareas de mover mercadería de todo el cargo (`alertas_montacarguista_tareas`: «Trasladar a la zona de
     despacho», «Liquidación: mover PT») se siguen viendo mientras nadie las tome, para no quitar un trabajo que hoy
     funciona (lo detectó la suite completa: `test_v07_almacen`).
   - La notificación en el celular solo suena a quien puede ver la alerta.
2. **Movimientos punto a punto**: la vista Tarjetas muestra **un día** (por defecto hoy, con «◀ Día anterior / Día
   siguiente ▶» y calendario): lo pedido ese día para ahora y lo programado para ese día. Hoy además muestra lo que
   quedó sin terminar de días anteriores. Si hay programados para después, se avisa. Nada se borra. Las fechas se ven
   con año. Para que guarde más rápido: la lista de lotes ya no se repite en cada movimiento (va una sola vez), las fotos
   se reducen en el celular a 1600 px y, si se toca «Guardar» mientras el celular aún achica la foto, espera a que
   termine (antes subía la foto original).
3. **Picking por peso (1524)** (`app/services/picking_peso.py`, pantalla `…/picking/cliente/<cliente>/<fecha>/<almacén>/peso`):
   solo para almacenes de uso `MP_INSUMOS`; ALM-001 sigue igual. Por producto: pedido, ya picado y falta en kg y en
   sacos; el auxiliar elige el **lote de SAP** (primero el recomendado) y usa la **calculadora**: sacos = sacos por cama ×
   camas de alto + sueltos; kg = sacos × peso de 1 saco (por defecto el del maestro o 50 kg). Guarda con las mismas piezas
   del picking manual (si es otro lote de SAP, la OV lo toma como al escanear). Empezar y «Todo listo» con foto, igual
   que siempre (lo valida el Líder).
4. **Lo que pide Producción** (`/almacen/1524/produccion`, menú «Lo que pide Producción (MP y GR)» para el personal de
   1524): «Llevar a Producción» (solicitudes de traslado abiertas de SAP y del módulo que salen del almacén, y lo que el
   plan necesita de MP/GR) y «Recibir y acomodar» (traslados que llegan y lo que Producción liquidó en el almacén en los
   últimos 3 días). Solo lectura.
- Pruebas: `tests/test_v264.py`.

## V269 · El montacarguista solo ve alertas de sus movimientos asignados

Pedido (21-dic-2026): «al montacarguista solo deben aparecerle alertas de movimientos punto a punto asignados, nada más,
porque se complican». Quien es **solo** Montacarguista ve únicamente las alertas `MOVIMIENTO_*` de un movimiento que
tiene asignado (solo o en el equipo): ni picking, ni traslados, ni «Trasladar a despacho» / «Mover PT», ni movimientos
sin asignar (esos los ve en su pantalla de Movimientos). Se aplica también a «Mis tareas» y al aviso en el celular.
Quien tiene además otro perfil (p. ej. Montacarguista + Auxiliar de Almacén) sigue viendo lo de ese perfil. Se quitó el
parámetro `alertas_montacarguista_tareas` (V264). `tests/test_v07_almacen.py` se actualizó (regla cambiada por el
usuario): el flujo de la tarea con foto se prueba con un usuario con doble perfil.

## V270 · Movimientos: vista simple de HOY para quien los hace

Pedido: «no lo hagas tan complicado; solo debe aparecer ya filtrado lo de la fecha actual; al montacarguista no le debe
aparecer resumen en tabla, productividad, incidencias ni tarjetas: eso lo ven los jefes de almacén». Para los roles que
ejecutan (Montacarguista, Auxiliar de Almacén, Auxiliar de Despacho) sin `movimiento.ver_todos`: solo HOY (sin cambiar de
día), en tres grupos: **🙋 Para ti**, **🟢 Sin dueño: puedes hacerlo tú** y **✅ Terminados hoy**. Cada tarjeta: DESDE ➡️
HASTA en grande, qué se mueve, ⚡ Ahora / ⏰ A las HH:MM, 🔴 URGENTE, botón del plano y dos pasos con foto («▶️ Empezar» y
«✅ Terminé»; lote, rack y comentario en «Más datos»), y «⚠️ ¿Pasó algo?». Jefes, coordinadores y supervisores siguen con
la vista completa (V263/V264).

## V272 · Pantallas más rápidas (menos consultas a la base)

Pedido: «revisa las páginas lentas y acelera las que demoran». Medido con 25 OV reservadas (consultas por carga):
Stock 686 → 163, Plan automático 346 → 110, Riesgo de entrega 232 → 109, Picking 115 → 61. Cómo: una memoria que dura
**solo la carga de una página al ver (GET)** (`picking._memo_vista`; al guardar no se usa) para lo que se preguntaba
una y otra vez por cada reserva: si la OV ya terminó su picking, lo picado de cada línea, las «otras fechas» del lote,
las tareas de picking de cada OV y los días no laborables (`dias_no_laborables.es_no_laborable`, que se lee una vez).
Los resultados no cambian (mismas pruebas de picking y stock en verde).

## V273 · Fallo «uq_lote_estado» al anotar un lote del sticker

Reporte (21-dic-2026, picking manual): «Ocurrió un fallo en el sistema… UniqueViolation… uq_lote_estado». Causa: al
anotar un lote del sticker por liquidar en SAP (V177/V247), si ese mismo número de lote ya tenía una parte anotada
«por liquidar» con OTRAS fechas, se intentaba crear un segundo registro igual (producto, almacén, lote y estado), que la
base no permite. Ahora (`lote_por_liquidar.anotar`): con las mismas fechas se suma a la parte ya anotada; con otras
fechas sale un aviso claro (revisar el sticker, separar esos sacos y avisar al Líder para registrarla en SAP; completar
con otro lote). Nada de lo ya guardado se pierde. Prueba: `tests/test_v273.py`.

## V276 · Movimientos: editar o reabrir; solo lo pedido hoy; fecha del pedido

Pedido (21-dic-2026): «dale editar en movimiento punto a punto: hay uno que se usó de prueba y se cerró antes de terminar
de entregar el pedido (#29)… solo deben aparecer los movimientos que se están pidiendo del día actual; los que quedaron
sin cerrar, ocultarlos… debe salir la fecha en que se está pidiendo el movimiento».
- **✏️ Editar o reabrir** (quien lo pidió, o quien tiene `movimiento.ver_todos` / `config.editar`), siempre con motivo:
  **Reabrir** un culminado lo vuelve a «En proceso» (quien lo hacía lo termina con su foto; la foto y la hora del cierre
  anterior quedan en el historial). **Editar** corrige desde, hasta, qué, cantidad, prioridad y observación. Se ve en
  «Correcciones» de la tarjeta (`movimientos_resumen.reabrir/editar`). El #29 se reabre desde la pantalla.
- Solo lo de hoy: ya no se muestran los abiertos de días anteriores (se ven cambiando el día o en la tabla). Un
  movimiento reabierto hoy sí sale hoy.
- La vista simple muestra «📅 Pedido dd/mm hh:mm». Prueba: `tests/test_v276.py`; `tests/test_v264.py` actualizado
  (regla cambiada por el usuario).

## V279 · Lote anotado (por liquidar o por trasladar): se puede editar y anotar otra fecha

Reporte (21-dic-2026): PT-072 con su lote en ALM-003 (Tránsito de Producción), anotado desde «¿No encuentra el lote en
ALM-001?»: al «Editar lo picado» de 1 a 3 salía «Del lote … solo se pueden tomar 0». Y PT-094, lote ya anotado con
otras fechas: el aviso de V273 no dejaba seguir.
- `picking_correccion.corregir`: si el registro es de un lote anotado (POR_LIQUIDAR, de SAP en otro almacén o del
  sticker), lo anotado sigue a lo picado: al quitar baja su cantidad y su reserva; al subir o cambiar a ese lote, sube.
- `lote_por_liquidar.anotar`: una parte del mismo lote con OTRAS fechas se anota como **variante del lote** (el mismo
  número con un punto, «332017FR.», como hace SAP con otra producción del mismo lote), sin bloquear.
Pruebas: `tests/test_v279.py`, `tests/test_v273.py` (actualizado: ya no se bloquea).

## V280 · OV guiada sigue en el picking; otras fechas en el mismo lote (sin punto); traslado desde Tránsito

- «A pesar de que se haga la guía a un pedido que está en el listado de picking, igual debe aparecer: arriba debe salir
  GUIADO»: `picking_cliente.guiada(o)` (entrega en SAP con número, todo despachado, o la OV despachada/entregada). En
  Programación de picking el despacho ya no desaparece cuando todo figura despachado (cambia la regla de V128) y lleva
  «✅ GUIADO» (o «✅ GUIADO n de m»); en el picking del cliente, cada OV guiada lleva «✅ GUIADO» en «OV incluidas» y
  las que ya salieron también se listan (no se pican). Prueba: `tests/test_v280.py`.
- «No hay que designar 332017FR. con punto, solo tenerlo con el lote y anotar la fecha»: reemplaza lo de V279. Otra
  parte del mismo lote con otras FP/FV se anota en el MISMO lote anotado, con esas fechas como variante
  (`variantes`, como los lotes de SAP con varias fechas, V240); lo picado cuenta en su parte con cualquiera de sus fechas
  (`fechas_de_parte`). `tests/test_v177.py` y `tests/test_v273.py` actualizados (regla cambiada por el usuario).
- PT-072: si el lote tiene poco en el almacén del picking y el resto en otro (ALM-003 · Tránsito de Producción), lo
  picado de más se anota como «falta el traslado en SAP desde ALM-003» (antes: «falta regularizar el stock»); un lote ya
  anotado así se corrige solo al volver a anotar.

## V284 · La calculadora del picking de 1524 se abre para todos

Reporte: «en el picking de 1524 (EXT-002) no sale la calculadora». La pantalla por peso (V264) solo se abría sola para
el auxiliar; quien también asigna o supervisa veía la pantalla normal sin acceso a la calculadora. Ahora, en un almacén
de MP y granel, el picking del cliente abre la pantalla por peso para TODOS (la normal sigue con «?modo=clasico» para
asignar y validar), y las pantallas normales del picking de 1524 llevan el botón «⚖️ Picking por peso (calculadora)».
Prueba: `tests/test_v264.py::test_v284_…`.

## V288 · Picking por peso (1524): calculadora obligatoria, peso del saco, fechas del sticker y por OV

Pedido: «lo que se va a guardar debe estar bloqueado, solo funcionaría con la calculadora; la casilla de sacos sueltos
debe estar de otro color; los sacos no siempre son de 50 kg; hay lotes que no traen FV ni FP, debe poder colocarlo;
también puede picar por OV».
- «C. Lo que vas a guardar» 🔒 bloqueado: kilos y sacos los llena solo la calculadora (si está vacío no deja guardar);
  el servidor también exige los sacos.
- «➕ Sacos sueltos (aparte)» en naranja, con borde punteado.
- Peso de 1 saco: el del maestro; si no lo tiene, vacío y obligatorio («revísalo: no siempre son de 50 kg»); el
  «≈ sacos que faltan» se recalcula con el peso escrito (`picking_peso.peso_saco` ya no asume 50 kg).
- Lote sin FP/FV en SAP: aparecen F.P. y F.V. del sticker (la F.V. es obligatoria); quedan en lo picado, el lote de
  SAP no se toca.
- Picar por OV: «Todas las OV juntas» o una OV (con su % y «✅ GUIADO»).
Prueba: `tests/test_v264.py::test_v288_…`.

## V291 · Picking por peso: «✏️ Otro lote: escribirlo»

- Pedido: «si no aparece el lote debe haber opción de otro lote o digitar lote, y el lote que digite debe guardarse a
  pesar que no esté en EXT-002; ya en la pre-guía sí o sí debe estar registrado en SAP».
- En «A. ¿De qué lote es?» siempre está la opción **✏️ Otro lote: escribirlo** (marcada sola si no hay lotes de SAP).
  Pide el N° de lote, la F.P. y la F.V. del sticker (obligatorias).
- `picking_peso.registrar(..., lot_id="otro", lote_txt=...)`:
  - si el lote escrito **sí está** en SAP en ese almacén, se usa ese lote (como si se eligiera de la lista);
  - si no, se guarda con `lote_por_liquidar.anotar` (repartido por OV/línea, con sus sacos): queda «Por liquidar»
    (o «falta el traslado» si está en otro almacén), cuenta como picado y se avisa a Producción y Operaciones.
- La pre-guía **no se valida** hasta que SAP traiga el lote (`lote_por_liquidar.bloquea_guia`, ya existente).
- `anotar` acepta `bultos`. Pruebas: `tests/test_v264.py` (2 nuevas).

## V293 · Las fotos tomadas ya no se borran solas (montacarguistas y todas las pantallas)

- Reporte: «toman su primera foto de evidencia y luego se elimina solita cuando se apaga la pantalla… a los segundos se
  elimina de la nada… lo mismo con la última foto… fíjate si en las demás vistas también».
- Causa 1: las listas con recarga automática (`data-refresh`: movimientos del montacarguista, movimientos, parte en
  curso, monitor de producción, seguimiento) reemplazaban su contenido cada 60 s y con eso el formulario y la foto
  elegida. Ahora (`ux.js`) **no se recargan** mientras haya una foto elegida, algo escrito o el cursor en una casilla.
- Causa 2: al apagar la pantalla o abrir la cámara, el celular a veces recarga la página. Ahora (`v94.js`) cada foto
  elegida se guarda en el mismo celular (IndexedDB) y, si la página se recarga, **vuelve a su casilla** con el aviso
  «Tu foto sigue guardada». Se borra al enviar el formulario o a las 12 horas.
- Probado en el navegador: la foto sigue tras la recarga automática y tras recargar la página; se borra al enviar; sin foto
  la lista se sigue actualizando.

## V298 · Pendiente por producto: las OV se pueden abrir

- Pedido: «acá también deberíamos poder hacer clic y visualizar la orden a la que hace referencia».
- En el detalle de cada grupo o marca, las tablas «Por fecha de entrega» y «A qué clientes y cuánto» muestran en la
  columna OV el número de cada OV (el de SAP si lo tiene), como enlace a su ficha, en vez de solo cuántas son.
- `pendiente_producto._links` (número → id de la OV). Pruebas: `tests/test_v298.py`.

## V308 · Sticker con el mismo lote y otras fechas: se pueden cambiar las fechas

- Reporte (con fotos): PT-008 CEBADA TOSTADA, lote 291011AS. SAP lo tiene en ALM-001 con FP 25/11/2026 · FV 25/11/2027
  (7, todo usado por la OV); el sticker dice FP 19/11/2026 · FV 19/11/2027. En «¿No encuentra el lote…?» la pantalla
  ponía las fechas de SAP y no dejaba cambiarlas.
- El servicio ya lo soportaba (V247: se anota como OTRA parte del lote con sus fechas, «falta registrarla en SAP», sin
  tocar la parte que SAP tiene). Era la pantalla (`_v177_sticker.html`): en el caso «SAP tiene menos» (y en «ya anotado»)
  bloqueaba las fechas. Ahora propone las de SAP pero se pueden cambiar a las del sticker, con la explicación de qué pasa
  en cada caso. En «está en otro almacén» (traslado) siguen siendo las de SAP.
- Pruebas: `tests/test_v226.py::test_v308_mismo_lote_sin_stock_sap_y_otras_fechas_del_sticker`.

## V309 · Lo anotado del sticker se va restando con cada liquidación o ingreso; alertas de 15 días

- Pedido: «cuando se vayan ingresando liquidaciones o ingresos de productos debe ir restando de lo que se anotó como
  pendiente de regularización» (respuesta: «Sí, que vaya restando»). Y: «recuerda que la guía también resta del stock».
- `lote_por_liquidar.al_cargar_stock`: en cada carga de stock de SAP, lo que el lote de SAP tiene LIBRE se descuenta de lo
  anotado (`_descontar`: reservas, pre-guías y aviso con «SAP ya trajo X; falta Y»). Si alcanza, se une todo como antes;
  si no, queda el saldo y la pre-guía sigue esperando hasta que el saldo llegue a cero.
- Libre = stock de SAP − lo reservado (activo) − lo despachado cuya guía aún NO está en SAP (`_ocupado`). Lo despachado con
  guía ya registrada en SAP no se cuenta: SAP ya lo descontó del stock (antes se contaba dos veces).
- Alertas: «que solo se quede aprox. 15 días, a menos que sean programadas» (respuesta: «Ocultarlas», no borrarlas). Las
  alertas creadas hace más de `alertas_dias_visibles` (15) días no se ven en las listas ni en el contador; siguen
  guardadas y se ven filtrando por fechas. Las programadas (código con PROGRAM) y los tipos de
  `alertas_tipos_siempre_visibles` se ven siempre (`alerts.ventana_visible`).
- Pruebas: `tests/test_v309.py`.

## V312 · «Todo listo» del picking no se queda cargando por la foto

- Reporte urgente: un auxiliar subió la foto de término, tocó el botón y la pantalla se quedó en «cargando».
- `v94.js` (reducción de fotos en el celular, V264): al enviar se esperaba a que terminara de reducir la foto, sin
  límite. Si el celular no terminaba (o el navegador no tenía `Promise.finally`, Android antiguo), la foto quedaba
  «en proceso» y el envío se reintentaba para siempre.
- Ahora: la reducción tiene un tope de 6 s (luego se usa la foto original), los errores usan la original, se quitó
  `finally`, y el envío espera como máximo 8 s y sale igual.
- Probado en el navegador: foto grande reducida y enviada en 0,3 s; con la reducción colgada, enviada a los 6 s con la
  foto original.

## V313 · Picking por peso (1524, GR y MP): cantidad de paletas en la calculadora

- Pedido urgente: «agregar un campo para cantidad de paletas porque si no va a estar picando uno por uno si, por ejemplo,
  son 25 toneladas».
- La calculadora tiene «¿Cuántas paletas iguales?» (por defecto 1): sacos = sacos por cama × camas de alto × paletas +
  sueltos. El resultado muestra el detalle, p. ej. «(5 × 10 × 25 paletas) = 1,250 sacos × 50 kg = 62,500 kg».
  `picking_peso.calcular(..., paletas=1)`.
- Pruebas: `tests/test_v264.py::test_v313_calculadora_con_paletas`.

## V315 · Picking por peso: más que lo recomendado del mismo lote

- Error urgente (foto): «Se pickeó 23600 pero solo faltan 1378.2 de MP-038 lote 260343MU para las OV de este cliente».
  El lote recomendado tenía reservados 1 378,2 kg para la OV, pero a la OV le faltaba mucho más.
- Ahora `picking_peso.registrar`: lo recomendado de ese lote se registra y el resto se toma del MISMO lote (si tiene stock
  libre en SAP), igual que al elegir otro lote; solo si se pesa más de lo que falta a la OV sale el aviso de sobrante.
- Pruebas: `tests/test_v264.py::test_v315_mas_que_lo_recomendado_del_mismo_lote`.

## V316 · Picking por peso: lote en SAP con otra fecha o con poco stock (no liquidaron)

- Reporte urgente (1524): el lote 260343MU está en SAP con otra fecha (no liquidaron lo de ayer). El primer picking se
  registró en «Otro lote» con su FP/FV, y al terminar de picar salía el error de «solo faltan 1378.2».
- «Otro lote: escribirlo» con un lote que SÍ está en SAP pero con OTRAS fechas: se anota como otra parte del lote con esas
  fechas (por registrar en SAP). Con las mismas fechas de SAP, se usa el lote de SAP.
- Al pesar más de lo que el lote tiene libre en SAP: lo libre se toma del lote y lo de más queda anotado «falta
  regularizar en SAP» (la pre-guía espera), sin error.
- Pruebas: `tests/test_v264.py` (2 nuevas; la de V291 usa ahora las fechas de SAP).

## V317 · Picking por peso: fechas de los lotes en negrita

- Pedido: «poner en negritas las fechas de los lotes, porque como son señores de 1524 tal vez no lo vayan a ver bien».
  F.P. y F.V. de cada lote en negrita y más grandes, en su propia línea.

## V318 · Picking por peso (1524): completar una OV ya guiada

- Pedido urgente: «a pesar de estar guiada me deje completar» (OV 1637544).
- En el almacén por peso, la OV que ya salió con guía (despachada o entrega parcial) y aún tiene saldo sigue en el
  picking con el botón «Completar lo que falta» (`picking_cliente.completar_guiada`): abre otro picking como un faltante
  por el saldo; lo que ya salió con la guía deja de contarse como preparado y como picado de este nuevo picking.
- También si la guía está en SAP (pre-guía con número) pero en el módulo la OV sigue «preparada» con su picking
  terminado.
- Pruebas: `tests/test_v264.py::test_v318_completar_ov_guiada_1524`, `test_v318_guiada_en_sap_aun_preparada`.

## V319 · Sin el aviso de notificaciones; el mensaje de «ya están guiadas» dice por qué

- «Quitar esta pregunta, sale activar y no activa nada»: el aviso «¿Recibir las alertas en este dispositivo?» ya no se
  muestra.
- «Todas las OV de este despacho ya están guiadas» ahora dice, por OV, su estado, lo pedido, despachado y picado: si lo
  despachado es igual a lo pedido, SAP le cerró el saldo (no queda nada por picar en el módulo).

## V329 · Validar la guía ya no la manda sola a SAP: completar y «Enviar a SAP»

- Pedido: «al darle Validar la guía del despacho desapareció y se mandó automáticamente a SAP; se debe editar chofer,
  placa, serie, comentario… al validar debería salir para completar lo que falta y recién Enviar a SAP»; «no tiene
  sentido que tenga que apretar dentro de la OV con letras verdes»; «en SAP sí está la OV».
- Al validar (desde la lista o el detalle) la guía queda `sap.estado = POR_ENVIAR` (parámetro `guia_envio_sap_manual`,
  por defecto verdadero) y el módulo abre «Completar y enviar la guía a SAP» (la vista previa de V295 con un formulario:
  serie, tipo de operación, motivo, inicio del traslado, transporte, placa, marca, conductor, licencia, transportista, OC
  y comentario). «Guardar y ver cómo queda» no envía; «Enviar a SAP» crea la guía (si SAP la rechaza, lo completado
  queda guardado y vuelve a POR_ENVIAR). El reintento automático no toca las POR_ENVIAR. En «Guías validadas»: botón
  «Completar y enviar a SAP».
- OV creadas en SAP: no tenían DocEntry. `sap_sl.ubicar_ov` (solo lectura) la busca por su número y el código del
  cliente, guarda el DocEntry y la línea de SAP de cada producto (`preguia.sap_lineas` → BaseLine).
- Pruebas: `tests/test_v307.py::test_v329_*`; actualizadas `tests/test_v12.py` y `tests/test_v18.py` (regla nueva).
- Las guías ya validadas antes de V329 y aún sin enviar tampoco se envían solas: el reintento automático solo toca las que
  alguien envió con «Enviar a SAP» (o con cambio de fecha ya en SAP).

## V330 · Tipo de operación 11 y series por tipo

- «Tipo de operación falta: 11 – su motivo de traslado 04 y 003; para tipo 01 solo va T001 y 001 y el número de
  devolución»; «11 es salida por transferencia entre almacenes; sí, la 7 es la devolución».
- `guia_datos.TIPOS_OPERACION` agrega 11 · Salida por transferencia entre almacenes. `SERIES_POR_TIPO`: 01 → T001, 001,
  07; 11 → T003 (13 sin restricción, no confirmado). Tipo 11: motivo «Traslado entre establecimientos de la misma
  empresa», código de motivo 04 a SAP. El tipo elegido reemplaza al copiado de las últimas entregas (U_…TIPOOPER).
- Pruebas: `tests/test_v307.py::test_v330_tipo_11_y_series_por_tipo`.

## V331 · Por validar: resumen de lo que realmente picaron, en color

- Pedido (foto de la validación del líder): «el producto quiere algo resumido, resumen al costado de lo que ha picado o
  de un color para agilizar; el cambio sale en otra parte, lo que quiere ver es lo que realmente picaron».
- En «Por validar» (picking por cliente), bajo cada OV, la tabla «Lo que picaron»: producto, pedido, picado y sus lotes
  (cantidad y FV); fila verde = completo, ámbar = parcial, roja = nada. Los cambios de lote siguen en «Ver cambios de
  lote y correcciones».
- Pruebas: `tests/test_v196.py::test_v331_resumen_de_lo_picado_al_validar`.

## V332 · Pre-guía: motivo de traslado, tipo de documento, motivo «otros», UM KGM e indicador M1/L

- «Faltan estos campos para la pre-guía»: motivo 01 venta (también recojo, confirmado), 13 muestra, 04 entre
  almacenes; Finanzas · tipo de documento 07 nota de crédito / 09 guía de remisión remitente; motivo de traslado / otros
  (se escribe); FEX GR UM peso bruto siempre KGM; FEX GR IND VH M1 L: con indicador = público, sin = nuestras unidades.
- `guia_datos`: `MOTIVOS_TRASLADO`, `TIPOS_DOCUMENTO`, campos `motivo_codigo` (por defecto según el tipo: 01→01, 11→04,
  13→13), `tipo_documento` (09; va a `Indicator`), `motivo_otros`, `peso_um` KGM. `guias_sunat.campos_guia_remision`:
  indicador de vehículo y «otros» = el texto escrito. Formularios de la pre-guía y de «Completar y enviar a SAP».
- Pruebas: `tests/test_v307.py::test_v332_campos_de_la_preguia`.

## V333 · Pre-guía: fecha de entrega propia (FEX GR fecha entrega)

- «FEX GR fecha entrega: también falta agregar como campo». Antes se llenaba con la fecha de inicio del traslado. Ahora
  campo `fecha_entrega` editable (por defecto igual al inicio del traslado: «son iguales, pero en campos distintos por si acaso»), que va al campo de SAP de fecha de entrega.
- Pruebas: `tests/test_v307.py::test_v333_fecha_de_entrega_propia`.

## V334 · Guía: OC desde la OV de SAP y comentario igual que SAP

- «Referencia Serie / N.° — allí sale la OC, debes buscarlo siempre del SAP; mira, no trae el mismo comentario».
- `ubicar_ov` lee también `NumAtCard` de la OV en SAP → `preguia.sap_oc`, que es la OC propuesta (va a NumAtCard).
- Comentario por defecto igual al de SAP: «Basado en Pedidos de cliente N.» (`guia_comentario_formato`, con
  PARAMS_CAMBIO desde el formato anterior). Prueba `tests/test_v86.py` actualizada (regla nueva).

## V335 · Guía: vacío queda vacío y un solo motivo de traslado

- «Placa, chofer, conductor: si no se escribe, envía vacío; le dimos Guardar y ver cómo queda y retornó lo escrito»;
  «solo debe haber una casilla de motivo de traslado (select) y otra motivo de traslado / otros donde se escribe».
- `guia_datos.propuesta`: lo guardado manda también si está vacío. Se quitó la casilla de texto «Motivo»: el texto del
  motivo sale del código elegido. Pruebas: `tests/test_v307.py::test_v335_*`.

## V336 · Guía a SAP: fecha del documento = hoy (tipo de cambio) y rechazo en rojo

- SAP respondió «Update the exchange rate» al enviar la guía con fecha 23/12. «La encargada hace en SAP guías para otro
  día sin problema». En SAP ella deja fecha de contabilización y de documento de HOY y el día siguiente solo en «Fecha
  inicio traslado» y «FEX GR fecha entrega». `delivery_body` ahora manda DocDate/TaxDate = hoy; la fecha de la guía va
  en los campos de traslado y entrega.
- El rechazo de SAP se muestra en rojo (antes salía en verde) y el del tipo de cambio se explica en simple.
- Pruebas: `tests/test_v307.py::test_v336_*`.

## V337 · Guía: explicación de las fechas

- «Mejor poner arriba de los campos específicamente cuál es la diferencia de esas fechas». Recuadro arriba de los datos
  de la guía (Completar y enviar a SAP y revisión de la pre-guía): fecha del documento y contabilización = hoy (la pone
  SAP; tipo de cambio de hoy), inicio del traslado (sale de planta) y fecha de entrega (llega al cliente). La vista
  previa muestra las tres por separado.

## V338 · Guía a SAP: campos de guía de remisión que llegaban vacíos

- SAP creó la guía 1836389 (OV 1637607), pero llegaron vacíos motivo de traslado, «otros», fechas y transportista; el
  tipo de operación sí llegó (sale de las últimas guías de SAP). Esos campos salen de la lista de campos de usuario de
  SAP (UserFieldsMD de ODLN); si SAP no la entregaba, se enviaban vacíos sin avisar.
- `_metas_entrega` deja dicho cuántos campos leyó o por qué falló; si no hay lista, respaldo con los campos U_ de las
  últimas guías y nombres conocidos de la localización (EXX_MOTTRA, EXX_MODTRA, EXX_FECINI, EXX_PLACA, EXX_MARCA,
  EXX_LICCON, EXX_NOMCON, EXX_OTROS, EXX_PESO). La guía guarda y muestra qué campos se mandaron.
- Indicador de vehículo M1/L: SAP usa 0 Sin / 1 Con; antes «si» coincidía dentro de «Sin» y elegía 0 siendo público.
- Pruebas: `tests/test_v307.py::test_v338_*`.

## V339 · Guía: transportista fijo con transporte privado; nada con público

- «Cuando es transporte público no rellena nada de ello; en transporte privado sí va todo» (imagen de SAP: código
  P20517540341, CORPORACION PRODUCTIVA…, RUC 20517540341, AV. AVIACION NRO. 1560).
- Parámetro `guia_transportista_propio`; `_G` lo pone con transporte privado y deja vacío el transportista con público.
  Se reconoce también «Código de transportista». Se quitó la casilla «Transportista (si es público)» y su aviso.
- Pruebas: `tests/test_v307.py::test_v339_*`.

## V340 · Motivos de traslado iguales a SAP

- «13 es Otros, como SAP»: la lista de motivos es la de SAP (EXX_MOTTRA): 01 Venta, 02 Compra, 04 Traslado entre
  establecimientos de la misma empresa, 08 Importación, 09 Exportación, 13 Otros, 14, 18 y 19. A SAP va solo el número.

## V341 · Corregir en SAP los campos de una guía ya creada

- Guía 1836389 con «Estado de Documento: Devuelto» (SUNAT la devolvió: llegó sin motivo, fechas ni transportista).
  Autorizado: «sí, agrega el botón para corregir en SAP».
- En «Completar y enviar a SAP», si la guía ya está en SAP: «Corregir los campos en SAP» (PATCH de DeliveryNotes) con
  los campos U_ de la guía de remisión, la OC (NumAtCard) y el comentario. No cambia número, serie, fechas del
  documento, cantidades ni lotes. Luego se reenvía a SUNAT desde SAP con el mismo número. Queda auditado.
- Pruebas: `tests/test_v307.py::test_v341_corregir_campos_en_sap`.

## V342 · Guía enviada: acceso al PDF con QR de SAP

- «Hay clientes que sí o sí necesitan su guía con QR; en SAP la encargada usa Regenerar PDF y Ver PDF». El QR lo genera
  SAP (complemento FEX). En la guía enviada: botón «Ver la guía de SAP (PDF con QR)» → la pantalla de V282 que muestra
  y descarga el PDF adjunto en SAP.

## V343 · Guía: un solo registro en el expediente; aviso cuando no hay PDF con QR

- «¿Cuál es la diferencia de T001-36515 y guía de remisión 1836389?»: es la misma guía (serie-número SUNAT y número
  interno de SAP). El expediente ya no repite la nota del módulo si la guía de SAP está listada; las nuevas guías se
  anotan como «Guía de remisión T001-N (SAP N.° interno M)» y la lista de pre-guías muestra ambos.
- «Sigue sin QR»: la pantalla de la guía de SAP avisa en rojo cuando muestra la versión del módulo (sin QR) porque SAP no
  tiene el PDF como anexo.

## V344 · Guía: transportista fijo visible, motivo sin buscador y nombres como en SAP

- «Faltan las casillas fijas de la imagen (transportista) que siempre arrastran esa misma info»: con transporte privado
  se ven (solo lectura) Código, Nombre, RUC y Dirección de transportista (`guia_transportista_propio`); con público se
  indica que no se envía nada.
- «Motivo de traslado que solo sea un select, no hay necesidad de buscar»: `data-sin-buscar` (v76.js ya no le pone el
  buscador).
- Casillas con el nombre de SAP: «Fecha Inicio Traslado» y «FEX GR Fecha Entrega».

## V345 · Guía: FEX GR Ind.VH M1-L visible

- «También debe aparecer el FEX GR IND VH M1-L, no oculto, y cambia según la lógica»: casilla de solo lectura con
  «1 - Con IndicadorTrasladoVehiculo» (público) o «0 - Sin IndicadorTrasladoVehiculo» (privado), que cambia al instante con
  «Transporte», igual que las casillas del transportista. «FEX GR UM Peso Bruto» con su nombre de SAP.

## V346 · Revisión de calidad (QA) de las guías a SAP

Revisión pedida por el usuario («revisa todo lo avanzado viendo si hay algún problema de QA»): prueba completa (1465/1465),
recorrido de 1613 pantallas con 61 usuarios (0 errores) y revisión de código del día. Corregido:
- Doble guía en SAP: «Enviar a SAP» marca ENVIANDO y lo guarda antes de llamar a SAP (otro envío en 5 min se
  rechaza) y guarda enseguida lo que SAP responde; un reintento automático por bloqueo ya no vuelve a enviar.
- BaseLine: con las líneas de SAP leídas, nunca la posición (si el artículo está cerrado en SAP, error claro); artículo
  repetido en dos líneas → cada una con su línea.
- `ubicar_ov`: con el código del cliente, nunca la OV de otro cliente con el mismo número.
- Cambiar la fecha (o validar el despacho con otra fecha) también cambia Fecha Inicio Traslado y FEX GR Fecha Entrega; en
  una guía ya en SAP se corrigen esos campos (antes se cambiaba la fecha del documento y SAP pedía tipo de cambio).
- Tipo 11 siempre con motivo 04. Transporte vacío («el cliente recoge»): sin transportista ni indicador.
- Canal de OV: bandera propia para el relleno inicial; no se reescribe el mapa si no cambió.
- Consolidado de OV: el filtro de fechas ahora sí filtra.
- Pendiente (sin cambio): el botón «Corregir en SAP» no vacía campos en SAP; los nombres FEX del respaldo sin UserFieldsMD
  no se conocen.
- Pruebas: `tests/test_v307.py::test_v346_qa_guias`.

## V347 · Picking entre 2 o más: una sola foto · V348 · avance que no queda en 0

- «Cuando se asigna a 2 personas el picking, que solo 1 tome la foto y a todos les deje seguir con el paso 2»: el
  segundo veía el paso 2 (parte del despacho iniciada) pero al registrar le pedía el paso 1, porque sus OV seguían sin
  iniciar. Ahora la foto de quien inicia inicia todo el despacho; al entrar o registrar, las OV del compañero se inician
  con esa foto (`picking_cliente.iniciar`, `unir_nuevas`, `picking.reanudar`). Prueba `tests/test_v178.py` actualizada.
- «Avanzados como parciales deben mostrar el porcentaje, no 0»: el % se redondeaba a entero (0.4 → 0). Ahora con
  decimales bajo 10 %, barra visible y «x/y prod.» con algo picado.

## V349 · Picking manual: lotes reservados no usados no se muestran si el producto ya está completo

- PT-144 (160 de 160 con el lote 211226RI) y PT-192 (316 de 316 con 166047NH y 344047NH) seguían mostrando en la
  vista manual las filas de los lotes que el sistema había reservado, con «pickeado 0» y «Registrar». Cada fila cuenta
  solo lo picado de su lote. Ahora, si el producto está completo en CADA OV, las filas de lotes reservados sin nada
  picado no se muestran ni piden picar (las reservas no se tocan).
- Prueba: `tests/test_v196.py::test_v349_lote_reservado_no_usado_no_se_muestra`.

## V350 · Picking manual: también los lotes realmente picados

- «Lo que es verdad es lo del escaneo (166047NH × 28 · 344047NH × 288)»: la vista manual solo armaba filas con los
  lotes reservados, así que 344047NH no salía. Ahora agrega una fila (solo para ver) por cada lote realmente picado que no
  tenga fila, con lo picado, quién y por OV (`almacen._lotes_picados_fuera`).
- Prueba: `tests/test_v196.py::test_v350_manual_muestra_el_lote_realmente_picado`.

## V351 · Lote recomendado solo si alcanza el 100 %; si se parte, sin lote recomendado

- «Si el lote recomendado no alcanza y lo parte en 2, mejor que no salga el lote recomendado; solo recomienda el que sí
  alcance el 100 %, pero eso luego se debe cambiar por lo que realmente se picó».
- `stock.evaluate_order`: si un lote alcanza para todo lo pedido (el que vence primero entre los que alcanzan) se reserva
  solo ese (`reserva_un_solo_lote`); si ninguno alcanza, se reparte como antes. No aplica con máximo de lotes del cliente.
- `picking_cliente.partida`: línea reservada en 2+ lotes y sin nada picado (fuera del almacén por peso) → no sale en las
  filas por lote; sale en «sin lote recomendado» con lo que falta y el auxiliar elige el lote (`picking_partido_sin_lote`).
  Al picar, la reserva sigue al lote picado y se ve lo realmente picado (V349, V350).
- Prueba: `tests/test_v196.py::test_v351_un_solo_lote_si_alcanza_y_sin_lote_si_se_parte`.

## V352 · Picking: sin el aviso «Las OV no tienen lotes reservados en este almacén»

- «No hay necesidad que salga esto»: con V351 (sin lote recomendado si se parte) la tabla por lote puede quedar vacía; el
  aviso ya no se muestra (lo pendiente sale en «sin lote recomendado»).

## V353 · «Sin lote recomendado»: la lista trae los lotes de SAP de la OV

- «Donde dice Lote del sticker, ¿no debería ser un select con los lotes que sí están en SAP para ese producto?»: ya era
  lista, pero dejaba fuera los lotes reservados a esa misma OV (con V351 son justo los que hay) y salía casilla vacía con
  «No hay lotes libres». Ahora la lista incluye esos lotes. Al registrar en una línea repartida no se cuenta dos veces lo
  reservado del lote elegido.
- Pruebas: `tests/test_v196.py::test_v351_*`, `::test_v353_registrar_sin_lote_en_linea_repartida`.

## V354 · Picking: «28 de 0» cuando la OV ya tiene guía en SAP

- OV 1637443 (PT-250): SAP ya registró la guía por los 28; el módulo resta lo entregado de lo pedido (28 − 28 = 0) y lo
  picado seguía en 28 → «28 de 0». Ahora lo picado que ya salió cuenta en lo pedido → «28 de 28 · ya tiene guía en SAP».
- Prueba: `tests/test_v196.py::test_v354_ya_guiado_en_sap_no_dice_de_0`.

## V355 · Programación de picking: OV ya guiadas cuentan como hechas en el avance

- SODEXO: «GUIADO 1 de 3» con 0 %: la OV guiada restaba lo entregado y no sumaba al avance. Ahora una OV que ya salió con su
  guía cuenta al 100 % en la barra. El «1 de 3» depende de que el módulo ya haya leído de SAP las otras guías.

## V356 · Avance del picking con guía parcial en SAP (GIAMEN, GISER, 1637608…)

- «6 de 12 picados y sale 0 %; hay varios, no debe ocurrir lo mismo»: la encargada guía en SAP lo ya picado y SAP lo marca
  entregado; el avance restaba lo entregado de la meta y lo picado de esos productos ya no contaba (pedido 0).
- `picking_validacion.avance_linea`: meta = todo lo pedido; hecho = picado + entregado (OV en picking) o el mayor de los
  dos (OV ya despachada), sin pasar de lo pedido; con despacho parcial aprobado sigue la meta reservada. Lo usan el % de
  cada OV, la programación de picking (barra) y «Lo que picaron» (que ahora muestra lo pedido completo).
- Prueba: `tests/test_v196.py::test_v356_avance_con_guia_parcial_en_sap`.

## V363–V365 · Picking cuando la guía se hace antes en SAP; lunes; reasignar

- V363 «se hace la guía antes de completar el picking: si salió completo ya no deja picar; si se guió incompleto debe dejar
  terminar lo que falta»: lo picado ya incluye lo que salió con la guía (el módulo no lo descuenta) y se contaba dos veces
  (4 − 2 guiado − 2 picado = 0). `picking_cliente.pendiente_linea`: lo hecho es el mayor entre despachado y picado (en
  OV ya despachadas que se completan, V318, la suma). Lo usan el escaneo, «sin lote recomendado», «Por validar» y el
  consolidado (de lo registrado solo cuenta lo que pasa de lo despachado). Botón «Completar lo que falta» también en
  ALM-001 para la OV con guía incompleta ya dada por picada. Guía completa → ya no deja picar.
- V364 «el lunes no salen los despachos de ese día (solo salían para picarlo el viernes)»: en «Hoy» también lo que se
  despacha hoy aunque su picking se programó antes (picado o no).
- V365 reasignar a mitad del picking: el nuevo auxiliar sigue sin otra foto y lo picado no se borra (ya era así; prueba).
- Pruebas: `tests/test_v196.py::test_v363_*`, `::test_v364_*`, `::test_v365_*`.

## V366 · Dos auxiliares en una OV: cada uno con su nombre

- «Si a dos auxiliares se les asigna 1 OV, al picar debe salir el nombre del que picó»: cada registro ya guarda quién picó
  (escaneo «Picó: …», vista manual por lote). Se agrega la columna «Picó» en «Lo que picaron» (validación del líder).
- Prueba: `tests/test_v196.py::test_v366_*`.

## V367 · Fotos más livianas y achicado rápido en el celular

- «Cuando mando para que el líder valide se demora en cargar (auxiliar)»: el servidor responde en centésimas; la demora es
  la subida de la foto. Si el celular no terminaba de achicar en 6 s se mandaba la original (varios MB) por datos móviles.
  `v94.js`: achica con createImageBitmap (rápido), lado mayor 1280 px, calidad 0.7, desde 300 KB; espera de 8–10 s.
  Prueba en navegador: 1.4 MB → 82 KB en 0,1 s.

## V368 · Programación de picking: cualquier fecha muestra sus despachos y los próximos días

- «Para el sábado 26 sí hay despachos pero no sale; debe salir hoy, mañana y los próximos cercanos»: las secciones
  «Hoy/Mañana/Pendiente» y los despachos del día solo se armaban si la fecha elegida era hoy. Ahora con cualquier fecha:
  «Despacho del dd/mm» (programado ese día o que se despacha ese día), «Siguiente día hábil» (también por fecha de
  despacho), «Próximos días (por fecha de despacho)» (hasta «picking_avance_dias», 7, sin lo ya picado) y lo pendiente.
- Pruebas: `tests/test_v196.py::test_v368_*`.

## V371 · 1524 / EXT-002 manual: AB solo cantidad; calculadora solo MP y GR

- «En 1524 o EXT-002, cuando pican en manual productos AB, solo poner la cantidad porque no tienen lotes; la calculadora
  solo es para MP, GR»: en la vista por peso, lo que no es MP/GR muestra solo «Cantidad picada». El lote lo pone el
  sistema (`picking_peso.registrar_cantidad`): primero el reservado; si falta, el de SAP en el almacén (vence primero),
  sin fechas obligatorias.
- Prueba: `tests/test_v264.py::test_v371_*`.

## V372 · 1524 AB: lo que hay en SAP y «¿No hay stock en SAP en tu almacén?»; sin duplicados en la programación

- «Le debe salir la cantidad que hay en SAP habilitado; si no queda, como siempre la opción ¿no tienes stock en tu
  almacén? y allí lo anota»: el producto AB (solo cantidad) muestra «En SAP hay X para picar» (lo reservado para estas
  OV + lo libre del almacén); no deja guardar más de eso; debajo, «¿No hay stock en SAP en tu almacén? Anótalo aquí»
  (lote, F.P., F.V., cantidad) que usa `picking_cliente.anotar_sticker` (queda por regularizar en SAP).
- V368 corregido: una OV programada para picar antes salía en «Próximos días» y en «Pendiente del día anterior»: los
  próximos días solo con picking programado desde la fecha elegida.
- Prueba: `tests/test_v264.py::test_v372_*`.

## V373 · AB: se asigna al personal de ALM-001 o de 1524 (EXT-002)

- «Por ahora asigna AB tanto para EXT-002 y ALM-001 para picking a pesar que diga ALM-001; ya le diré a Comercial»: si
  todas las líneas activas de la OV son AB, al asignar sale también el personal del almacén hermano (parámetro
  `picking_ab_almacenes_alternos`, ALM-001 ↔ EXT-002). No cambia el almacén del picking ni lo que se envía a SAP.
  `picking.staff_para/staff_tarea` en asignar, programación, consolidado y picking por cliente.
- Prueba: `tests/test_v264.py::test_v373_*`.

## V374 · Supervisor de 1524 asignable al picking

- «Aquí también falta el supervisor de EXT-002»: en el almacén de materia prima (1524, uso MP_INSUMOS) el Supervisor de
  Almacén sale en «Asignar picking» (también en las OV de AB de ALM-001, V373). En ALM-001 no cambia.
- Prueba: `tests/test_v264.py::test_v374_*`.

## V375 · Rol «Supervisor de Almacén 1524» asignable al picking

- «No sale aún el supervisor de 1524 que está con ese rol»: el rol es COORD_ALMACEN_MP (no SUPERV_ALMACEN) y su ficha no
  tiene almacén. En 1524 sale también ese rol; sin almacén en su ficha se toma como de 1524.
- Prueba: `tests/test_v264.py::test_v375_*`.

## V376 · Jefe de Logística asignable al picking en 1524 y 1560

- «También el Jefe de Logística debe salir; está en 1524 y 1560»: en «Asignar picking» de ALM-001 (1560) y EXT-002 (1524)
  sale el Jefe de Logística (parámetro `picking_almacenes_jefe_logistica`).
- Prueba: `tests/test_v264.py::test_v376_*`.

## V377 · Lápiz para corregir lo picado desde «Por validar»

- «Como líder operativo o asistente de almacén no me sale para editar lo picado (lote, FP, FV, cantidad): pon un lapicito
  y que salga un pop-up»: en «Lo que picaron» de cada OV, un ✏️ por producto abre una ventana con cada registro (lote,
  cantidad, FP, FV y motivo). Usa la corrección de V181/V195 (`picking_correccion.corregir`): ajusta reserva, picado y
  pre-guía; solo quienes validan y mientras se puede corregir. `_lotes_corr_rec` pasa a nivel de módulo.
- Prueba: `tests/test_v196.py::test_v377_*`.

## V378 · 1524 no pasa por validación

- «En 1524 no pasa por validación»: en el almacén de picking por peso, al «Todo listo» lo que quedaba «por validar» (p. ej.
  otro lote de SAP) se valida solo (`picking_cliente._sin_validacion_1524`, `picking_validacion.validar(_auto=True)`).
  Lo incompleto o sin picar sí espera al responsable (decidir saldo o reprogramar). Parámetro `picking_1524_sin_validacion`.
- Prueba: `tests/test_v264.py::test_v378_*`.

## V382 · Revisión de código V363–V381: sin duplicados ni efectos cruzados

- «Cada cambio, cuidado con sobreponer código, duplicar funcionalidades o afectar otro código»: revisión de todo lo
  cambiado desde V363.
- Efecto no pedido corregido: `picking.staff()` también decide a quién avisar del picking programado; al agregarle el
  supervisor de 1524 y el Jefe de Logística (V374–V376) les llegaban esos avisos. Ahora `staff()` vuelve a ser el
  personal operativo y la lista para ASIGNAR es `picking.asignables()` (usada por `staff_para`, la programación y el
  consolidado).
- Regla duplicada unificada: `saldo_guiada` (V318) contaba dos veces lo guiado en OV aún no despachadas; usa
  `pendiente_linea` (V363). El botón «Completar lo que falta» de ALM-001 usa la misma condición que en 1524, y las dos
  pantallas comparten `_completar_guiada`.
- Lecturas repetidas: la programación de picking pedía a la base rangos de fechas encimados (V364/V368): ahora una
  lectura hacia adelante y otra hacia atrás.
- Fórmula repetida: «lo libre que la línea puede tomar del lote» en el picking por peso y en el de solo cantidad →
  `picking_peso._libre_para`. Limpieza de marcas (quitar tamaños) va en `logos_marca.marca_limpia`, junto a
  `marca_de`/`normalizar`.
- Prueba: `tests/test_v264.py::test_v382_*`.

## V383 · Fotos: decodificar ya achicadas y no esperar 8 s

- «Se demora en subir las imágenes (foto del montacarguista y otras partes)»: el servidor solo guarda el archivo; la
  demora es del celular. `v94.js`: la foto se decodifica ya achicada (createImageBitmap con resizeWidth) y, si ese método
  no responde en 2,5 s, se usa el otro (antes se esperaban 8 s y se mandaba la original de varios MB). Probado en
  navegador: 1,47 MB → 73 KB en 0,14 s (vertical 960×1280).

## V387 · Guía interna: serie 0001, Nro SUNAT que sigue según SAP, VENTA, peso, transporte y almacén de salida

- Pedido del usuario con capturas de SAP (guía interna 0001-28790):
  - la guía interna es la serie **0001** (antes 0001 se guardaba como «001»; lo guardado así se lee como 0001);
  - «ella busca con un query el Nro SUNAT que sigue»: `guia_datos.proximo_interna(sl)` lee de SAP la mayor guía 0001
    (solo lectura) y propone la siguiente; se muestra serie 0001 + número para verificar o corregir (campo `numero`);
  - modalidad de traslado: solo Transporte público / privado (el recojo va como público);
  - «Peso neto / carga total KG — falta»: campo `peso` (por defecto la suma en kg de lo preparado) y se envía;
  - «Motivo traslado / otros: siempre VENTA, pero modificable» (lo vaciado queda vacío);
  - «al generar la guía sí se puede cambiar el almacén» (el AB se picó en EXT-002): campo `almacen` → `WarehouseCode` en
    cada línea de la entrega; vacío = el de la OV en SAP;
  - las casillas vacías no se envían (ya era así; se indica en la pantalla).
- Sin duplicar: los campos de la guía estaban copiados en la pre-guía y en la vista SAP; ahora una sola pieza
  `_guia_campos.html` que incluyen las dos.
- Prueba actualizada por la regla (serie 0001): `test_v219::test_guia_interna_001_correlativo_unico`. Nueva:
  `test_v219::test_v387_*`.

## V388 · Lupa suelta en el stock

- «¿Por qué sale esa lupa? No debería estar»: el filtro de marca lleva la búsqueda escrita en una casilla escondida
  (`q`) y `v19.js` le ponía la lupa automática. La lupa ya no se pone en casillas escondidas (arreglo general).

## V391 · Guía interna: serie antes del tipo de operación; los dos números de la última guía interna + 1

- «La serie siempre va antes del tipo de operación»; «guía interna casi siempre con transporte público»; «trae y muestra
  el número de la serie que debería seguir, igual que el Nro SUNAT»; «solo debes buscar las series de la última guía
  interna»: `guia_datos.leer_interna_sap` lee de SAP la última guía 0001 (mayor Nro SUNAT; solo lectura) y se proponen
  su número de documento + 1 (p. ej. 1901929 → 1901930) y su Nro SUNAT + 1 (28790 → 28791), los dos editables. El
  número de documento solo se envía a SAP si la encargada lo cambió (si no, lo pone SAP). Al elegir la serie 0001 la
  modalidad pasa a transporte público (se puede cambiar).
- Prueba: `tests/test_v219.py::test_v391_*`.

## V392 · Guía: el almacén de salida plegado

- «Solo ponlo como una opción abajo, que no esté expuesto; un botón para que salga»: «Cambiar el almacén de salida» va
  plegado al final (se abre solo si ya se eligió otro almacén). La nota de series dice 0001 (guía interna).

## V403 · Guía con transporte público: placa, marca, conductor y licencia a la vista pero en blanco

- «Deberían salir placa, marca, conductor, licencia: deben salir las casillas pero en blanco»: con transporte público las
  cuatro casillas se ven y vienen vacías (no se llenan con los choferes de nuestras rutas); si las completan, se guardan
  y se envían; vacías no se envían. El transportista propio solo con transporte privado.
- Corrección: en V399 la parte de «dejar las casillas limpias» no llegó a aplicarse (el paso se cortó) aunque se informó
  como hecha; quedó aplicada aquí con la regla nueva.
- Prueba: `tests/test_v219.py::test_v399_*` (actualizada a la regla V403).

## V404 · Picking avanzado recomendado (Líder Operativo, Asistente y Supervisores de Almacén)

- «No quieren registrar uno por uno: un picking recomendado, consolidado y por OV, con lotes recomendados y su fecha,
  como si todo se hubiera picado al 100 %, y solo editen lo que su hoja física dice distinto; solo supervisor, asistente
  y líder operativo». Decisiones del usuario: al confirmar pasa directo a la pre-guía; foto de la hoja física
  obligatoria; el plazo de vida del lote es el del cuadro de clientes (no 6 meses).
- `picking_avanzado.propuesta/confirmar` y pantalla `/almacen/picking/cliente/<cid>/<fecha>/<almacen>/avanzado`
  (botón «Picking avanzado (propuesto al 100 %)» en el picking del cliente). Sin reglas nuevas: propone los lotes
  recomendados de la reserva (vida útil del cliente; donde no hay, el primero utilizable que vence antes); al confirmar
  usa las mismas piezas del picking normal (iniciar con la foto, registrar como el escaneo, Todo listo y la validación).
  Lo incompleto (si se editó a menos) espera la decisión del saldo. Las filas editadas se marcan; queda auditoría
  `PICKING_AVANZADO` con lo propuesto y lo picado. Permiso nuevo `picking.avanzado` (LIDER_ALMACEN, ASIST_ALMACEN,
  SUPERV_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP).
- Pruebas: `tests/test_v196.py::test_v404_*`.

## V405 · Armar rutas: traslados agrupados y plegados

- «No va a estar así todo salido» (lista de armar rutas): cada traslado salía como grupo aparte y abierto. Ahora los
  traslados del mismo origen y destino van en un solo grupo, y todos dentro de «Traslados entre almacenes (N · kg)»
  plegado al final; las OV de clientes arriba como antes.

## V406 · Pre-guías: «ya guiada» con su número; el faltante que falta picar no dice «picó»

- «Las que ya se guiaron deben decir ya guiadas, y las OV que se han guiado, porque algunas se guían en el mismo SAP»: en
  la lista de pre-guías cada OV con guía (la del módulo o las hechas en SAP, leídas en la última actualización) muestra
  «✅ ya guiada: T001-…» (`guides.guias_de`).
- Las líneas «picó Patrick · Sin validar» eran el picking del faltante que aún no se pica: ahora dicen «faltante por
  picar el dd/mm · asignado a …».
- Prueba: `tests/test_v219.py::test_v406_*`.
- V407: «se salen las letras, no es responsivo» (vista «cómo quedaría en SAP»): una sola columna salvo pantallas muy anchas (la hoja de la guía, de ancho fijo, aplastaba la tabla de datos) y la hoja se desplaza dentro de su recuadro si no entra.

## V408 · Lote anotado que SAP ya trae: la pre-guía deja de esperar sola

- «Si ya está liquidado lo que faltaba, ya no debe aparecer el mensaje ni la nota» (lote 003806IT ya en SAP y la
  pre-guía seguía esperando la liquidación): la unión del lote anotado con el de SAP solo se hacía en algunas cargas de
  stock. Ahora también en cada revisión con SAP (`sap_vigia`, paso «lotes_ya_en_sap») y al abrir Pre-guías
  (`lote_por_liquidar.unir_ya_en_sap`). Si el lote ya está en SAP pero sin stock libre suficiente, la nota lo dice con
  números (antes decía «espera la liquidación»).
- Prueba: `tests/test_v177.py::test_v408_*`.

## V409 · Pre-guía: productos picados sin lote, FP ni FV

- «¿Por qué hay productos en la pre-guía sin lote, FP, FV?» (MQ-061 y PT-110 con 168 preparados y sin lote): los lotes
  de la pre-guía salían solo de las reservas de la línea; si una reserva se liberó o no coincidía con lo picado, la
  línea quedaba con su cantidad y sin lote. Ahora lo que falte para cubrir lo preparado se completa con lo registrado
  en el picking (lote, FP, FV del registro) al generar la pre-guía (`guides.completar_con_registros`), y las pre-guías
  aún no validadas que ya estaban así se completan al abrir Pre-guías (`guides.completar_lotes_pendientes`). Sin
  registro de picking (p. ej. el faltante con 0 preparado) sigue sin lote.
- Prueba: `tests/test_v177.py::test_v409_*`.

## V410 · Asistente de Almacén asignable al picking aunque su ficha no tenga almacén

- «Los asistentes de almacén también pueden picar, deben salir para asignarlos»: el rol ya era asignable, pero solo si su
  ficha tenía almacén. Con el almacén vacío ahora sale en ALM-001 (1560) y EXT-002 (1524) (`picking.asignables`); los
  avisos del picking siguen solo al personal con almacén.
- Prueba: `tests/test_v264.py::test_v410_*`.

## V411 · Lote ya liquidado: no restar dos veces lo guiado en SAP ni quedar trabado con cantidad 0

- «Aquí sigue así, otro ejemplo» (003806IT: en SAP 502 y 62 libres; la pre-guía de NEWREST seguía esperando):
  1. lo ocupado del lote de SAP restaba lo despachado «con guía aún no en SAP», pero solo reconocía las guías creadas por
     el módulo: las hechas directamente en SAP se restaban dos veces y el lote parecía sin stock libre
     (`lote_por_liquidar._ocupado`: también OV guiada o línea con despachado);
  2. el lote anotado quedaba con cantidad 0 y una OV aún apuntándolo (ya no salía en el stock y nunca se unía): lo que
     falta unir es lo que las OV aún tienen en él.
- Prueba: `tests/test_v177.py::test_v411_*`.

## V412 · Pre-guías: lo de 0 preparado no va en la guía; la marca «por liquidar» vieja se quita

- «Para guías o picking que quedaron en 0 porque no hay para despachar, la encargada solo elimina ese producto de la guía»:
  en la lista de Pre-guías esas filas ya no salen como parte de la guía; se listan aparte («No van en la guía (0
  preparado)»). Al enviar a SAP ya se dejaban fuera.
- La nota «La guía espera la liquidación» de la lista sale de la marca guardada en la pre-guía: si el lote ya no está
  pendiente (se liquidó y se unió), la marca se quita al abrir Pre-guías (para todos los clientes).
- Prueba: `tests/test_v177.py::test_v412_*`.

## V413 · La nota de la lista de Pre-guías sale de la misma revisión que bloquea la guía

- «¿Sigue igual o aún no se sube?»: la nota amarilla de la lista se armaba con la marca «por liquidar» guardada en la
  pre-guía, que podía quedar vieja. Ahora sale de `lote_por_liquidar.bloquea_guia` (la misma que deja o no validar):
  si el lote ya se unió con el de SAP, la nota desaparece; si falta stock libre, lo dice con números.

## V414 · Guía en SAP: campos verificados, vista previa con lo guardado y la guía recién creada visible

- «No está completando los campos» (guía creada con motivo, modalidad, fechas e indicador vacíos en SAP): después de
  crearla se lee de vuelta; lo que SAP no guardó se completa con un PATCH de esos campos (autorizado: completar en SAP
  los campos de la guía) y la pantalla dice qué quedó («Revisión en SAP después de crearla»). Si no se pudieron leer
  los campos de SAP, lo dice en rojo.
- «Cuando se guarda no se refleja abajo»: la hoja «Así se vería la guía» tomaba siempre la placa y el transportista de
  la ruta; ahora muestra lo guardado (público: transportista, placa y licencia solo si se escribieron; privado: nosotros
  con la placa guardada). También en el detalle de la pre-guía.
- «Página no encontrada» al abrir la guía recién creada (/ov/guia-sap/<docentry>): aún no había llegado con la revisión
  de SAP; ahora se arma con la lectura directa de SAP.

## V415 · Comentario de la guía con el comentario de la OV (campamento)

- «No está jalando el comentario completo… también debería jalar los campamentos»: al «Basado en Pedidos de cliente N.»
  se suma el comentario de la OV del módulo y, al enviar, el de la OV en SAP (si no estaba). Si Distribución escribió
  otro comentario, se respeta.
- Pruebas: `tests/test_v219.py::test_v414_*`, `test_v415_*`.

## V423 · Una guía por OV (nunca varias OV en una guía)

- Regla del usuario (29-dic): «una OV puede tener varias guías si se despacha por partes o incompleto, o solo 1 si sale
  completa, pero 1 guía no puede tener varias OV juntas». El envío a SAP ya creaba una guía por OV; se corrigieron los
  textos de Pre-guías que decían «N OV en una sola guía» (ahora «una guía por OV») y la validación del despacho ya no
  exige motivo cuando otra OV del mismo despacho sigue en picking (esa OV tendrá su propia guía). Pruebas de V186
  actualizadas por el cambio de regla. Se descarta la «guía conjunta» que estaba pendiente.

## V424 · Pre-guías: menos clics y guías validadas por día

- «Cuando se realiza una guía debe salir filtrado por día; demasiados clics: validar, se cierra y hay que volver abajo a
  Completar y enviar a SAP; en cambiar también hay que dar clic en editar»:
  - «Guías validadas» agrupadas por fecha de la guía (la más reciente primero), con una fila de título por día; columna
    «Cambios» con «—» si no hay y las acciones como botones en la columna «Acciones».
  - Al enviar una guía a SAP se abre directo la siguiente OV del mismo despacho que falta enviar
    (`guides.siguiente_por_enviar`), sin volver a la lista.
  - «✎ Cambiar» abre el detalle con los campos de cambio ya abiertos (`?cambiar=1`): sin el clic extra en cada lápiz.
- Prueba: `tests/test_v219.py::test_v424_*`.
