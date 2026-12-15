"""V185 (15-dic-2026): las OV de 1524 con MP, GR y desmedro (ME) van por kilos: la cantidad de la OV ya son kg, aunque
el maestro de SAP diga UNIDAD. Datos ficticios."""
from app.models import Product
from app.services.almacen_v66 import productos_de_ordenes
from app.services.core import param
from app.services.orders import kg_unidad, unit_for


def test_mp_gr_y_desmedro_por_kilo(app, s):
    assert param("um_por_prefijo")["ME"] == "KG"
    for code, desc in (("MP-9185", "LENTEJA FICTICIA"), ("GR-9185", "GRANO FICTICIO"), ("ME-9185", "ARVEJA FICTICIA - DESMEDRO")):
        p = Product(code=code, descripcion=desc, um="UNIDAD")
        s.add(p)
        s.flush()
        assert unit_for(p) == "KG" and kg_unidad(p) == 1.0
    pt = Product(code="PT-9185", descripcion="FRIJOL FICTICIO * 500 G", um="UNIDAD")
    s.add(pt)
    s.flush()
    assert unit_for(pt) == "UND" and kg_unidad(pt) == 0.5


def test_consolidado_muestra_kg(app, s, U, new_order):
    s.add(Product(code="ME-9186", descripcion="LENTEJA FICTICIA - DESMEDRO", um="UNIDAD"))
    s.commit()
    o = new_order([("ME-9186", 600)])
    fila = productos_de_ordenes([o])[0] if isinstance(productos_de_ordenes([o]), list) else None
    if fila is None:  # forma del resultado: lista de productos
        fila = next(iter(productos_de_ordenes([o])))
    assert fila["um"] == "KG" and abs(fila["kg"] - 600) < 1e-9
