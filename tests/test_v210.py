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
