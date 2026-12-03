"""V111 (03-dic-2026): respuestas del usuario.
- Candado de salida (opción A): bloquean solo el chofer y el almacén, más el auxiliar si va en la ruta; lo que haga o
  falte de Seguridad queda registrado y se le avisa, pero no detiene la salida.
- Viajes (opción B): cada viaje es una ruta propia de la unidad; el checklist vehicular es del día.
- Fumigación pasada: el control de 20 días se calcula desde su fin (si ya pasaron, no; si no, sí; nunca sobre una
  fumigación más reciente o en curso).
Solo datos ficticios."""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.services import despacho as dsp
from app.services import distribution as dist
from app.services import orders as osvc
from app.services.core import BusinessError, set_param

from .conftest import alerts_of
from .test_flujos import approve_certs

CHECK = {k: True for k, _ in dist.CHECKLIST}


def _ruta_sin_seguridad(s, U, o, con_aux=True):
    """Ruta lista para salir con lo del chofer, el almacén y el auxiliar, sin nada de Seguridad."""
    set_param("vistos_buenos_salida", ["CHOFER", "AUX_DESPACHO", "LIDER_ALMACEN"])  # el valor de V111
    osvc.validate_picking_plan(o, U("lider.almacen"))
    for l in o.lines:
        for r in [r for r in l.reservations if r.estado == "ACTIVA"]:
            osvc.register_picking(o, U("lider.almacen"), l.id, r.cantidad, r.lot.lote)
    r = dist.active_stop(o).route
    if not con_aux:
        r.auxiliares, r.auxiliar_id = [], None
    dist.confirm_route(r, U("coord.distribucion"))
    dsp.add_photo(r, U("aux.despacho"), "vehiculo", "v.jpg")
    dsp.add_photo(r, U("aux.despacho"), "mercaderia_cargada", "m.jpg")
    dsp.add_photo(r, U("conductor1"), "vehiculo_salida", "salida.jpg")
    chofer = s.get(type(U("conductor1")), r.driver.user_id) if r.driver and r.driver.user_id else U("coord.distribucion")
    if r.driver and r.driver.user_id:
        dsp.driver_check_load(r, chofer, {})
    dsp.validate_load(r, U("aux.despacho"), {})  # camión cargado (almacén / auxiliar)
    for st in r.stops:
        dsp.set_guide(st, U("coord.distribucion"), "T001-9", "SISTEMA")
        dsp.set_invoice(st, U("facturacion"), f"F-{st.order.numero}", "f.pdf")
        approve_certs(s, U, st.order)
    dsp.give_exit_ok(r, chofer)
    s.commit()
    return r


def test_salida_sin_seguridad_queda_registrada_y_no_bloquea(s, U, new_order):
    o = new_order([("PT-905", 40)])
    r = _ruta_sin_seguridad(s, U, o)
    if "AUX_DESPACHO" in dsp.missing_exit_approvals(r):  # con auxiliar en la ruta, su visto bueno sí es candado
        with pytest.raises(BusinessError, match="Auxiliar"):
            dist.confirm_departure(r, U("lider.almacen"), CHECK)
        dsp.give_exit_ok(r, U("aux.despacho"))
    assert not r.seguridad and not r.autorizacion_seguridad  # Seguridad no hizo nada
    dist.confirm_departure(r, U("lider.almacen"), CHECK)
    s.commit()
    assert r.estado == "EN_RUTA" and o.estado == "DESPACHADA"
    assert r.checklist["salio_sin_seguridad"] and any("Seguridad" in a for a in r.advertencias)
    a = alerts_of(s, "SALIDA_SIN_SEGURIDAD")
    assert a and "SEGURIDAD" in a[0].roles


def test_el_chofer_sigue_siendo_candado(s, U, new_order):
    o = new_order([("PT-905", 40)])
    r = _ruta_sin_seguridad(s, U, o)
    vb = dict(r.vistos_buenos or {})
    vb.pop("CHOFER", None)
    r.vistos_buenos = vb
    s.commit()
    with pytest.raises(BusinessError):
        dist.confirm_departure(r, U("lider.almacen"), CHECK)


