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

## Pendiente

**Caso 4 (sin sticker o ilegible):** necesita definir quién asigna el lote real (Inventarios o Calidad) y desde qué pantalla. Mientras tanto se usa «¿No encuentra el lote en ALM-001?» escribiendo lo que se lea del sticker.

## Archivos

- `app/services/picking.py` (`tomar_lote`, `_avisar_validador`, `_avisar_fechas`), `picking_validacion.py`, `lote_por_liquidar.py` (`bloqueados_calidad`) y `picking_cliente.py`.
- `app/views/almacen.py`.
- Plantillas `picking_cliente.html`, `_v155_escaneo.html`, `picking_schedule.html` y `base.html`.
- `app/static/style.css` (versión 1.8.4).
- `app/catalogs.py`: alertas y parámetros.
- `tests/test_v228.py`: 4 pruebas; `tests/test_v229.py`: 2 pruebas.
- V229: `app/services/picking_casos.py` (nuevo), `lote_por_liquidar.py` (vuelve el lote al cargar stock) y la plantilla `_v229_casos.html`.

Sin migración.
