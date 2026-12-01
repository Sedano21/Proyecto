# Ronda V90 (01-dic-2026): la programación de distribución se sube en el formato de la empresa

## Observación

«En la parte de subir Excel, en "Suba su programación" de distribución, debe poder subirse en ese formato en Excel para
que lo reconozca, y no pedir obligatorio placa ni OV, sino permitir subir el archivo» (foto del Excel diario: TRANSPORTE ·
CLIENTE · PESO · DIRECCIÓN · HR CITA · HR SALIDA PROGRAMADA · PERSONAL, con el día y la fecha arriba).

## Qué se hizo

En **Distribución → Subir mi programación en Excel** se acepta, además de la plantilla del módulo, el formato de siempre
de Distribución.

**Cómo se lee el archivo**
- **Columna TRANSPORTE:** la unidad, por ejemplo «HYUNDAI CBB883». Puede estar en celdas combinadas que abarcan sus filas.
- **Un bloque por día:** cada día lleva el nombre del día y la fecha arriba, y las columnas CLIENTE · PESO · DIRECCIÓN ·
  HR CITA · HR SALIDA PROGRAMADA · PERSONAL. Puede haber varios días uno al lado del otro y se leen todas las hojas del
  libro.
- **Cada unidad de cada día es una ruta.**

**Placa y personal (no son obligatorios)**
- **Placa:** se toma del texto de TRANSPORTE si coincide con una unidad de Flota. Si no coincide, la ruta se crea sin
  unidad, con un aviso.
- **PERSONAL:** el nombre que coincide con un chofer registrado es el chofer, y los que coinciden con auxiliares de
  despacho son los auxiliares. Los nombres no registrados se avisan y no impiden la carga.
- La ruta sin unidad o sin chofer queda con el aviso «Falta asignar…». Para confirmarla hay que completarlos en la ruta,
  como en cualquier ruta.

**Clientes y OV (la OV no es obligatoria)**
- Si el cliente tiene una OV por despachar ese día, la OV se agrega a la ruta.
- Si no, va como **carga sin OV** con su dirección, peso y hora de cita. Por ejemplo, un recojo de mercadería.
- «UT DISPONIBLE» (unidad libre) no es una parada.

**Fechas pasadas**
- Los días anteriores a hoy no se cargan, porque las rutas no se registran en fechas pasadas. La revisión dice cuántas
  unidades se omitieron y de qué días.

**Se mantiene igual**
- Primero se revisa y nada se guarda. Luego se confirma y se crean las rutas sin problemas.

**Corrección relacionada**
- Una ruta que solo lleva carga sin OV ya se puede confirmar. Antes daba «La ruta no tiene paradas».

## Técnico

- `rutas_excel.leer_empresa` y `rutas_excel._agrupar_empresa`: lectura del formato de la empresa. `procesar` la usa
  cuando el archivo no es la plantilla.
- `rutas_manual.create_manual(..., sin_unidad_ok=True)`: la ruta se crea sin unidad ni chofer, con aviso.
- Pruebas: `tests/test_v90.py`, con un archivo ficticio en ese formato.
