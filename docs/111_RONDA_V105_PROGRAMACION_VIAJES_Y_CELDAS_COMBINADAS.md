# Ronda V105 (03-dic-2026): programación de distribución con viajes, celdas combinadas y auxiliares pendientes

Observación de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v105.py`). Parte de
`5277f6a`; el punto de recuperación local es la etiqueta `recuperacion/antes-v105`.

## Observación del usuario
- Al subir la programación de Distribución en Excel salen alertas y no deja subirla. Si falta el auxiliar, se completa
  después.
- Salen errores de que no tiene placa o unidad.
- Una unidad (celda combinada «HYUNDAI …») tiene sus clientes repartidos en 1er, 2do y 3er viaje: todo pertenece a esa
  misma unidad.

## Problemas encontrados (reproducidos con archivos ficticios con la misma estructura)

| # | Problema | Efecto |
|---|---|---|
| 1 | Si la columna de la unidad se llamaba «UNIDAD», «PLACA» o «VEHÍCULO» y había una columna «OV», el archivo se leía como **plantilla del módulo** en lugar del formato de la empresa. | Esa lectura no repartía la celda combinada (solo la primera fila tenía placa: «indique la ruta o la placa»). Tomaba «1ER VIAJE» como número de ruta, juntando unidades distintas. Un auxiliar no registrado era un error que impedía cargar la ruta. |
| 2 | En el formato de la empresa se ignoraba la columna OV: cada fila se emparejaba solo por el nombre del cliente. | Las varias filas de una misma OV (una por producto) se cargaban como varias entregas sueltas «sin OV». |
| 3 | La columna VIAJE no se leía. | Los viajes no se veían en la revisión. |

## Qué se hizo
- **Formato de la empresa reconocido siempre:** un archivo con CLIENTE y PERSONAL se lee como formato de la empresa,
  aunque la columna de la unidad se llame UNIDAD, PLACA o VEHÍCULO (además de TRANSPORTE).
- **Columna OV** (opcional), antes de CLIENTE o dentro del bloque:
  - se busca la OV por su número del módulo o por su número de SAP;
  - las filas repetidas de una OV forman una sola parada;
  - si la OV no está en el módulo o no se puede programar ese día, la fila va como entrega sin OV («OV n · cliente»)
    con un aviso: no impide la carga;
  - sin número de OV, las filas siguientes de un cliente cuya OV ya está en la ruta no se duplican.
- **Columna VIAJE** (opcional): las filas sin viaje escrito siguen en el viaje anterior de la misma unidad. La unidad
  sigue siendo una sola ruta por día, con los clientes en el orden del archivo, y la revisión avisa «N viajes (1ER VIAJE,
  2DO VIAJE, …) en una sola ruta». Se reconocen «1ER VIAJE», «2do viaje», «VIAJE 2», «4TO VIAJE»…
- **Celdas combinadas** también en la plantilla del módulo; allí «1ER VIAJE» en la columna Ruta ya no forma una ruta
  entre unidades (agrupa por placa).
- **Auxiliar no registrado en la plantilla del módulo:** pasa a ser aviso, igual que en el formato de la empresa, y se
  completa después en la ruta.

**Dónde:** `services/rutas_excel.py` (`_con_combinadas`, `_viaje`, `_ov_por_numero`, `leer`, `leer_empresa`,
`_agrupar`, `_agrupar_empresa`).

**Sin cambios de base de datos ni de catálogo.** Los viajes no se guardan por parada (no hay columna para eso): se ven
en la revisión y el orden de la ruta es el del archivo.

## Pruebas
- `tests/test_v105.py`: 4 pruebas.
  - Unidad combinada con viajes, OV repetidas, OV desconocida y auxiliar no registrado (revisión y creación).
  - Encabezado TRANSPORTE sin OV, sin duplicar filas del mismo cliente.
  - Plantilla con placa combinada y viajes.
  - Reconocimiento de las formas de escribir el viaje.
- Pruebas relacionadas (`test_v24`, `test_v80`, `test_v90`, `test_v94`, `test_v97`, `test_v99`): 48 aprobadas con las de
  esta ronda.
- Suite completa: **946 passed, 1 skipped** (14 min; línea base 942 + 4 nuevas, sin regresiones).

## Consultado al usuario (sin implementar)
1. **Candado de salida del vehículo.** El usuario indica: «por ahora el candado es chofer y almacén que entrega; con
   auxiliar de despacho registrado, también él».
   - El parámetro `vistos_buenos_salida` ya exige al Auxiliar de Despacho solo si la ruta lleva uno.
   - Pero la confirmación de la salida (`distribution.confirm_departure`) exige además, fijado en el código:
     - la validación de Seguridad de la carga contra la guía;
     - la revisión de documentos de Seguridad;
     - la validación de la carga por el auxiliar;
     - además, el checklist vehicular cuando el parámetro `exigir_checklist_vehicular` está activo.
   - Se consultó qué controles deben dejar de bloquear antes de cambiarlo.
2. **Viajes como rutas separadas.** Se consultó si cada viaje (1er, 2do, 3er) debe ser una ruta distinta de la misma
   unidad o si basta una ruta por unidad con los clientes en orden (lo implementado).
