"""V94 (01-dic-2026): eliminar unidades y conductores de Flota (de baja si tienen historial) y varias fotos en la
inspección del vehículo. Solo datos ficticios."""
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def test_eliminar_unidad_y_conductores(app, s, U, new_order):
    from app.models import Driver, User, Vehicle
    from app.services import fleet, rutas_manual as rm
    coord = U("coord.distribucion")
    nueva = Vehicle(placa="TST-001", capacidad_kg=1000)
    externo = Driver(nombre="Chofer de prueba externo", licencia="Q9999", externo=True, documento="00000000", foto_dni="x.jpg")
    s.add_all([nueva, externo])
    s.commit()
    with pytest.raises(BusinessError, match="motivo"):
        fleet.eliminar(coord, "vehiculo", nueva.id, "")
    with pytest.raises(BusinessError):
        fleet.eliminar(U("vendedor1"), "vehiculo", nueva.id, "prueba")
    assert fleet.eliminar(coord, "vehiculo", nueva.id, "unidad de prueba") == "eliminado"
    assert fleet.eliminar(coord, "conductor", externo.id, "chofer de prueba") == "eliminado"
    s.commit()
    assert s.get(Vehicle, nueva.id) is None and s.get(Driver, externo.id) is None
    # con una ruta activa no se elimina; con historial queda de baja
    o = new_order([("PT-901", 5)], ruc="20000000001")
    s.commit()
    man = date.today() + timedelta(days=1)
    while man.weekday() == 6:
        man += timedelta(days=1)
    v = s.query(Vehicle).filter_by(placa="DEM-4T5").one()
    d = s.query(Driver).filter_by(nombre="Chofer 2").first()
    r = rm.create_manual(coord, man, {"vehicle_id": v.id, "driver_id": d.id}, [o.id])
    s.commit()
    with pytest.raises(BusinessError, match="ruta"):
        fleet.eliminar(coord, "vehiculo", v.id, "prueba")
    r.estado = "ANULADA"
    s.commit()
    assert fleet.eliminar(coord, "vehiculo", v.id, "unidad de prueba") == "de baja"
    assert fleet.eliminar(coord, "conductor", d.id, "chofer de prueba", desactivar_usuario=True) == "de baja"
    s.commit()
    assert s.get(Vehicle, v.id).baja and not s.get(Vehicle, v.id).disponible
    assert s.get(User, d.user_id).activo is False
    html = _cliente(app, "coord.distribucion").get("/distribucion/flota").get_data(as_text=True)
    assert "DEM-4T5" not in html and "dados de baja" in html
    assert "DEM-4T5" in _cliente(app, "coord.distribucion").get("/distribucion/flota?baja=1").get_data(as_text=True)
    assert all(x.placa != "DEM-4T5" for x in __import__("app.services.rutas_excel", fromlist=["x"])._vehiculos())


def test_inspeccion_con_varias_fotos(app, s, U):
    from app.models import Vehicle, VehicleChecklist
    from app.services import vehicle_checklist as vc
    u = U("conductor1")
    v = s.query(Vehicle).filter_by(placa="DEM-450").one()
    valores = {code: "B" for code, *_ in vc.items()}
    c = vc.register_daily(u, v, "INICIO_DIA", valores, km=1000, foto_adelante="a.jpg", foto_atras="b.jpg",
                          fotos_otras=["c.jpg", "d.jpg", "e.jpg"])
    s.commit()
    c = s.get(VehicleChecklist, c.id)
    assert c.fotos["adelante"] == "a.jpg" and c.fotos["foto 3"] == "c.jpg" and c.fotos["foto 5"] == "e.jpg"
    html = _cliente(app, "conductor1").get(f"/distribucion/checklist-diario?vehiculo={v.id}").get_data(as_text=True)
    assert 'name="fotos_otras"' in html and "multiple" in html
