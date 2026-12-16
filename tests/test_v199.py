"""V199 (16-dic-2026): el auxiliar edita o elimina lo que ya picó (escaneo y manual) mientras pica: cambia el lote (solo
lotes del producto) y la cantidad; se refleja en lo picado y queda en el historial que ve el Líder; MANUAL muestra el
total del producto y la presentación en grande con confirmación; lo escaneado se ve en MANUAL. Datos ficticios."""
import json
import re
from datetime import date, timedelta

import pytest

from app.models import PickingRecord, StockLot
from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services import picking_correccion as pcorr
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v164 import _dos_ov
from .test_v64 import _cliente
from .test_web import csrf


def _otro(s, res, lote="L905E199"):
    x = StockLot(product_code="PT-905", lote=lote, warehouse_code=res.lot.warehouse_code, cantidad=300, estado="DISPONIBLE",
                 fecha_venc=date.today() + timedelta(days=400), fecha_fab=date.today() - timedelta(days=5), verificado=True)
    s.add(x)
    s.commit()
    return x


def test_auxiliar_edita_y_elimina_mientras_pica(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, res)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 6, res.lot.lote)
    s.commit()
    rec = s.query(PickingRecord).filter_by(task_id=t.id).one()
    with pytest.raises(BusinessError, match="no le fue asignado"):
        pcorr.editar_auxiliar(t, U("aux.almacen"), rec.id, otro.lote, 6)
    pcorr.editar_auxiliar(t, aux, rec.id, otro.lote, 5)  # se equivocó de lote y de cantidad
    s.commit()
    s.expire_all()
    recs = s.query(PickingRecord).filter_by(task_id=t.id).all()
    assert [(r.lote, r.cantidad, r.user_id) for r in recs] == [("L905E199", 5, aux.id)] and line.preparado == 5
    c = [x for x in t.cambios_lote if x.get("motivo") == "CORRECCION"][-1]
    assert c.get("auxiliar") and c["lote_anterior"] == res.lot.lote
    with pytest.raises(BusinessError):
        pcorr.editar_auxiliar(t, aux, recs[0].id, "LOTE-QUE-NO-ES-DEL-PRODUCTO", 5)
    s.rollback()
    pcorr.editar_auxiliar(t, aux, recs[0].id, "", 0)  # eliminar
    s.commit()
    s.expire_all()
    assert not s.query(PickingRecord).filter_by(task_id=t.id).all() and line.preparado == 0
    pk.record(t, aux, line.id, 10, res.lot.lote)
    pk.finish(t, aux, "fin.jpg")
    s.commit()
    rec = s.query(PickingRecord).filter_by(task_id=t.id).one()
    with pytest.raises(BusinessError, match="Todo listo"):
        pcorr.editar_auxiliar(t, aux, rec.id, res.lot.lote, 9)
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Historial de ediciones de lo picado" in html and "eliminado" in html


def test_pantalla_conjunta_editar_total_y_presentacion(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.escaneo_sumar(U("aux.almacen2"), ts, "PT-905", lote, 3)  # escaneado
    s.commit()
    c = _cliente(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    html = c.get(url + "?modo=manual").get_data(as_text=True)
    assert "Del producto (todos los lotes, escaneo y manual): <b>3 de 7</b>" in html
    assert 'class="small sec v199-ed"' in html and "window.editarPicado" in html
    datos = json.loads(re.search(r'<script id="esc-datos" type="application/json">(.*?)</script>', html, re.S).group(1))
    regs = datos[0]["registros"]
    assert regs and regs[0]["cantidad"] == 3
    r = c.post(f"/almacen/picking/registro/{regs[0]['id']}/editar",
               data={"_csrf": csrf(c, url), "lote": regs[0]["lote"], "cantidad": "2"}).get_json()
    assert r["ok"]
    s.expire_all()
    assert pc.estado_escaneo(pc.tareas(o1.customer_id, o1.fecha_compromiso, ts[0].warehouse_code), "PT-905")["picado"] == 2


def test_presentacion_de():
    from app.views.almacen import presentacion_de
    p = presentacion_de("MAIZ POP CORN * 5 KG - COSECHA ANDINA")
    assert p["txt"] == "5 KG" and p["marca"] == "COSECHA ANDINA" and p["cls"] == "v199-grande"
    assert presentacion_de("LENTEJA ESTON * 500 G - COSECHA ANDINA")["cls"] == "v199-chica"
