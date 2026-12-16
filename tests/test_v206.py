"""V206 (16-dic-2026): GR y MP necesarios = unidades × presentación (kg) × lista de materiales + merma (promedio de los
partes del producto o ≈3 %). Datos ficticios."""
from datetime import date

from app.models import BOMLine, BOMVersion, Product, ProductionReport
from app.services import pendiente_producto as pp


def _bom(s, lineas):
    for v in s.query(BOMVersion).filter_by(activa=True):
        v.activa = False
    v = BOMVersion(version=206, archivo="bom_ficticia.xlsx", activa=True)
    s.add(v)
    s.flush()
    for padre, comp, cant in lineas:
        s.add(BOMLine(version_id=v.id, padre=padre, padre_desc="PT FICTICIO", cantidad_bom=1, componente=comp,
                      componente_desc=f"{comp} FICTICIO", cantidad=cant, um="KG"))
    s.commit()


def test_grano_por_presentacion_y_merma(s):
    s.add_all([Product(code="PT-2061", descripcion="MAIZ FICTICIO * 5 KG", um="UND", peso_kg=5),
               Product(code="PT-2062", descripcion="MAIZ FICTICIO * 500 G", um="UND", peso_kg=0.5),
               Product(code="PT-2063", descripcion="FREJOL FICTICIO * 5 KG", um="UND", peso_kg=5)])
    s.flush()
    _bom(s, [("PT-2061", "MP-2061", 1), ("PT-2061", "EN-2061", 0.25), ("PT-2061", "ME-2061", 0.05),
             ("PT-2062", "MP-2061", 1), ("PT-2063", "MP-2063", 5)])
    filas = [{"codigo": "PT-2061", "a_producir": 18.0}, {"codigo": "PT-2062", "a_producir": 50.0},
             {"codigo": "PT-2063", "a_producir": 10.0}]
    comps, hay = pp.componentes(filas)
    c = {x["codigo"]: x for x in comps}
    # 18 × 5 kg + 50 × 0,5 kg = 115 kg, más 3 % de merma aproximada
    assert hay and abs(c["MP-2061"]["necesario"] - 115 * 1.03) < 1e-3 and c["MP-2061"]["um"] == "KG"
    assert "aproximada" in " ".join(c["MP-2061"]["merma"])
    # la lista ya trae el grano por unidad (5 kg por bolsa de 5 kg): no se multiplica otra vez
    assert abs(c["MP-2063"]["necesario"] - 50 * 1.03) < 1e-3
    # el envase sigue por unidad y el desmedro (merma de salida) no se pide
    assert abs(c["EN-2061"]["necesario"] - 4.5) < 1e-6 and "ME-2061" not in c


def test_merma_promedio_de_los_partes(s):
    s.add(Product(code="PT-2064", descripcion="MAIZ FICTICIO * 5 KG", um="UND", peso_kg=5))
    s.flush()
    cols = {c.name for c in ProductionReport.__table__.columns}
    datos = {"fecha": date.today(), "product_code": "PT-2064", "peso_entrada_kg": 1000, "desmedro_kg": 50,
             "estado": "TERMINADO"}
    req = {c.name for c in ProductionReport.__table__.columns if not c.nullable and c.default is None
           and not c.primary_key and c.server_default is None}
    for k in req - set(datos):
        datos[k] = "X" if str(ProductionReport.__table__.columns[k].type).startswith(("VARCHAR", "TEXT")) else 0
    s.add(ProductionReport(**{k: v for k, v in datos.items() if k in cols}))
    s.flush()
    assert pp.merma_producto("PT-2064") == (5.0, "promedio de sus partes")
    _bom(s, [("PT-2064", "GR-2064", 1)])
    comps, _ = pp.componentes([{"codigo": "PT-2064", "a_producir": 10.0}])
    assert abs(comps[0]["necesario"] - 50 * 1.05) < 1e-3
