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

## V91: subir la programación como imagen (foto o captura)

**Observación:** «también permite que pueda subir en imagen, por favor».

**Qué se hizo.** En la misma pantalla se puede subir una **foto o captura** de la programación, en JPG, PNG o WEBP de
hasta 5 MB.
- La imagen se lee con la API de Claude (visión). La respuesta es un JSON con un esquema fijo: días, unidades y filas
  con CLIENTE, PESO, DIRECCIÓN, HR CITA, HR SALIDA y PERSONAL. Se transcribe lo que se ve, sin completar datos.
- Lo leído pasa por **la misma revisión** que el Excel: placa y personal reconocidos, OV del cliente si la hay, carga sin
  OV si no, días pasados omitidos. Nada se guarda hasta confirmar.
- Lo leído se guarda junto al archivo. Al confirmar no se vuelve a leer la imagen, y por eso no hay un segundo cobro de
  la API.
- Si algo se leyó mal, se corrige en la ruta después de crearla, o se sube el Excel.

**Para activarlo en el servidor (Sistemas)**
1. Instalar las dependencias actualizadas (`pip install -r requirements.txt`, que ahora incluye `anthropic`).
2. Definir la variable de entorno `ANTHROPIC_API_KEY` con la clave de la API de Anthropic.
3. Opcional: definir `RUTAS_IMAGEN_MODELO` para elegir el modelo. Por defecto es `claude-opus-5-5`.

**Sin la clave**, la pantalla dice que la lectura de imágenes no está activada y se sigue usando el Excel.

**Importante:** la imagen se envía a la API de Anthropic para leerla. Contiene nombres de clientes, direcciones y
personal. Activarla es decisión de la empresa. Cada lectura tiene costo según el uso de la API.

Pruebas: `tests/test_v90.py::test_programacion_desde_una_imagen`. La lectura de la imagen está simulada: no se llama a
la API.

## V96: lo que se sube (Excel o imagen) son las rutas, prima, y le llega a los choferes

**Observación:** «Del Excel de la programación de distribución, eso considera como rutas y que le llegue a los choferes;
primero es lo que cargan en Excel o imagen, eso es lo que prima».

**Qué se hizo**

- Lo subido en **Excel o imagen** crea las **rutas del día**. Con ellas siguen la carga, la salida y la entrega.
- **Lo subido prima** sobre lo que no está confirmado:
  - Se anulan las rutas aún no confirmadas de ese día que usan la misma unidad o el mismo chofer, sean propuestas del
    sistema o de una carga anterior.
  - Se anulan las rutas que venían de una carga anterior de Excel o imagen del mismo día. Volver a subir el archivo
    corregido reemplaza la programación anterior, sin duplicar.
  - Las OV que estaban en otra ruta no confirmada pasan a la ruta subida.
  - En la revisión se ve qué rutas reemplaza cada una.
- Las rutas **ya confirmadas** (o en ruta) no se tocan. Esas se cambian con el lápiz de la ruta.
- Al confirmar la carga, **a cada chofer y auxiliar le llega un aviso**: «Tiene ruta el dd/mm: #ruta · unidad · hora de
  salida», con sus clientes. La ruta aparece en su «Mi ruta».

Pruebas: `tests/test_v90.py::test_lo_subido_prima_y_le_llega_al_chofer` y `tests/test_v80.py`.
