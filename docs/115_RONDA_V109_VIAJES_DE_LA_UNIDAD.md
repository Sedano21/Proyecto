# Ronda V109 (03-dic-2026): viajes de la unidad (vuelve a la base entre viajes)

Observación de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v109.py`). Parte de
`d629bd5`; el punto de recuperación local es la etiqueta `recuperacion/antes-v109`.

## Observación del usuario
«Hay que considerar el número de viajes: si es cliente X, cliente Y y luego para el cliente Z dice segundo viaje,
significa que terminando con el cliente Y retorna a base y luego sale en el segundo viaje; la misma lógica para el
tercer o cuarto viaje. Actualízalo porque puede generar confusión.»

## Antes (V105)
Los viajes se leían, pero solo para un aviso. La ruta mostraba todos los clientes seguidos, sin indicar dónde volvía a la
base. La capacidad se comparaba con la suma de todos los viajes.

## Qué se hizo
- **Cada cliente guarda su viaje.**
  - Paradas con OV: columna nueva `route_stops.viaje` (migración 0080).
  - Entregas sin OV y clientes cancelados: el dato `viaje` de cada línea.
  - Vacío = 1er viaje.
- **Lectura de la programación** (plantilla del módulo y formato de la empresa):
  - **Cómo se escribe el viaje:**
    - formas reconocidas: «1ER VIAJE», «2DO VIAJE», «2° VIAJE», «2º viaje», «VIAJE 2» y ahora también en palabras
      («SEGUNDO VIAJE», «TERCER VIAJE», «CUARTO VIAJE»…);
    - en la plantilla: columna VIAJE (o VUELTA), o el texto en la columna Ruta.
  - **Filas sin viaje escrito:** siguen en el viaje anterior de la misma unidad. Las primeras, antes del «2do viaje», son
    el 1er viaje.
- **Orden:**
  - primero los clientes del 1er viaje, luego los del 2do…, cada viaje en el orden del archivo;
  - una sola ruta por unidad y día, como hasta ahora.
- **Dónde se ve:**
  - **Revisión del archivo:** cada viaje en su línea con sus kg, separados por «Vuelve a la base y sale con el 2do
    viaje».
  - **Ruta y lista de rutas** (clientes en orden y bolitas):
    - el corte «Vuelve a la base y sale con el 2do viaje»;
    - la marca del viaje en las bolitas.
  - **«Mi ruta» del chofer y los auxiliares:**
    - el corte «Vuelve a la base, cargue y salga con el 2do viaje»;
    - los kg de cada viaje.
  - **Cuadro diario en el formato de la empresa:** «(2DO VIAJE)» según el viaje de cada cliente.
- **Capacidad por viaje:**
  - la sobrecarga (aviso en la revisión, alerta de la ruta y barra de peso de «Mi ruta») se compara con el viaje más
    cargado, no con la suma de los viajes;
  - los traslados entre almacenes cuentan en el 1er viaje.
- **Corrección con el lápiz:** en «OV en la ruta» y en «Carga sin OV» cada línea tiene su campo **Viaje** (1 a 9). El
  cambio queda en el rastro de la ruta.

**Dónde:**
- `models.RouteStop.viaje`, `migrations/versions/0080_v109.py`;
- `services/rutas_excel.py`: `_viaje`, `_agrupar`, `_agrupar_empresa`, `procesar`;
- `services/rutas_manual.py`: `create_manual(viajes=…)`, `modify`, `pesos_por_viaje`, `overload`, `cuadro_empresa`;
- `services/ruta_puntos.py`: `num_viaje`, `viajes`, `puntos`, `renumerar`, `cancelar`;
- `services/ruta_chofer_v73.py`: `vista_ruta`, `exceso_peso`;
- plantillas `_v99_puntos.html`, `_v99_bolitas.html`, `v79_mi_ruta.html`, `v80_rutas_excel.html`, `_ruta_v22.html`, y
  `style.css`.

**Base de datos:**
- Migración **0080**: agrega la columna opcional `route_stops.viaje`. Es aditiva: no cambia ni borra datos.
- Las rutas existentes quedan como 1er viaje.

## Pruebas
- `tests/test_v109.py`: 6 pruebas.
  - Plantilla con X, Y, Z «SEGUNDO VIAJE», W y V «3ER VIAJE»: revisión, viajes guardados, orden, cortes, pantalla de
    la ruta y «Mi ruta».
  - Capacidad por viaje (sin sobrecarga por la suma; aviso «Sobrecarga en el 2do viaje»).
  - Cambio del viaje con el lápiz.
  - Formato de la empresa: las filas antes del «2DO VIAJE» son el 1ro.
  - Viaje en palabras.
  - «Mi ruta» de práctica.
- Pruebas relacionadas (25 archivos de rutas, programación, «Mi ruta», cuadro diario y sobrecarga, más migraciones y
  configuración): 271 aprobadas.
- Suite completa: **962 passed, 1 skipped** (14 min; línea base 956 + 6 nuevas, sin regresiones).

## Consultado al usuario (sin implementar)
Hoy los viajes son tramos de **una sola ruta**: el chofer valida la carga de todas las guías y registra una sola salida
al inicio. Si en la práctica cada viaje se carga y sale por separado (validación de carga, candado de salida y checklist
por viaje), conviene que cada viaje sea una ruta propia de la misma unidad. Eso cambia la regla de «una ruta por unidad
y chofer al día», así que se consultó antes de hacerlo.
