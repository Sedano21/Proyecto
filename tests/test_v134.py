"""V134 (05-dic-2026): Reporte de registros de Calidad: los lotes fumigados (y otras listas) se ven como tabla y no
como texto en bruto, cada registro tiene «abrir el registro» y una fecha mal escrita en el filtro no lleva a la pantalla
de error. Solo datos ficticios."""
from datetime import date

from sqlalchemy import select

from .test_v64 import _cliente


def test_reporte_legible_y_con_enlace(app, s, U):
    from app.models import StockLot
    from app.services import quality as q
    lots = list(s.execute(select(StockLot).where(StockLot.cantidad > 0)).scalars())[:2]
    lin = [{"lot_id": l.id, "product_code": l.product_code, "lote": l.lote, "cantidad": float(l.cantidad)} for l in lots]
    rec = q.register(U("superv.calidad"), "FUMIGACION", {"inicio_fecha": date.today().isoformat(),
                                                         "fin_fecha": date.today().isoformat(), "lineas": lin}, lot_id=lots[0].id)
    s.commit()
    c = _cliente(app, "superv.calidad")
    html = c.get(f"/calidad/reporte?dia={rec.fecha.isoformat()}").get_data(as_text=True)
    assert "{'lot_id'" not in html and "Productos y lotes" in html and f"<td>{lots[1].lote}</td>" in html
    assert f'href="/calidad/registro/{rec.id}"' in html
    assert c.get(f"/calidad/registro/{rec.id}").status_code == 200
    for sal in ("pdf", "xlsx"):
        assert c.get(f"/calidad/reporte?dia={rec.fecha.isoformat()}&salida={sal}").status_code == 200


def test_fecha_mal_escrita_no_es_error(app, s):
    r = _cliente(app, "superv.calidad").get("/calidad/reporte?dia=04/12/2026", follow_redirects=True)
    assert r.status_code == 200 and "Fecha inválida" in r.get_data(as_text=True)


def test_capacidades_registradas_y_desde_configuracion(app, s, U):
    import re
    from app.models import Param
    from app.seed import sync_catalogs
    from app.services.core import param
    from app.services import semaforo_lotes as sl
    p = s.get(Param, "almacen_capacidad_ton")
    p.valor = {"v": {"EXT-002": {"capacidad": 600, "tipo": "ALQUILADO", "observacion": "ya registrado"}}}  # como en producción
    s.commit()
    sync_catalogs()
    s.commit()
    conf = param("almacen_capacidad_ton")
    assert conf["EXT-001"] == {"capacidad": 275, "tipo": "PROPIO", "observacion": ""} and conf["EXT-013"]["capacidad"] == 1027
    assert conf["EXT-002"]["capacidad"] == 600  # lo ya registrado en el módulo no se pisa
    # Configuración › Almacenes: la capacidad del 1560
    c = _cliente(app, "sistemas")
    html = c.get("/configuracion").get_data(as_text=True)
    assert 'name="capacidad"' in html and 'name="tipo_capacidad"' in html
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    c.post("/configuracion/almacen", data={"_csrf": tok, "code": "ALM-001", "nombre": "1560", "uso": "PT", "prioridad": "1",
                                           "reservable": "1", "habilitado": "1", "observacion": "", "capacidad": "1500",
                                           "tipo_capacidad": "PROPIO"})
    s.expire_all()
    assert param("almacen_capacidad_ton")["ALM-001"]["capacidad"] == 1500
    x = next(f for f in sl.capacidad("TODOS")["filas"] if f["w"].code == "ALM-001")
    assert x["capacidad"] == 1500 and x["tipo"] == "PROPIO"


def test_mi_ruta_y_carga_hasta_el_siguiente_dia_habil(app, s, U, tmp_path):
    """Un sábado, la ruta del lunes (siguiente día hábil) ya se ve en «Mi ruta» y en «Carga de unidades»."""
    from app.services import rutas_excel as rx
    from app.services.carga_v70 import de_hoy
    from app.services.dias_no_laborables import siguiente_habil
    from app.services.ruta_chofer_v73 import rutas_de
    from .test_v109 import _plantilla_viajes
    hab = siguiente_habil("Distribución", date.today())
    p = _plantilla_viajes(tmp_path / "p.xlsx", hab, [("", "CLIENTE DEMO HABIL", 10, "1ER VIAJE")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    assert res["creadas"]
    assert set(res["creadas"]) <= {r.id for r in rutas_de(U("coord.distribucion"))}
    assert set(res["creadas"]) <= {r.id for r in de_hoy()}
