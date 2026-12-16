"""V210 (16-dic-2026): logo de la marca en el picking (en vez del nombre en negrita). Datos ficticios."""
import io

from app.services import logos_marca as lm
from app.services.core import param

from .test_v64 import _cliente
from .test_web import csrf


def test_logo_de_marca_se_guarda_y_se_usa(app, s, U):
    assert lm.marca_de("MAIZ FICTICIO * 250 G - MARCA FICTICIA") == "MARCA FICTICIA"
    assert lm.logo_de("MARCA FICTICIA") == ""
    lm.guardar(U("sistemas"), "marca ficticia", "logo_marca_ficticio.png")
    s.commit()
    assert lm.logo_de("Marca Ficticia") == "logo_marca_ficticio.png"
    from app.views.almacen import presentacion_de
    pr = presentacion_de("MAIZ FICTICIO * 250 G - MARCA FICTICIA")
    assert pr["marca"] == "MARCA FICTICIA" and pr["logo"] == "logo_marca_ficticio.png" and pr["txt"]
    lm.quitar(U("sistemas"), "MARCA FICTICIA")
    s.commit()
    assert "MARCA FICTICIA" not in (param("logos_marca", {}) or {})


def test_pantalla_de_logos(app, s, U):
    c = _cliente(app, "sistemas")
    r = c.get("/ov/catalogo/logos-marca")
    assert r.status_code == 200 and "Logos de marca" in r.get_data(as_text=True)
    r = c.post("/ov/catalogo/logos-marca", data={"_csrf": csrf(c, "/ov/catalogo/logos-marca"),
                                                       "marca": "MARCA FICTICIA 2",
                                                       "logo": (io.BytesIO(b"\x89PNG\r\n\x1a\nficticio"), "logo.png")},
               content_type="multipart/form-data")
    assert r.status_code in (200, 302)
    assert lm.logo_de("MARCA FICTICIA 2").startswith("logo_marca")


def test_v212_una_sola_marca_sin_repetir(app, s, U):
    """V212: «aquí es por marca nomás, no tiene por qué repetirse»."""
    assert lm.marca_de("LENTEJA FICTICIA * 500 G - MARCA FICTICIA * PAQUETE 4 UNID") == "MARCA FICTICIA"
    assert lm.normalizar("MARCA\u00a0 FICTICIA ") == "MARCA FICTICIA"
    from app.services.core import set_param
    set_param("logos_marca", {"MARCA FICTICIA * PAQUETE 4 UNID": "logo_a.png", "MARCA  FICTICIA": "logo_b.png"}, U("sistemas"))
    s.commit()
    assert lm.logo_de("Marca Ficticia") in ("logo_a.png", "logo_b.png")
    assert [m["marca"] for m in lm.marcas()].count("MARCA FICTICIA") == 1
    lm.guardar(U("sistemas"), "MARCA FICTICIA * PAQUETE 4 UNID", "logo_c.png")
    s.commit()
    assert param("logos_marca") == {"MARCA FICTICIA": "logo_c.png"}
    lm.quitar(U("sistemas"), "marca ficticia")
    s.commit()
    assert lm.logo_de("MARCA FICTICIA") == ""
