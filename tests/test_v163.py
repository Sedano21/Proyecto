"""V163 (12-dic-2026): picking como en el supermercado. Cada escaneo suma al lote confirmado (la unidad 1, el paquete sus
unidades); no se pasa de lo reservado; se puede quitar el último escaneo; la OV pasa a «Preparada» (pre-guía) al
marcar listo o cuando el líder valida, no al llegar al 100 %. Datos ficticios."""
import pytest

from app.models import PickingRecord, Product, ProductGTIN
from app.services import etiquetas_rf as et
from app.services import picking as pk
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_cada_escaneo_suma_en_un_solo_registro_y_no_se_pasa(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=6)
    aux = U("aux.almacen2")
    pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 4)  # un paquete de 4
    r = pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 1)  # una unidad
    assert r["picado"] == 5 and r["avance"] < 100
    recs = s.query(PickingRecord).filter_by(task_id=t.id).all()
    assert len(recs) == 1 and recs[0].cantidad == 5
    with pytest.raises(BusinessError, match="abra el paquete"):
        pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 4)
    r = pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 1)
    assert r["avance"] >= 100 and o.estado != "PREPARADA"  # la pre-guía sale al marcar listo
    with pytest.raises(BusinessError, match="ya completó"):
        pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 1)
    assert pk.finish(t, aux, "fin.jpg") == "POR_VALIDAR" and t.validacion_final["coincide"]  # V183: todo picking terminado lo valida el líder (aunque coincida)
    __import__("app.services.picking_validacion", fromlist=["x"]).validar(t, U("lider.almacen"))
    assert o.estado == "PREPARADA"


def test_quitar_el_ultimo_escaneo(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=6)
    aux = U("aux.almacen2")
    pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 1)
    pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 1)
    r = pk.escaneo_quitar(t, aux, line.id, res.lot.lote, 1)
    assert r["picado"] == 1 and line.preparado == 1
    with pytest.raises(BusinessError, match="no tiene stock"):
        pk.escaneo_sumar(t, aux, line.id, "OTROLOTE", 1)  # V169: un lote sin stock no se puede tomar


def test_unidades_que_suma_cada_codigo(s):
    s.add(Product(code="PT-9163", descripcion="QUINUA * 500 G - MARCAFICT", tipo="PT", unidades_por_bulto=12))
    s.add(Product(code="PT-9164", descripcion="QUINUA * 500 G - MARCAFICT * PAQUETE 4 UNID", tipo="PT"))
    s.add_all([ProductGTIN(gtin="7700000163010", tipo="EAN13", product_code="PT-9163"),
               ProductGTIN(gtin="17700000163017", tipo="EAN14", product_code="PT-9163", contenido="6.00", unidad="UNIDADES"),
               ProductGTIN(gtin="17700000163024", tipo="EAN14", product_code="PT-9163", contenido="500", unidad="GRAMOS"),
               ProductGTIN(gtin="17700000164014", tipo="EAN14", product_code="PT-9164", contenido="4", unidad="UNIDADES")])
    s.commit()
    u = et.unidades_por_codigo({"PT-9163", "PT-9164"})
    assert u["PT-9163"]["7700000163010"] == 1
    assert u["PT-9163"]["17700000163017"] == 6  # de la tabla GS1
    assert u["PT-9163"]["17700000163024"] == 12  # de las unidades por bulto del producto
    assert u["PT-9164"]["17700000164014"] == 1  # el producto SAP ya es el paquete


def test_ruta_del_escaneo_y_pantalla(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=6)
    c = _cliente(app, "aux.almacen2")
    r = c.post(f"/almacen/picking/{t.id}/escaneo", data={"accion": "sumar", "line_id": line.id, "lote": res.lot.lote,
                                                         "unidades": "2"}).get_json()
    assert r["ok"] and r["picado"] == 2
    r = c.post(f"/almacen/picking/{t.id}/escaneo", data={"accion": "sumar", "line_id": line.id, "lote": res.lot.lote,
                                                         "unidades": "50"})
    assert r.status_code == 400 and not r.get_json()["ok"]
    html = c.get(f"/almacen/picking/{t.id}?modo=escaneo", follow_redirects=True).get_data(as_text=True)  # V164: va a la pantalla conjunta
    assert 'id="v163-panel"' in html and "Quitar el último escaneo" in html and '"por_codigo"' in html
