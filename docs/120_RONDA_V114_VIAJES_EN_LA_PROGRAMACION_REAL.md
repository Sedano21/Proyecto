# Ronda V114 (03-dic-2026): los viajes de la programación real se separan (encabezado «Nª VIAJE»)

Observación de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v114.py`). Parte de
`9f22693`; el punto de recuperación local es la etiqueta `recuperacion/antes-v114`.

## Observación del usuario
«Ya está permitiendo la carga, pero no está discriminando cuándo es primer viaje y cuándo segundo viaje. Recuerda la
regla: el primer viaje sale de la central, realiza toda la ruta del primer viaje y vuelve a la central; carga de nuevo lo
que le toca al segundo viaje y sale con toda la ruta del segundo viaje, y así para todos los vehículos y viajes. Si no
hay esa discriminación pensarán que la ruta es continua.» En la captura, AWT-415 aparecía con 10 entregas en
«1 vuelta».

## Causa
Se revisó el archivo real (copiado fuera del repositorio; no se sube). La regla de V111 (cada viaje es una ruta propia)
estaba bien, pero el archivo escribe el viaje en la columna **«Nª VIAJE»**, y la lectura reconocía solo «VIAJE»,
«N° VIAJE», «NRO VIAJE» o «VUELTA». Sin esa columna, todos los viajes de la unidad quedaban en el 1ro.

Pasaba lo mismo con:
- **«AUXILIAR(ES)»**: por eso salía «sin auxiliar»;
- **«HR SALIDA PROG»**: no se tomaba la hora de salida.

## Qué se hizo
- **Encabezados:** se agregaron esas formas y, además, la columna se reconoce por su palabra clave cuando el
  encabezado es otra variante: «VIAJE» para el viaje, «AUXILIAR» para los auxiliares y «SALIDA» para la hora.
- **Resultado con el archivo real:**
  - AWT-415 y BBV-787 salen en **dos rutas cada una** (1er y 2do viaje);
  - CBB-883 y BJH-917 en una;
  - EXTERNO aparte.
- **Nombre de la ruta:** el 2do viaje ahora se llama «PLACA · 2do viaje» (antes salía «· 1er viaje · 2do viaje»).
- **«Recorrido de los vehículos»:**
  - los viajes van en orden;
  - cada viaje tiene su encabezado («1ER VIAJE», «2DO VIAJE»), «Nº viaje: sale de la central / planta con su carga» y
    «Retorno a la central (fin del 1er viaje) · carga el siguiente viaje»;
  - las bolitas marcan dónde empieza cada viaje.

**Dónde:**
- `services/rutas_excel.py`: `_ALIAS`, `leer` (reconocimiento por palabra clave) y `_viajes_por_unidad`;
- `services/recorrido.py`: `del_dia`;
- plantilla `v70_recorridos.html`.

**Sin cambios de base de datos ni de catálogo.**

## Pruebas
- `tests/test_v114.py`: un archivo ficticio con los mismos encabezados que el real (título, fecha, placa combinada,
  «Nª VIAJE», «AUXILIAR(ES)», «HR SALIDA PROG» y una fila vacía entre viajes). Comprueba:
  - dos rutas;
  - los nombres;
  - la hora;
  - que se lee el auxiliar;
  - en «Recorrido de los vehículos»: 2 vueltas, encabezados y retorno.
- El archivo real, probado fuera del repositorio: 7 rutas, sin errores.
- Pruebas relacionadas (15 archivos de programación y recorridos): 114 aprobadas.
- Suite completa: **982 passed, 1 skipped** (15 min; línea base 981 + 1 nueva, sin regresiones).
