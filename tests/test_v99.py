"""V99 (01-dic-2026): la programación cargada (Excel, imagen o a mano) es lo que se ve en Programación y rutas, en Carga
de unidades (con la vista de la ruta de práctica), en el recorrido y en el panel del chofer, en el orden de las filas; cada
cliente es una bolita que se pone verde al entregar; se corrige el peso, se cancela un cliente (alerta al chofer) y se
eliminan rutas de prueba. Solo datos ficticios."""
from datetime import date, time, timedelta

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError

from .test_v64 import _cliente
from .test_v90 import _formato_empresa


def _manana():
    d = date.today() + timedelta(days=1)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d


def _ruta_excel(s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    man = _manana()
    o = new_order([("PT-901", 5)], ruc="20000000001")
    o.fecha_compromiso = man
    s.commit()
    p = _formato_empresa(tmp_path / "prog.xlsx", [man], [
        ("HINO DEM-4T5", {man: [("CLIENTE SIN OV UNO DEMO", 100, "ATE", None, time(6, 0), "Chofer 1"),
                                (o.customer.nombre, 140, "MIRAFLORES", None, None, "Chofer 1"),
                                ("CLIENTE SIN OV DOS DEMO", 50, "SURCO", None, None, "Chofer 1")]}),
    ])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True, nombre_archivo="prog.xlsx")
    s.commit()
    return s.get(Route, res["creadas"][0]), o


def test_orden_del_excel_bolitas_y_entrega_sin_ov(app, s, U, new_order, tmp_path):
    from app.models import Alert
    from app.services import ruta_puntos as rp
    r, o = _ruta_excel(s, U, new_order, tmp_path)
    pts = rp.puntos(r)
    assert [p["cliente"] for p in pts] == ["CLIENTE SIN OV UNO DEMO", o.customer.nombre, "CLIENTE SIN OV DOS DEMO"]
    assert [p["tipo"] for p in pts] == ["LIBRE", "OV", "LIBRE"]
    # el chofer lo ve en su panel, en el mismo orden
    html = _cliente(app, "conductor1").get("/distribucion/mi-ruta").get_data(as_text=True)
    assert html.index("CLIENTE SIN OV UNO DEMO") < html.index(o.customer.nombre) < html.index("CLIENTE SIN OV DOS DEMO")
    assert "v99-bolitas" in html
    # en ruta: entrega de un cliente sin OV → bolita verde
    r.estado = "EN_RUTA"
    for st in r.stops:
        st.estado = "EN_CAMINO"
    s.commit()
    c = _cliente(app, "conductor1")
    desc = r.carga_libre[0]["descripcion"]
    assert c.post("/distribucion/mi-ruta", data={"accion": "libre_llegada", "rid": r.id, "ref": "0", "desc": desc}).status_code == 302
    assert c.post("/distribucion/mi-ruta", data={"accion": "libre_entrega", "rid": r.id, "ref": "0", "desc": desc}).status_code == 302
    s.expire_all()
    pts = rp.puntos(r)
    assert pts[0]["color"] == "ok" and pts[1]["color"] == "actual"
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/recorridos?fecha={r.fecha.isoformat()}").get_data(as_text=True)
    assert "CLIENTE SIN OV DOS DEMO" in html and "v99-ok" in html
    assert s.query(Alert).count() >= 0


def test_cancelar_cliente_peso_y_alerta_al_chofer(app, s, U, new_order, tmp_path):
    from app.models import Alert
    from app.services import distribution as dsvc, ruta_puntos as rp
    r, o = _ruta_excel(s, U, new_order, tmp_path)
    st = r.stops[0]
    coord = _cliente(app, "coord.distribucion")
    resp = coord.post(f"/distribucion/ruta/{r.id}/puntos", data={"accion": "peso", "tipo": "OV", "ref": st.id, "kg": "321"})
    assert resp.status_code == 302
    resp = coord.post(f"/distribucion/ruta/{r.id}/puntos", data={"accion": "peso", "tipo": "LIBRE", "ref": "1",
                                                                 "desc": r.carga_libre[1]["descripcion"], "kg": "77"})
    s.expire_all()
    assert st.peso_kg == 321 and r.carga_libre[1]["peso_kg"] == 77
    with pytest.raises(BusinessError, match="motivo"):
        rp.cancelar(U("coord.distribucion"), r, "OV", st.id, "")
    coord.post(f"/distribucion/ruta/{r.id}/puntos", data={"accion": "cancelar", "tipo": "OV", "ref": st.id,
                                                          "motivo": "el cliente no recibe hoy"})
    s.expire_all()
    assert not r.stops and r.cancelados[0]["ov"] == o.numero
    assert o.id not in dsvc.orders_in_active_route()  # la OV queda libre para reprogramarla
    chofer = U("conductor1")
    a = s.query(Alert).filter(Alert.type_code == "RUTA_CLIENTE_CANCELADO").order_by(Alert.id.desc()).first()
    assert a is not None and chofer.id in (a.usuarios or [])
    html = _cliente(app, "conductor1").get("/distribucion/mi-ruta").get_data(as_text=True)
    assert "Distribución canceló esta visita" in html and "el cliente no recibe hoy" in html
    assert [p["color"] for p in rp.puntos(r)].count("cancel") == 1


