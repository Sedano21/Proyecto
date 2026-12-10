# Ronda V154 – Botón «Asignar auxiliares» en todos los clientes del consolidado (10-dic-2026)

> «¿Por qué solo algunos tienen el botón? Te dije en todos.»

## Causa

En V153 el botón salía solo en los clientes cuyas OV ya tenían su **tarea de picking**. Esa tarea se crea sola
(preprogramación) únicamente cuando la OV tiene stock reservado. Las OV que van «(sin reserva)» no tenían tarea, así que
su cliente quedaba sin botón.

## Qué se hizo

- **Todos** los clientes del consolidado (agrupado por cliente) tienen el botón «Asignar auxiliares» con el mismo modal.
- El modal tiene un solo formulario por cliente y fecha:
  - el personal está agrupado por almacén (el de sus tareas o reservas);
  - si alguna OV no tiene tarea ni reserva, aparece «Almacén del picking (para las OV sin reserva)», con el almacén del
    usuario o ALM-001 como valor por defecto;
  - si ya todo está picado, el modal lo dice y no deja guardar.
- `picking.asignar_consolidado` (ruta `alm.consolidated_assign`):
  - crea la tarea de picking que falte, en el almacén de su reserva o en el elegido, con la fecha programada habitual;
  - asigna a cada tarea pendiente las personas marcadas de su almacén, con la misma regla de turno y almacén de
    siempre (`picking.assign`);
  - vuelve al consolidado.
- El resto de la pantalla no cambia.

## Pruebas

`tests/test_v153.py`:

- el botón y el modal, y la asignación con vuelta al consolidado;
- sin permiso no aparece el botón;
- un cliente cuya OV no tiene tarea de picking igual tiene el botón, y al asignar se crea la tarea asignada.

Revisado en la demo: 5 clientes, 5 botones. Una OV sin reserva quedó con su tarea creada y asignada.
