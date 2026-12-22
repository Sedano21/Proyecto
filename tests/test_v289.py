"""V289: «Armar programación» en el Cuadro de despacho: planilla como su Excel, se guarda y se vuelve a abrir, se
descarga en Excel (mismo formato) y crea las rutas por la revisión de la programación en Excel."""
import io
import json
from datetime import date, timedelta

from .test_web import csrf, login


def _datos(s):
    from app.models import Driver, Vehicle
    v = s.query(Vehicle).filter(Vehicle.baja.is_(False)).first()
    d = s.query(Driver).filter(Driver.disponible.is_(True)).first()
    return v, d, {"vehiculos": [{"placa": v.placa, "chofer": d.nombre, "auxiliares": "",
                                 "filas": [{"cliente": "CLIENTE DEMO UNO", "peso": "350", "direccion": "LA PARADA", "viaje": 1},
                                           {"cliente": "CLIENTE DEMO DOS", "peso": 102, "direccion": "ATE", "viaje": 1},
                                           {"cliente": "CLIENTE DEMO TRES", "peso": 320, "direccion": "HUACHIPA", "viaje": 2}]}]}


def test_guardar_volver_a_abrir_y_excel(app, s, U):
    from openpyxl import load_workbook
    from app.services import programacion_armada as pa
    v, d, datos = _datos(s)
    f = date.today() + timedelta(days=1)
    pa.guardar(U("coord.distribucion"), f, datos)
    s.commit()
    x = pa.cargar(f)
    assert x["vehiculos"][0]["placa"] == v.placa and len(x["vehiculos"][0]["filas"]) == 3 and x["guardado"]["usuario"]
    wb = load_workbook(io.BytesIO(pa.excel(f, x)))
    ws = wb.active
    cab = [c.value for c in ws[3]]
    assert cab == ["PLACA", "OV", "TRASLADO", "CLIENTE", "PESO", "DIRECCIÓN", "N° VIAJE", "CHÓFER", "AUXILIAR(ES)"]
    assert ws.cell(4, 7).value == "1ER VIAJE - 1ER PTO" and ws.cell(5, 7).value == "1ER VIAJE - 2DO PTO"
    assert ws.cell(6, 7).value == "2DO VIAJE - 1ER PTO" and ws.cell(2, 2).value == f.strftime("%d/%m/%Y")


def test_pantalla_guardar_y_crear_rutas(app, s, U):
    v, d, datos = _datos(s)
    f = (date.today() + timedelta(days=1)).isoformat()
    c = app.test_client(); login(c, "coord.distribucion")
    assert "Armar programación" in c.get(f"/operacion/despacho?fecha={f}").get_data(as_text=True)
    url = f"/operacion/despacho/armar?fecha={f}"
    h = c.get(url).get_data(as_text=True)
    assert "Agregar vehículo" in h and "CLIENTES" in h and "AUXILIAR(ES)" in h and "Crear las rutas" in h
    tok = csrf(c, url)
    r = c.post(url, data=json.dumps({"accion": "guardar", "programacion": datos}), content_type="application/json",
               headers={"X-CSRF": tok})
    assert r.get_json()["ok"] and r.get_json()["clientes"] == 3
    assert "CLIENTE DEMO DOS" in c.get(url).get_data(as_text=True)
    r = c.get(url + "&excel=1")
    assert r.status_code == 200 and r.data[:2] == b"PK"
    # crear: pasa por la revisión de «Programación en Excel» (todavía no crea nada)
    r = c.post(url, data={"_csrf": tok, "accion": "crear", "datos": json.dumps(datos), "fecha": f})
    h = r.get_data(as_text=True)
    assert r.status_code == 200 and "CLIENTE DEMO UNO" in h
    # otro perfil sin permiso no entra
    c2 = app.test_client(); login(c2, "vendedor1")
    assert c2.get(url).status_code in (302, 403)



