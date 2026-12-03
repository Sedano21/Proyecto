# Ronda V118 (03-dic-2026): los viajes se ven en todas las pantallas de rutas de cada perfil

Observación de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v118.py`). Parte de
`19e3265`; el punto de recuperación local es la etiqueta `recuperacion/antes-v118`.

## Observación del usuario
«Ya está figurando, pero solo desde el perfil de Coordinador de Distribución. Los cambios deben poder visualizarse desde
todos los perfiles que tengan acceso.»

## Revisión
- **Ninguna pantalla filtra las rutas por perfil.** «Recorrido de los vehículos», «Programación y rutas» y el detalle de
  la ruta muestran los mismos datos a todos los perfiles que las pueden abrir. Lo comprueba la prueba nueva, que entra
  con cada usuario activo de la demostración.
- **Tampoco es caché del navegador:** el service worker solo muestra notificaciones y no guarda páginas.
- **Pero otras pantallas que usan otros perfiles no decían qué viaje es cada ruta:**
  - «Cuadro de despacho» (Operaciones);
  - «Carga del día» de los vehículos;
  - «Rastreo»;
  - «Seguridad: salidas de hoy»;
  - «Mis entregas» y «Mi ruta» del chofer y del auxiliar;
  - checklist vehicular;
  - editar ruta.
- **Además, «Carga del día» marcaba una SOBRECARGA falsa:** sumaba los kilos de todos los viajes de la unidad y los
  comparaba con la capacidad.

## Qué se hizo
- **Viaje junto al número de ruta:** en todas esas pantallas aparece «Ruta #n · 2do viaje» cuando la unidad hace varios
  viajes ese día.
- **«Carga del día»:**
  - las rutas de cada unidad van en orden de viaje y dicen «(2do viaje)»;
  - se muestra «N viajes · el más cargado X kg»;
  - el uso y la sobrecarga se calculan con el viaje más cargado (la unidad vuelve a la base y carga de nuevo entre
    viajes).

**Dónde:**
- `services/rutas_manual.daily_loads`;
- plantillas `v22_cargas.html`, `v22_board.html`, `_ruta_v22.html`, `tracking.html`, `v79_seguridad.html`,
  `my_deliveries.html`, `_v99_ruta_mr.html`, `v73_mi_ruta.html`, `checklist.html`.

**Sin cambios de base de datos ni de catálogo.**

## Pruebas
- `tests/test_v118.py`: 2 pruebas.
  - Con un archivo de dos viajes, cada usuario activo entra a las pantallas de rutas que su perfil puede abrir (recorrido,
    programación, detalle, cuadro de despacho, rastreo, seguridad, mi ruta, mis entregas y carga del día). En toda
    pantalla que lista esas rutas debe verse el 2do viaje. Cubre, entre otros, Coordinador y Asistente de Distribución,
    Jefatura de Operaciones, Sistemas, Líder Operativo, Seguridad, Jefatura de Logística y Gerencia General.
  - «Carga del día» sin sobrecarga falsa con dos viajes.
- Pruebas relacionadas (28 archivos de pantallas de distribución y flota): 322 aprobadas y 1 omitida.
- Suite completa: **994 passed, 1 skipped** (15 min; línea base 992 + 2 nuevas, sin regresiones).

## Si en otro perfil todavía no se ve
Pedir la captura de esa pantalla (con su dirección). Puede ser una pantalla fuera de esta lista o una fecha distinta en
el filtro: «Recorrido» muestra por defecto el día de hoy, y la programación suele ser para mañana.
