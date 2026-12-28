"""V264: alertas del almacén 1524 (sin PT/MQ de otros almacenes) y del montacarguista (solo lo que se le asigna)."""
from app.services import alerts


def test_1524_no_ve_ov_de_pt_y_si_de_gr(s, U, new_order, cust):
    sup = U("superv.almacen.mp")
    o_pt = new_order([("PT-905", 10)])
    o_gr = new_order([("GR-901", 10)])
    a1 = alerts.emit("OV_FALTANTE", "Faltante PT", "", "SalesOrder", o_pt.id, extra_roles=[sup.role_code])
    a2 = alerts.emit("OV_FALTANTE", "Faltante GR", "", "SalesOrder", o_gr.id, extra_roles=[sup.role_code])
    s.flush()
    assert not alerts.can_see(sup, a1) and alerts.can_see(sup, a2)
    # el personal de 1560 sigue viendo las de PT
    assert alerts.can_see(U("lider.almacen"), a1) or "LIDER_ALMACEN" not in (a1.roles or [])


def test_montacarguista_solo_movimientos_asignados(s, U):
    """V269: «al montacarguista solo deben aparecerle alertas de movimientos punto a punto asignados, nada más»."""
    from app.services import supply
    mc, otro = U("montacarguista"), U("montacarguista2")
    jp = U("jefe.produccion")
    m1 = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "8"}, asignado_id=mc.id)
    m2 = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "8"}, asignado_id=otro.id)
    m3 = supply.request_move(jp, "Línea R2", "Despacho", carga={"tipo": "MERMA", "kg": "8"})  # sin asignar
    s.flush()
    a1, a2, a3 = (s.query(alerts.Alert).filter_by(dedup_key=f"MOV:{m.id}").one() for m in (m1, m2, m3))
    assert alerts.can_see(mc, a1) and not alerts.can_see(mc, a2) and alerts.can_see(otro, a2)
    assert not alerts.can_see(mc, a3)  # sin asignar: lo ve en la pantalla de Movimientos, no como alerta
    # nada más: ni tareas de su cargo ni lo que le dirijan por nombre (p. ej. picking)
    a4 = alerts.emit("MONTACARGUISTA_DESPACHO", "Trasladar a despacho", "")
    a5 = alerts.emit("LIQUIDACION_MONTACARGUISTA", "Mover PT", "", extra_users=[mc.id])
    s.flush()
    assert not alerts.can_see(mc, a4) and not alerts.can_see(mc, a5)
    assert all(a.entidad == "MoveRequest" for a in alerts.my_tasks(mc))
    # quien no es solo montacarguista sigue igual
    assert alerts.can_see(U("coord.almacen"), a4) or "COORD_ALMACEN" not in (a4.roles or [])


def test_movimientos_por_dia_sin_perder_pendientes(app, s, U):
    from datetime import date, datetime, timedelta
    from app.services import movimientos_resumen as mr
    from app.services import supply
    from .test_web import login
    jp, mc = U("jefe.produccion"), U("montacarguista")
    hoy = supply.request_move(jp, "Línea R2", "Despacho A", carga={"tipo": "MERMA", "kg": "8"})
    viejo = supply.request_move(jp, "Línea R2", "Despacho B", carga={"tipo": "MERMA", "kg": "8"})
    viejo.ts = datetime.now() - timedelta(days=3)          # quedó pendiente de hace 3 días
    hecho_viejo = supply.request_move(jp, "Línea R2", "Despacho C", carga={"tipo": "MERMA", "kg": "8"}, asignado_id=mc.id)
    supply.start_move(mc, hecho_viejo, "i.jpg"); supply.finish_move(mc, hecho_viejo, "f.jpg")
    hecho_viejo.ts = datetime.now() - timedelta(days=3)    # terminado hace 3 días: ya no se acumula hoy
    manana = date.today() + timedelta(days=1)
    prog = supply.request_move(jp, "Línea R2", "Despacho D", carga={"tipo": "MERMA", "kg": "8"},
                               programado_para=supply._when(manana.isoformat(), "10:00"))
    s.commit()
    d = mr.del_dia(mc, date.today())
    # V276 (regla cambiada por el usuario el 21-dic-2026): solo lo pedido hoy; lo que quedó abierto de días anteriores
    # se oculta (se ve cambiando el día)
    assert hoy in d["lista"] and viejo not in d["lista"] + d["previos"] and hecho_viejo not in d["lista"] + d["previos"]
    assert prog not in d["lista"] and d["proximos"] >= 1
    assert prog in mr.del_dia(mc, manana)["lista"]
    assert hecho_viejo in mr.del_dia(mc, date.today() - timedelta(days=3))["lista"]   # nada se borra
    c = app.test_client(); login(c, "jefe.produccion")  # V270: la vista por días es la de jefes y solicitantes
    h = c.get("/suministro/movimientos").get_data(as_text=True)
    assert "Hoy, " in h and "Quedaron sin terminar de días anteriores" not in h and "programado(s) para los próximos días" in h
    assert f"#{prog.id} ·" not in h and f"#{hoy.id} ·" in h and f"#{viejo.id} ·" not in h  # V276
    h = c.get(f"/suministro/movimientos?dia={manana.isoformat()}").get_data(as_text=True)
    assert f"#{prog.id} ·" in h and "Mañana, " in h
    assert c.get("/suministro/movimientos?dia=no-es-fecha").status_code == 200


