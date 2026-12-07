# Ronda V140 – Canales por ejecutivo (07-dic-2026)

Respuestas del área Comercial:

> a) «Sí, cada ejecutivo debe tener asignado su canal en el sistema por el Jefe Comercial; solo el Jefe Comercial lo
> puede cambiar. El Jefe Comercial y el Coordinador Comercial también pueden estar a cargo de canales.»
> c) «Sí [varios canales a la vez], por eso lo designa el Jefe Comercial y lo puede cambiar o editar.»

## Qué se hizo

- Columna `users.canales` (lista; migración aditiva `0084_v140.py`, vacía para todos).
- Servicio `services/canales_ejecutivo.py`:
  - `asignar`: solo con el permiso `canales.asignar`, que tiene únicamente el Jefe Comercial (`JEFE_VENTAS`).
  - Solo se asignan canales a ejecutivos, coordinadores y jefes comerciales.
  - Los canales son los ya registrados (`prices.canales`). Se guarda auditoría con los canales de antes y de después.
  - `por_canal` agrupa a los responsables de cada canal y muestra qué canales no tienen responsable.
- Pantalla **Comercial → Canales por ejecutivo** (`/ov/canales-ejecutivos`).
  - El Jefe Comercial marca los canales de cada persona y guarda.
  - El Coordinador y la Gerencia Comercial la ven sin poder cambiarla.
  - Muestra qué canales no tienen responsable y, en cada canal, quién más lo tiene.

## Pendiente de confirmar

b) «el ejecutivo solo ve o trabaja los clientes de sus canales». **Todavía no se restringe nada**. Antes hay que
confirmar los casos que no quedaron claros (ver el informe de la ronda).

## Pruebas

`tests/test_v140.py`:

- solo el Jefe Comercial asigna;
- se permiten varios canales;
- el coordinador y el jefe también pueden tener canales;
- se rechazan canales no registrados;
- la pantalla, en modo edición y en modo lectura.
