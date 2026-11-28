# Ronda V80 (28-nov-2026): programación de rutas por Excel (Coordinador de Distribución)

Fuente: el mensaje del usuario del 28-nov.

> «En programación de rutas, el coordinador debería poder subir su Excel de programación porque a veces lo programa un
> día antes del despacho. Está bien que el sistema genere la propuesta de rutas, pero también le debería dejar hacer su
> planificación si él lo quiere subir por Excel hasta que se acostumbre con el sistema, con chofer, auxiliar, etc.»

## Qué se hizo
En «Programación y rutas», junto a «Generar propuesta de rutas», hay un botón nuevo: **«Subir mi programación en
Excel»**. Lo usa quien tiene el permiso de programar distribución.

### 1. Plantilla
Se descarga para la fecha de despacho elegida, que puede ser mañana o cualquier día siguiente.

Viene llena con:
- **Las OV por programar hasta esa fecha:** registradas, aprobadas, evaluadas, en preparación o preparadas. Se incluyen
  aunque el picking no haya terminado, porque se programan con anticipación. Las de recojo en almacén no van.
- **Lo que el sistema ya propuso para esa fecha:** ruta, orden, placa y chofer. Así el coordinador corrige en lugar de
  empezar de cero.

Columnas:
- Fecha despacho
- Ruta
- Orden
- OV
- Traslado
- Cliente, distrito y peso (solo de referencia)
- Placa
- Chofer
- Auxiliar 1 y Auxiliar 2
- Hora salida
- Zona
- Transporte (CHOFER o TERCERO)
- Costo y proveedor del tercero

Placa, chofer, auxiliares y transporte se eligen de **listas desplegables** que salen de la hoja «Datos»: la flota, los
choferes disponibles y los auxiliares de despacho activos. También se pueden escribir: el nombre se reconoce sin tildes
ni mayúsculas.

### 2. Subir y revisar
- Las filas con el mismo valor en «Ruta» forman una ruta. Si «Ruta» está vacía, se agrupan por placa.
- **Primero se revisa sin guardar nada.** Cada ruta aparece en una tarjeta con su placa, chofer, auxiliares, hora, peso
  y las OV en el orden de visita, marcada OK o con sus problemas.
- Se avisa, por ejemplo, si:
  - la OV no existe o está dos veces;
  - la placa no está en Flota;
  - el chofer no está registrado, o el nombre coincide con varias personas;
  - la misma placa o el mismo chofer están en dos rutas del archivo;
  - la unidad ya tiene ruta ese día o no tiene SOAT vigente;
  - el chofer o el auxiliar están de vacaciones o con descanso;
  - la fecha ya pasó;
  - es un día no laborable de Distribución;
  - hay sobrecarga.
- Se aceptan .xlsx y CSV. La cabecera puede no estar en la primera fila.

### 3. Crear
- «Crear N ruta(s)» crea solo las rutas que están bien. Las que tienen problemas se corrigen en el Excel y se suben de
  nuevo: las ya creadas no se duplican.
- Cada ruta se crea con las mismas reglas que la ruta manual del módulo. Queda como ruta registrada por Distribución, con
  la nota «Programada desde el Excel …», y sigue el flujo normal: confirmación, carga, Seguridad y salida.
- Si una OV estaba en una ruta propuesta por el sistema, pasa a la ruta del Excel. Si la propuesta queda vacía, se anula.
  Las rutas ya confirmadas no se tocan.
- Se envía la alerta de «Programación de distribución» de esa fecha con el resumen, y queda en la auditoría.

## No cambia
- «Generar propuesta de rutas» sigue igual. El coordinador elige cómo programar: con la propuesta, a mano o con su
  Excel.

## Por decidir
| Punto | Situación |
|---|---|
| Formato propio del coordinador | Se reconocen nombres de columna habituales (OV / Pedido, Placa / Unidad, Chofer / Conductor, Auxiliar / Ayudante, etc.). Si su Excel actual tiene otra forma, enviarlo para leerlo tal cual. |

## Pruebas
- `tests/test_v80.py`: 7 pruebas, sobre:
  - la plantilla con OV, listas y propuesta;
  - revisar sin guardar y crear para el día siguiente, con orden de visita, hora, auxiliares y sin duplicar;
  - los errores por fila y entre rutas;
  - la fecha pasada y la cabecera irreconocible;
  - la OV tomada de la propuesta del sistema;
  - la pantalla, la descarga y el acceso;
  - la ruta de práctica en el menú.
- Probado en el navegador: se descarga la plantilla, se completa, se sube, se revisa y se crean las 2 rutas.
- Suite completa: 832 pruebas aprobadas.

## Ruta de práctica en el menú
La ruta de práctica de V79 solo se abría desde «Mi ruta». Ahora también está en el menú:
- **«Ruta de práctica (capacitar choferes)»**, en Distribución, para quien programa o supervisa la carga. Sirve para
  capacitar a los choferes.
- **«Practicar mi ruta (ejemplo)»**, debajo de «Mi ruta», para el chofer y el auxiliar.
