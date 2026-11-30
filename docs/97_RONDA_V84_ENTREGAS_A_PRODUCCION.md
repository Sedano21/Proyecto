# Ronda V84 (30-nov-2026): entregas de Almacén a Producción según el plan y su traslado en SAP

Pedido del usuario: «con la planificación de Producción llegue una alerta a almacén para qué cosas debe entregarle y en
qué fecha y poder registrar qué le va entregando, y validar si el traslado ya está en el SAP o solo en el módulo».

## Lo que ya existía (V72) y se mantiene

- Al cargar o cambiar el plan, Almacén recibe la alerta «Materiales para Producción» con qué entregar y cuándo (el día de
  producción menos `plan_almacen_anticipacion_dias`), calculado con la lista de materiales de cada producto del plan.

## Lo nuevo

1. **Recordatorio del día.** Tarea programada `entregas_produccion_hoy`: cada día avisa a Almacén lo que toca entregar
   ese día y aún está pendiente (una alerta por día).
2. **Registro de entregas** en «Materiales para Producción» (botón «Entregar» por material): cantidad (puede ser en
   partes), lote, línea, quién recibe, observación. La tabla muestra requerido, entregado, pendiente y el estado
   (Pendiente, Parcial, Entregado). Las entregas se pueden anular con motivo. Queda auditoría de cada acción.
3. **¿En SAP o solo en el módulo?** Cada entrega indica con qué se movió el material:
   - traslado del módulo (vinculado): pendiente de enviar a SAP, enviado (con número de documento) o con error;
   - traslado hecho directamente en SAP: se anota el número de documento (DocNum);
   - ninguno: «Solo en el módulo».
   «Verificar en SAP» (por entrega o todas a la vez) consulta SAP **solo en lectura** (`StockTransfers`) y confirma que
   el documento existe y que trae ese material y esa cantidad; si no, lo marca como «no encontrado» o «con diferencia».
4. Resumen arriba de la tabla: materiales entregados, parciales, pendientes, entregas con traslado en SAP y solo en el
   módulo.

## Límites (registrados)

- Registrar la entrega **no mueve stock**: el stock lo mueve el traslado (del módulo o de SAP). Así no se descuenta dos
  veces.
- Si la conexión con SAP no está configurada en el servidor, la verificación indica que no se puede consultar.
- Si el plan cambia después de registrar una entrega, la entrega se lista aparte como «ya no coincide con el plan».

## Permisos

Nuevo permiso `produccion.materiales_entregar` (DEFINIDO): Coordinación de Almacén 1524 y 1560, Supervisión, Líder
Operativo, Asistente y Auxiliar de Almacén, Jefatura y Coordinación de Logística y Jefatura de Operaciones. Producción
ve el avance (permiso existente `produccion.materiales_plan`) pero no registra entregas.

## Técnico

- Modelo `PlanMaterialDelivery` (tabla `plan_material_deliveries`), migración `0067_v84`.
- Servicio `app/services/entregas_produccion.py`; rutas en `app/views/produccion.py`; pantalla
  `v72_plan_materiales.html`.
- Pruebas `tests/test_v84.py` (SAP simulado, solo lectura). Solo datos ficticios.
