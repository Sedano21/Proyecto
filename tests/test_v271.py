"""V271: la lista de alertas, simple (tarjetas con color y «Tienes que hacer algo» / «Solo para que sepas»)."""
from .test_web import login


def test_alertas_en_tarjetas_simples(app, s, U, new_order):
    from app.services import alerts
    o = new_order([("PT-905", 5)])
    alerts.emit("OV_FALTANTE", "Faltante en OV de prueba V271", "", "SalesOrder", o.id)
    s.commit()
    c = app.test_client(); login(c, "lider.almacen")
    h = c.get("/alertas?vista=lista").get_data(as_text=True)
    assert "Buscar o filtrar" in h and "v271-al" in h and ("Tienes que hacer algo" in h or "Solo para que sepas" in h)
    assert "<th>Naturaleza</th>" not in h
