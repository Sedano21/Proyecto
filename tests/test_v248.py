"""V248 (18-dic-2026): en la recepción de contenedores el cliente se elige de los clientes de SAP del módulo, se escribe
a mano o se añade a la lista si no se encuentra (sin crear un cliente comercial). Datos ficticios."""
import re
from datetime import date

from app.models import ContainerReport, Customer
from app.services import contenedores as cs
from app.services.core import param

from .test_v64 import _cliente


def _post(c, **extra):
    html = c.get("/almacen/contenedores/nuevo").get_data(as_text=True)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    datos = {"_csrf": tok, "warehouse_code": "EXT-002", "fecha": date.today().isoformat(), "producto": "MP-902",
             "proveedor": "Proveedor Demo", "lote": "DEMO248"}
    datos.update(extra)
    return c.post("/almacen/contenedores/nuevo", data=datos, follow_redirects=True), html


def test_cliente_de_sap_escrito_o_añadido(app, s, U, cust):
    c = _cliente(app, "superv.almacen.mp")
    cli = cust("20000000001")
    rv, html = _post(c, cliente=cli.nombre.lower())
    assert 'id="v248-clientes"' in html and cli.nombre.upper() in html
    r = s.query(ContainerReport).order_by(ContainerReport.id.desc()).first()
    assert r.cliente == cli.nombre.upper()
    n_clientes = s.query(Customer).count()
    # escrito a mano y añadido a la lista (no crea un cliente comercial)
    _post(c, cliente="Cliente Contenedor Demo", cliente_agregar="1")
    s.expire_all()
    assert "CLIENTE CONTENEDOR DEMO" in (param("contenedores_clientes") or [])
    assert s.query(Customer).count() == n_clientes
    assert any(x["nombre"] == "CLIENTE CONTENEDOR DEMO" and x["origen"] == "Añadido" for x in cs.clientes())
    # solo escrito (sin añadir)
    _post(c, cliente="Otro Cliente Escrito")
    s.expire_all()
    r = s.query(ContainerReport).order_by(ContainerReport.id.desc()).first()
    assert r.cliente == "OTRO CLIENTE ESCRITO" and "OTRO CLIENTE ESCRITO" not in (param("contenedores_clientes") or [])
    lista = c.get("/almacen/contenedores?q=escrito").get_data(as_text=True)
    assert "OTRO CLIENTE ESCRITO" in lista


def test_cliente_en_el_formato_cp_log_001(app, s, U):
    import io
    from openpyxl import load_workbook
    c = _cliente(app, "superv.almacen.mp")
    _post(c, cliente="Cliente Formato Demo")
    r = s.query(ContainerReport).order_by(ContainerReport.id.desc()).first()
    x = c.get(f"/almacen/contenedores/{r.id}/excel")
    ws = load_workbook(io.BytesIO(x.data))["INFORME_RM"]
    assert ws["E14"].value == "Cliente" and ws["F14"].value == "CLIENTE FORMATO DEMO"
    assert ws["B15"].value == "CONTROL DE RECEPCIÓN"  # lo demás no se movió