def test_vista_1524_lo_que_pide_produccion(app, s, U):
    from datetime import date
    from app.models import SapTransferRequest
    from .test_web import login
    s.add(SapTransferRequest(docentry=990001, docnum="77001", fecha=date.today(), origen="EXT-002", destino="ALM-003",
                             estado="ABIERTA", lineas=[{"codigo": "MP-901", "descripcion": "Grano prueba", "cantidad": 1500},
                                                       {"codigo": "PT-905", "descripcion": "Terminado", "cantidad": 3}]))
    s.add(SapTransferRequest(docentry=990002, docnum="77002", fecha=date.today(), origen="ALM-003", destino="EXT-002",
                             estado="ABIERTA", lineas=[{"codigo": "GR-901", "descripcion": "Granel prueba", "cantidad": 800}]))
    s.commit()
    c = app.test_client(); login(c, "superv.almacen.mp")
    home = c.get("/", follow_redirects=True).get_data(as_text=True)
    assert "Lo que pide Producción (MP y GR)" in home
    h = c.get("/almacen/1524/produccion").get_data(as_text=True)
    assert "Llevar a Producción" in h and "77001" in h and "MP-901" in h and "PT-905" not in h
    assert "Recibir y acomodar" in h and "77002" in h and "GR-901" in h
    c2 = app.test_client(); login(c2, "lider.almacen")
    assert "Lo que pide Producción (MP y GR)" not in c2.get("/", follow_redirects=True).get_data(as_text=True)


def _picking_gr(s, U, new_order, q=100, peso_saco=50):
    from app.models import Product
    from app.services import picking as pk
    if peso_saco:  # V288: el peso del saco sale del maestro (ya no se asume 50 kg)
        s.get(Product, "GR-901").unidades_por_bulto = peso_saco
    o = new_order([("GR-901", q)])
    t = pk.tasks_of(o)[0]
    assert t.warehouse_code == "EXT-002"
    pk.assign(t, U("superv.almacen.mp"), [U("aux.almacen.mp").id])
    pk.start(t, U("aux.almacen.mp"), "ini.jpg")
    s.commit()
    return o, t


def test_calculadora_de_sacos():
    from app.services import picking_peso as pp
    assert pp.calcular(50, 5, 10, 2) == {"sacos": 52, "kg": 2600}


