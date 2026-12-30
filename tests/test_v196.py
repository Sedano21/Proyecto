"""V196 (16-dic-2026): quienes validan validan (o devuelven) todo el despacho del cliente de una vez desde el picking
conjunto; la programación de picking muestra el avance % de cada cliente. Datos ficticios."""
from datetime import date

import pytest

from app.services import picking_cliente as pc
from app.services.core import BusinessError

from .test_v164 import _dos_ov
from .test_v64 import _cliente
from .test_web import csrf


def test_validar_todo_el_despacho(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 6)  # 4 + 2 de 3: la segunda incompleta
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg", "faltó 1", falta=True)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    html = c.get(url).get_data(as_text=True)
    assert "Validar todo el despacho (2 OV)" in html and 'name="fecha_faltante"' in html
    r = c.post(url, data={"_csrf": csrf(c, url), "accion": "validar_todas", "modo": "FALTANTE",
                          "fecha_faltante": date.today().isoformat(), "comentario": "ok"})
    assert r.status_code == 302
    s.expire_all()
    assert o1.estado == "PREPARADA" and o2.estado == "PREPARADA"
    from app.services import picking as pk
    assert len(pk.tasks_of(o2)) == 2  # el faltante de la segunda se vuelve a picar


def test_devolver_todo_y_avance_por_cliente(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 7)
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg")
    s.commit()
    with pytest.raises(BusinessError):
        pc.devolver_todas(U("lider.almacen"), ts, "")
    assert pc.devolver_todas(U("lider.almacen"), ts, "revisen el rack B") == 2
    s.commit()
    assert all(t.validacion_final["estado"] == "OBSERVADO" for t in ts)
    for t in ts:
        t.fecha = date.today()
    s.commit()
    html = _cliente(app, "jefe.operaciones").get("/almacen/picking").get_data(as_text=True)
    assert "v196-avance" in html and "100 %" in html


def test_v331_resumen_de_lo_picado_al_validar(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 6)
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg", "faltó 1", falta=True)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    html = c.get(url).get_data(as_text=True)
    assert html.count("Lo que picaron") == 2 and "v331-ok" in html and "v331-parcial" in html and lote in html


def test_v347_una_sola_foto_para_dos_personas(app, s, U, new_order):
    from app.services import picking as pk
    o1, o2, ts = _dos_ov(s, U, new_order)
    a, b = U("aux.almacen2"), U("aux.almacen")
    for t in ts:  # OV repartidas: la primera para A, la segunda para B
        t.estado, t.foto_inicio = "PROGRAMADO", ""
    ts[0].asignados, ts[1].asignados = [a.id], [b.id]
    s.flush()
    pc.iniciar(a, ts, "ini.jpg")
    assert all(t.estado == "EN_PROCESO" and t.foto_inicio == "ini.jpg" for t in ts)
    # si B entra a un despacho ya iniciado por A (su OV aún programada), sigue al paso 2 sin foto
    ts[1].estado, ts[1].foto_inicio = "PROGRAMADO", ""
    s.flush()
    assert pc.unir_nuevas(b, ts) and ts[1].estado == "EN_PROCESO" and ts[1].foto_inicio == "ini.jpg"


