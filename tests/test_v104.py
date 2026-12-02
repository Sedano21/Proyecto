"""V104 (02-dic-2026): observaciones de la marcha blanca. Solo datos ficticios.

1. Reempaque: el Líder Operativo obtenía un fallo del sistema (clave foránea «repack_requests_producto_destino_fkey»)
   al escribir en «Producto destino» un texto que no es un código del maestro. Ahora el código se toma de lo escrito o,
   si no existe, se muestra un mensaje claro (cambio de presentación / conversión) o se conserva el producto del lote
   (actualización de fecha, que no usa producto destino)."""
import pytest
from sqlalchemy import select

from app.services.core import BusinessError

from .test_v64 import _cliente


def _lote(s, codigo=None):
    from app.models import StockLot
    from app.services.stock import free_qty
    q = select(StockLot).where(StockLot.estado == "DISPONIBLE", StockLot.warehouse_code == "ALM-001",
                               StockLot.product_code.like("PT-%"))
    if codigo:
        q = q.where(StockLot.product_code == codigo)
    return next(l for l in s.execute(q).scalars() if free_qty(l) >= 5)


def test_actualizacion_de_fecha_con_texto_libre_no_falla(app, s, U):
    from app.services import repack
    lot = _lote(s)
    r = repack.request(U("lider.almacen"), "ACTUALIZACION_FECHA", lot.id, 5,
                       "PT-002 ARVEJA VERDE PARTIDA * 250 G - MARCA DEMO", motivo="prueba")
    s.commit()
    assert r.producto_destino == lot.product_code  # conserva el producto del lote


def test_cambio_de_presentacion_con_destino_inexistente_da_mensaje_claro(app, s, U):
    from app.services import repack
    lot = _lote(s)
    with pytest.raises(BusinessError, match="no existe en el maestro"):
        repack.request(U("lider.almacen"), "CAMBIO_PRESENTACION", lot.id, 5, "ARVEJA DEMO NO EXISTE")
    with pytest.raises(BusinessError, match="Indique el producto destino"):
        repack.request(U("lider.almacen"), "CAMBIO_PRESENTACION", lot.id, 5, "")


def test_destino_con_codigo_y_descripcion_toma_el_codigo(app, s, U):
    from app.models import Product
    from app.services import repack
    lot = _lote(s)
    otro = next(p for p in s.execute(select(Product).where(Product.code.like("PT-%"), Product.code != lot.product_code)).scalars())
    r = repack.request(U("lider.almacen"), "CAMBIO_PRESENTACION", lot.id, 5, f"{otro.code} · {otro.descripcion}")
    s.commit()
    assert r.producto_destino == otro.code
    r2 = repack.request(U("lider.almacen"), "CONVERSION_CALIDAD", lot.id, 1, otro.code.lower())
    assert r2.producto_destino == otro.code


def test_pantalla_de_reempaque_del_lider_no_da_fallo(app, s, U):
    """El caso reportado: el Líder Operativo envía la solicitud desde Almacén › Reempaque."""
    from app.models import RepackRequest
    lot = _lote(s)
    antes = s.query(RepackRequest).count()
    c = _cliente(app, "lider.almacen")
    r = c.post("/almacen/reempaques", data={"tipo": "ACTUALIZACION_FECHA", "lot_id": lot.id, "cantidad": "5",
                                            "producto_destino": "PT-002 ARVEJA VERDE PARTIDA * 250 G", "motivo": "prueba"})
    assert r.status_code == 302
    s.expire_all()
    assert s.query(RepackRequest).count() == antes + 1
    r = c.post("/almacen/reempaques", data={"tipo": "CAMBIO_PRESENTACION", "lot_id": lot.id, "cantidad": "5",
                                            "producto_destino": "NO EXISTE", "motivo": "prueba"}, follow_redirects=True)
    assert r.status_code == 200 and "no existe en el maestro" in r.get_data(as_text=True)
    s.expire_all()
    assert s.query(RepackRequest).count() == antes + 1  # el segundo no se guardó
