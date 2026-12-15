"""V157 (11-dic-2026): dos validaciones del picking. Al inicio el líder revisa los lotes que asignó el sistema; al final
el sistema compara lo picado con lo asignado: si coincide sigue solo; si no (lote cambiado, incompleto, OV sin picar) lo
valida el Líder Operativo, el Coordinador de Almacén o el Jefe de Logística. Al escanear otra presentación o un lote que
no es el reservado sale un aviso grande. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import PickingTask, StockLot
from app.services import orders as osvc
from app.services import picking as pk
from app.services import picking_validacion as pv
from app.services.core import BusinessError

from .conftest import alerts_of
from .test_v64 import _cliente


def _iniciada(s, U, new_order, q=10):
    o = new_order([("PT-905", q)])
    t = pk.tasks_of(o)[0]
    pk.assign(t, U("lider.almacen"), [U("aux.almacen2").id])
    pk.start(t, U("aux.almacen2"), "ini.jpg")
    osvc.validate_picking_plan(o, U("lider.almacen"))  # 1.ª validación: lo que asignó el sistema
    s.commit()
    line = o.lines[0]
    res = next(r for r in line.reservations if r.estado == "ACTIVA")
    return o, t, line, res


def test_si_coincide_sigue_solo_sin_otra_revision(s, U, new_order):
    """Regla de V157, que V183 dejó solo con el parámetro «picking_validar_siempre» en falso."""
    from app.services.core import set_param
    set_param("picking_validar_siempre", False, U("sistemas"))
    o, t, line, res = _iniciada(s, U, new_order)
    pk.record(t, U("aux.almacen2"), line.id, res.cantidad, res.lot.lote)
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg") == "COINCIDE"
    s.commit()
    assert t.estado == "LISTO" and t.validacion_final["estado"] == "COINCIDE" and o.estado == "PREPARADA"
    assert not alerts_of(s, "PICKING_POR_VALIDAR", o.id)


def test_lote_cambiado_lo_valida_el_lider_al_final(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order)
    otro = StockLot(product_code="PT-905", lote="L905V157", warehouse_code=res.lot.warehouse_code, cantidad=500,
                    estado="DISPONIBLE", fecha_venc=date.today() + timedelta(days=400), fecha_fab=date.today(), verificado=True)
    s.add(otro)
    s.commit()
    pk.change_lot(t, U("aux.almacen2"), res.id, otro.id, res.cantidad, "DIFICIL_ACCESO", "el reservado está atrás")
    pk.record(t, U("aux.almacen2"), line.id, line.cantidad, "L905V157")
    s.commit()
    assert o.estado != "PREPARADA"  # con lote cambiado no pasa sola a preparada
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg") == "POR_VALIDAR"
    s.commit()
    assert t.estado == "EN_PROCESO" and alerts_of(s, "PICKING_POR_VALIDAR", o.id)
    assert pv.diferencias(t)[0]["tipo"] == "LOTE_CAMBIADO"
    with pytest.raises(BusinessError, match="por validar"):
        pk.record(t, U("aux.almacen2"), line.id, 1, "L905V157")
    with pytest.raises(BusinessError, match="Líder Operativo"):
        pv.validar(t, U("aux.almacen2"))
    for rol_user in ("coord.almacen", "jefe.logistica"):
        assert __import__("app.services.core", fromlist=["x"]).has_perm(U(rol_user), "picking.validar_final")
    pv.validar(t, U("lider.almacen"), comentario="ok, el reservado estaba bloqueado")
    s.commit()
    assert t.estado == "LISTO" and t.validacion_final["estado"] == "VALIDADO" and o.estado == "PREPARADA"
    assert alerts_of(s, "MONTACARGUISTA_DESPACHO", o.id)


def test_incompleto_pide_motivo_y_al_validar_el_saldo_se_reprograma(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    with pytest.raises(BusinessError, match="falta picar"):  # V162: con algo pendiente hay que declararlo
        pk.finish(t, U("aux.almacen2"), "fin.jpg")
    with pytest.raises(BusinessError, match="motivo"):
        pk.finish(t, U("aux.almacen2"), "fin.jpg", "", "INCOMPLETO")
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg", "solo había 6 en el rack", "INCOMPLETO") == "POR_VALIDAR"
    with pytest.raises(BusinessError, match="fecha"):
        pv.validar(t, U("lider.almacen"))
    pv.validar(t, U("lider.almacen"), date.today() + timedelta(days=2))
    s.commit()
    assert o.decision_parcial == "APROBADA" and o.fecha_saldo == date.today() + timedelta(days=2)
    assert sum(r.cantidad for r in line.reservations if r.estado == "ACTIVA") == 6  # lo no picado quedó libre
    assert o.estado == "PREPARADA" and t.estado == "LISTO"


def test_ov_sin_picar_se_reprograma_y_se_avisa_al_ejecutivo(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order)
    assert pk.finish(t, U("aux.almacen2"), "", "no se encontró el producto", "NO_SALE") == "POR_VALIDAR"
    with pytest.raises(BusinessError, match="Reprogramar"):
        pv.validar(t, U("lider.almacen"), date.today() + timedelta(days=2))
    nueva = date.today() + timedelta(days=5)
    pv.reprogramar(t, U("coord.almacen"), nueva, "falta de stock físico")
    s.commit()
    assert o.fecha_compromiso == nueva and t.fecha == nueva and t.estado == "PROGRAMADO"
    a = alerts_of(s, "PICKING_OV_REPROGRAMADA", o.id)
    assert a and U("vendedor1").id in a[0].usuarios


def test_devolver_para_corregir_avisa_a_los_auxiliares(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg", "faltó", "INCOMPLETO")
    pv.devolver(t, U("lider.almacen"), "busque el resto en el rack C")
    s.commit()
    assert t.validacion_final["estado"] == "OBSERVADO"
    a = alerts_of(s, "PICKING_OBSERVADO", o.id)
    assert a and U("aux.almacen2").id in a[0].usuarios
    pk.record(t, U("aux.almacen2"), line.id, res.cantidad - 4, res.lot.lote)  # corrige
    assert pk.finish(t, U("aux.almacen2"), "fin2.jpg") == "POR_VALIDAR"  # V183: todo picking terminado lo valida el líder (aunque coincida)


def test_pantalla_y_busqueda_de_otra_presentacion(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order)
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking/{t.id}?modo=escaneo").get_data(as_text=True)
    assert 'id="v157-modal"' in html and "OTRA PRESENTACIÓN" in html and "Lote recomendado" in html  # V169
    assert "esc-validar" in html and "BarcodeDetector" in html  # el código de barras funciona dentro del paso 2
    otro = s.query(StockLot).filter(StockLot.product_code != "PT-905", StockLot.cantidad > 0).first()
    d = c.get(f"/almacen/picking/{t.id}/buscar-lote?lote={otro.lote}").get_json()
    assert any(x["sku"] == otro.product_code for x in d["lotes"])
    pk.record(t, U("aux.almacen2"), line.id, 1, res.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg", "faltó", "INCOMPLETO")
    s.commit()
    html = c.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Revisar el picking" in html and 'name="accion" value="validar_final"' in html and 'name="fecha_saldo"' in html