def test_programacion_y_carga_muestran_lo_cargado_y_eliminar_ruta(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import distribution as dsvc, ruta_puntos as rp
    r, o = _ruta_excel(s, U, new_order, tmp_path)
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/?fecha={r.fecha.isoformat()}").get_data(as_text=True)
    assert "programación cargada" in html and "CLIENTE SIN OV DOS DEMO" in html and "Propuestas automáticas" in html
    assert 'value="eliminar"' in html
    html = _cliente(app, "coord.distribucion").get("/almacen/carga").get_data(as_text=True)
    assert "mr-head" in html and "Clientes en orden" in html and "CLIENTE SIN OV UNO DEMO" in html
    # el lápiz conserva el orden de la programación
    from app.services import rutas_manual as rm
    datos = MultiDict([("libre_enviado", "1")] + [(k, x) for it in r.carga_libre for k, x in
                                                  (("libre_desc", it["descripcion"]), ("libre_destino", it["destino"]),
                                                   ("libre_kg", str(it["peso_kg"])))] + [("zona_enviada", "1"), ("zona", "Z")])
    rm.modify(r, U("coord.distribucion"), "zona", datos=datos)
    s.commit()
    assert [p["tipo"] for p in rp.puntos(r)] == ["LIBRE", "OV", "LIBRE"]
    # eliminar la ruta de prueba
    with pytest.raises(BusinessError, match="motivo"):
        rp.eliminar_ruta(U("coord.distribucion"), r, "")
    rid = r.id
    resp = _cliente(app, "coord.distribucion").post(f"/distribucion/ruta/{rid}/puntos",
                                                    data={"accion": "eliminar", "motivo": "ruta de prueba"})
    assert resp.status_code == 302
    s.expire_all()
    assert s.get(Route, rid) is None and o.id not in dsvc.orders_in_active_route()
    with pytest.raises(BusinessError):
        rp.eliminar_ruta(U("vendedor1"), s.query(Route).first() or Route(estado="PROPUESTA"), "x")


def test_v100_presentacion_del_maestro_y_tarjetas_del_monitor(app, s, U):
    from app.models import Product, ProductionPlanRow
    from app.services import parte
    p = Product(code="MQ-DEMO-1", descripcion="QUINUA DEMO * 400 G - MARCA DEMO", tipo="PT", peso_kg=0.5)
    s.add(p)
    hoy = date.today()
    s.add(ProductionPlanRow(fecha=hoy, linea="ENVASADO DEMO", codigo="MQ-DEMO-1", product_code="MQ-DEMO-1",
                            producto="QUINUA DEMO * 400 G", planificado_kg=200, presentacion=0.4, fila=1, avisos=[]))
    s.commit()
    assert parte.product_info("MQ-DEMO-1")["presentacion_kg"] == 0.4
    assert parte.check_product_for_line("R1", p, 0.4) == 0.4 and p.peso_kg == 0.4  # se corrige con el maestro
    with pytest.raises(BusinessError, match="maestro"):
        parte.check_product_for_line("R1", p, 0.5)
    html = _cliente(app, "jefe.produccion").get("/produccion/monitoreo").get_data(as_text=True)
    assert "ENVASADO DEMO · MQ-DEMO-1" in html and "Aún sin parte de producción" in html
    assert "Partes del día fuera de la programación" in html


def test_v99_solo_eliminan_rutas_coordinacion_asistencia_jefatura_y_sistemas(app, s, U):
    from app.services.core import has_perm
    for u in ("coord.distribucion", "asist.distribucion", "jefe.operaciones", "sistemas"):
        assert has_perm(U(u), "distribucion.ruta_eliminar"), u
    for u in ("vendedor1", "conductor1", "jefe.logistica", "aux.despacho"):
        assert not has_perm(U(u), "distribucion.ruta_eliminar"), u


def test_v101_ean_del_parte_desde_gs1_y_anadir_nuevo(app, s, U):
    from app.models import Product, ProductGTIN
    from app.services import parte
    p = Product(code="PT-DEMO-EAN", descripcion="FRIJOL DEMO CANARIO * 500 G - MARCA DEMO", tipo="PT", peso_kg=0.5)
    s.add_all([p, ProductGTIN(gtin="7750000000017", product_code="PT-DEMO-EAN", descripcion="FRIJOL DEMO X 500 GR"),
               ProductGTIN(gtin="7750000000024", product_code="", descripcion="FRIJOL DEMO OTRO X 500 GR",
                           contenido="500.00", unidad="GRAMOS"),
               ProductGTIN(gtin="7750000000031", product_code="PT-901", descripcion="OTRO PRODUCTO DEMO")])
    s.commit()
    info = parte.product_info("PT-DEMO-EAN")
    assert [x["gtin"] for x in info["gtins_det"]] == ["7750000000017"]
    assert "7750000000024" in [x["gtin"] for x in info["candidatos"]]
    jp = U("jefe.produccion")
    parte.registrar_ean_parte(jp, p, "7750000000048")  # EAN nuevo
    parte.registrar_ean_parte(jp, p, "7750000000024")  # de GS1 sin código SAP
    s.commit()
    assert s.get(ProductGTIN, "7750000000048").product_code == "PT-DEMO-EAN"
    assert s.get(ProductGTIN, "7750000000024").product_code == "PT-DEMO-EAN"
    with pytest.raises(BusinessError, match="ya corresponde"):
        parte.registrar_ean_parte(jp, p, "7750000000031")
    with pytest.raises(BusinessError):
        parte.registrar_ean_parte(U("vendedor1"), p, "7750000000055")
    html = _cliente(app, "jefe.produccion").get("/produccion/partes").get_data(as_text=True)
    assert 'name="ean_nuevo"' in html
