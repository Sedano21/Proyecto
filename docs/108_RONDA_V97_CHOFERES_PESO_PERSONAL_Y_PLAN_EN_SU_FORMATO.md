# Ronda V97 (01-dic-2026): choferes de prueba, peso, OV, PERSONAL, zona limpia, checklists y plan de Producción

Observaciones del usuario del 01-dic-2026. Solo datos ficticios en demo y pruebas (`tests/test_v97.py`).

| # | Observación | Qué se hizo | Dónde |
|---|---|---|---|
| 1 | «Desvincular las rutas de los choferes de prueba y del chofer Jhonn Jaramillo; reasignarlas o eliminarlo» | Al eliminar una unidad o un conductor en **Flota** hay una casilla **«Quitarlo de sus rutas»** (marcada por defecto). Las rutas activas (propuesta, confirmada, en ruta) quedan sin ese chofer/unidad, con el cambio en el historial de la ruta y el aviso «asigne otro con el lápiz». Sin la casilla, el sistema sigue impidiendo eliminar lo que está en una ruta activa. | `fleet.eliminar(..., desvincular=True)`, `fleet.html` |
| 2 | «Poder editar el peso en las rutas» | En el lápiz de la ruta, cada OV tiene su **peso (kg)** editable. El cambio queda en el historial («peso OV …») y ya no lo reemplaza el peso calculado de la OV. | `rutas_manual.modify` (`peso_<parada>`), `_ruta_v22.html`, `distribution.sync_order_route` |
| 3 | «Si no tiene OV que salga sin OV de referencia y luego permita editarla» | Las filas de la programación sin OV entran como **carga sin OV** (si el PESO no es número, p. ej. «6 PALLETS», se conserva en la descripción). En el lápiz, cada línea sin OV tiene el campo **OV**: al escribir el número (con sugerencias de las OV pendientes) la línea pasa a ser una parada con esa OV. | `rutas_excel._agrupar_empresa`, `rutas_manual.modify` (`libre_ov`) |
| 4 | «Basarse en PERSONAL: el primero es el chofer y luego los auxiliares» | En la columna PERSONAL el **primer nombre es el chofer** y los siguientes son **auxiliares**. Si el chofer no está en Flota, la ruta lo muestra por su nombre con el aviso de registrarlo o asignarlo; los auxiliares no registrados se avisan. | `rutas_excel._agrupar_empresa` |
| 5 | «Producción: referencia rango configurable para Jefe y Asistente de Producción» | El rango de referencia de capacidad (antes fijo 80 %–100 %) son los parámetros `plan_capacidad_min_pct` y `plan_capacidad_max_pct`. En **Planeamiento** el Jefe y el Asistente de Producción lo cambian en «Rango de referencia de capacidad»; las marcas en rojo usan ese rango. Queda en el historial de parámetros y en auditoría. | `prod.plan` (`accion=rango`), `prod_plan.html`, `catalogs.py` |
| 6 | Plan de Producción «que jale la información como ellos rellenan su Excel» | El Excel (hoja PROGRAMACION) ya se leía completo (las 16 columnas). Ahora el **Planeamiento diario** muestra primero **«Programación del día como en su Excel»**: mismas columnas y mismo orden de filas del archivo, agrupadas por LINEA, con **PROGRAMADO** (casilla) y **EJECUTADO** (lista) que se marcan ahí mismo como en el Excel. «Editar todas las columnas» lleva al plan semanal. | `plan_semanal.del_dia`, `plan_semanal.marcar`, `prod.plan` (`accion=marcar_fila`) |
| 7 | «Los choferes de la carga: tomar foto a la zona que dejen limpia» | En **Mi ruta**, con la ruta confirmada (antes de salir), el chofer o auxiliar sube **una o varias fotos de la zona de carga limpia**; se ve el aviso hasta que se registre. Las fotos quedan en la ruta (etapa «Foto de la zona de carga limpia»). | `dist.my_route` (`accion=zona_limpia`), `despacho.ETAPAS_FOTO`, `v79_mi_ruta.html` |
| 8 | «Checklist vehicular diario: no le carga al coordinador de distribución lo que cargan los choferes» | La pantalla del checklist diario muestra «Checklists diarios de hoy (todos los conductores)» también a quien programa o edita rutas (Coordinación y Asistencia de Distribución, Jefatura de Operaciones). | `distribucion_v12.daily_checklist` |

## Lo que se hace en el servidor (no desde el código)

No tengo acceso a la base de producción. Para quitar a los choferes de prueba y a Jhonn Jaramillo: **Distribución → Flota →
eliminar el conductor** con motivo y la casilla «Quitarlo de sus rutas» marcada (y «desactivar su usuario» si corresponde).
Sus rutas activas quedan sin chofer para reasignarlas con el lápiz. Si tienen historial quedan «de baja» (no se borra el
historial).

## Verificación

`tests/test_v97.py` (5 pruebas) y la suite completa.