def test_picking_por_peso_lote_recomendado_y_otro_lote_de_sap(s, U, new_order):
    from datetime import date, timedelta
    from app.models import PickingRecord, StockLot
    from app.services import picking_peso as pp
    o, t = _picking_gr(s, U, new_order, 100)
    otro = StockLot(product_code="GR-901", warehouse_code="EXT-002", lote="G901B", cantidad=500,
                    fecha_fab=date.today() - timedelta(days=5), fecha_venc=date.today() + timedelta(days=400), estado="DISPONIBLE")
    s.add(otro); s.commit()
    ts = [t]
    p = pp.productos(ts)[0]
    assert p["falta"] == 100 and p["unidad"] == "KG" and p["sacos_falta"] == 2   # 100 kg / 50 kg por saco
    assert p["lotes"][0]["recomendado"] and {x["lot"].lote for x in p["lotes"]} >= {"G901A", "G901B"}
    aux = U("aux.almacen.mp")
    rec = next(x["lot"] for x in p["lotes"] if x["recomendado"])
    pp.registrar(aux, ts, "GR-901", rec.id, 60, 1.2)
    s.flush()
    assert pp.productos(ts)[0]["falta"] == 40
    # otro lote de SAP (no recomendado): la OV lo toma y se registra
    pp.registrar(aux, ts, "GR-901", otro.id, 40, 0.8)
    s.flush()
    assert pp.productos(ts)[0]["falta"] == 0
    lotes = {r.lote for r in s.query(PickingRecord).filter_by(task_id=t.id)}
    assert lotes == {"G901A", "G901B"}
    import pytest
    from app.services.core import BusinessError
    with pytest.raises(BusinessError, match="todo lo pedido"):
        pp.registrar(aux, ts, "GR-901", otro.id, 10)


def test_pantalla_por_peso_y_alm001_sigue_igual(app, s, U, new_order):
    from .test_web import login
    o, t = _picking_gr(s, U, new_order, 100)
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/EXT-002"
    c = app.test_client(); login(c, "aux.almacen.mp")
    r = c.get(url)
    assert r.status_code == 302 and r.headers["Location"].endswith("/peso")
    h = c.get(url + "/peso").get_data(as_text=True)
    assert "Calculadora de sacos" in h and "G901A" in h and "Recomendado" in h and "≈ 2 sacos<" in h and "sacos de 50 kg" not in h
    from .test_web import csrf
    lot_id = s.query(__import__("app.models", fromlist=["x"]).StockLot).filter_by(lote="G901A").one().id
    r = c.post(url + "/peso", data={"_csrf": csrf(c, url + "/peso"), "accion": "peso", "producto": "GR-901",
                                    "lot_id": lot_id, "kg": "100", "sacos": "2"})
    assert r.status_code == 302
    assert "Este producto ya está completo" in c.get(url + "/peso").get_data(as_text=True)
    # ALM-001 no cambia: la pantalla de siempre
    o2 = new_order([("PT-905", 5)])
    from app.services import picking as pk
    t2 = pk.tasks_of(o2)[0]
    pk.assign(t2, U("lider.almacen"), [U("aux.almacen2").id]); s.commit()
    c2 = app.test_client(); login(c2, "aux.almacen2")
    r2 = c2.get(f"/almacen/picking/cliente/{o2.customer_id}/{o2.fecha_compromiso.isoformat()}/{t2.warehouse_code}")
    assert r2.status_code == 200 and "Calculadora de sacos" not in r2.get_data(as_text=True)


def test_v270_montacarguista_vista_simple_de_hoy(app, s, U):
    """V270: quien hace los movimientos ve solo los de HOY, lo suyo y lo sin dueño; sin pestañas de resumen."""
    from datetime import datetime, timedelta
    from app.services import supply
    from .test_web import login
    jp, mc, otro = U("jefe.produccion"), U("montacarguista"), U("montacarguista2")
    mio = supply.request_move(jp, "Línea R2", "Despacho A", carga={"tipo": "MERMA", "kg": "8"}, asignado_id=mc.id)
    libre = supply.request_move(jp, "Línea R2", "Despacho B", carga={"tipo": "MERMA", "kg": "8"})
    ajeno = supply.request_move(jp, "Línea R2", "Despacho C", carga={"tipo": "MERMA", "kg": "8"}, asignado_id=otro.id)
    s.commit()
    c = app.test_client(); login(c, "montacarguista")
    h = c.get("/suministro/movimientos?vista=tabla&dia=2026-01-01").get_data(as_text=True)
    assert "Para ti" in h and "Sin dueño" in h and "Despacho A" in h and "Despacho B" in h and "Despacho C" not in h
    assert "Resumen en tabla" not in h and "Productividad por persona" not in h and "Día anterior" not in h
    assert "Empezar" in h
    # el jefe sigue viendo todo
    c2 = app.test_client(); login(c2, "coord.almacen")
    h2 = c2.get("/suministro/movimientos").get_data(as_text=True)
    assert "Resumen en tabla" in h2 and "Para ti" not in h2


