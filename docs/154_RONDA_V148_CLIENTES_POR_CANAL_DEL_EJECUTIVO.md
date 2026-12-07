# Ronda V148 – El ejecutivo ve solo los clientes de sus canales (07-dic-2026)

Respuestas de Comercial:

1. «Ejecutivo sin canales: claro [sigue viendo lo de hoy], pero sí o sí el Jefe Comercial lo va a tener que asignar.»
2. «¿Estás seguro de que en SAP no está registrado un cliente para un canal? Un cliente puede tener varios canales; en
   caso que SAP no traiga esa información, que el Jefe Comercial o el Coordinador Comercial lo asignen.»
3. «Los ejecutivos solo deben ver los clientes que pertenecen a su canal o canales.»
5. «El Coordinador también ve todos, porque debe hacer seguimiento, pero también tiene un canal donde se desenvuelve.»

## Qué se hizo

### Varios canales por cliente
- Columna `customers.canales` (lista), con la migración aditiva `0087_v148.py`.
- Canales del cliente = los asignados más el canal de precios (o el de su grupo de SAP): `canales_ejecutivo.canales_cliente`.
- Asignación con el permiso `clientes.canales` (Jefe y Coordinador Comercial):
  - en la ficha del cliente, sección «Canales del cliente»;
  - en bloque, en «Canales por ejecutivo → Clientes sin canal».

### Qué ve cada uno (`canales_ejecutivo.canales_que_limitan`)
- El Ejecutivo de Ventas con canales asignados ve solo los clientes cuyos canales coinciden con los suyos, en:
  - la lista de clientes;
  - la ficha (la de otro canal responde 403);
  - «Nueva OV»: la lista de clientes y la validación al guardar;
  - oportunidades.
- El ejecutivo sin canales asignados sigue viendo todo.
- El Jefe, el Coordinador y las demás áreas ven todo.
- La lista de OV y los reportes siguen como estaban: cada ejecutivo ve sus OV.

### Aviso al Jefe
- Alerta diaria `EJECUTIVO_SIN_CANAL` al Jefe Comercial mientras haya ejecutivos sin canal (paso del planificador
  `ejecutivos_sin_canal`). El aviso indica también cuántos clientes no tienen canal.
- La página «Canales por ejecutivo» muestra los ejecutivos sin canal.

### SAP
- `rows_clientes` ahora trae el **grupo del cliente** (`GroupCode` → nombre, desde `BusinessPartnerGroups`). La
  sincronización de clientes no lo traía; con el grupo, el mapeo grupo → canal ya existente da el canal.
- **«Revisar canal de clientes en SAP»** en Datos de SAP (`sap_sl.canales_clientes`), solo lectura: muestra los grupos de
  clientes y los campos propios (U_…) con valor en una muestra, para confirmar si SAP guarda el canal en alguno. El
  resultado queda en el parámetro `sap_canales_clientes`.

## Pruebas

`tests/test_v148.py`:

- filtro por canales: sin canales, con canales, Coordinador y Jefe;
- asignación individual y en bloque;
- aviso al Jefe;
- pantallas del ejecutivo y del Jefe;
- grupo y revisión desde SAP con un SAP simulado.

`tests/test_v139.py` ahora busca la lectura de clientes entre las llamadas a SAP, porque antes se leen los grupos.
