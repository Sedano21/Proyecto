"""V286: checklist vehicular: los daños se muestran con foto, marcándolos en el dibujo o las dos (todo opcional)."""
from .test_v12 import _route, _vals
from .test_web import login


def test_daños_con_foto_o_dibujo_opcionales(app, s, U, cust):
    from app.services import vehicle_checklist as vc
    r, _ = _route(s, U, cust)
    c = vc.register(U("coord.distribucion"), r, "SALIDA", _vals(), 1000, "", fotos_danos=["dano1.jpg", "dano2.jpg"])
    assert c.fotos["danos"] == ["dano1.jpg", "dano2.jpg"] and "2 foto(s) de daños" in c.observaciones
    s.commit()
    c = app.test_client(); login(c, "coord.distribucion")
    h = c.get(f"/distribucion/ruta/{r.id}/checklist").get_data(as_text=True)
    assert "Fotos de los daños" in h and "tómale una foto" in h and "márcalo en el dibujo" in h
    assert 'enctype="multipart/form-data"' in h
