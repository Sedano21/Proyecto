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
    assert cab == ["PLACA", "OV", "CLIENTE", "PESO", "DIRECCIÓN", "N° VIAJE", "CHÓFER", "AUXILIAR(ES)"]
    assert ws.cell(4, 6).value == "1ER VIAJE - 1ER PTO" and ws.cell(5, 6).value == "1ER VIAJE - 2DO PTO"
    assert ws.cell(6, 6).value == "2DO VIAJE - 1ER PTO" and ws.cell(2, 2).value == f.strftime("%d/%m/%Y")


def test_pantalla_guardar_y_crear_rutas(app, s, U):
    v, d, datos = _datos(s)
    f = (date.today() + timedelta(days=1)).isoformat()
    c = app.test_client(); login(c, "coord.distribucion")
    assert "Armar programación" in c.get(f"/operacion/despacho?fecha={f}").get_data(as_text=True)
    url = f"/operacion/despacho/armar?fecha={f}"
    h = c.get(url).get_data(as_text=True)
    assert "Agregar vehículo" in h and "Clientes por programar" in h and "Crear las rutas" in h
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