def test_con_el_parametro_seguridad_vuelve_a_bloquear(s, U, new_order):
    o = new_order([("PT-905", 40)])
    r = _ruta_sin_seguridad(s, U, o)
    if "AUX_DESPACHO" in dsp.missing_exit_approvals(r):
        dsp.give_exit_ok(r, U("aux.despacho"))
    set_param("seguridad_bloquea_salida", True)
    with pytest.raises(BusinessError, match="Seguridad"):
        dist.confirm_departure(r, U("lider.almacen"), CHECK)


def test_checklist_vehicular_del_dia_para_el_segundo_viaje(s, U):
    from app.models import Route, Vehicle, VehicleChecklist
    from app.services.vehicle_checklist import can_close_return, can_depart
    v = s.execute(select(Vehicle).where(Vehicle.placa == "DEM-10T")).scalar_one()
    hoy = date.today() + timedelta(days=1)
    r1 = Route(fecha=hoy, vehicle_id=v.id, estado="CONFIRMADA", viaje=1, peso_total=1)
    r2 = Route(fecha=hoy, vehicle_id=v.id, estado="CONFIRMADA", viaje=2, peso_total=1)
    s.add_all([r1, r2])
    s.flush()
    assert can_depart(r2) and "checklist" in can_depart(r2)  # aún no hay checklist del día
    s.add(VehicleChecklist(route_id=r1.id, vehicle_id=v.id, momento="SALIDA", estado="VALIDADO", fecha=hoy, nn_fallidos=[]))
    s.flush()
    assert can_depart(r1) is None and can_depart(r2) is None  # el 2do viaje usa el checklist del día
    assert can_close_return(r1) is None  # vuelve a la base para otro viaje: el de retorno es al final del día
    assert can_close_return(r2) is not None


def _lote(s):
    from app.models import StockLot
    return next(l for l in s.execute(select(StockLot).where(StockLot.estado == "DISPONIBLE", StockLot.cantidad > 50,
                                                            StockLot.warehouse_code == "ALM-001")).scalars())


def test_fumigacion_pasada_dentro_de_los_20_dias_activa_el_control(app, s, U):
    from app.services import fumigados
    from app.services import quality as q
    lot = _lote(s)
    lot.fumigacion = {}
    hoy = date.today()
    q.registrar_fumigacion_historica(U("superv.calidad"), lot, "TOTAL", None, (hoy - timedelta(days=18)).isoformat(),
                                     (hoy - timedelta(days=16)).isoformat())
    s.commit()
    assert lot.fumigacion["fin"] == (hoy - timedelta(days=16)).isoformat() and lot.estado == "DISPONIBLE"
    fila = next(x for x in fumigados.listar()["filas"] if x["lot"].id == lot.id)
    assert fila["dias"] == 16 and fila["nivel"] == "AVISO"  # aviso a los 15 días; alerta a los 20


def test_fumigacion_pasada_de_hace_mas_de_20_dias_no_activa_nada(app, s, U):
    from app.services import quality as q
    lot = _lote(s)
    lot.fumigacion = {}
    hoy = date.today()
    q.registrar_fumigacion_historica(U("superv.calidad"), lot, "TOTAL", None, (hoy - timedelta(days=30)).isoformat(),
                                     (hoy - timedelta(days=25)).isoformat())
    s.commit()
    assert not lot.fumigacion  # ya pasaron los 20 días desde que terminó: no hace falta el control


def test_fumigacion_pasada_no_pisa_una_mas_reciente_ni_una_en_curso(app, s, U):
    from app.services import quality as q
    lot = _lote(s)
    hoy = date.today()
    lot.fumigacion = {"inicio": (hoy - timedelta(days=4)).isoformat(), "fin": (hoy - timedelta(days=2)).isoformat()}
    s.commit()
    q.registrar_fumigacion_historica(U("superv.calidad"), lot, "TOTAL", None, (hoy - timedelta(days=12)).isoformat(),
                                     (hoy - timedelta(days=10)).isoformat())
    s.commit()
    assert lot.fumigacion["fin"] == (hoy - timedelta(days=2)).isoformat()  # manda la más reciente
    lot.fumigacion = {}
    lot.estado = "EN_FUMIGACION"
    s.commit()
    q.registrar_fumigacion_historica(U("superv.calidad"), lot, "TOTAL", None, (hoy - timedelta(days=12)).isoformat(),
                                     (hoy - timedelta(days=10)).isoformat())
    s.commit()
    assert not lot.fumigacion  # lo enviaron de nuevo a fumigar: no se lanza la alarma
