# Ronda V153 – Asignar auxiliares desde el consolidado del picking (10-dic-2026)

> «En el consolidado de picking debe haber un botón para asignar auxiliares de picking como el modal; solo agrega el
> botón con el modal.»

## Qué se hizo

- En **Consolidado del picking**, agrupado por cliente (como viene por defecto), cada tarjeta de cliente y fecha tiene
  arriba a la derecha el botón **«Asignar auxiliares»**. Si ya hay personas asignadas, el botón muestra sus nombres.
- El botón abre **el mismo modal** de Programación de picking: casillas con el personal del almacén y los ya asignados
  marcados. Si el cliente tiene OV en más de un almacén, el modal trae una sección por almacén, cada una con su botón de
  guardar.
- Guarda con la misma acción de siempre (`alm.picking_customer`, `accion=asignar`) y vuelve al consolidado.
- Solo lo ven quienes asignan picking (`picking.asignar`). Quien solo ve el picking, como Calidad, no ve el botón.
- `views/almacen._asignar_consolidado` arma, por grupo: el cliente, la fecha y, por almacén, las OV pendientes, los ya
  asignados y el personal (`picking.staff`).

## Pruebas

`tests/test_v153.py`:

- el botón y el modal aparecen;
- se asigna desde el consolidado y vuelve a él;
- sin el permiso no aparece el botón.
