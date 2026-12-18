"""V249 (18-dic-2026): en la Programación de picking cada OV sale una sola vez (su picking más reciente); los pickings
anteriores de la OV reabierta van en «Historial»; el estado de la tarjeta usa los nombres del avance. Datos ficticios."""
from app.models import PickingTask
from app.services import picking_informe as pi

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_ov_reabierta_una_sola_fila_con_historial(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    t.estado = "LISTO"
    t.validacion_final = {"estado": "VALIDADO", "validado_por": "Validador Demo"}
    nueva = PickingTask(order_id=o.id, warehouse_code=t.warehouse_code, fecha=t.fecha, asignados=[U("aux.almacen2").id],
                        estado="EN_PROCESO")
    s.add(nueva)
    s.commit()
    ult, hist = pi.ultimas_por_ov([t, nueva])
    assert ult == [nueva] and hist == {nueva.id: [t]}
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={t.fecha.isoformat()}&vista=dia").get_data(as_text=True)
    assert html.count(f"<td data-label=\"OV\"><b>{o.numero}</b></td>") == 1
    assert "Historial · 1 picking anterior (reabierto)" in html and "validó Validador Demo" in html
    assert "Picando ahora" in html