def test_v284_calculadora_tambien_para_supervision_y_boton(app, s, U, new_order):
    from .test_web import login
    o, t = _picking_gr(s, U, new_order, 100)
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/EXT-002"
    c = app.test_client(); login(c, "superv.almacen.mp")
    r = c.get(url)
    assert r.status_code == 302 and r.headers["Location"].endswith("/peso")
    h = c.get(url + "?modo=clasico").get_data(as_text=True)
    assert "Picking por peso (calculadora de sacos)" in h
    h = c.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Picking por peso (calculadora)" in h



def test_v288_sin_peso_en_maestro_fechas_del_sticker_y_por_ov(app, s, U, new_order):
    import pytest
    from datetime import date, timedelta
    from app.models import PickingRecord, StockLot
    from app.services import picking_peso as pp
    from app.services.core import BusinessError
    from .test_web import csrf, login
    o, t = _picking_gr(s, U, new_order, 100, peso_saco=None)
    s.query(StockLot).filter_by(lote="G901A").one().fecha_venc = None   # lote sin FV en SAP
    s.commit()
    p = pp.productos([t])[0]
    assert p["peso_saco"] is None and p["sacos_falta"] is None
    lot = s.query(StockLot).filter_by(lote="G901A").one()
    with pytest.raises(BusinessError, match="F.V. del sticker"):
        pp.registrar(U("aux.almacen.mp"), [t], "GR-901", lot.id, 50, 2)
    fv = date.today() + timedelta(days=200)
    pp.registrar(U("aux.almacen.mp"), [t], "GR-901", lot.id, 50, 2, None, fv)
    s.commit()
    assert s.query(PickingRecord).filter_by(task_id=t.id).one().fecha_venc == fv
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/EXT-002/peso"
    c = app.test_client(); login(c, "aux.almacen.mp")
    h = c.get(url + f"?ov={t.id}").get_data(as_text=True)
    assert "Todas las OV juntas" in h and f"OV {o.numero}" in h and "readonly" in h and "Sacos sueltos" in h
    assert "escribe el peso de 1 saco" in h and "no siempre son de 50 kg" in h


def test_v291_lote_escrito_a_mano_por_liquidar_y_preguia_espera(app, s, U, new_order):
    """«si no aparece el lote debe haber opción de digitar lote, y debe guardarse a pesar que no esté en EXT-002; ya en la
    pre-guía sí o sí debe estar registrado en SAP»."""
    from datetime import date, timedelta
    import pytest
    from app.models import PickingRecord, StockLot
    from app.services import lote_por_liquidar as lpl, picking_peso as pp
    from app.services.core import BusinessError
    o, t = _picking_gr(s, U, new_order, 100)
    aux = U("aux.almacen.mp")
    fp, fv = date.today() - timedelta(days=3), date.today() + timedelta(days=300)
    with pytest.raises(BusinessError, match="número de lote"):
        pp.registrar(aux, [t], "GR-901", "otro", 50, 1, fp, fv, "")
    with pytest.raises(BusinessError, match="F.P. y la F.V."):
        pp.registrar(aux, [t], "GR-901", "otro", 50, 1, None, fv, "20727do")
    pp.registrar(aux, [t], "GR-901", "otro", 50, 1, fp, fv, "20727do")
    s.flush()
    lot = s.query(StockLot).filter_by(product_code="GR-901", warehouse_code="EXT-002", lote="20727DO").one()
    assert lot.estado == "POR_LIQUIDAR" and lot.cantidad == 50
    r = s.query(PickingRecord).filter_by(task_id=t.id, lote="20727DO").one()
    assert r.cantidad == 50 and r.bultos == 1 and r.fecha_venc == fv
    assert pp.productos([t])[0]["falta"] == 50
    assert "20727DO" in lpl.bloquea_guia(o)  # la pre-guía espera que SAP lo tenga
    # un lote escrito que sí está en SAP en el almacén, con SUS fechas, se toma de SAP (no queda «por liquidar»);
    # V316: con otras fechas sería otra parte del lote
    g = s.query(StockLot).filter_by(product_code="GR-901", warehouse_code="EXT-002", lote="G901A").one()
    pp.registrar(aux, [t], "GR-901", "otro", 50, 1, g.fecha_fab, g.fecha_venc, "g901a")
    s.flush()
    assert s.query(StockLot).filter_by(lote="G901A", estado="POR_LIQUIDAR").count() == 0
    assert pp.productos([t])[0]["falta"] == 0


