"""V97 (01-dic-2026): quitar choferes de prueba de sus rutas, editar el peso, OV a la carga sin OV, PERSONAL (primero el
chofer), foto de la zona de carga limpia, checklists para Coordinación, rango de capacidad configurable y el plan del
día con el formato del Excel de Producción. Solo datos ficticios."""
import io
from datetime import date, time, timedelta

from werkzeug.datastructures import MultiDict

from .test_v64 import _cliente
from .test_v90 import _formato_empresa


def _manana():
    d = date.today() + timedelta(days=1)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d


def test_eliminar_chofer_quitandolo_de_sus_rutas(app, s, U, new_order):
    from app.models import Driver, Route, Vehicle
    from app.services import fleet, rutas_manual as rm
    coord = U("coord.distribucion")
    o = new_order([("PT-901", 5)], ruc="20000000001")
    s.commit()
    v = s.query(Vehicle).filter_by(placa="DEM-4T5").one()
    d = s.query(Driver).filter_by(nombre="Chofer 2").first()
    r = rm.create_manual(coord, _manana(), {"vehicle_id": v.id, "driver_id": d.id}, [o.id])
    s.commit()
    assert fleet.eliminar(coord, "conductor", d.id, "chofer de prueba", desvincular=True) == "de baja"
    s.commit()
    r = s.get(Route, r.id)
    assert r.driver_id is None and r.vehicle_id == v.id
    assert any("eliminado de Flota" in a for a in r.advertencias) and any(c["campo"] == "chofer" for c in r.cambios)
    assert 'name="desvincular"' in _cliente(app, "coord.distribucion").get("/distribucion/flota").get_data(as_text=True)


def test_editar_peso_y_asignar_ov_a_la_carga_sin_ov(app, s, U, new_order):
    from app.models import Driver, Route, Vehicle
    from app.services import rutas_manual as rm
    o1 = new_order([("PT-901", 5)], ruc="20000000001")
    o2 = new_order([("PT-901", 3)], ruc="20000000002")
    s.commit()
    v = s.query(Vehicle).filter_by(placa="DEM-4T5").one()
    d = s.query(Driver).filter_by(nombre="Chofer 1").first()
    r = rm.create_manual(U("coord.distribucion"), _manana(), {"vehicle_id": v.id, "driver_id": d.id}, [o1.id])
    rm.modify(r, U("coord.distribucion"), "carga sin OV", datos=MultiDict([
        ("libre_enviado", "1"), ("libre_desc", "CLIENTE SIN OV DEMO"), ("libre_destino", "ATE"), ("libre_kg", "50")]))
    s.commit()
    assert r.carga_libre
    st = r.stops[0]
    datos = MultiDict([("libre_enviado", "1"), ("libre_desc", "CLIENTE SIN OV DEMO"), ("libre_destino", "ATE"),
                       ("libre_kg", "50"), ("libre_ov", o2.numero), (f"peso_{st.id}", "777")])
    rm.modify(r, U("asist.distribucion"), "ajuste", datos=datos)
    s.commit()
    r = s.get(Route, r.id)
    assert sorted(x.order.numero for x in r.stops) == sorted([o1.numero, o2.numero])
    assert not r.carga_libre
    assert next(x for x in r.stops if x.order_id == o1.id).peso_kg == 777
    assert {c["campo"] for c in r.cambios} >= {"OV asignada a la carga sin OV", f"peso OV {o1.numero}"}
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/ruta/{r.id}?editar=1").get_data(as_text=True)
    assert f'name="peso_{st.id}"' in html


def test_personal_primero_es_el_chofer(app, s, U, tmp_path):
    from app.services import rutas_excel as rx
    man = _manana()
    aux = U("aux.despacho").nombre
    p = _formato_empresa(tmp_path / "prog.xlsx", [man], [
        ("HINO DEM-4T5", {man: [("CLIENTE SIN OV DEMO", "6 PALLETS", "ATE", None, time(6, 0), f"Chofer 3, {aux}")]}),
        ("UNIDAD DEMO", {man: [("OTRO CLIENTE DEMO", 100, "LIMA", None, None, "CHOFER NUEVO DEMO, AUXILIAR NUEVO DEMO")]}),
    ])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    r1, r2 = res["rutas"]
    assert r1["chofer"] == "Chofer 3" and r1["auxiliares"] == [aux]
    assert any("6 PALLETS" in x for x in r1["libre"])
    assert r2["chofer"] == "CHOFER NUEVO DEMO" and not r2["auxiliares"]
    assert any("Chofer «CHOFER NUEVO DEMO»" in a for a in r2["avisos"])
    assert any("Auxiliar «AUXILIAR NUEVO DEMO»" in a for a in r2["avisos"])


