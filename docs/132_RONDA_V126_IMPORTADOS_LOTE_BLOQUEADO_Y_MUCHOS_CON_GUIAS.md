# Ronda V126: lo importado no se fumiga, no se pica un lote bloqueado para el cliente, destinatarios y «MUCHOS» con guías

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V126 (destinatarios de `PICKING_LOTE_BLOQUEADO`)

## 1. Lo importado no pasa a fumigación (respuesta «A»)
**Regla:** un lote es **importado** cuando Calidad registró su recepción como importación **en el módulo** con ese lote. Sirve cualquiera de estas dos vías:
- el formato REG-CAL-005 generado en el sistema;
- el informe subido con el tipo «Importación» (V122), indicando producto y lote.

**Qué cambia para esos lotes:**
- No entran al «Planeamiento de fumigación» ni generan avisos de fumigación próxima. Solo entran si Calidad programa una fumigación a mano.
- El aviso de tiempo máximo de almacenamiento ya no dice «evaluar fumigación», sino «lote importado (no pasa a fumigación): evaluar estado No utilizable».

**Límite:** el seguimiento de importaciones no guarda el lote. Un lote importado sin informe de recepción con su lote no se reconoce como importado.

## 2. No se pica un lote bloqueado para el cliente de la OV
- Si Calidad restringió el lote para ese cliente («solo a…» que no lo incluye, o «excepto…» que lo incluye), **no se puede registrar como picado** para sus OV. Aplica por OV, por cliente, con escaneo y desde la OV.
- El mensaje indica que se use «Cambiar lote».
- Para otros clientes, ese lote se pica normalmente.
- El picking sí se puede iniciar, para poder cambiar el lote. Al iniciarlo llega la alerta V125.
- Con un lote no disponible (observado, en fumigación…) se mantiene la alerta de V125, sin bloqueo.

## 3. Destinatarios de «Se está picando un lote bloqueado por Calidad»
- **Se mantienen:** Calidad (Jefatura, Supervisión y Asistente).
- **Se agregan:** Líder, Supervisión y Coordinación de Almacén (1560 y 1524), Jefe de Logística y Jefe de Operaciones.

## 4. «MUCHOS» con las guías de SAP (trazabilidad)
**Cuándo se marca:** la línea de la programación con «MUCHOS» (o «VARIAS»…) que no se pudo resolver con las OV del día queda marcada con el cliente.

**Qué se registra:**
- Cada minuto, junto con las verificaciones, se contrasta con las **guías de SAP** (entregas) del día de la ruta.
- Las OV de ese cliente que salieron ese día quedan registradas en la línea, en el historial de la ruta y en la auditoría (`RUTA_VARIAS_OV_GUIAS`).
- En la ruta se ve «OV según las guías de SAP: …».

**Alcance:**
- Aplica a las rutas de los últimos 7 días, también a las ya cargadas antes de esta ronda, como la del 04/12.
- Solo deja la trazabilidad. Esas OV ya salieron con su guía: no se agregan como paradas.

## Archivos
`app/services/quality.py` (`lotes_importados`, `es_importado`), `app/services/scheduler.py`, `app/services/picking.py`
(`restringido_para`), `app/services/orders.py`, `app/catalogs.py`, `app/services/rutas_excel.py`
(`trazar_varias_por_guias`, `seguimiento_programacion`), `app/services/ruta_puntos.py`, `app/templates/_v99_puntos.html`,
`tests/test_v126.py`.