def test_v291_pantalla_ofrece_otro_lote(app, s, U, new_order):
    from .test_web import csrf, login
    o, t = _picking_gr(s, U, new_order, 100)
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/EXT-002/peso"
    c = app.test_client(); login(c, "aux.almacen.mp")
    h = c.get(url).get_data(as_text=True)
    assert "Otro lote: escribirlo" in h and 'name="lote_txt"' in h and "sí o sí tiene que estar registrado en SAP" in h
    r = c.post(url, data={"_csrf": csrf(c, url), "accion": "peso", "producto": "GR-901", "lot_id": "otro",
                          "lote_txt": "x777", "kg": "50", "sacos": "1", "fp": "2026-12-01", "fv": "2027-12-01"},
               follow_redirects=True)
    assert "Guardado" in r.get_data(as_text=True)


def test_v313_calculadora_con_paletas():
    """«agregar un campo para cantidad de paletas porque sino va a estar picando uno por uno (25 toneladas)»."""
    from app.services import picking_peso as pp
    assert pp.calcular(50, 5, 10, 0, 25) == {"sacos": 1250, "kg": 62500}
    assert pp.calcular(50, 5, 10, 2) == {"sacos": 52, "kg": 2600}  # sin paletas: como antes


def test_v315_mas_que_lo_recomendado_del_mismo_lote(s, U, new_order):
    """«Se pickeó 23600 pero solo faltan 1378.2 de MP-038 lote 260343MU»: lo recomendado se registra y el resto se toma
    del mismo lote (tiene stock libre)."""
    from app.models import PickingRecord
    from app.services import picking_peso as pp
    o, t = _picking_gr(s, U, new_order, 100)
    p = pp.productos([t])[0]
    rec = next(x["lot"] for x in p["lotes"] if x["recomendado"])
    res = next(r for r in o.lines[0].reservations if r.estado == "ACTIVA" and r.lot_id == rec.id)
    res.cantidad = 30  # solo 30 recomendados de ese lote
    s.commit()
    q = pp.registrar(U("aux.almacen.mp"), [t], "GR-901", rec.id, 100, 2)
    s.flush()
    assert abs(q - 100) < 1e-6 and pp.productos([t])[0]["falta"] == 0
    assert sum(r.cantidad for r in s.query(PickingRecord).filter_by(task_id=t.id)) == 100


def test_v316_pesado_por_encima_del_stock_sap_queda_anotado(s, U, new_order):
    """El lote está en SAP con poco stock (no liquidaron lo de ayer): lo libre se toma del lote y el resto queda anotado
    «falta regularizar en SAP» (sin error)."""
    from app.services import lote_por_liquidar as lpl
    from app.services import picking_peso as pp
    o, t = _picking_gr(s, U, new_order, 100)
    p = pp.productos([t])[0]
    rec = next(x["lot"] for x in p["lotes"] if x["recomendado"])
    res = next(r for r in o.lines[0].reservations if r.estado == "ACTIVA" and r.lot_id == rec.id)
    otras = sum(r.cantidad or 0 for r in rec.reservations if r.estado == "ACTIVA" and r.id != res.id)
    res.cantidad = 30
    rec.cantidad = 50 + otras  # SAP solo tiene 50 libres para esta OV
    s.commit()
    q = pp.registrar(U("aux.almacen.mp"), [t], "GR-901", rec.id, 100, 2)
    s.flush()
    assert abs(q - 100) < 1e-6 and pp.productos([t])[0]["falta"] == 0
    assert lpl.bloquea_guia(o)  # lo pesado por encima espera la regularización en SAP


