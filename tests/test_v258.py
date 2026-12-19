"""V258 (19-dic-2026): en el Consolidado del picking, el personal del almacén 1524 (materia prima, granel e insumos)
solo ve GR, MP e insumos; no PT ni MQ. Datos ficticios."""
from app.services import almacen_v66 as av

from .test_v64 import _cliente


def test_1524_no_ve_pt(app, s, U, new_order):
    o_pt = new_order([("PT-905", 3)])
    o_mp = new_order([("MP-901", 5)])
    assert av.tipos_de_usuario(U("superv.almacen.mp")) == ("MP", "GR", "INSUMO")
    assert av.tipos_de_usuario(U("lider.almacen")) is None
    f = o_pt.fecha_compromiso.isoformat()
    html = _cliente(app, "superv.almacen.mp").get(f"/almacen/consolidado?fecha={f}").get_data(as_text=True)
    assert "PT-905" not in html
    html = _cliente(app, "lider.almacen").get(f"/almacen/consolidado?fecha={f}").get_data(as_text=True)
    assert "PT-905" in html
    d = av.consolidado(o_mp.fecha_compromiso, o_mp.fecha_compromiso, tipos=("MP", "GR", "INSUMO"))
    assert {x["codigo"] for x in d["filas"]} <= {"MP-901"} and not any(x["codigo"].startswith(("PT", "MQ")) for x in d["filas"])