def test_v348_avance_poco_no_es_cero(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    o1.lines[0].cantidad = 1000
    o1.lines[0].preparado = 3  # 3 de 1003 = 0.3 %
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/picking").get_data(as_text=True)
    assert "0.3 %" in html and "prod.</small>" not in html  # sin «x/y prod.» (pedido del usuario)


def test_v349_lote_reservado_no_usado_no_se_muestra(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    for t in ts:
        for l in t.order.lines:
            l.preparado = l.cantidad  # completo (como si se picara con otro lote)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}?modo=manual"
    html = c.get(url).get_data(as_text=True)
    assert 'name="producto" value="PT-905"><input type="hidden" name="lote"' not in html


def test_v350_manual_muestra_el_lote_realmente_picado(app, s, U, new_order):
    from app.models import PickingRecord
    o1, o2, ts = _dos_ov(s, U, new_order)
    l = o1.lines[0]
    s.add(PickingRecord(order_id=o1.id, line_id=l.id, task_id=ts[0].id, lote="LOTEFICT99", cantidad=4,
                        user_id=U("aux.almacen2").id))
    l.preparado = 4
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}?modo=manual"
    html = c.get(url).get_data(as_text=True)
    assert "LOTEFICT99" in html


def test_v351_un_solo_lote_si_alcanza_y_sin_lote_si_se_parte(app, s, U, new_order):
    from datetime import date as _d, timedelta as _td
    from app.models import StockLot
    from app.services import picking as pk
    for x in s.query(StockLot).filter_by(product_code="PT-905").all():
        x.cantidad = 0
    def lote(n, q, dias):
        s.add(StockLot(product_code="PT-905", lote=n, warehouse_code="ALM-001", cantidad=q, estado="DISPONIBLE",
                       verificado=True, fecha_fab=_d.today() - _td(days=10), fecha_venc=_d.today() + _td(days=dias)))
    lote("V351A", 5, 300)    # vence primero pero no alcanza
    lote("V351B", 20, 400)
    s.commit()
    o = new_order([("PT-905", 10)])
    lotes_res = {r.lot.lote for r in o.lines[0].reservations if r.estado == "ACTIVA"}
    assert lotes_res == {"V351B"}  # un solo lote que alcanza el 100 %
    o2 = new_order([("PT-905", 14)])  # quedan 5 (A) + 10 (B): ninguno alcanza → se reparte
    t2 = pk.tasks_of(o2)[0]
    l2 = o2.lines[0]
    assert len({r.lot_id for r in l2.reservations if r.estado == "ACTIVA"}) == 2
    assert pc.partida(t2, l2)
    ts2 = [t2]
    assert not [f for f in pc.consolidado(ts2) if f["producto"] == "PT-905"]  # sin lote recomendado
    fila = [f for f in pc.sin_lote(ts2) if f["producto"] == "PT-905"][0]
    assert fila["falta"] == 14
    assert {"V351A", "V351B"} <= {x.lote for x in fila["lotes"]}  # V353: la lista trae los lotes de SAP de la OV


def test_v353_registrar_sin_lote_en_linea_repartida(app, s, U, new_order):
    from datetime import date as _d, timedelta as _td
    from app.models import StockLot
    from app.services import picking as pk
    for x in s.query(StockLot).filter_by(product_code="PT-905").all():
        x.cantidad = 0
    for n, q, dias in (("V353A", 5, 300), ("V353B", 10, 400)):
        s.add(StockLot(product_code="PT-905", lote=n, warehouse_code="ALM-001", cantidad=q, estado="DISPONIBLE",
                       verificado=True, fecha_fab=_d.today() - _td(days=10), fecha_venc=_d.today() + _td(days=dias)))
    s.commit()
    o = new_order([("PT-905", 14)])
    t = pk.tasks_of(o)[0]
    pc.asignar(U("lider.almacen"), [t], [U("aux.almacen2").id])
    pc.iniciar(U("aux.almacen2"), [t], "ini.jpg")
    s.commit()
    assert pc.partida(t, o.lines[0])
    pc.registrar_sin_lote(U("aux.almacen2"), [t], "PT-905", "V353B", 10)
    s.commit()
    assert o.lines[0].preparado == 10
    fila = [f for f in pc.consolidado([t]) if f["lote"] == "V353B"][0]
    assert fila["hecho"] == 10


def test_v354_ya_guiado_en_sap_no_dice_de_0(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    l = o1.lines[0]
    l.preparado = l.cantidad
    l.despachado = l.cantidad  # SAP ya hizo la guía por lo picado
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}?modo=manual"
    html = c.get(url).get_data(as_text=True)
    assert " de 0</b>" not in html


def test_v356_avance_con_guia_parcial_en_sap(app, s, U, new_order):
    from app.services import picking_validacion as pv
    o = new_order([("PT-905", 2), ("PT-901", 2)])
    a, b = o.lines
    a.preparado, a.despachado = 2, 2  # picado y ya entregado en SAP (guía parcial)
    b.preparado, b.despachado = 0, 0
    s.commit()
    assert pv.avance(o) == 50.0


def test_v363_guia_parcial_deja_picar_lo_que_falta(app, s, U, new_order):
    o = new_order([("PT-905", 4)])
    from app.services import picking as pk
    t = pk.tasks_of(o)[0]
    pc.asignar(U("lider.almacen"), [t], [U("aux.almacen2").id])
    pc.iniciar(U("aux.almacen2"), [t], "ini.jpg")
    s.commit()
    lote = pc.consolidado([t])[0]["lote"]
    pc.registrar(U("aux.almacen2"), [t], "PT-905", lote, 2)
    l = o.lines[0]
    l.despachado = 2  # SAP guió lo picado (2 de 4)
    o.estado = "DESPACHO_PARCIAL"
    s.commit()
    assert pc.pendiente_linea(l) == 2  # antes 4 - 2 - 2 = 0: no dejaba picar
    r = pc.escaneo_sumar(U("aux.almacen2"), [t], "PT-905", lote, 2)
    assert l.preparado == 4 and pc.pendiente_linea(l) == 0
    l.despachado = 4
    s.commit()
    import pytest as _pt
    from app.services.core import BusinessError
    with _pt.raises(BusinessError):  # guiado completo: ya no deja picar
        pc.escaneo_sumar(U("aux.almacen2"), [t], "PT-905", lote, 1)


def test_v364_lunes_muestra_los_despachos_de_hoy(app, s, U, new_order):
    from datetime import timedelta
    from app.services import picking as pk
    o = new_order([("PT-905", 3)])
    t = pk.tasks_of(o)[0]
    o.fecha_compromiso = date.today()
    t.fecha = date.today() - timedelta(days=3)  # se programó el viernes
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/picking").get_data(as_text=True)
    hoy = html.split("Mañana")[0]
    assert o.customer.nombre in hoy


def test_v365_reasignar_a_mitad_sigue_sin_foto(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)  # asignado a aux.almacen2 e iniciado con foto
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 2)
    s.commit()
    pc.asignar(U("lider.almacen"), ts, [U("aux.almacen").id])  # se lo quitan y lo pasan a otro
    s.commit()
    assert all(t.estado == "EN_PROCESO" and t.foto_inicio == "ini.jpg" for t in ts)  # no pide otra foto
    pc.registrar(U("aux.almacen"), ts, "PT-905", lote, 3)  # el nuevo sigue picando
    s.commit()
    assert o1.lines[0].preparado + o2.lines[0].preparado == 5  # lo picado antes no se borra


