"""V171 (14-dic-2026): aviso al que valida (urgente si salió incompleto; normal si solo cambió el lote; también a quien
asignó el picking); validan también el Asistente de Almacén y el Coordinador de Logística; los cambios del mismo lote se
muestran juntos; al marcar listo la OV se cierra para el auxiliar; el escaneo muestra el stock de cada lote y los lotes
picados. Datos ficticios."""
import json
import re
from datetime import date, timedelta

from app.models import Alert, AlertType, StockLot
from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services import picking_validacion as pv
from app.services.core import has_perm

from .test_v157 import _iniciada
from .test_v64 import _cliente


def _otro(s, wh):
    s.add(StockLot(product_code="PT-905", lote="L905Z171", warehouse_code=wh, cantidad=50, estado="DISPONIBLE",
                   verificado=True, fecha_fab=date.today() - timedelta(days=5), fecha_venc=date.today() + timedelta(days=400)))
    s.commit()


def test_aviso_normal_si_solo_cambio_el_lote_y_juntos(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=5)
    _otro(s, res.lot.warehouse_code)
    for _ in range(5):
        pk.escaneo_sumar(t, U("aux.almacen2"), line.id, "L905Z171", 1)
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg") == "POR_VALIDAR"
    s.commit()
    difs = pv.diferencias(t)
    assert len(difs) == 1 and "(5)" in difs[0]["detalle"]  # los 5 escaneos en una sola línea
    a = s.query(Alert).filter_by(type_code="PICKING_POR_VALIDAR", entidad_id=str(o.id)).one()
    assert a.prioridad == "MEDIA" and "URGENTE" not in a.titulo and U("lider.almacen").id in a.usuarios
    assert {"ASIST_ALMACEN", "COORD_LOGISTICA"} <= set(s.get(AlertType, "PICKING_POR_VALIDAR").roles)
    assert has_perm(U("coord.logistica"), "picking.validar_final")
    pv.validar(t, U("coord.logistica"))
    assert t.estado == "LISTO" and a.estado in ("CERRADA", "RESUELTA", "CERRADA_SISTEMA") or a.estado != "ABIERTA"


def test_aviso_urgente_si_sale_incompleto_y_ov_cerrada_para_el_auxiliar(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=5)
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 2)
    ts = pc.tareas(o.customer_id, o.fecha_compromiso, t.warehouse_code)
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg", "solo había 2", falta=True)
    s.commit()
    a = s.query(Alert).filter_by(type_code="PICKING_POR_VALIDAR", entidad_id=str(o.id)).one()
    assert a.prioridad == "ALTA" and a.titulo.startswith("URGENTE")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
    html = _cliente(app, "aux.almacen2").get(url).get_data(as_text=True)
    assert "Picking enviado para validar" in html and 'id="v163-panel"' not in html


def test_escaneo_muestra_stock_y_lotes_picados(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=5)
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 2)
    s.commit()
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
    html = _cliente(app, "aux.almacen2").get(url).get_data(as_text=True)
    datos = json.loads(re.search(r'<script id="esc-datos" type="application/json">(.*?)</script>', html, re.S).group(1))
    x = datos[0]
    assert x["picados"] == {res.lot.lote: 2} and all("stock" in v for v in x["lotes_info"].values() if v["estado"] != "NO")
    assert "v171-stock" in html and "Lotes picados" in html
