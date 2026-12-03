"""V108 (03-dic-2026): en la programación subida, una OV ya despachada es un saldo (parcial) pendiente: aviso y alerta,
sin bloquear; y «EXTERNO» crea la ruta de transporte externo, cuya placa y chofer se regularizan después. Datos ficticios."""
from sqlalchemy import select

from .test_v105 import _archivo_empresa, _manana
from .test_v107 import _plantilla


def test_plantilla_ov_despachada_y_externo_no_bloquean(app, s, U, new_order, tmp_path):
    from app.models import Alert, Route
    from app.services import rutas_excel as rx
    man = _manana()
    o1, o2 = new_order([("PT-901", 5)]), new_order([("PT-901", 3)])
    o1.fecha_compromiso = o2.fecha_compromiso = man
    o2.estado = "DESPACHADA"  # se despachó una parte; el saldo sale en esta programación
    s.commit()
    p = _plantilla(tmp_path / "prog.xlsx", man, [
        (o1.numero, o1.customer.nombre, 40, "MITSUBISHI DEM 4T5", "Chofer 1"),
        (o2.numero, o2.customer.nombre, 30, "MITSUBISHI DEM 4T5", "Chofer 1"),
        (o2.numero, o2.customer.nombre, 10, "MITSUBISHI DEM 4T5", "Chofer 1"),  # otro producto del mismo saldo
        ("", "CLIENTE MULTI DEMO - SIN OV", 25, "EXTERNO", ""),
    ])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    assert not res["errores"] and res["con_error"] == 0 and res["ok"] == 2, res
    por = {r["placa"]: r for r in res["rutas"]}
    r1 = por["DEM-4T5"]
    assert r1["ov"] == [o1.numero] and len(r1["libre"]) == 1 and "saldo pendiente" in r1["libre"][0]
    assert any(f"La OV {o2.numero} ya está despachada" in a for a in r1["avisos"])
    rext = por["EXTERNO"]
    assert any("Transporte externo" in a for a in rext["avisos"])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    rutas = [s.get(Route, i) for i in res["creadas"]]
    ext = next(r for r in rutas if r.vehicle is None)
    assert ext.requiere_externo and ext.transportista["tipo"] == "TERCERO" and ext.transportista.get("pendiente")
    assert s.execute(select(Alert).where(Alert.dedup_key == f"EXTERNO:{ext.id}")).scalar_one()
    assert s.execute(select(Alert).where(Alert.dedup_key.like(f"SALDO_OV:{o2.id}:%"))).scalar_one()
    assert o2.estado == "DESPACHADA"  # la OV no cambia: se regulariza después


def test_externo_se_regulariza_despues(app, s, U, new_order, tmp_path):
    from app.models import Route, Vehicle
    from app.services import rutas_excel as rx
    from app.services.rutas_manual import modify
    man = _manana()
    p = _plantilla(tmp_path / "prog.xlsx", man, [("", "CLIENTE EXTERNO DEMO", 25, "EXTERNO", "")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    r = s.get(Route, res["creadas"][0])
    from .test_v64 import _cliente
    c = _cliente(app, "coord.distribucion")
    for url in ("/distribucion/", f"/distribucion/ruta/{r.id}", f"/distribucion/ruta/{r.id}/folio"):
        assert c.get(url).status_code == 200, url  # la ruta externa sin unidad ni costo se muestra
    v = s.execute(select(Vehicle).where(Vehicle.placa == "DEM-10T")).scalar_one()
    modify(r, U("coord.distribucion"), "placa del externo confirmada", vehicle_id=v.id,
           datos={"tipo_transportista": "TERCERO", "costo_tercero": "350", "proveedor_tercero": "TRANSPORTES DEMO"})
    s.commit()
    assert r.vehicle_id == v.id and r.transportista["costo"] == 350 and not r.transportista.get("pendiente")


def test_formato_empresa_externo_y_despachada(app, s, U, new_order, tmp_path):
    from app.services import rutas_excel as rx
    man = _manana()
    o = new_order([("PT-901", 5)])
    o.fecha_compromiso = man
    o.estado = "DESPACHADA"
    s.commit()
    p = _archivo_empresa(tmp_path / "prog.xlsx", man, "EXTERNO", "UNIDAD",
                         [(o.numero, o.customer.nombre, 48, "ATE", "", ""),
                          ("", "MULTI DEMO - SIN OV", 20, "ATE", "", "")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    assert not res["errores"] and res["ok"] == 1, res
    r = res["rutas"][0]
    assert any("saldo pendiente" in x for x in r["libre"]) and any("Transporte externo" in a for a in r["avisos"])
    assert rx.es_externo("Externo - por confirmar") and not rx.es_externo("HYUNDAI DEM-4T5")
