"""V93 (01-dic-2026): la ruta cargada se edita en todos sus aspectos con el lápiz (Coordinador y Asistente de
Distribución, Jefe de Operaciones). Solo datos ficticios."""
from datetime import date, timedelta

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError

from .test_v64 import _cliente


def _manana():
    d = date.today() + timedelta(days=1)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d


def test_editar_ruta_en_todos_sus_aspectos(app, s, U, new_order):
    from app.models import Driver, Route, Vehicle
    from app.services import rutas_manual as rm
    o1 = new_order([("PT-901", 5)], ruc="20000000001")
    o2 = new_order([("PT-905", 20)], ruc="20000000002")
    s.commit()
    man = _manana()
    v = s.query(Vehicle).filter_by(placa="DEM-4T5").one()
    d = s.query(Driver).filter_by(nombre="Chofer 1").first()
    r = rm.create_manual(U("coord.distribucion"), man, {"vehicle_id": v.id, "driver_id": d.id, "hora_salida": "07:00"},
                         [o1.id, o2.id])
    s.commit()
    jefe = U("jefe.operaciones")
    pasado = man + timedelta(days=1)
    while pasado.weekday() == 6:
        pasado += timedelta(days=1)
    datos = MultiDict([("fecha", pasado.isoformat()), ("hora_enviada", "1"), ("hora_salida", "0830"), ("zona_enviada", "1"),
                       ("zona", "ZONA DEMO"), ("libre_enviado", "1"), ("libre_desc", "RECOJO DEMO"),
                       ("libre_destino", "ATE"), ("libre_kg", "120"), ("tipo_transportista", "CHOFER"),
                       (f"orden_{r.stops[0].id}", "2"), (f"orden_{r.stops[1].id}", "1")])
    rm.modify(r, jefe, "prueba de edición", vehicle_id="0", driver_id=None, auxiliar_ids=[U("aux.despacho").id], datos=datos)
    s.commit()
    r = s.get(Route, r.id)
    assert r.fecha == pasado and r.hora_salida_prog == "08:30" and r.zona == "ZONA DEMO" and r.vehicle_id is None
    assert [st.order.numero for st in sorted(r.stops, key=lambda x: x.orden)] == [o2.numero, o1.numero]
    assert r.carga_libre and r.carga_libre[0]["descripcion"] == "RECOJO DEMO"
    assert {c["campo"] for c in r.cambios} >= {"fecha", "hora de salida", "zona", "vehículo", "orden de visita", "carga sin OV",
                                               "auxiliares"}
    with pytest.raises(BusinessError):
        rm.modify(r, U("vendedor1"), "x", datos=MultiDict())
    # el lápiz aparece para los tres perfiles
    for u in ("coord.distribucion", "asist.distribucion", "jefe.operaciones"):
        html = _cliente(app, u).get(f"/distribucion/ruta/{r.id}?editar=1").get_data(as_text=True)
        assert "Editar ruta" in html and 'name="libre_desc"' in html and 'name="fecha"' in html, u
    c = _cliente(app, "jefe.operaciones")
    resp = c.post(f"/operacion/ruta/{r.id}", data={"accion": "modificar", "aux_enviado": "1", "auxiliar": "",
                                                       "zona_enviada": "1", "zona": "OTRA ZONA", "libre_enviado": "1",
                                                       "libre_desc": "RECOJO DEMO", "libre_destino": "ATE", "libre_kg": "120"})
    assert resp.status_code == 302
    s.expire_all()
    assert s.get(Route, r.id).zona == "OTRA ZONA"