def test_v290_traslados_y_ov_en_la_ruta_y_dia_siguiente(app, s, U, new_order):
    """Los traslados por programar salen al costado y, con su OV, llegan a la ruta al crearla."""
    import os
    from app.models import StockLot, Transfer, Warehouse
    from app.services import programacion_armada as pa
    from app.services import rutas_excel as rx
    o = new_order([("PT-905", 5)], dias=1)
    # un lote de un producto con peso conocido (en la suite completa el primer lote puede ser un insumo sin peso: 0 kg)
    lot = s.query(StockLot).filter(StockLot.cantidad > 10, StockLot.product_code == "PT-905").first()
    destino = next(w.code for w in s.query(Warehouse) if w.code != lot.warehouse_code)
    t = Transfer(origen_lot_id=lot.id, destino_code=destino, cantidad=2, estado="AUTORIZADO")
    s.add(t); s.commit()
    f = o.fecha_compromiso
    pool = pa.por_programar(f)
    tr = next(x for x in pool if x.get("traslado") == str(t.id))
    assert tr["cliente"].startswith("Traslado") and tr["peso"] > 0
    ovf = next(x for x in pool if x.get("ov") in (o.numero, o.sap_docnum))
    v, d, _ = _datos(s)
    datos = {"vehiculos": [{"placa": v.placa, "chofer": d.nombre, "auxiliares": "",
                            "filas": [dict(ovf, viaje=1), dict(tr, viaje=1)]}]}
    pa.guardar(U("coord.distribucion"), f, datos)
    s.flush()
    assert not any(x.get("traslado") == str(t.id) for x in pa.por_programar(f, pa.cargar(f)))
    up = app.config["UPLOAD_DIR"]; os.makedirs(up, exist_ok=True)
    path = os.path.join(up, "rutas_excel_prueba290.xlsx")
    with open(path, "wb") as fh:
        fh.write(pa.excel(f, pa.cargar(f)))
    res = rx.procesar(U("coord.distribucion"), path, f, aplicar=False)
    ruta = res["rutas"][0]
    assert t.id in ruta["traslados"]
    s.rollback()
    # sin fecha, se abre el día siguiente hábil
    from .test_web import login
    c = app.test_client(); login(c, "coord.distribucion")
    from datetime import date
    h = c.get("/operacion/despacho/armar").get_data(as_text=True)
    assert date.today().isoformat() not in h.split('name="fecha" value="')[1][:10]


def test_v290_buscar_ov_de_otra_fecha(app, s, U, new_order, cust, today):
    """«puede que una OV no le cambiaron la fecha de despacho»: se busca por cliente/número aunque sea de otra fecha."""
    from datetime import timedelta
    from app.services import programacion_armada as pa
    o = new_order([("PT-905", 5)], dias=20)
    nombre = o.customer.nombre.split()[0]
    assert o.sap_docnum or o.numero
    res = pa.buscar(nombre)
    assert any(r["ov"] in (o.sap_docnum, o.numero) for r in res)
    assert pa.buscar(o.numero) and pa.buscar("") == []
    # no está en el panel del día (su fecha es otra) pero sí en el buscador
    assert not any(r["ov"] in (o.sap_docnum, o.numero) for r in pa.por_programar(today + timedelta(days=1), {}))


def test_v291_orden_vehiculos_registrados_y_enlace_al_dia_siguiente(app, s, U, new_order, cust, today):
    """«los vehículos ya se tienen registrados y choferes también; lo primero que tienen que salir es los clientes con OV
    para despacho con esa fecha (se programa un día antes)»."""
    from datetime import timedelta
    from app.services import programacion_armada as pa
    from tests.test_web import login
    hoy_ov = new_order([("PT-905", 5)], dias=0)
    man = new_order([("PT-905", 5)], dias=1)
    s.commit()
    pool = pa.por_programar(man.fecha_compromiso)
    ovs = [x for x in pool if x.get("ov")]
    ids = [x["ov"] for x in ovs]
    num = lambda o: o.sap_docnum or o.numero  # noqa: E731
    if num(hoy_ov) in ids:  # la atrasada va después de las del día
        assert ids.index(num(man)) < ids.index(num(hoy_ov)) and ovs[ids.index(num(hoy_ov))]["atrasada"]
    assert all(not x.get("traslado") for x in pool[:len(ovs)])  # los traslados al final
    cat = pa.catalogos()
    assert cat["vehiculos"] and {"placa", "capacidad", "chofer", "disponible"} <= set(cat["vehiculos"][0])
    c = app.test_client(); login(c, "coord.distribucion")
    h = c.get("/operacion/despacho/armar").get_data(as_text=True)
    assert "Elige el vehículo" in h and "data-armar" in h and "🧩" not in h


def test_v297_motivo_de_vehiculo_no_disponible(app, s, U):
    """«¿por qué sale CBB no disponible?»: se dice el motivo (avería grave sin cerrar o marcado en Flota)."""
    from app.models import Vehicle
    from app.services import maintenance, programacion_armada as pa
    v = s.query(Vehicle).filter(Vehicle.baja.is_(False), Vehicle.capacidad_kg > 0).first()
    v.disponible = False
    s.flush()
    m = {c["placa"]: c for c in pa.catalogos()["vehiculos"]}[v.placa]
    assert not m["disponible"] and "Flota" in m["motivo"]
    v.disponible = True
    maintenance.report_breakdown(U("coord.distribucion"), v, "Frenos sin fuerza", "ALTA")
    s.flush()
    m = {c["placa"]: c for c in pa.catalogos()["vehiculos"]}[v.placa]
    assert not m["disponible"] and "avería grave" in m["motivo"] and "Frenos" in m["motivo"]


