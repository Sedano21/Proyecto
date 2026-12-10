# Ronda V156 – Los lotes nuevos que trae SAP entran Disponibles

## Pedido
Una OV del PT-170 salía «sin stock» aunque SAP y el módulo tenían el lote 322017VG en el almacén principal: el lote
estaba «Pendiente de revisión» por la regla `estado_lote_nuevo_carga` (13-oct-2026). El usuario aclaró: «eso de que
Calidad lo libere es en cuanto a fumigación… si seguimos así no se va a poder hacer el picking».

## Qué se hizo
- `estado_lote_nuevo_carga` pasa a **DISPONIBLE** (catálogo V156, `PARAMS_CAMBIO`): en las bases existentes se aplica una
  sola vez si el parámetro conserva el valor anterior (queda en la auditoría; si alguien lo configuró distinto, se respeta).
- La liberación de Calidad («Pendiente de revisión») sigue aplicando al terminar una fumigación.
- No cambian las recepciones del propio módulo (producción, compras, importaciones, devoluciones, reempaque, desembalaje):
  siguen su flujo actual.
- No se tocan los lotes que ya están «Pendiente de revisión»: su corrección requiere autorización del usuario
  (pueden liberarse con «Cambiar estado»).

## Corrección encontrada por la suite
- `uploads._c_stock`: si una fila de la carga se excluye (p. ej. duplicada) y el lote ya existe en el módulo, el lote
  conserva lo que tenía (V120). Antes se creaba un segundo lote «Pendiente de revisión» con la cantidad de la otra fila
  (stock duplicado); con el nuevo estado chocaba con el lote existente. Lo cubre
  `test_controles.py::test_carga_stock_con_errores_se_corrige_antes_de_autorizar`.

## Pruebas
- `tests/test_v156.py`: valor por defecto, corrección única en base existente.
- `tests/test_respuestas_13oct.py::test_q6…`: actualizada a la nueva regla (el lote nuevo entra DISPONIBLE).

## Sin migración.
