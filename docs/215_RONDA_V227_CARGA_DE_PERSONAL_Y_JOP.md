# Ronda V227: carga de personal desde Excel y Jefatura de Operaciones con todas las áreas (17-dic-2026)

## Pedido del usuario

> Este archivo se quiere cargar desde la parte de Almacén para que se registre el personal (Almacén → Asistencia de personal), pero indica que no hay nombres, cuando claramente el archivo sí los contiene. Y recuerda también que el Jefe de Operaciones puede visualizar todo lo de las demás áreas y ejecutar todo también.

## Causa

La carga de colaboradores (`attendance.import_workers`) leía el encabezado (Nombre, Documento, Puesto, Externo) **solo en la primera fila**. El archivo del usuario tiene **una fila vacía arriba** y el encabezado en la segunda, así que no encontraba la columna «Nombre» («Falta la columna Nombre»).

## Qué cambia

- **El encabezado se busca en las primeras 15 filas.** Valen «Nombre», «Nombres», «Colaborador», «Apellidos y nombres», «Nombres y apellidos», «Trabajador» o «Personal».
- El documento acepta también «Nro documento». Los espacios de más en el puesto se quitan.
- Las filas de resumen (TOTAL, DM, VACACIONES…) se siguen saltando.
- El personal se registra en el área elegida (Almacén) cuando carga la Jefatura de Operaciones.
- **Jefatura de Operaciones con todas las áreas** (`JOP_TODO_AREAS`):
  - además de Distribución, Almacén, Logística y Producción (V190), recibe los permisos de Calidad, Comercial, Compras, Importaciones, Mantenimiento, Seguridad, Facturación, Finanzas, Gestión Humana y Operaciones;
  - **salvo Sistemas** (usuarios, configuración, integraciones) **y Gerencia** (decisiones de Gerencia General);
  - se aplica en cada actualización y solo agrega lo que falta, sin quitar nada; queda en la bitácora.

## Archivos

- `app/services/attendance.py` y `app/catalogs.py`.
- `tests/test_v227.py`: 2 pruebas.

Sin migración.
