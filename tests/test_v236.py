"""V236 (18-dic-2026): el estado del «Avance del picking por cliente» sigue al auxiliar y al validador: cerrado por
validar, validado, incompleto validado, devuelto, reabierto y cuántas validaciones lleva. Datos ficticios."""
from app.models import PickingTask
from app.services import picking as pk
from app.views.almacen import _tablero_picking

from .test_v157 import _iniciada


def _estado(app, t):
    with app.test_request_context():
        return next(g for g in _tablero_picking(pk.tasks_of(t.order)) if g["fecha"] == t.order.fecha_compromiso)


def test_estados_del_tablero(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    assert _estado(app, t)["estado"] == "EN_PROCESO"
    t.estado = "LISTO"
    t.validacion_final = {"estado": "POR_VALIDAR"}
    s.commit()
    assert _estado(app, t)["estado"] == "CERRADO"  # V245: cerrado completo · por validar
    t.validacion_final = {"estado": "VALIDADO", "incompleto": True}
    s.commit()
    g = _estado(app, t)
    assert g["estado"] == "VALIDADO_INCOMPLETO" and g["validaciones"] == 1
    t.validacion_final = {"estado": "VALIDADO"}
    s.commit()
    assert _estado(app, t)["estado"] == "VALIDADO"
    # se reabre (faltante o cambio de SAP): otra tarea de la misma OV
    nueva = PickingTask(order_id=o.id, warehouse_code=t.warehouse_code, fecha=t.fecha, asignados=[U("aux.almacen2").id],
                        estado="EN_PROCESO")
    s.add(nueva)
    s.commit()
    g = _estado(app, t)
    assert g["estado"] == "EN_PROCESO" and g["reabierto"]
    nueva.estado = "LISTO"
    nueva.validacion_final = {"estado": "OBSERVADO"}
    s.commit()
    nueva.estado = "EN_PROCESO"
    s.commit()
    assert _estado(app, t)["estado"] == "DEVUELTO"
    nueva.estado = "LISTO"
    nueva.validacion_final = {"estado": "VALIDADO"}
    s.commit()
    g = _estado(app, t)
    assert g["estado"] == "VALIDADO" and g["validaciones"] == 2
