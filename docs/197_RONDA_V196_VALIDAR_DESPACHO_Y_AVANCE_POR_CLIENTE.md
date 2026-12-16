# Ronda V196: validar el despacho completo del cliente y avance por cliente (16-dic-2026)

## Pedido del usuario

1. «Quienes validan (Líder Operativo, etc.) deberían poder validar por cliente y fecha de despacho, todo como un consolidado, para no estar validando OV por OV.»
2. «¿Dónde puedo ver el avance del picking por cliente? Por ejemplo, ahora están picando Newrest y como Jefe de Operaciones no veo ese progreso.»

## Qué cambia

- **Validar todo el despacho.** En el picking conjunto del cliente (cliente + fecha de despacho + almacén), la tarjeta «Por validar» tiene, para quienes validan (`picking.validar_final`), dos formularios:
  - **Validar las N OV** (`picking_cliente.validar_todas`): valida de una vez todas las OV por validar. Si alguna salió incompleta, se elige para todas lo mismo: **faltante en la misma OV**, con fecha para volver a picar (V187), o **saldo en otra OV**. Las OV sin nada picado no se validan aquí; se reprograman desde su pantalla, y el resto sí se valida.
  - **Devolver las N OV** (`picking_cliente.devolver_todas`): las devuelve a los auxiliares con el mismo motivo.
  - Validar OV por OV sigue disponible desde la pantalla de cada OV.
- **Avance por cliente.** En «Programación de picking», la tarjeta de cada cliente muestra una barra con el **% de avance total**: picado frente a lo pedido, sumando todas sus OV. Se ve sin abrir la tarjeta. La Jefatura de Operaciones ya ve esta pantalla con los permisos de V190.

## Archivos

- `app/services/picking_cliente.py` y `app/views/almacen.py`.
- Plantillas: `picking_cliente.html` y `picking_schedule.html`.
- `app/static/style.css` (versión 1.7.0).
- `tests/test_v196.py`: 2 pruebas.

Sin migración.
