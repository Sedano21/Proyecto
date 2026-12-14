# Ronda V170 – Plazo desde la producción por cliente, máximo de lotes por despacho y aviso de lotes antiguos

## Respuestas (14-dic-2026)
- Cuadro de condiciones: PT «máx. N.º de lotes por producto» y «plazo máx. para despacho desde su F. producción» (6
  meses; Sodexo 1 mes); MP «vida útil» 12 o 14 meses = **el lote no puede tener más de 12 o 14 meses desde su
  producción**. «Debe recomendar el más antiguo, pero dentro del plazo de meses establecido por cliente.»
- El máximo de lotes es **por producto en todo el despacho del cliente** (todas sus OV de esa fecha y almacén).
- Los lotes con más de 6 meses desde su producción deben avisarse a Inventarios: Supervisores de Almacén, Líder
  Operativo y Coordinador de Logística.

## Qué se hizo
- La «vida útil» de la lista de clientes (`CustomerCondition.vida_util_texto/vida_util_meses`) pasa a ser el **plazo
  máximo desde la producción** (antes se usaba como vida útil restante mínima). Si el cliente no lo tiene, el del tipo de
  producto: parámetro `plazo_produccion_por_tipo` (PT: 6 meses).
  - `customer_conditions.plazo_produccion_meses`, `fuera_de_plazo`; `stock.lot_usable` excluye el lote que pasó el plazo
    a la fecha comprometida (reserva recomendada, picking y opciones). La vida útil mínima en días de la ficha del cliente
    se mantiene.
  - Se recomienda el más antiguo (FEFO) de los que están dentro del plazo.
  - Textos: ficha del cliente, opciones y detalle de la OV muestran «meses desde su producción».
- Máximo de lotes por producto **en todo el despacho del cliente**: al recomendar (`stock._lotes_mismo_despacho`, se
  prefieren los lotes que ya usan sus otras OV) y al picar (`picking.lotes_del_despacho` en `tomar_lote`).
- Aviso diario `LOTES_FUERA_DE_PLAZO` (paso `lotes_fuera_de_plazo` del programador) a Supervisores de Almacén, Líder
  Operativo y Coordinador de Logística con los lotes con existencias y más de `lotes_antiguos_meses` (6) desde su
  producción (`semaforo_lotes.lotes_antiguos`).
- Ojo: al reevaluar las OV, las reservas recomendadas de lotes fuera del plazo del cliente se liberan y se busca otro
  lote; si no hay, la OV queda con faltante.

## Pruebas
- `tests/test_v170.py`. `test_flujos` y `test_respuestas_13oct_b`: las pruebas de faltantes y despacho parcial desactivan
  solo el plazo (sus lotes de demostración tienen hasta un año); la de vida útil del cliente pasa a la regla nueva.

## Sin migración.
