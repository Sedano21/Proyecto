"""V140 (07-dic-2026): canales comerciales a cargo de cada ejecutivo. Los asigna y cambia solo el Jefe Comercial; un
ejecutivo puede tener varios; el Jefe y el Coordinador Comercial también pueden estar a cargo de canales. Datos ficticios."""
import pytest

from app.services.core import BusinessError, set_param


@pytest.fixture
def canales_demo(s):
    set_param("canales_adicionales", ["CANAL DEMO A", "CANAL DEMO B", "CANAL DEMO C"])
    s.commit()


def test_solo_el_jefe_comercial_asigna_varios_canales(s, U, canales_demo):
    from app.services import canales_ejecutivo as ce
    v = U("vendedor1")
    assert ce.asignar(U("jefe.ventas"), v, ["canal demo a", "CANAL DEMO B", " "]) == ["CANAL DEMO A", "CANAL DEMO B"]
    assert ce.canales_de(v) == ["CANAL DEMO A", "CANAL DEMO B"]
    ce.asignar(U("jefe.ventas"), U("coord.ventas"), ["CANAL DEMO C"])   # el coordinador también puede tener canales
    ce.asignar(U("jefe.ventas"), U("jefe.ventas"), ["CANAL DEMO C"])    # y el propio jefe
    for quien in ("coord.ventas", "vendedor1", "sistemas"):
        with pytest.raises(BusinessError, match="Solo el Jefe Comercial"):
            ce.asignar(U(quien), v, ["CANAL DEMO C"])
    assert ce.canales_de(v) == ["CANAL DEMO A", "CANAL DEMO B"]
    with pytest.raises(BusinessError, match="Canal no registrado"):
        ce.asignar(U("jefe.ventas"), v, ["CANAL INEXISTENTE"])
    with pytest.raises(BusinessError, match="Solo se asignan canales"):
        ce.asignar(U("jefe.ventas"), U("asist.ventas"), ["CANAL DEMO A"])
    pc = ce.por_canal()
    assert [u.username for u in pc["CANAL DEMO C"]] == ["jefe.ventas", "coord.ventas"] or \
        {u.username for u in pc["CANAL DEMO C"]} == {"jefe.ventas", "coord.ventas"}
    assert ce.asignar(U("jefe.ventas"), v, []) == []  # se pueden quitar todos


def test_pantalla_canales_por_ejecutivo(app, s, U, canales_demo):
    from .test_web import login
    c = app.test_client()
    login(c, "jefe.ventas")
    html = c.get("/ov/canales-ejecutivos").get_data(as_text=True)
    assert "Canales por ejecutivo" in html and "CANAL DEMO A" in html and 'name="canales"' in html
    assert "Canales sin responsable" in html
    from app.models import User
    vid = s.query(User).filter_by(username="vendedor2").one().id
    tok = __import__("re").search(r'name="_csrf" value="([^"]+)"', html).group(1)
    data = {"_csrf": tok, "user_id": vid, "canales": ["CANAL DEMO A", "CANAL DEMO C"]}
    r = c.post("/ov/canales-ejecutivos", data=data, follow_redirects=True)
    assert r.status_code == 200
    s.expire_all()
    assert s.get(User, vid).canales == ["CANAL DEMO A", "CANAL DEMO C"]
    c2 = app.test_client()
    login(c2, "coord.ventas")
    html2 = c2.get("/ov/canales-ejecutivos").get_data(as_text=True)
    assert "Solo el Jefe Comercial los asigna" in html2 and 'name="canales"' not in html2
