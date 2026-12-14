"""V172 (14-dic-2026): vista más simple para quien valida el picking: resumen, lo pedido frente a lo picado por
producto (lote recomendado, lotes picados y estado), botones claros y el detalle plegado. Datos ficticios."""
from datetime import date, timedelta

from app.models import StockLot
from app.services import picking as pk
from app.services import picking_validacion as pv

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_comparacion_y_pantalla_del_que_valida(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=5)
    s.add(StockLot(product_code="PT-905", lote="L905Q172", warehouse_code=res.lot.warehouse_code, cantidad=50,
                   estado="DISPONIBLE", verificado=True, fecha_fab=date.today() - timedelta(days=5),
                   fecha_venc=date.today() + timedelta(days=400)))
    s.commit()
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, "L905Q172", 3)
    pk.finish(t, U("aux.almacen2"), "fin.jpg", "no había más", "INCOMPLETO")
    s.commit()
    f = pv.comparar(t)[0]
    assert f["estado"] == "FALTA" and f["falta"] == 2 and f["picados"] == {"L905Q172": 3} and res.lot.lote in f["recomendados"]
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Lo pedido frente a lo picado" in html and "Urgente · salió incompleto" in html and "Faltan 2" in html
    assert 'class="v172-btn">' in html and "Detalle: cambios de lote" in html
    assert '<details class="card" id="asignar" >' in html  # la asignación queda plegada
