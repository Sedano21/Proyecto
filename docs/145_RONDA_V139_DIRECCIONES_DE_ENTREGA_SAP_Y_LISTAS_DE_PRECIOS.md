# Ronda V139 – Direcciones de entrega desde SAP y revisión de listas de precios (05-dic-2026)

Respuestas del área Comercial.

## 1. Direcciones de entrega del cliente

> «si trae también trae de sap las direcciones de entrega de cada cliente si no está en sap que salga agregarlo en el sistema»

- `sap_sl.rows_clientes` pide ahora `BPAddresses` del socio de negocio y, por cada dirección de tipo
  **destinatario** (`bo_ShipTo`), emite una fila con los datos del cliente más:
  - «Lugar de entrega» = `AddressName`;
  - «Dirección de entrega» = `Street` + `Block`;
  - «Distrito de entrega» = `County`;
  - «Provincia de entrega» = `City`.
- La misma dirección repetida en SAP se toma una sola vez. Las direcciones de facturación (`bo_BillTo`) no se toman.
- La carga de clientes (`uploads._c_clientes`) ya creaba el lugar de entrega (`CustomerSite`) que no existe, sin
  duplicar por cliente y dirección: traer de SAP varias veces no repite lugares.
- El cliente sin direcciones de entrega en SAP se sigue trayendo igual. Sus lugares se agregan en el sistema desde la
  ficha del cliente («Lugares de entrega»), como hasta ahora.
- Solo lectura en SAP: no se escribe nada.

## 2. Ejecutivos de venta

La pantalla «Vendedores de SAP por usuario» enlaza a cada usuario del sistema con el nombre del vendedor que tiene en
SAP. No hubo cambios.

## 3. Precio mínimo: ¿está en SAP?

> «el precio mínimo siempre lo actualizan y ellos lo manejan en ese excel… no sé si lo suben al SAP, tendrías que fijarte»

Desde aquí no se puede consultar la base SAP de la empresa, así que se agregó una revisión de solo lectura:

- **Datos de SAP → «Revisar listas de precios en SAP»**. La ven el Jefe Comercial (`precios.editar`) y Sistemas
  (`config.editar`).
- `sap_sl.listas_precios` lee:
  - `PriceLists`: número, nombre, lista base y factor;
  - una muestra de los 30 artículos de venta vigentes modificados más recientemente (`Items` con `ItemPrices`). De esa
    muestra se cuenta cuántos tienen precio en cada lista, con un ejemplo de cada una y la fecha del último cambio.
- El resultado queda en el parámetro `sap_listas_precios` (lo escribe el sistema) y se muestra en la misma pantalla.
- Si aparece una lista con nombre de «mínimo» y precios recientes, el precio mínimo sí se registra en SAP y se puede
  traer de allí. Si no, sigue cargándose con el Excel de Comercial (carga de listas de precios mínimos).

## 4. Canal del ejecutivo

Queda pendiente de confirmación del usuario. No se implementó.

## Pruebas

`tests/test_v139.py`:

- direcciones de entrega en las filas de SAP;
- lugares creados sin duplicar;
- revisión de listas de precios (solo GET);
- pantalla para el Jefe Comercial.