def test_v316_otro_lote_que_esta_en_sap_con_otras_fechas(s, U, new_order):
    from datetime import timedelta
    from app.services import lote_por_liquidar as lpl
    from app.services import picking_peso as pp
    o, t = _picking_gr(s, U, new_order, 100)
    rec = next(x["lot"] for x in pp.productos([t])[0]["lotes"] if x["recomendado"])
    fp = (rec.fecha_fab or rec.fecha_venc - timedelta(days=300)) + timedelta(days=1)
    fv = rec.fecha_venc + timedelta(days=1)
    pp.registrar(U("aux.almacen.mp"), [t], "GR-901", "otro", 40, 1, fp, fv, rec.lote)
    s.flush()
    from app.models import StockLot
    anot = s.query(StockLot).filter_by(lote=rec.lote, estado="POR_LIQUIDAR").one()
    assert lpl.otra_fecha(anot) and anot.fecha_venc == fv


def test_v318_completar_ov_guiada_1524(app, s, U, new_order):
    """«a pesar de estar guiada me deje completar» (1524, picking por peso)."""
    from app.services import picking as pk, picking_peso as pp, picking_cliente as pc
    from app.services.stock import consume_order
    from .test_web import csrf, login
    o, t = _picking_gr(s, U, new_order, 100)
    rec = next(x["lot"] for x in pp.productos([t])[0]["lotes"] if x["recomendado"])
    pp.registrar(U("aux.almacen.mp"), [t], "GR-901", rec.id, 40, 1)
    s.flush()
    t.estado = "LISTO"
    consume_order(o, U("lider.almacen"))
    o.estado = "ENTREGA_PARCIAL"
    s.commit()
    assert abs(pc.saldo_guiada(o) - 60) < 1e-9
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/EXT-002/peso"
    c = app.test_client(); login(c, "aux.almacen.mp")
    h = c.get(url).get_data(as_text=True)
    assert "Completar lo que falta" in h, h[:300]
    r = c.post(url, data={"_csrf": csrf(c, url), "accion": "completar", "tid": str(t.id)}, follow_redirects=True)
    assert "ya puedes picar" in r.get_data(as_text=True)
    s.expire_all()
    ts = pc.tareas(o.customer_id, o.fecha_compromiso, "EXT-002")
    p = pp.productos(ts)[0]
    assert abs(p["falta"] - 60) < 1e-9
    rec = p["lotes"][0]["lot"]
    pp.registrar(U("aux.almacen.mp"), ts, "GR-901", rec.id, 60, 1.2)
    s.flush()
    assert pp.productos(ts)[0]["falta"] == 0


def test_v318_guiada_en_sap_aun_preparada(app, s, U, new_order):
    """La OV tiene guía en SAP (pre-guía) pero en el módulo sigue «preparada» con su picking terminado: también se
    completa lo que falta."""
    from app.services import picking_cliente as pc, picking_peso as pp
    o, t = _picking_gr(s, U, new_order, 100)
    rec = next(x["lot"] for x in pp.productos([t])[0]["lotes"] if x["recomendado"])
    pp.registrar(U("aux.almacen.mp"), [t], "GR-901", rec.id, 40, 1)
    s.flush()
    t.estado = "LISTO"
    o.estado = "PREPARADA"
    o.preguia = {"sap": {"docnum": "70077"}, "items": []}
    s.commit()
    assert pc.guiada(o) and abs(pc.saldo_guiada(o) - 60) < 1e-9
    nueva = pc.completar_guiada(U("aux.almacen.mp"), t)
    s.flush()
    ts = pc.tareas(o.customer_id, o.fecha_compromiso, "EXT-002")
    assert ts[0].id == nueva.id and abs(pp.productos(ts)[0]["falta"] - 60) < 1e-9
    rec = pp.productos(ts)[0]["lotes"][0]["lot"]
    pp.registrar(U("aux.almacen.mp"), ts, "GR-901", rec.id, 60, 1.2)
    s.flush()
    assert pp.productos(ts)[0]["falta"] == 0


