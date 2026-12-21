"""V267: registro de páginas lentas para Sistemas (con cuántas consultas hizo cada una)."""
from .test_web import login


def test_pagina_lenta_se_anota_y_se_ve(app, s, U):
    from app.services import rendimiento
    from app.services.core import set_param
    set_param("pagina_lenta_seg", 0.0, U("sistemas"))
    s.commit()
    c = app.test_client(); login(c, "lider.almacen")
    r = c.get("/suministro/movimientos")
    assert "consultas" in r.headers.get("Server-Timing", "")
    xs = rendimiento.leer(app)
    assert any(x["pantalla"] == "sup.moves" and x["usuario"] == "lider.almacen" and x["consultas"] > 0 for x in xs)
    c2 = app.test_client(); login(c2, "sistemas")
    h = c2.get("/sistemas/paginas-lentas").get_data(as_text=True)
    assert "Páginas lentas" in h and "sup.moves" in h
    c3 = app.test_client(); login(c3, "lider.almacen")
    assert c3.get("/sistemas/paginas-lentas").status_code in (302, 403)
