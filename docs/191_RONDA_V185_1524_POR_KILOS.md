# Ronda V185: MP, GR y desmedro de 1524 por kilos (15-dic-2026)

## Pedido del usuario

Las OV que se despachan desde 1524 (MP y GR) y el desmedro no se manejan en unidades, sino por peso. La cantidad de la OV ya está en kilos: por ejemplo, 25,000.00 = 25 t.

En la programación y en la preparación esas OV mostraban «UND» y «0.00 kg», porque el maestro de SAP las trae como UNIDAD y sin peso por unidad.

## Qué cambia

- `orders.kg_unidad`: si el prefijo del código es de venta por kilo según el parámetro `um_por_prefijo` (MP, GR y ahora **ME**, el desmedro), 1 unidad = 1 kg. Lo mismo si la unidad de SAP empieza con K, como antes.
- Lista de productos a preparar y consolidado (`almacen_v66`): la unidad sale de `orders.unit_for` (KG o UND según el prefijo). Ahora se ve **KG** y los kilos son iguales a la cantidad.
- `um_por_prefijo` gana la clave `ME: KG`. En una base existente se agrega una sola vez, sin pisar lo configurado.
- Pendiente con el usuario: si al picar se registran kilos de balanza o sacos convertidos a kilos.

## Archivos

- `app/services/orders.py`, `app/services/almacen_v66.py` y `app/catalogs.py`.
- `tests/test_v185.py`: 2 pruebas.

Sin migración.