def test_foto_zona_de_carga_limpia_y_checklists_para_coordinacion(app, s, U, new_order):
    from app.models import Driver, Route, Vehicle
    from app.services import rutas_manual as rm, vehicle_checklist as vc
    o = new_order([("PT-901", 5)], ruc="20000000001")
    s.commit()
    v = s.query(Vehicle).filter_by(placa="DEM-450").one()
    d = s.query(Driver).filter_by(nombre="Chofer 1").first()
    r = rm.create_manual(U("coord.distribucion"), _manana(), {"vehicle_id": v.id, "driver_id": d.id}, [o.id])
    r.estado = "CONFIRMADA"
    s.commit()
    chofer = s.get(__import__("app.models", fromlist=["User"]).User, d.user_id)
    c = _cliente(app, chofer.username)
    resp = c.post("/distribucion/mi-ruta", data={"accion": "zona_limpia", "rid": str(r.id),
                                                 "fotos": [(io.BytesIO(b"\xff\xd8\xff demo"), "a.jpg"),
                                                           (io.BytesIO(b"\xff\xd8\xff demo"), "b.jpg")]},
                  content_type="multipart/form-data")
    assert resp.status_code == 302
    s.expire_all()
    assert len(s.get(Route, r.id).fotos["zona_limpia"]) == 2
    # lo que registran los choferes en el checklist diario lo ve Coordinación de Distribución
    vc.register_daily(chofer, v, "INICIO_DIA", {code: "B" for code, *_ in vc.items()}, km=1000,
                      foto_adelante="a.jpg", foto_atras="b.jpg")
    s.commit()
    html = _cliente(app, "coord.distribucion").get("/distribucion/checklist-diario").get_data(as_text=True)
    assert "Checklists diarios de hoy (todos los conductores)" in html and "DEM-450" in html


def test_rango_de_capacidad_y_plan_del_dia_como_su_excel(app, s, U):
    from app.models import ProductionPlanRow
    from app.services.core import param
    hoy = date.today()
    s.add_all([ProductionPlanRow(fecha=hoy, semana=hoy.isocalendar()[1], op="OP-1", linea="LINEA DEMO B", cliente="CLI DEMO",
                                 planificado_kg=500, presentacion=50, codigo="PT-901", producto="PRODUCTO DEMO", fila=2,
                                 avisos=[]),
               ProductionPlanRow(fecha=hoy, linea="LINEA DEMO A", producto="OTRO DEMO", fila=1, avisos=[])])
    s.commit()
    fila = s.query(ProductionPlanRow).filter_by(op="OP-1").one()
    for u in ("jefe.produccion", "asist.produccion"):
        c = _cliente(app, u)
        html = c.get(f"/produccion/plan?periodo=DIA&dia={hoy.isoformat()}").get_data(as_text=True)
        assert "como en su Excel" in html and "LINEA DEMO B" in html and 'name="rmin"' in html, u
        assert html.index("LINEA DEMO A") < html.index("LINEA DEMO B")  # orden de las filas del Excel
    c = _cliente(app, "asist.produccion")
    assert c.post("/produccion/plan", data={"accion": "rango", "rmin": "70", "rmax": "110", "periodo": "DIA"}).status_code == 302
    assert c.post("/produccion/plan", data={"accion": "marcar_fila", "fila_id": str(fila.id), "programado": "1",
                                            "ejecutado": "FINALIZADO", "periodo": "DIA"}).status_code == 302
    s.expire_all()
    from app.services.core import clear_cache
    clear_cache()
    assert param("plan_capacidad_min_pct") == 70 and param("plan_capacidad_max_pct") == 110
    fila = s.get(ProductionPlanRow, fila.id)
    assert fila.programado and fila.ejecutado == "FINALIZADO"
    assert _cliente(app, "vendedor1").post("/produccion/plan", data={"accion": "rango", "rmin": "1", "rmax": "2"}).status_code in (302, 403)
    clear_cache()
    assert param("plan_capacidad_min_pct") == 70


def test_v98_checklist_lista_todas_las_unidades_y_monitor_con_el_plan_de_hoy(app, s, U):
    from app.models import ProductionPlanRow, Vehicle
    s.add_all([Vehicle(placa="CBB-001", capacidad_kg=0, propio=True, disponible=False),  # como las cargadas de GEOSAT
               Vehicle(placa="TER-002", capacidad_kg=1000, propio=False),
               Vehicle(placa="BAJ-003", capacidad_kg=1000, baja=True)])
    hoy = date.today()
    s.add_all([ProductionPlanRow(fecha=hoy, linea="CIMBRIA + IQ", cliente="CLI DEMO", planificado_kg=25000, presentacion=50,
                                 codigo="PT-901", producto="PRODUCTO DEMO HOY", product_code="PT-901", fila=1, avisos=[]),
               ProductionPlanRow(fecha=hoy + timedelta(days=1), linea="R3", producto="PRODUCTO DEMO MANANA", fila=2,
                                 avisos=[])])
    s.commit()
    html = _cliente(app, "conductor1").get("/distribucion/checklist-diario").get_data(as_text=True)
    assert "CBB-001" in html and "TER-002" in html and "BAJ-003" not in html
    html = _cliente(app, "jefe.produccion").get("/produccion/monitoreo").get_data(as_text=True)
    assert "según el Excel de Producción" in html and "PRODUCTO DEMO HOY" in html and "PRODUCTO DEMO MANANA" not in html
    assert "CIMBRIA + IQ" in html and "SIN INICIAR" in html.replace("_", " ")
