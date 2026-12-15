"""V175 (14-dic-2026): la lista de pre-guías muestra la FP y la FV de cada lote. Datos ficticios."""
from app.services import picking as pk

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_preguias_con_fp_y_fv(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=2)
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 2)
    pk.finish(t, U("aux.almacen2"), "fin.jpg")
    __import__("app.services.picking_validacion", fromlist=["x"]).validar(t, U("lider.almacen"))  # V183: todo picking terminado lo valida el líder (aunque coincida)
    s.commit()
    html = _cliente(app, "asist.distribucion").get("/distribucion/preguias").get_data(as_text=True)
    assert "F. producción" in html and "F. vencimiento" in html
    assert res.lot.fecha_venc.strftime("%d/%m/%Y") in html
