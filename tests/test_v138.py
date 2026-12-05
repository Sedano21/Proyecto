"""V138 (05-dic-2026): mensaje a varios en el chat (jefes y coordinadores), «Recordar mi cuenta» al ingresar, arrastrar
archivos y cámara en celulares (v14.js), y Calidad sin el panel de checklists vehiculares de Seguridad.
Solo datos ficticios."""
import re

import pytest

from app.services.core import BusinessError
from .test_v64 import _cliente


def test_mensaje_a_varios(app, s, U):
    from app.models import ChatMessage
    from app.services import chat
    coord = U("coord.distribucion")
    assert chat.puede_masivo(coord) and not chat.puede_masivo(U("conductor1"))
    c = _cliente(app, "coord.distribucion")
    html = c.get("/chat/").get_data(as_text=True)
    assert 'data-open="dlg-masivo"' in html and "Todos: " in html
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    para = [U("conductor1").id, U("conductor2").id]
    rv = c.post("/chat/", data={"_csrf": tok, "accion": "masivo", "texto": "Mañana salida 7:00 (demo)", "para": para},
                follow_redirects=True)
    assert "Mensaje enviado a 2 persona(s)" in rv.get_data(as_text=True)
    assert {m.para_id for m in s.query(ChatMessage).filter_by(de_id=coord.id, texto="Mañana salida 7:00 (demo)")} == set(para)
    with pytest.raises(BusinessError):
        chat.enviar_masivo(U("conductor1"), [coord.id], "hola")
    with pytest.raises(BusinessError):
        chat.enviar_masivo(coord, [], "hola")
    assert 'data-open="dlg-masivo"' not in _cliente(app, "conductor1").get("/chat/").get_data(as_text=True)


def test_recordar_mi_cuenta(app, s):
    c = app.test_client()
    html = c.get("/login").get_data(as_text=True)
    assert 'name="recordar"' in html and "cp_usuario" in html
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    r = c.post("/login", data={"_csrf": tok, "username": "superv.calidad", "password": "Demo2026!", "recordar": "1"})
    galleta = r.headers.get("Set-Cookie", "")
    assert r.status_code == 302 and "Expires=" in galleta  # la sesión sigue aunque se cierre el navegador
    c2 = app.test_client()
    tok = re.search(r'name="_csrf" value="([^"]+)"', c2.get("/login").get_data(as_text=True)).group(1)
    r2 = c2.post("/login", data={"_csrf": tok, "username": "superv.calidad", "password": "Demo2026!"})
    assert r2.status_code == 302 and "Expires=" not in r2.headers.get("Set-Cookie", "")


def test_calidad_sin_checklists_de_seguridad(app, s):
    c = _cliente(app, "superv.calidad")
    assert "Seguridad: validaciones de hoy" not in c.get("/").get_data(as_text=True)
    r = c.get("/distribucion/seguridad/hoy")
    assert r.status_code == 302 and "/distribucion/seguridad/llegadas" in r.headers["Location"]
    assert "Checklists vehiculares de hoy" in _cliente(app, "seguridad").get("/distribucion/seguridad/hoy").get_data(as_text=True)


def test_arrastrar_y_camara_en_v14(app):
    js = open(app.static_folder + "/v14.js", encoding="utf-8").read()
    assert "addEventListener('drop'" in js and "new DataTransfer()" in js and "cam.accept = 'image/*'" in js