def test_v318_guiada_marcada_entregada_con_saldo(app, s, U, new_order):
    from app.services import picking_cliente as pc, picking_peso as pp
    from app.services.stock import consume_order
    o, t = _picking_gr(s, U, new_order, 100)
    rec = next(x["lot"] for x in pp.productos([t])[0]["lotes"] if x["recomendado"])
    pp.registrar(U("aux.almacen.mp"), [t], "GR-901", rec.id, 40, 1)
    s.flush()
    t.estado = "LISTO"
    consume_order(o, U("lider.almacen"))
    o.estado = "ENTREGADA"
    s.commit()
    assert pc.tareas(o.customer_id, o.fecha_compromiso, "EXT-002") and abs(pc.saldo_guiada(o) - 60) < 1e-9


def test_v371_ab_en_1524_solo_cantidad_sin_lote_ni_calculadora(app, s, U, new_order):
    from datetime import date, timedelta
    from app.models import PickingRecord, Product, StockLot
    from app.services import picking as pk
    from app.services import picking_peso as pp
    from .test_v64 import _cliente
    base = s.get(Product, "GR-901")
    s.add(Product(code="AB-991", descripcion="CONSERVA DE PRUEBA - MARCA X * 820 G", tipo="PT", peso_kg=0.82))
    s.add(StockLot(product_code="AB-991", warehouse_code="EXT-002", lote="SIN LOTE", cantidad=100,
                   fecha_venc=date.today() + timedelta(days=300), estado="DISPONIBLE"))
    s.commit()
    o = new_order([("AB-991", 12)])
    t = pk.tasks_of(o)[0]
    t.warehouse_code = "EXT-002"  # el AB se pica en 1524 (sin reserva de lote)
    s.commit()
    pk.assign(t, U("superv.almacen.mp"), [U("aux.almacen.mp").id])
    pk.start(t, U("aux.almacen.mp"), "ini.jpg")
    s.commit()
    assert not pp.con_calculadora("AB-991") and pp.con_calculadora("MP-001") and pp.con_calculadora("GR-901")
    c = _cliente(app, "aux.almacen.mp")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/EXT-002"
    html = c.get(url, follow_redirects=True).get_data(as_text=True)
    assert 'value="cantidad"' in html and "solo escribe <b>cuánto picaste</b>" in html
    assert pp.registrar_cantidad(U("aux.almacen.mp"), [t], "AB-991", 12) == 12
    s.commit()
    recs = s.query(PickingRecord).filter_by(task_id=t.id).all()
    assert sum(r.cantidad for r in recs) == 12 and o.lines[0].preparado == 12


def test_v372_ab_muestra_lo_de_sap_y_sin_stock_se_anota(app, s, U, new_order):
    from datetime import date, timedelta
    import pytest
    from app.models import Product, StockLot
    from app.services import picking as pk
    from app.services import picking_cliente as pc
    from app.services import picking_peso as pp
    from app.services.core import BusinessError
    from .test_v64 import _cliente
    s.add(Product(code="AB-992", descripcion="CONSERVA DE PRUEBA - MARCA X * 820 G", tipo="PT", peso_kg=0.82))
    s.add(StockLot(product_code="AB-992", warehouse_code="EXT-002", lote="SIN LOTE", cantidad=5,
                   fecha_venc=date.today() + timedelta(days=300), estado="DISPONIBLE"))
    s.commit()
    o = new_order([("AB-992", 12)])
    t = pk.tasks_of(o)[0]
    t.warehouse_code = "EXT-002"
    s.commit()
    pk.assign(t, U("superv.almacen.mp"), [U("aux.almacen.mp").id])
    pk.start(t, U("aux.almacen.mp"), "ini.jpg")
    s.commit()
    prod = next(p for p in pp.productos([t]) if p["producto"] == "AB-992")
    assert prod["sap_disp"] == 5
    c = _cliente(app, "aux.almacen.mp")
    html = c.get(f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/EXT-002",
                 follow_redirects=True).get_data(as_text=True)
    assert "En SAP hay <b>5" in html and "¿No hay stock en SAP en tu almacén?" in html
    with pytest.raises(BusinessError):
        pp.registrar_cantidad(U("aux.almacen.mp"), [t], "AB-992", 12)
    s.rollback()
    assert pp.registrar_cantidad(U("aux.almacen.mp"), [t], "AB-992", 5) == 5
    s.commit()
    pc.anotar_sticker(U("aux.almacen.mp"), [t], "AB-992", "SIN LOTE", date.today() - timedelta(days=10),
                      date.today() + timedelta(days=300), 7)
    s.commit()
    assert o.lines[0].preparado == 12


