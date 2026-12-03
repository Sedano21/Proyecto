# Ronda V111 (03-dic-2026): candado de salida, viajes como rutas propias y control de la fumigación pasada

Respuestas del usuario a las consultas de V105, V106 y V109. Solo datos ficticios en pruebas (`tests/test_v111.py`;
actualizadas `tests/test_v105.py`, `tests/test_v106.py`, `tests/test_v109.py`, `tests/test_v8.py` y
`tests/test_respuestas_12oct.py`). Parte de `8754fc4`; el punto de recuperación local es la etiqueta
`recuperacion/antes-v111`.

## 1. Candado de salida (opción A)
Respuesta: «Bloquean solo el chofer y el almacén, más el auxiliar si va en la ruta. Lo que haga Seguridad queda
registrado, pero no bloquea».

- **Siguen bloqueando la salida:**
  - del chofer:
    - su validación de la carga, guía por guía;
    - su visto bueno;
    - el checklist vehicular que llena (sin puntos no negociables en mal estado);
    - la foto del vehículo al salir;
  - del almacén:
    - «camión cargado»;
    - el visto bueno del Líder Operativo al autorizar la salida;
    - la verificación de la salida;
    - los pedidos preparados;
  - del auxiliar, si va en la ruta: su visto bueno;
  - además, como antes, las OV detenidas por precio y las fotos de carga si se exigen.
- **Ya no bloquean (lo de Seguridad):**
  - la validación de la carga contra la guía;
  - la revisión de documentos;
  - la validación del checklist vehicular por Seguridad;
  - las discrepancias carga vs guía que registra Seguridad;
  - Seguridad deja de estar en los vistos buenos obligatorios.
- **Cómo queda registrado:** si la ruta sale sin algo de Seguridad o con discrepancias registradas por ella, queda en la
  ruta («Salió sin … de Seguridad») y se emite la alerta nueva **«Ruta salió sin la revisión completa de Seguridad»**
  (para Seguridad, Distribución, el Líder Operativo y Logística).
- **Al volver:** que Seguridad no haya validado el checklist de retorno tampoco detiene el cierre de la ruta.
- **Parámetros:**
  - `seguridad_bloquea_salida` (nuevo, por defecto No). En Sí vuelve todo lo de Seguridad como candado.
  - `vistos_buenos_salida` pasa a [Chofer, Auxiliar de Despacho (solo si va), Líder Operativo]. Se aplica en el servidor
    solo si seguía con el valor anterior.
- **Dónde:** `distribution.confirm_departure`, `despacho.register_return`, `catalogs.py` (bloque V111).

## 2. Viajes: cada viaje es una ruta propia (opción B)
Respuesta: «Cada viaje como ruta propia, con su propia revisión de carga y su propia salida: en un viaje pueden llevar
para 2 clientes distintos y esa carga la deben validar los choferes».

- **La ruta guarda su viaje:** columna nueva `routes.viaje` (migración **0081**). Vacía = única salida de la unidad. La
  ruta muestra «2do viaje» en su título, en la lista de rutas, en «Mi ruta» y en la revisión del archivo.
- **Programación subida:**
  - cada viaje de la unidad es una ruta propia, con sus clientes y su peso;
  - el 1er viaje son las filas antes del «2DO VIAJE»;
  - la placa, el chofer y los auxiliares de la unidad valen para todos sus viajes.
  - Si una OV aparece en dos viajes de la misma unidad, la segunda parte va como entrega sin OV, con aviso. Antes
    era un error.
  - Vale para la plantilla del módulo y para el formato de la empresa.
- **Una unidad o un chofer, varias rutas el mismo día:** sí, si son viajes distintos. Antes se rechazaba siempre.
  - A mano: el campo nuevo «Viaje de la unidad» en el lápiz de la ruta, o el dato `viaje` al crearla.
  - El mensaje indica «si es otra salida, indique el n.° de viaje».
