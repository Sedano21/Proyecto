"""V266: informe de estibas: opción «Productos varios» en «Producto o servicio» (solo se pone la cantidad)."""
from .test_v141 import _form
from .test_web import login


def test_productos_varios_solo_con_cantidad(app, s, U):
    from app.services import estibas as es
    r = es.guardar(U("lider.almacen"), _form(producto="PRODUCTOS VARIOS", cantidad="35", peso_presentacion=""))
    assert r.descripcion == "PRODUCTOS VARIOS" and es.lineas_de(r)[0]["cantidad"] == 35
    s.commit()
    c = app.test_client(); login(c, "lider.almacen")
    h = c.get("/almacen/estibas/nuevo").get_data(as_text=True)
    assert "data-varios" not in h and "data-sug-extra=\"PRODUCTOS VARIOS\"" in h