def test_v299_externo_y_recojo_en_planta(app, s, U, new_order):
    """«también debemos poder jalar externo y recojo en planta… fijo… en el nombre de ECOFER también falta si es externo»."""
    import io
    import os
    from openpyxl import load_workbook
    from app.services import programacion_armada as pa
    from app.services import rutas_excel as rx
    o = new_order([("PT-905", 5)], dias=1)
    r = new_order([("PT-905", 3)], dias=1)
    r.modalidad_entrega = "RECOJO"
    s.commit()
    f = o.fecha_compromiso
    pool = pa.por_programar(f)
    rec = next(x for x in pool if x.get("ov") in (r.numero, r.sap_docnum))
    assert rec.get("recojo") and rec["direccion"] == "RECOJO EN PLANTA"
    ovf = next(x for x in pool if x.get("ov") in (o.numero, o.sap_docnum))
    datos = {"vehiculos": [
        {"tipo": "EXTERNO", "placa": "EXTERNO", "empresa": "ECOFER", "chofer": "Juan Ficticio", "auxiliares": "",
         "filas": [dict(ovf, viaje=1)]},
        {"tipo": "RECOJO", "placa": "RECOJO EN PLANTA", "filas": [dict(rec, viaje=1)]},
        {"placa": "SIN-FILAS", "filas": []}]}
    d = pa.guardar(U("coord.distribucion"), f, datos)
    assert [v["tipo"] for v in d["vehiculos"]] == ["EXTERNO", "RECOJO"]  # sin clientes no se guarda
    assert d["vehiculos"][0]["empresa"] == "ECOFER"
    ws = load_workbook(io.BytesIO(pa.excel(f, d))).active
    col = [str(ws.cell(i, 1).value or "") for i in range(4, ws.max_row + 1)]
    assert any(c.startswith("EXTERNO - ECOFER") for c in col) and any("RECOJO" in c for c in col)
    ws2 = load_workbook(io.BytesIO(pa.excel(f, d, para_rutas=True))).active
    assert not any("RECOJO" in str(ws2.cell(i, 1).value or "") for i in range(4, ws2.max_row + 1))
    up = app.config["UPLOAD_DIR"]; os.makedirs(up, exist_ok=True)
    path = os.path.join(up, "rutas_excel_prueba299.xlsx")
    with open(path, "wb") as fh:
        fh.write(pa.excel(f, d, para_rutas=True))
    res = rx.procesar(U("coord.distribucion"), path, f, aplicar=False)
    ruta = res["rutas"][0]
    assert ruta.get("externo") or any("externo" in a.lower() for a in ruta.get("avisos") or []), ruta
    s.rollback()


def test_v300_varios_auxiliares(app, s, U, new_order):
    """«en auxiliares también puede haber más de 1»: se guardan juntos y la pantalla trae la lista para elegirlos."""
    from app.services import programacion_armada as pa
    from .test_web import login
    o = new_order([("PT-905", 5)], dias=1)
    s.commit()
    f = o.fecha_compromiso
    ovf = next(x for x in pa.por_programar(f) if x.get("ov") in (o.numero, o.sap_docnum))
    d = pa.guardar(U("coord.distribucion"), f, {"vehiculos": [{"placa": "X", "chofer": "", "auxiliares": "ANA, LUIS, NOE",
                                                               "filas": [dict(ovf, viaje=1)]}]})
    assert d["vehiculos"][0]["auxiliares"] == "ANA, LUIS, NOE"
    c = app.test_client(); login(c, "coord.distribucion")
    h = c.get("/operacion/despacho/armar").get_data(as_text=True)
    assert '"auxiliares": [' in h and "data-aux-add" in h


def test_v301_buscador_con_guiadas_y_ojito(app, s, U, new_order):
    """«en el buscador debe poder seleccionar de otras fechas (atrasadas o adelantadas) y las que han sido guiadas»; el
    ojito muestra la OV; cada OV trae su fecha de despacho."""
    from app.services import programacion_armada as pa
    from .test_web import login
    adelantada = new_order([("PT-905", 5)], dias=9)
    guiada = new_order([("PT-905", 2)], dias=0)
    guiada.estado = "DESPACHADA"
    s.commit()
    num = lambda o: o.sap_docnum or o.numero  # noqa: E731
    assert any(r["ov"] == num(adelantada) and r["entrega"] for r in pa.buscar(adelantada.numero))
    r = next(r for r in pa.buscar(guiada.numero) if r["ov"] == num(guiada))
    assert r["guiada"]
    hoy = next(x for x in pa.por_programar(adelantada.fecha_compromiso) if x.get("ov") == num(adelantada))
    assert hoy["entrega"] and "guiada" in hoy
    info = pa.info_ov(num(adelantada))
    assert info["lineas"][0]["codigo"] == "PT-905" and info["entrega"] and info["kg"] >= 0
    c = app.test_client(); login(c, "coord.distribucion")
    j = c.get(f"/operacion/despacho/armar?ov_info={num(adelantada)}").get_json()
    assert j["cliente"] and j["lineas"]
    assert "error" in c.get("/operacion/despacho/armar?ov_info=NO-EXISTE").get_json()
    h = c.get("/operacion/despacho/armar").get_data(as_text=True)
    assert "data-modal" in h