- **Cada viaje con su carga y su salida:** el chofer valida la carga de ese viaje y se registra su salida. Si el viaje
  anterior aún figura en ruta, la salida no se detiene, pero queda la advertencia de registrar su retorno.
- **Checklist vehicular del día** (CP-OPE-004, al comienzo y al final del día):
  - el 2do viaje usa el checklist de salida de un viaje anterior de la unidad;
  - el retorno de un viaje que no es el último no pide el checklist de retorno.
- **Capacidad:** se mide en cada ruta (cada viaje).
- **«Mi ruta»** muestra los viajes en orden: 1er, 2do…
- **Lo de V109:**
  - el número de viaje por cliente dentro de una ruta queda guardado y se sigue mostrando si existiera;
  - el lápiz ya no ofrece el viaje por cliente, sino el **viaje de la ruta**.
- **Dónde:**
  - `models.Route.viaje` y `texto_viaje`, `migrations/versions/0081_v111.py`;
  - `rutas_manual` (`_vehicle_free`, `_driver_free`, `create_manual`, `modify`, `cuadro_empresa`);
  - `rutas_excel` (`_agrupar`, `_viajes_por_unidad`, `_bloques_por_viaje`, `_agrupar_empresa`);
  - `vehicle_checklist` (`can_depart`, `can_close_return`), `ruta_chofer_v73.rutas_de`, `distribution.confirm_departure`;
  - plantillas `routes.html`, `route_detail.html`, `v79_mi_ruta.html`, `v80_rutas_excel.html`, `_ruta_v22.html`.

## 3. Fumigación pasada y el control de los 20 días
Respuesta: el control depende del inicio y fin de la fumigación. Si desde que terminó ya pasaron 20 días o más, ya no hay
necesidad. Si aún está dentro del plazo, sí aplica. Si ya lo enviaron de nuevo a fumigar, no se lanza la alarma.

- **Al registrar una fumigación pasada** (Almacén › Stock, Calidad):
  - si desde su fin ya pasaron los 20 días (`fumigado_dias_max`) o más, no se activa nada;
  - si aún no, el control de producto fumigado almacenado sigue desde ese fin: aviso a los 15 días y alerta a los 20;
  - si el lote está en fumigación o ya tiene una fumigación más reciente (registrada o en curso), no se toca.
- El lote no cambia de estado (sigue igual que en V106).
- **Dónde:** `quality.registrar_fumigacion_historica` y `_control_fumigado_historico`.

## Base de datos
- Migración **0081**: columna opcional `routes.viaje`. Es aditiva: no cambia ni borra datos.
- Catálogo V111:
  - parámetro `seguridad_bloquea_salida`;
  - cambio de `vistos_buenos_salida`;
  - tipo de alerta `SALIDA_SIN_SEGURIDAD`.

## Pruebas
- `tests/test_v111.py`: 7 pruebas.
  - Salida sin Seguridad registrada y con alerta.
  - El chofer sigue siendo candado.
  - Con el parámetro, Seguridad vuelve a bloquear.
  - Checklist del día para el 2do viaje.
  - Fumigación pasada dentro y fuera de los 20 días, sin pisar una más reciente o en curso.
- **Actualizadas por las nuevas reglas** (con nota V111):
  - viajes: `test_v105` y `test_v109` (reescritas a una ruta por viaje, con el caso unidad/chofer en dos viajes y el
    cambio de viaje con el lápiz);
  - fumigación: `test_v106`;
  - vistos buenos: `test_v8`;
  - discrepancia bloquea solo con el parámetro: `test_respuestas_12oct`.
- Pruebas relacionadas (32 archivos de salida, rutas, programación, «Mi ruta», checklist y fumigación, más migraciones
  y configuración): 290 aprobadas.
- Suite completa: **974 passed, 1 skipped** (17 min; línea base 967 + 7 nuevas, sin regresiones).
