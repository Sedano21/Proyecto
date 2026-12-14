# Ronda V164 – Una sola validación (la final) y el auxiliar pica todas las OV del cliente juntas

## Pedido (14-dic-2026)
- «Al auxiliar de almacén no le debería salir aprobar o validar picking; está bien que solo haya una validación, la
  final, por parte del Líder Operativo.»
- «Cuando el auxiliar entra a lo que le toca picar le debe salir directamente [la pantalla de picking]… y debe poder
  picar todas las OV juntas del pedido, porque los auxiliares se van a marear al entrar y volver a entrar a otra OV.»

## Qué se hizo
- **Sin validación al inicio** en el picking por tarea: `register_picking(requiere_plan=False)` desde `picking.record`
  (el flujo de Preparación sin tarea no cambia). Se quitaron los avisos «Validar la planificación» de la pantalla de la
  OV y de la pantalla conjunta. Queda solo la validación final (V157).
- **El auxiliar entra directo a la pantalla conjunta del cliente**: si abre una OV suelta (alerta, programación, enlace)
  se le lleva a la pantalla de todas las OV de su cliente para ese despacho y almacén. El líder sigue viendo la OV suelta
  (para validar al final).
- **Pantalla conjunta** (`picking_cliente.html`) con los mismos pasos: 1. Iniciar con foto · 2. Picar (ESCANEADO /
  MANUAL) · 3. Todo listo (bloqueado mientras falte, V162) · 4. Validación final del líder.
  - ESCANEADO (por defecto): el mismo escaneo tipo supermercado (V163) por producto; cada escaneo se reparte entre las
    OV en orden (`picking_cliente.escaneo_sumar/escaneo_quitar`, ruta `alm.picking_customer_scan`).
  - MANUAL: la lista consolidada de siempre.
  - «Cambiar de lote» desde el escaneo cambia la reserva de la OV a la que pertenece y vuelve a la pantalla conjunta.

## Pruebas
- `tests/test_v164.py`; `tests/test_v163.py` ajustado (el auxiliar ahora va a la pantalla conjunta).
- Navegador (Pixel 5): pantalla conjunta sin «Validar la planificación», ESCANEADO por defecto, escaneos que suman.

## Sin migración.