def test_v373_ab_se_asigna_a_alm001_o_1524(app, s, U, new_order):
    from datetime import date, timedelta
    from app.models import Product, StockLot
    from app.services import picking as pk
    s.add(Product(code="AB-993", descripcion="CONSERVA DE PRUEBA - MARCA X * 820 G", tipo="PT", peso_kg=0.82))
    s.add(StockLot(product_code="AB-993", warehouse_code="ALM-001", lote="SIN LOTE", cantidad=50,
                   fecha_venc=date.today() + timedelta(days=300), estado="DISPONIBLE"))
    s.commit()
    o = new_order([("AB-993", 12)])
    t = pk.tasks_of(o)[0]
    assert t.warehouse_code == "ALM-001"
    ids = {u.id for u in pk.staff_tarea(t)}
    assert U("aux.almacen.mp").id in ids and U("aux.almacen").id in ids
    pk.assign(t, U("lider.almacen"), [U("aux.almacen.mp").id])
    s.commit()
    assert t.asignados == [U("aux.almacen.mp").id] and t.warehouse_code == "ALM-001"
    o2 = new_order([("PT-905", 3)])  # lo que no es AB sigue solo con su almacén
    assert U("aux.almacen.mp").id not in {u.id for u in pk.staff_tarea(pk.tasks_of(o2)[0])}


def test_v374_supervisor_1524_asignable(s, U, new_order):
    from app.services import picking as pk
    assert U("superv.almacen.mp").id in {u.id for u in pk.asignables("EXT-002")}
    assert U("superv.almacen.mp").id not in {u.id for u in pk.asignables("ALM-001")}


def test_v375_rol_supervisor_1524_sin_almacen_en_ficha(s, U):
    from app.services import picking as pk
    u = U("coord.almacen.mp")
    u.almacen = ""
    s.commit()
    assert u.id in {x.id for x in pk.asignables("EXT-002")} and u.id not in {x.id for x in pk.asignables("ALM-001")}


def test_v376_jefe_logistica_en_1524_y_1560(s, U):
    from app.models import User
    from app.services import picking as pk
    j = s.query(User).filter_by(role_code="JEFE_LOGISTICA", activo=True).first()
    assert j is not None
    assert j.id in {x.id for x in pk.asignables("EXT-002")} and j.id in {x.id for x in pk.asignables("ALM-001")}


def test_v378_1524_sin_validacion_al_todo_listo(s, U, new_order):
    from app.models import StockLot
    from app.services import picking_cliente as pc
    from app.services import picking_peso as pp
    from app.services import picking_validacion as pv
    o, t = _picking_gr(s, U, new_order, 100)
    lot = s.query(StockLot).filter_by(product_code="GR-901", warehouse_code="EXT-002").first()
    pp.registrar(U("aux.almacen.mp"), [t], "GR-901", lot.id, 100, 2)
    s.commit()
    pc.finalizar(U("aux.almacen.mp"), [t], "fin.jpg")
    s.commit()
    assert not pv.por_validar(t) and t.estado == "LISTO"


def test_v382_avisos_del_picking_solo_al_personal_operativo(s, U):
    from app.models import User
    from app.services import picking as pk
    j = s.query(User).filter_by(role_code="JEFE_LOGISTICA", activo=True).first()
    assert j.id in {u.id for u in pk.asignables("ALM-001")}  # se le puede asignar
    assert j.id not in {u.id for u in pk.staff("ALM-001")}  # pero no recibe los avisos del picking programado
    assert U("superv.almacen.mp").id not in {u.id for u in pk.staff("EXT-002")}


def test_v410_asistente_de_almacen_asignable(s, U):
    from app.services import picking as pk
    a = U("asist.almacen")
    assert a.id in {u.id for u in pk.asignables("ALM-001")}  # con su almacén
    a.almacen = ""
    s.commit()
    assert a.id in {u.id for u in pk.asignables("ALM-001")} and a.id in {u.id for u in pk.asignables("EXT-002")}
    assert a.id not in {u.id for u in pk.staff("ALM-001")}  # los avisos siguen solo al personal con almacén
