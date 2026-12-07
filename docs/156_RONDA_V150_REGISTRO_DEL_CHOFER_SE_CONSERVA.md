# Ronda V150 – Lo registrado por el chofer se conserva al volver a subir la programación (07-dic-2026)

> «Que se guarde como borrador lo que el chofer vaya subiendo a sus rutas a pesar que el coordinador de distribución
> haya vuelto a subir la programación… hoy el chofer ya había registrado info sobre su ruta y el coordinador volvió a
> subir la programación porque estaba mal o faltaba algo; por ello se volvió a borrar todo lo que registró el chofer.»

## Causa

Al subir la programación (Excel o imagen), «lo subido prima» (V96/V112): la ruta anterior que aún no salió, de la misma
unidad o del mismo chofer, se **anula** y se crea una nueva. Todo lo registrado quedaba en la ruta anulada y la nueva
empezaba vacía. No se borraba nada, pero ya no se veía.

## Qué se hizo

`services/rutas_traspaso.py`, llamado desde `rutas_excel.procesar` cuando la ruta nueva reemplaza a otras:

- `elegir_anterior`: de las rutas anuladas, la de la misma unidad o el mismo chofer, del mismo viaje y con registro.
- `traspasar` pasa a la ruta nueva:
  - aviso de unidad lista y quiénes cargan;
  - la revisión de cada guía de los clientes que siguen en la ruta;
  - las novedades de la carga (faltantes y sobrantes de esos productos, y los productos de más);
  - las observaciones de calidad;
  - las fotos de todas las etapas, los gastos, el pernocte y el km de salida;
  - el checklist vehicular, el combustible y las incidencias de esa ruta (se reasignan a la ruta nueva).
- Si la carga no cambió (mismos clientes, productos y cantidades), también siguen valiendo la validación de la carga,
  la validación del chofer, la de Seguridad, el checklist de salida y los vistos buenos.
- Si cambió, esos se vuelven a dar: la ruta lo advierte y la revisión de guías vigente se recalcula como validación del
  chofer.
- La ruta nueva muestra «Se conservó lo registrado en la ruta #…». Ese aviso también sale en el resultado de la carga
  de la programación y queda en el historial de cambios de ambas rutas.

La ruta anterior sigue anulada; su registro queda también allí, como respaldo.

## Pruebas

`tests/test_v150.py`:

- volver a subir con una OV más conserva unidad lista, guía revisada, fotos, gastos e incidencias;
- sin cambios en la carga, se conservan la carga validada y el visto bueno del chofer.
