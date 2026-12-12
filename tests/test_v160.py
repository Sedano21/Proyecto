"""V160 (12-dic-2026): la tabla GS1 sin código SAP se empareja por marca, tamaño (de «Contenido» o de la descripción) y
producto; un paquete (EAN-14) va al PT del paquete o, si no existe, al de la unidad. Datos ficticios."""
from app.models import Product, ProductGTIN
from app.services import parte as pt


def _pts(s):
    for code, d in [("PT-9175", "QUINUA * 1 KG - MARCAFICT"), ("PT-9179", "QUINUA * 500 G - MARCAFICT"),
                    ("PT-9013", "CHIA * 5 KG - OTRAFICT"), ("PT-9014", "CHIA * 5 KG - OTRAFICT * PAQUETE 4 UNID"),
                    ("PT-9015", "CHIA NEGRA * 500 G - OTRAFICT")]:
        s.add(Product(code=code, descripcion=d, tipo="PT"))
    s.commit()


def test_empareja_por_marca_tamano_y_producto(app, s, U):
    _pts(s)
    e = pt.emparejar_gtin
    assert e("MARCAFICT", "QUINUA MARCAFICT BLANCA BOLSA PLASTICA X 500 GRBOLSA PLASTICA X 12 UDS", "12.00", "UNIDADES") == "PT-9179"
    assert e("OTRAFICT", "CHIA OTRAFICT X 5 KG", "5", "KILOS") == "PT-9013"
    assert e("OTRAFICT", "CHIA OTRAFICT X 5 KG X 4 UND", "4", "UNIDADES") == "PT-9014"
    # solo hay chía NEGRA de 500 g y GS1 no dice «negra»: no se asigna solo
    assert e("OTRAFICT", "SEMILLAS DE CHIA OTRAFICT BOLSA BILAMINADA X 500 GR", "500.00", "GRAMOS") is None


def test_volver_a_emparejar_asigna_los_que_quedaron_sin_codigo(app, s, U):
    _pts(s)
    s.add(ProductGTIN(gtin="17700000160017", tipo="EAN14", product_code="", marca="MARCAFICT",
                      descripcion="QUINUA MARCAFICT BLANCA BOLSA PLASTICA X 500 GR X 12 UDS", contenido="12.00", unidad="UNIDADES"))
    s.commit()
    asig, sigue = pt.reemparejar_gtins(U("jefe.produccion"))
    assert asig >= 1 and s.get(ProductGTIN, "17700000160017").product_code == "PT-9179"
