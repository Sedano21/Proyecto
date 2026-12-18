"""V235 (18-dic-2026): se sigue picando y corrigiendo aunque la OV cambie de estado por SAP con el picking abierto; las
OV anuladas o cerradas no aparecen en el picking; «Por validar» simple. Datos ficticios."""
from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services.orders import puede_picar
from app.services.picking_correccion import puede_corregir

from .test_v157 import _iniciada


def test_estado_registrada_con_picking_abierto(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    o.estado = "REGISTRADA"
    s.commit()
    assert puede_picar(o)
    pk.record(t, U("aux.almacen2"), line.id, 2, res.lot.lote)
    assert puede_corregir(t)[0] or "salió" not in puede_corregir(t)[1]


def test_ov_anulada_no_aparece(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    assert pc.tareas(o.customer_id, o.fecha_compromiso, t.warehouse_code)
    o.estado = "CANCELADA"
    s.commit()
    assert not [x for x in pc.tareas(o.customer_id, o.fecha_compromiso, t.warehouse_code) if x.order_id == o.id]
