"""V237 (18-dic-2026): alertas con el cliente y su conjunto de OV; si Comercial cambia la OV en SAP con el picking
iniciado y sin pre-guía, se borra lo picado SOLO de lo cambiado y se vuelve a picar; con pre-guía, alerta urgente (cantidad
y fecha). Datos ficticios."""
from datetime import timedelta

from app.models import PickingRecord
from app.services import alerts
from app.services import ov_cambios_sap as ocs
from app.services import ov_sap
from app.services import picking as pk
from app.services import picking_validacion as pv

from .conftest import alerts_of
from .test_v157 import _iniciada


def _lineas(**cant):
    return [{"product_code": k.replace("_", "-"), "cantidad": v, "precio_unitario": 999.0} for k, v in cant.items()]


def test_titulo_de_alerta_con_cliente_y_sus_ov(s, U, new_order):
    o1 = new_order([("PT-905", 2)])
    o2 = new_order([("PT-905", 3)])
    a = alerts.emit("OV_CAMBIO_SAP_PICKING", f"URGENTE: la OV {o1.numero} cambió", "x", "SalesOrder", o1.id)
    cli = o1.customer.nombre
    assert a.titulo.startswith(f"URGENTE: {cli} · OV {o1.numero}, {o2.numero}")
    b = alerts.emit("OV_CAMBIO_SAP_PICKING", "Sin número de OV", "x", "SalesOrder", o2.id)
    assert b.titulo == f"{cli} · OV {o2.numero}, {o1.numero} — Sin número de OV"
    c = alerts.emit("OV_CAMBIO_SAP_PICKING", f"Corrija el picking de la OV {o1.numero}", "", "SalesOrder", o1.id)
    assert c.titulo.startswith(f"Corrija el picking de {cli} · OV {o1.numero}")
    assert alerts.titulo_con_cliente("Otra cosa", "StockLot", 1) == "Otra cosa"


def test_cambio_sap_borra_solo_lo_picado_de_lo_cambiado(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 8, res.lot.lote)
    s.commit()
    r = ocs.aplicar(o, None, _lineas(PT_905=5), origen="prueba")
    s.commit()
    assert r["repicar"] == ["PT-905"] and r["cambios"][0]["borrado"] == 8 and not r["cambios"][0]["devolver"]
    assert line.cantidad == 5 and (line.preparado or 0) == 0
    assert not s.query(PickingRecord).filter_by(line_id=line.id).all()
    assert any(c["motivo"] == "CAMBIO_SAP" and c["cantidad_anterior"] == 8 for c in t.cambios_lote)
    al = alerts_of(s, "OV_CAMBIO_SAP_PICKING", o.id)
    assert al and o.customer.nombre in al[0].titulo and "vuelva a picarlo" in al[0].mensaje
    assert not alerts_of(s, "OV_CAMBIO_SAP_PREGUIA", o.id)


def test_lo_no_cambiado_se_conserva_y_la_tarea_lista_se_reabre(s, U, new_order):
    o = new_order([("PT-905", 10), ("PT-906", 2)])
    t = pk.tasks_of(o)[0]
    pk.assign(t, U("lider.almacen"), [U("aux.almacen2").id])
    pk.start(t, U("aux.almacen2"), "ini.jpg")
    s.commit()
    l1, l2 = o.lines
    for ln in (l1, l2):
        r0 = next(r for r in ln.reservations if r.estado == "ACTIVA")
        pk.record(t, U("aux.almacen2"), ln.id, ln.cantidad, r0.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg")
    s.commit()
    assert pv.estado(t) == "POR_VALIDAR"  # cerrada por el auxiliar, esperando al validador
    r = ocs.aplicar(o, None, _lineas(PT_905=12, PT_906=2), origen="prueba")
    s.commit()
    assert r["repicar"] == ["PT-905"]
    assert l1.cantidad == 12 and (l1.preparado or 0) == 0
    assert l2.preparado == 2 and s.query(PickingRecord).filter_by(line_id=l2.id).count() == 1  # no se tocó
    assert t.estado == "EN_PROCESO" and pv.estado(t) == "" and t.validacion_final["reabierto_sap"]
    assert t.validacion_final["anteriores"][0]["estado"] == "POR_VALIDAR"


def test_con_preguia_no_se_borra_y_alerta_urgente(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 10, res.lot.lote)
    o.preguia = {"estado": "POR_VALIDAR", "items": []}
    s.commit()
    r = ocs.aplicar(o, None, _lineas(PT_905=6), origen="prueba")
    s.commit()
    assert r["en_preguia"] and not r["repicar"] and line.preparado == 10 and line.cantidad == 10
    a = alerts_of(s, "OV_CAMBIO_SAP_PREGUIA", o.id)
    assert a and a[0].prioridad == "ALTA" and "URGENTE" in a[0].titulo and o.customer.nombre in a[0].titulo


def test_fecha_cambiada_con_preguia_alerta_urgente(s, U, new_order, today):
    o = new_order([("PT-905", 2)])
    o.preguia = {"estado": "VALIDADA", "items": []}
    s.commit()
    assert ov_sap._fecha_desde_sap(o, today + timedelta(days=6))
    s.commit()
    a = alerts_of(s, "OV_CAMBIO_SAP_PREGUIA", o.id)
    assert a and a[0].prioridad == "ALTA" and "ya estaba validada" in a[0].mensaje
    o2 = new_order([("PT-905", 2)])
    assert ov_sap._fecha_desde_sap(o2, today + timedelta(days=6))
    s.commit()
    assert not alerts_of(s, "OV_CAMBIO_SAP_PREGUIA", o2.id)