def test_v366_dos_auxiliares_en_una_ov_cada_uno_con_su_nombre(app, s, U, new_order):
    from app.services import picking as pk
    o = new_order([("PT-905", 6)])
    t = pk.tasks_of(o)[0]
    a, b = U("aux.almacen2"), U("aux.almacen")
    pc.asignar(U("lider.almacen"), [t], [a.id, b.id])
    pc.iniciar(a, [t], "ini.jpg")
    s.commit()
    lote = pc.consolidado([t])[0]["lote"]
    pc.registrar(a, [t], "PT-905", lote, 2)
    pc.escaneo_sumar(b, [t], "PT-905", lote, 3)
    s.commit()
    quien = pk.quien_pico(o.lines)
    assert quien == {a.nombre: 2, b.nombre: 3}
    fila = pc.consolidado([t])[0]
    assert fila["quien"] == {a.nombre: 2, b.nombre: 3}
    from app.views.almacen import _picado_de
    assert _picado_de(t)[0]["quien"] == {a.nombre: 2, b.nombre: 3}  # también en «Lo que picaron» del líder


def test_v368_otra_fecha_muestra_los_despachos_de_ese_dia(app, s, U, new_order):
    from datetime import timedelta
    from app.services import picking as pk
    o = new_order([("PT-905", 3)], dias=5)
    t = pk.tasks_of(o)[0]
    dia = o.fecha_compromiso
    t.fecha = dia - timedelta(days=2)  # se programó dos días antes
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking?vista=dia&fecha={dia.isoformat()}").get_data(as_text=True)
    assert f"Despacho del {dia:%d/%m/%Y}" in html and o.customer.nombre in html.split("Siguiente día hábil")[0]


def test_v368_proximos_dias_por_fecha_de_despacho(app, s, U, new_order):
    from datetime import timedelta
    from app.services import picking as pk
    o = new_order([("PT-905", 3)], dias=4)
    t = pk.tasks_of(o)[0]
    t.fecha = o.fecha_compromiso + timedelta(days=10)  # picking programado lejos: igual debe verse por su despacho
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/picking").get_data(as_text=True)
    assert "Próximos días (por fecha de despacho)" in html and o.customer.nombre in html


