# Ronda V120 (04-dic-2026): lo que trae SAP se aplica solo y tal cual, sin validación de un área

Observación del usuario del 04-dic-2026 (muy importante, repetida varias veces), con su aclaración. Solo datos
ficticios en pruebas (`tests/test_v120.py`; SAP simulado; actualizadas `tests/test_v46.py`). Parte de `b840097`; el
punto de recuperación local es la etiqueta `recuperacion/antes-v120`.

## Observación del usuario
- **El problema:**
  - el stock no se actualizaba con los lotes de SAP B1, y en el picking se mostraba información que no era verídica;
  - en «Datos de SAP», el stock por lote estaba «Validado con errores» por 2 lotes con la fecha mal digitada en SAP;
  - hasta que alguien no validara, no se reflejaba nada de lo que pasa en el día.
- **Pedido:**
  - actualizar automáticamente sin que un área valide;
  - lo mismo para el resto de la información;
  - comunicación bidireccional;
  - traer solo cuando hay un cambio en SAP.
- **Aclaración:**
  - todo lo que se traiga debe estar **tal igual que en SAP**, salvo los almacenes que no se cargan;
  - las filas con error **no deben quedar fuera** de la carga, y **no se deben vaciar** las fechas mal escritas;
  - solo debe quedar registrado el error o aviso de la carga, para auditoría: Sistemas lo revisa cuando un usuario
    avisa.

## Causas encontradas
1. Una carga traída de SAP solo se aplicaba sola si su tipo estaba en `sap_autoconfirmar` (en el catálogo: OV,
   liquidaciones y recetas). El stock y las guías quedaban esperando una autorización.
2. Una fila con error dejaba toda la carga «Validado con errores». Solo las OV, las liquidaciones y las recetas
   excluían esas filas.
3. La carga de stock exigía la doble revisión: el usuario de la integración no podía autorizarla.
4. Una fecha fuera de rango (año mal digitado) era un error que detenía todo el stock.
5. Si la última carga quedó detenida y SAP no volvía a cambiar, no se volvía a traer (misma huella).

## Qué se hizo
- **Parámetro nuevo `sap_aplicar_siempre` (Sí):** todo lo que se trae de SAP se aplica solo y **tal cual**. Vale para el
  vigilante cada minuto y para «Traer de SAP».
- **Filas con datos observados:** se incluyen igual (mecanismo de «fila incluida con motivo» de V30), con el motivo «Dato
  traído de SAP tal cual; queda registrado para auditoría».
  - Su observación queda como advertencia de la carga.
  - **No se excluyen ni se cambian.** En el stock, una fecha con el año mal digitado se guarda tal como está en SAP.
- **Únicas excepciones, también registradas en la carga:**
  - una fila sin sus datos clave (por ejemplo, una línea de OV sin fecha comprometida). En las OV se deja fuera la OV
    completa, para no crearla a medias;
  - una cantidad ilegible en el stock: ese lote conserva lo que tenía en el módulo;
  - los almacenes no habilitados en Configuración.
  - Si al guardar una fila observada falla algo, se reintenta sin esas filas (registradas) para que el resto se aplique.
- **Doble revisión:** las cargas que trae la integración con SAP se aplican sin la doble revisión de un área, porque SAP
  es la fuente. Las cargas de Excel que sube una persona la mantienen.
- **Registro para auditoría:**
  - en la carga («Datos de SAP» › carga n.°), cada fila con su observación;
  - además, un aviso informativo de baja prioridad, solo para Sistemas: «Datos de SAP con observaciones (cargados tal
    cual)».
- **Carga detenida:** si la última carga de un tipo quedó sin aplicar, la siguiente sincronización la vuelve a traer y la
  aplica, aunque SAP no haya cambiado. La carga #1800 de stock del servidor se aplicará en la próxima vuelta.
- **El vigilante trae siempre** el stock, las guías y las liquidaciones cuando SAP avisa un cambio.

## Consumo: solo lo que cambia
- **Ya existía:** el vigilante de SAP (servicio aparte).
  - Cada minuto pregunta solo qué documentos cambiaron (consulta liviana) y trae únicamente ese tipo.
  - Además compara la huella y no crea una carga si nada cambió.
- **Ahora:** el stock se actualiza al minuto de cualquier guía, entrada, salida, recepción de compra o traslado en SAP.

## Bidireccional
- **Del módulo a SAP:** las OV, las guías y las liquidaciones ya se envían (bases autorizadas; sin cambios aquí).
- **De SAP al módulo:** ya no se detiene en una validación.

## Asistencia (respuesta del usuario)
El Auxiliar de Almacén y el Montacarguista no registran asistencia ni personal, porque son el personal. Queda como en
V119.

**Dónde:**
- `services/sap_sl.sync`;
- `services/sap_vigia.ciclo`;
- `services/uploads`: `confirm(desde_sap)`, `incluir_tal_cual_sap`, `MOTIVO_SAP`, `_c_stock`, `_date_o_nada`;
- catálogo, bloque V120.

**Sin cambios de base de datos.**

## Pruebas
- `tests/test_v120.py`: 4 pruebas.
  - **Stock:** el año mal digitado se guarda tal cual; ninguna fila queda fuera; la observación queda registrada; la
    cantidad ilegible conserva la cantidad; el aviso es solo para Sistemas.
  - Con el parámetro en No vuelve la validación.
  - El vigilante incluye stock, guías y liquidaciones.
  - Una carga detenida se vuelve a aplicar.
- `tests/test_v46.py`: actualizada (la receta observada se carga tal cual).
- `tests/test_v89.py`: sigue pasando (la OV sin fecha comprometida queda fuera completa y registrada).
- Pruebas relacionadas (41 archivos de integración SAP, vigilante y cargas): aprobadas.
- Suite completa: **1001 passed, 1 skipped** (18 min; línea base 997 + 4 nuevas, sin regresiones).
