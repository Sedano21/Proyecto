# Ronda V117 (03-dic-2026): cada viaje en el orden de las filas del Excel (caso AWT-415)

Observación de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v117.py`). Parte de
`2d12f80`; el punto de recuperación local es la etiqueta `recuperacion/antes-v117`.

## Observación del usuario
En «Recorrido de los vehículos», AWT-415 aparecía en **una sola vuelta** con 10 entregas. Primero las OV del 2do viaje
(1636939, 1637038, 1637039) y luego los saldos del 1er viaje (1637021, 1637022…). En el Excel, la unidad tiene 1er
viaje (TEMPANO) y 2do viaje (CORPORACIÓN TURÍSTICA, ANTICUCHOS, CINCO MILLAS, LOY SING). «Al terminar todo lo del primer
viaje regresa a la central y luego sale con lo del segundo viaje.»

## Causas
1. La ruta de la captura (#141) es de una carga anterior a V114, cuando todavía no se leía la columna «Nª VIAJE». Con
   V114 el archivo se separa en 1er y 2do viaje. Volver a subirlo reemplaza esa ruta: lo subido prima sobre las rutas
   que aún no salen (V112).
2. **Defecto adicional (corregido aquí):** con el formato de la plantilla, dentro de una misma ruta las paradas con OV
   se ordenaban antes que las entregas sin OV (saldos de OV despachadas, OV no registradas). No respetaban el orden de
   las filas del Excel. Por eso, en la captura, las OV aparecían primero y los saldos al final.

## Qué se hizo
- En cada ruta (cada viaje) el orden de visita es el de las filas del Excel, con OV y sin OV intercaladas.
- Si el archivo trae la columna «Orden», manda esa columna.
- **Dónde:** `services/rutas_excel.procesar`.

## Pruebas
- `tests/test_v117.py`: el caso de AWT-415 con OV ficticias. Comprueba:
  - el 1er viaje solo con los saldos;
  - el 2do viaje con un saldo y dos OV, en el orden del Excel;
  - las dos rutas de la misma unidad;
  - la pantalla de recorridos con 2 vueltas, «1ER VIAJE», «2DO VIAJE» y «carga el siguiente viaje»;
  - que volver a subir el archivo reemplaza las rutas anteriores.
- Pruebas relacionadas (16 archivos de programación y recorridos): 115 aprobadas.
- Suite completa: **992 passed, 1 skipped** (15 min; línea base 991 + 1 nueva, sin regresiones).

## Qué debe hacer el usuario
Volver a subir el Excel del día en «Subir mi programación», una vez que el servidor tome esta versión. Las rutas
anteriores que aún no salieron se reemplazan por las del 1er y el 2do viaje de cada unidad.