def test_v377_lider_corrige_lo_picado_desde_por_validar(app, s, U, new_order):
    from app.models import PickingRecord
    from tests.test_web import csrf
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 7)
    s.commit()
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg", "", False)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    html = c.get(url).get_data(as_text=True)
    assert "v377-lapiz" in html and 'value="corregir_picado"' in html
    rec = s.query(PickingRecord).filter_by(task_id=ts[0].id).first()
    q0 = rec.cantidad
    r = c.post(url, data={"_csrf": csrf(c, url), "accion": "corregir_picado", "tid": ts[0].id, "record_id": rec.id,
                          "lote": rec.lote, "cantidad": q0 - 1, "motivo": "contó de más"})
    assert r.status_code == 302
    s.expire_all()
    assert sum(x.cantidad for x in s.query(PickingRecord).filter_by(task_id=ts[0].id)) == q0 - 1


def test_v404_picking_avanzado_propuesto_al_100_y_editado(app, s, U, new_order):
    from app.models import PickingRecord
    from app.services import picking as pk
    from app.services import picking_avanzado as pav
    from app.services.core import BusinessError
    import pytest
    o1 = new_order([("PT-905", 4)])
    o2 = new_order([("PT-905", 3)])
    o2.customer_id, o2.fecha_compromiso = o1.customer_id, o1.fecha_compromiso
    s.commit()
    ts = pc.tareas(o1.customer_id, o1.fecha_compromiso, pk.tasks_of(o1)[0].warehouse_code)
    filas = pav.propuesta(ts)
    assert filas and sum(x["cantidad"] for x in filas) == 7 and all(x["lote"] for x in filas)
    assert {ov for x in filas for ov, _q in x["ovs"]} == {o1.numero, o2.numero}
    with pytest.raises(BusinessError):
        pav.confirmar(U("lider.almacen"), ts, {}, "")  # foto obligatoria
    with pytest.raises(BusinessError):
        pav.confirmar(U("aux.almacen"), ts, {}, "hoja.jpg")  # solo quienes validan
    r = pav.confirmar(U("lider.almacen"), ts, {}, "hoja.jpg")  # tal cual se propuso
    s.commit()
    assert r["validadas"] and not r["incompleto"]
    assert sum(x.cantidad for x in s.query(PickingRecord).filter(PickingRecord.order_id.in_([o1.id, o2.id]))) == 7
    assert all(t.estado == "LISTO" for t in ts)


def test_v404_pantalla_y_editado_menos_queda_incompleto(app, s, U, new_order):
    from app.services import picking as pk
    from app.services import picking_avanzado as pav
    o1 = new_order([("PT-905", 4)])
    ts = pc.tareas(o1.customer_id, o1.fecha_compromiso, pk.tasks_of(o1)[0].warehouse_code)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    assert "Picking avanzado (propuesto al 100 %)" in c.get(url).get_data(as_text=True)
    h = c.get(url + "/avanzado").get_data(as_text=True)
    assert "Consolidado del despacho" in h and "Foto de la hoja física" in h
    k = pav.propuesta(ts)[0]["k"]
    r = pav.confirmar(U("lider.almacen"), ts, {f"q_{k}": "3"}, "hoja.jpg")
    s.commit()
    assert r["editadas"] == 1 and r["incompleto"] and not r["validadas"]


def test_v404_confirmar_desde_la_pantalla_con_foto(app, s, U, new_order):
    """Revisión 30-dic: el botón «Confirmar» de la pantalla (POST con foto) funciona."""
    import io
    from app.services import picking as pk
    o1 = new_order([("PT-905", 4)])
    ts = pc.tareas(o1.customer_id, o1.fecha_compromiso, pk.tasks_of(o1)[0].warehouse_code)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}/avanzado"
    r = c.post(url, data={"_csrf": csrf(c, url), "foto": (io.BytesIO(b"\xff\xd8\xff\xe0fakejpg"), "hoja.jpg")},
               content_type="multipart/form-data")
    assert r.status_code == 302
    s.expire_all()
    assert all(t.estado == "LISTO" for t in pc.tareas(o1.customer_id, o1.fecha_compromiso, ts[0].warehouse_code))
