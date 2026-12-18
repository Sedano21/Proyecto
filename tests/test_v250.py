"""V250 (18-dic-2026): batería de casos de picking de punta a punta («sigue pensando más casuísticas para picking y
resuélvelas todas… que puedan picar con normalidad»). Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import Alert, PickingRecord
from app.services import ov_cambios_sap as ocs
from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services import picking_validacion as pv
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v164 import _dos_ov
from .test_v64 import _cliente


def _lote(ts):
    return pc.consolidado(ts)[0]["lote"]


def test_flujo_completo_dos_ov_hasta_preguia(s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    aux = U("aux.almacen2")
    pc.registrar(aux, ts, "PT-905", _lote(ts), 5)
    pc.escaneo_sumar(aux, ts, "PT-905", _lote(ts), 2)
    s.commit()
    assert o1.lines[0].preparado == 4 and o2.lines[0].preparado == 3
    pc.finalizar(aux, ts, "fin.jpg")
    s.commit()
    pc.validar_todas(U("lider.almacen"), ts)
    s.commit()
    assert all(pv.estado(t) == "VALIDADO" for t in ts)
    assert o1.preguia and o2.preguia


def test_incompleto_con_faltante_se_vuelve_a_picar(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 6, res.lot.lote)
    pk.finish(t, aux, "fin.jpg", "solo había 6", "INCOMPLETO")
    s.commit()
    pv.validar(t, U("lider.almacen"), comentario="sale el resto luego", faltante=True,
               fecha_faltante=min(o.fecha_compromiso, date.today() + timedelta(days=1)))
    s.commit()
    nueva = [x for x in pk.tasks_of(o) if x.id != t.id][0]
    assert nueva.estado != "LISTO"
    pk.start(nueva, aux, "ini2.jpg") if nueva.estado == "PROGRAMADO" else None
    pk.record(nueva, aux, line.id, 4, res.lot.lote)
    pk.finish(nueva, aux, "fin2.jpg")
    s.commit()
    assert line.preparado == 10


def test_devuelto_se_corrige_y_vuelve_a_cerrar(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 10, res.lot.lote)
    pk.finish(t, aux, "fin.jpg")
    s.commit()
    pv.devolver(t, U("lider.almacen"), "revise el lote")
    s.commit()
    assert pv.estado(t) == "OBSERVADO"
    pk.finish(t, aux, "fin2.jpg")  # corrigió y vuelve a marcar «Todo listo»
    s.commit()
    assert pv.estado(t) == "POR_VALIDAR"


def test_picar_cuando_ya_cerro_avisa_claro(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 5, res.lot.lote)
    pk.finish(t, aux, "fin.jpg", "falta", "INCOMPLETO")
    s.commit()
    with pytest.raises(BusinessError) as e:
        pk.record(t, aux, line.id, 1, res.lot.lote)
    assert "valid" in str(e.value).lower()


def test_quitar_escaneo_y_volver_a_escanear(s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    aux = U("aux.almacen2")
    lote = _lote(ts)
    pc.escaneo_sumar(aux, ts, "PT-905", lote, 3)
    pc.escaneo_quitar(aux, ts, "PT-905", lote, 1)
    pc.escaneo_sumar(aux, ts, "PT-905", lote, 5)
    s.commit()
    assert o1.lines[0].preparado + o2.lines[0].preparado == 7


def test_otro_auxiliar_no_asignado(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    with pytest.raises(BusinessError, match="no le fue asignado"):
        pk.record(t, U("aux.almacen"), line.id, 1, res.lot.lote)


def test_ov_anulada_con_picking_avisa_devolver_y_sale_de_la_programacion(app, s, U, new_order):
    from app.services.orders import cancel_order
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    t.fecha = date.today()
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    s.commit()
    cancel_order(o, U("coord.ventas"), "el cliente ya no lo quiere")
    s.commit()
    a = s.query(Alert).filter_by(type_code="PICKING_DEVOLVER_OV_ANULADA").all()
    assert a and res.lot.lote in a[0].mensaje and "6" in a[0].mensaje
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={date.today().isoformat()}").get_data(as_text=True)
    assert f"<b>{o.numero}</b>" not in html


def test_sap_aumenta_despues_de_validado_se_reabre(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 10, res.lot.lote)
    pk.finish(t, aux, "fin.jpg")
    s.commit()
    pv.validar(t, U("lider.almacen"))
    s.commit()
    o.preguia = None
    s.commit()
    r = ocs.aplicar(o, None, [{"product_code": "PT-905", "cantidad": 12, "precio_unitario": 999.0}], origen="prueba")
    s.commit()
    abierta = [x for x in pk.tasks_of(o) if x.estado != "LISTO"]
    assert r and abierta  # se puede volver a picar
    assert line.cantidad == 12


def test_sin_picar_nada_no_sale_y_se_reprograma(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pc.finalizar(U("aux.almacen2"), [t], "fin.jpg", "no hubo producto", falta=True)
    s.commit()
    assert pv.estado(t) == "POR_VALIDAR" and t.validacion_final.get("declarado") == "NO_SALE"
    pv.reprogramar(t, U("lider.almacen"), date.today() + timedelta(days=3), "sin stock físico")
    s.commit()
    assert t.estado == "PROGRAMADO"


def test_producto_cambiado_en_sap_sale_resaltado(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    s.commit()
    ocs.aplicar(o, None, [{"product_code": "PT-905", "cantidad": 8, "precio_unitario": 999.0}], origen="prueba")
    s.commit()
    assert line.preparado == 0  # volvió a 0 (V237)
    c = _cliente(app, "aux.almacen2")
    html = c.get(f"/almacen/picking/{t.id}", follow_redirects=True).get_data(as_text=True)
    assert "v250-repicar" in html and "VUELVA A PICARLO DESDE 0" in html
    assert '"PT-905"' in html.split("var REPICAR =")[1][:60]  # también en el escaneo
    # al marcar «visto» deja de parpadear
    a = ocs.pendientes([o])[0]
    ocs.marcar_visto(U("lider.almacen"), a.id)
    s.commit()
    html = c.get(f"/almacen/picking/{t.id}", follow_redirects=True).get_data(as_text=True)
    assert "var REPICAR = []" in html and 'class="v250-aviso">⚠ CAMBIÓ EN SAP: VUELVA A PICARLO DESDE 0</div><b>' not in html


def test_todo_listo_solo_cierra_las_ov_de_esa_persona(app, s, U, new_order):
    from .test_web import csrf
    o1, o2, ts = _dos_ov(s, U, new_order)
    aux1, aux2 = U("aux.almacen2"), U("aux.almacen")
    ts[1].asignados = [aux2.id]  # la 2.ª OV la pica otro compañero
    s.commit()
    pc.registrar(aux1, [ts[0]], "PT-905", _lote(ts), 4)
    s.commit()
    pc.finalizar(aux1, ts, "fin.jpg", "", falta=True)  # en «Total»: solo cierra la suya
    s.commit()
    assert pv.estado(ts[0]) in ("POR_VALIDAR", "COINCIDE") and pv.estado(ts[1]) == ""
    # viendo una sola OV, «Todo listo» cierra solo esa
    c = _cliente(app, "aux.almacen")
    base = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    pc.registrar(aux2, [ts[1]], "PT-905", _lote([ts[1]]), 3)
    s.commit()
    import io
    from .test_v133 import _png
    r = c.post(f"{base}?ov={ts[1].id}", data={"_csrf": csrf(c), "accion": "listo", "observacion": "",
                                             "foto": (io.BytesIO(_png()), "fin.png")},
               content_type="multipart/form-data")
    assert r.status_code == 302
    s.expire_all()
    assert pv.estado(ts[1]) in ("POR_VALIDAR", "COINCIDE")


def test_total_reparte_solo_entre_las_ov_de_esa_persona(s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    aux1, aux2 = U("aux.almacen2"), U("aux.almacen")
    ts[1].asignados = [aux2.id]
    s.commit()
    lote = _lote(ts)
    with pytest.raises(BusinessError, match="solo faltan 4"):
        pc.registrar(aux1, ts, "PT-905", lote, 7)  # no se pasa a la OV del compañero
    s.rollback()
    pc.escaneo_sumar(aux1, ts, "PT-905", lote, 4)
    pc.escaneo_sumar(aux2, ts, "PT-905", lote, 3)
    s.commit()
    assert o1.lines[0].preparado == 4 and o2.lines[0].preparado == 3
