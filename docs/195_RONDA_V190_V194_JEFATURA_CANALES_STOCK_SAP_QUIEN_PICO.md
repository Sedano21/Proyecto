# Rondas V190–V194 (16-dic-2026)

## V190: Jefatura de Operaciones con todos los permisos de las áreas de Operaciones

- **Pedido:** «Jefatura de Operaciones: ejecutar todo de todos los perfiles de distribución, almacén, logística y producción… ¿en todo el sistema? Sí».
- `seed._jefe_operaciones_todo()` agrega a `JEFE_OPERACIONES` todos los permisos que tienen en la base los perfiles de las áreas Distribución, Almacén, Logística y Producción. Eso incluye los del catálogo y los dados en Configuración.
- Corre en cada actualización (`sync_catalogs`) y en una base nueva (`seed_catalogs`). Solo agrega lo que falta, no quita nada, y queda en la auditoría (`PERMISOS_JEFE_OPERACIONES`).
- Hoy son 59 permisos nuevos: asignar y validar picking, distribución, guías, producción, liquidaciones, recepción, entre otros.
- Los comportamientos que el código decide por el código del perfil (no por permiso) no cambian.

## V191: listados de OV por ejecutivo y canal

- **Pedido:** «¿Los listados y reportes de OV se limitan por el canal del ejecutivo? Sí, por ejecutivo. Al coordinador, jefe y gerente les sale todo, al igual que a Almacén, Calidad, Jefatura de Operaciones y Jefatura de Logística».
- En el listado de OV, cuando el ejecutivo pide ver «todas» (`mias=0`), ahora ve sus OV y las de clientes de sus canales. Si no tiene canal asignado, solo las suyas. Antes veía todas.
- Los demás perfiles ven todo. Los informes que ya mostraban al ejecutivo «lo suyo» siguen igual, y el detalle de la OV ya estaba limitado al canal (V148).

## V192: Stock y reservas: grupo de artículo y orden por cantidad de SAP

- En «Lotes» hay chips **Grupo: Todos · GR · MP · MQ · PT · AB** (por el prefijo del código).
- El encabezado **Cant. SAP** ordena de mayor a menor (▼) o de menor a mayor (▲). Se combina con los filtros de almacén, estado y búsqueda.

## V193: capacidad por almacén frente a SAP

- `semaforo_lotes.kg_sap_ultima_carga()` calcula los kilos por almacén de la última carga de stock de SAP confirmada (filas tal como vinieron, sin las excluidas).
- En «Capacidad por almacén», debajo de las toneladas del módulo, se ve **«SAP: N t»** y, si difieren más de 1 %, **«dif. ±N»** en rojo.
- Sirve para verificar el 1524 directamente en el sistema.

## V194: quién picó cada SKU

- **Pedido:** «que figure qué usuario picó cada cosa o SKU, porque a veces a varios se asigna un mismo picking».
- La persona y la cantidad salen de los registros de picking, y se ven en tres lugares:
  - **Escaneo:** «Picó: Juan 20 · Pedro 10», que se actualiza con cada escaneo.
  - **Tabla MANUAL de la OV:** debajo de «Registrado».
  - **Lista consolidada del cliente:** debajo de «Pickeado».

## Archivos

- `app/seed.py` y `app/catalogs.py`.
- Servicios: `app/services/semaforo_lotes.py`, `app/services/picking.py` y `app/services/picking_cliente.py`.
- Vistas: `app/views/comercial.py` y `app/views/almacen.py`.
- Plantillas: `stock.html`, `v130_semaforo_lotes.html`, `_v193_sap.html` (nueva), `_v155_escaneo.html`, `picking_task.html` y `picking_cliente.html`.
- `app/static/style.css` (versión 1.6.9).
- Pruebas: `tests/test_v190.py`, `tests/test_v191_192.py` y `tests/test_v193_194.py`. Por el cambio de permisos autorizado se actualizaron `test_controles::test_matriz_permisos_reglas_documentadas` y `test_v17::test_jefatura_de_operaciones_y_despacho_parcial` (ahora valida conteos).

Sin migración.

## V198 (16-dic-2026): grupos EN, ME y SU

- **Pedido:** «acá faltan los códigos EN y ME para los filtros… agrega también el SU».
- Los chips de grupo de «Stock y reservas» (`GRUPOS_STOCK`) y el filtro de «Pendiente por producto» (`pendiente_producto.GRUPOS`) ahora incluyen **EN** y **SU** (insumos y suministros) y **ME** (desmedro).
- Prueba: `tests/test_v191_192.py::test_v198_grupos_en_y_me`.
