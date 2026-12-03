# Ronda V106 (03-dic-2026): Calidad — zonas que no se fumigan y registro de fumigaciones pasadas

Observaciones de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v106.py`). Parte de
`b77f5e0`; el punto de recuperación local es la etiqueta `recuperacion/antes-v106`.

## 1. «En zonas de fumigación borra el tema de los baños, no fumigamos los baños»
- La lista «Zona (lugar de la fumigación)» de Calidad mostraba todas las zonas de saneamiento, incluidos los servicios
  higiénicos (zona de área común creada en V86 para la limpieza).
- **Qué se hizo:** se excluyen de esa lista las zonas del parámetro nuevo **`fumigacion_zonas_excluidas`**.
  - Valores por defecto: «SERVICIOS HIGIENICOS», «SS.HH», «SSHH» y «BAÑO».
  - Basta parte del nombre, sin importar tildes ni mayúsculas, así que se puede ajustar en Configuración si la zona se
    llama distinto.
- **La zona no se borra ni se desactiva:** sigue existiendo para Mantenimiento › Limpieza.
- **Dónde:**
  - formulario de registros de Calidad (`calidad.py`, formato de fumigación);
  - bandeja de Calidad (`calidad_v13.py`);
  - función común `quality.zonas_fumigacion`.

## 2. Fumigaciones pasadas desde Almacén › Stock
Pedido: «que Calidad pueda registrar fumigaciones pasadas desde Almacén › Stock: seleccionar el lote, fumigado total o
parcial (cantidad si es parcial), fecha de inicio y de fin, para saber cuándo se fumigó, cuántas veces y cuántos días».

- **Formulario:** en la lista de lotes de **Almacén › Stock y reservas**, cada lote tiene «Registrar fumigación pasada».
  - **Quién lo usa:** solo Calidad (permiso `calidad.registrar`).
  - **Campos:**
    - total o parcial; si es parcial, la cantidad fumigada;
    - fecha de inicio y fecha de fin;
    - zona y observación, opcionales.
- **Validaciones:**
  - la fecha de fin no puede ser anterior al inicio;
  - no se aceptan fechas futuras: una fumigación en curso o programada se registra como siempre, en Calidad ›
    Liberación y registros;
  - la cantidad es obligatoria y mayor que cero si es parcial.
- **Cómo se guarda:** es un registro del formato de fumigación REG-BPM-CAL-005 con la fecha de fin, marcado como
  **histórico**.
  - Cuenta en el historial de fumigaciones del lote y en los reportes de Calidad.
  - **No cambia el estado del lote** ni inicia el control de «producto fumigado almacenado» (alertas a los 15 y 20
    días): es un registro interno de algo que ya pasó.
- **Historial en cada lote:** «Fumigado N veces», con cada fumigación (inicio → fin, días, total o parcial y cantidad,
  zona, quién la registró). Se marcan las registradas después de ocurridas. Lo ve todo quien accede a Stock.
  - Incluye las fumigaciones registradas por la vía normal.
  - Los días son la diferencia entre la fecha de fin y la de inicio.
- **Dónde:**
  - `quality.registrar_fumigacion_historica`;
  - `quality.fumigaciones_de_lotes`;
  - `quality.register`: lo histórico no pasa por `_apply_fumigation`;
  - ruta `alm.lot_fumigation_history`;
  - `stock.html`.

**Base de datos:** sin migración (se usa la tabla de registros de Calidad). Se agregó un parámetro en el catálogo
(bloque V106), que `app.cli init` añade en el servidor sin pisar lo configurado.

## Pruebas
- `tests/test_v106.py`: 4 pruebas.
  - Zonas excluidas, también en la pantalla de Calidad, y la zona sigue activa para limpieza.
  - Fumigación pasada parcial y total, sin cambio del lote.
  - Validaciones.
  - Pantalla de Stock: Calidad registra; Almacén ve el historial pero no registra (403).
- Pruebas relacionadas (22 archivos de fumigación, Calidad, Stock y zonas, más migraciones y configuración): 344
  aprobadas y 1 omitida (la de siempre).
- Suite completa: **950 passed, 1 skipped** (14 min; línea base 946 + 4 nuevas, sin regresiones).

## Decisión tomada (a confirmar con el usuario)
La fumigación pasada **no** activa el control de producto fumigado almacenado: con una fecha antigua dispararía de
inmediato las alertas de 15 y 20 días. Si se quiere que la última fumigación registrada así también cuente para ese
control, es un cambio pequeño.
