# Ronda V82 (29-nov-2026): desembalaje de producto terminado

Fuente: el mensaje del usuario del 29-nov.

> «También debería poder tener un registro de lo que se desembala; por ejemplo, hubo un pedido de PT que fue rechazado y
> debe desembalarse para pasar a proceso nuevamente. Debe tener una opción de desembalaje y de qué lotes.»

Las pruebas usan solo datos ficticios.

## Qué se hizo
**Almacén → «Desembalaje de PT (vuelve a proceso)».** Es distinto del reempaque: el reempaque cambia la fecha, la
presentación o la calidad de un lote de PT. El desembalaje abre uno o varios lotes de PT para que su contenido vuelva a
proceso como granel o MP.

### 1. Registrar
Lo registran Almacén, la jefatura y coordinación de Logística, la Jefatura de Operaciones, la Jefatura de Producción y
Calidad (permiso `desembalaje.registrar`).

Se registra:
- **El motivo:** pedido rechazado por el cliente, devolución, observación de Calidad, vencimiento próximo u otro (este
  último con descripción).
- **La OV relacionada (opcional)** y un detalle.
- **Los lotes de PT:** se escribe el producto y aparecen todos sus lotes, de todos los almacenes, con:
  - lo que se puede desembalar;
  - el estado;
  - el vencimiento;
  - la ubicación.

  Se indica cuántas unidades de cada lote. Se pueden agregar varios productos. Los lotes en los que no se escribe
  cantidad no entran.
- **A qué vuelve:** el granel o la MP (se sugiere el de la receta del PT) y el almacén de destino.

Las unidades elegidas **quedan retenidas**: no se reservan ni se pican hasta que el desembalaje se ejecute o se anule.

### 2. Calidad decide
Calidad recibe una alerta y decide si el producto **puede volver a proceso** o **no procede**. Si no procede, debe dar el
motivo y las unidades se liberan.

Esta revisión de Calidad se puede apagar con el parámetro «desembalaje_requiere_calidad», que está propuesto como
encendido, igual que en el reempaque.

### 3. Ejecutar
Quien ejecuta los reempaques (Producción o Almacén, permiso `desembalaje.ejecutar`) recibe la alerta y registra:
- los kg recuperados;
- la merma (si no la escribe, se calcula contra los kg que contenían los PT);
- el lote del granel o MP recuperado (sugerido «DES-n»);
- qué se hizo con el empaque;
- una observación.

Al registrarlo:
- Se **descuentan las unidades de los lotes de PT**.
- Se **crea o aumenta el lote de granel o MP** en el almacén de destino como **Pendiente de revisión**. Calidad debe
  liberarlo antes de usarlo y recibe la alerta.
- No se permite recuperar más kg de los que contenían los PT (con 2 % de tolerancia).

## Trazabilidad
- Cada desembalaje guarda los lotes de PT de origen con su almacén, unidades, kg, fecha de producción y vencimiento.
  También guarda el lote resultante, los kg recuperados, la merma (kg y %) y quién hizo cada paso y cuándo.
- El lote resultante tiene como origen «DESEMBALAJE-n».
- La pantalla del desembalaje muestra el flujo «lotes de PT → granel o MP» y el estado actual del lote recuperado, con
  enlace al stock.
- Cada paso queda en la auditoría: registrado, decisión de Calidad, ejecutado o anulado.

## Por decidir
| Punto | Situación |
|---|---|
| Revisión de Calidad antes de desembalar | Encendida, propuesto como en el reempaque. Se apaga en el parámetro «desembalaje_requiere_calidad». |
| Envío a SAP | El desembalaje mueve el stock del módulo. El documento de SAP (salida del PT y entrada del granel) aún no se genera: hay que definir con Finanzas o Sistemas qué transacción usar. |

## Pruebas
`tests/test_v82.py`: 4 pruebas.
- Flujo completo con trazabilidad y retención.
- Validaciones, anulación y rechazo de Calidad.
- Pantallas.
- Lotes sin cantidad.

Además se probó en el navegador (celular) de punta a punta: registrar, decisión de Calidad y ejecución.

Suite completa: 847 pruebas aprobadas y 1 fallida, `test_v70::test_regla_de_calidad…`. Falló una sola vez, justo cuando
el reloj cambiaba de día a medianoche. Pasa en tres repeticiones y con su archivo completo (13 de 13), y no usa el
desembalaje.
