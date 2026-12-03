# Ronda V119 (03-dic-2026): stock de SAP en las partes bloqueadas del lote, quitar colaboradores desde la lista y asistencia de todo Almacén

Observaciones de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v119.py`). Parte de
`4d3b5c7`; el punto de recuperación local es la etiqueta `recuperacion/antes-v119`.

## 1. «¿De dónde jalas el stock y los lotes de SAP? No está actualizado»
Caso del usuario: el informe de números de lote de SAP tiene MP-100 lote 031023JB en EXT-002 con 2 950. En el módulo
(fumigación) el mismo lote aparece con 12 600.

### De dónde sale
- **Consulta:** la consulta guardada en SAP **`CPOPS_STOCK_LOTE`** (Service Layer, solo lectura). Lee las mismas tablas
  que el «Informe de operaciones de números de lote»: OBTQ (cantidad por lote y almacén), OBTN (lote y fechas) y OITM
  (artículo).
- **Artículos sin lote:** se leen del maestro de artículos por almacén.
- **Cada cuánto:** la sincronización automática del servidor (`SAP_SYNC_MIN`, tipos en `sap_sync_tipos`, de 06:00 a
  21:00), o el botón «Actualizar con SAP».
- **Qué hace la carga:** deja en el módulo, por lote y almacén, la cantidad de SAP. Lo que no figura en SAP queda en 0.
  Solo se cargan los almacenes habilitados en Configuración, y EXT-002 lo está por defecto.

### Por qué quedaba desactualizado
- **Lote dividido en partes:** en el módulo un lote puede tener una parte DISPONIBLE y otras partes bloqueadas (en
  fumigación, pendiente de revisión, observada).
- **La carga solo ajustaba la parte disponible:** cuando SAP tenía menos que la suma de las partes bloqueadas, dejaba
  esas partes como estaban, con un aviso que nadie veía. Así el módulo mostraba más que SAP. Es lo que calza con el lote
  en fumigación de la captura.

### Corrección
- **Ajuste a SAP:** si SAP tiene menos que las partes bloqueadas, esas partes se ajustan a lo que dice SAP (en orden de
  antigüedad, conservando su estado), y la parte disponible queda en 0.
- **Registro:** el cambio queda en las advertencias de la carga y en la auditoría («STOCK_SEGMENTO_AJUSTADO_SAP»). La
  diferencia también sigue en Conciliación SAP.
- **Cuándo se refleja:** en la próxima sincronización del stock, el lote del ejemplo quedará con lo que diga SAP.
- **Dónde:** `services/uploads._c_stock`.

## 2. Quitar o agregar colaboradores desde la lista
- **Quitar:** en Asistencia, cada fila de la lista tiene una **«×»**. Pide confirmación y el colaborador sale de la lista.
  Si tiene asistencia registrada queda inactivo y se conserva su historial; si no, se borra.
- **Agregar:** el encabezado de la tabla tiene un **«+»** que lleva al formulario.
- El formulario «Quitar a un colaborador» sigue disponible.

## 3. Todo Almacén registra su personal y su asistencia
- **Antes:** solo el Coordinador y el Asistente de Almacén podían.
- **Ahora:** también el Supervisor de Almacén, el Coordinador de Almacén MP (1524) y el Líder Operativo, con el permiso
  `asistencia.area` (bloque V119 del catálogo; `app.cli init` lo agrega en el servidor). Ven y registran al personal de
  Almacén y su asistencia en «Asistencia de mi personal».
- **No se agregó a los operarios** (Auxiliar de Almacén y Montacarguista), que son a quienes se les registra la
  asistencia.

**Sin cambios de base de datos.**

## Pruebas
- `tests/test_v119.py`: 3 pruebas.
  - La carga de SAP ajusta la parte en fumigación (12 600 → 2 950), conserva su estado y lo deja registrado.
  - Quitar a un colaborador con la «×» y el «+» para agregar.
  - Los perfiles de Almacén registran asistencia.
- Pruebas relacionadas (31 archivos de cargas de stock, conciliación y asistencia, más configuración): 414 aprobadas.
- Suite completa: **997 passed, 1 skipped** (14 min; línea base 994 + 3 nuevas, sin regresiones).
