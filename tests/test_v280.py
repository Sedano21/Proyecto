"""V280: aunque se haga la guía de una OV que está en el picking, sigue apareciendo, con «✅ GUIADO» arriba."""
from .test_v157 import _iniciada
from .test_web import login


def test_ov_guiada_sigue_en_el_picking(app, s, U, new_order):
    from app.services import picking_cliente as pc
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    o2, t2, line2, _ = _iniciada(s, U, new_order, q=5)
    line.despachado = line.cantidad          # SAP ya trae la guía de la OV (lo despachado)
    o2.estado = "DESPACHADA"                 # y otra del mismo despacho ya salió
    s.commit()
    assert pc.guiada(o) and pc.guiada(o2)
    c = app.test_client(); login(c, "lider.almacen")
    from datetime import date, timedelta
    h = c.get(f"/almacen/picking?vista=semana&desde={date.today()}&hasta={date.today() + timedelta(days=10)}").get_data(as_text=True)
    assert "✅ GUIADO" in h
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
    h2 = c.get(url).get_data(as_text=True)
    assert h2.count("✅ GUIADO") >= 2 and o2.numero in h2
