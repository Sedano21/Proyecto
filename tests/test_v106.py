"""V106 (03-dic-2026): Calidad — los servicios higiénicos no se fumigan (fuera de la lista de zonas de fumigación) y
registro de fumigaciones pasadas desde Almacén › Stock (total o parcial, inicio y fin). Solo datos ficticios."""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.services.core import BusinessError

from .test_v64 import _cliente


def _lote(s):
    from app.models import StockLot
    return next(l for l in s.execute(select(StockLot).where(StockLot.estado == "DISPONIBLE", StockLot.cantidad > 50,
                                                            StockLot.warehouse_code == "ALM-001")).scalars())


def test_servicios_higienicos_no_se_ofrecen_para_fumigar(app, s, U):
    from app.models import SanitationZone
    from app.services.quality import zonas_fumigacion
    if not s.query(SanitationZone).filter_by(nombre="Servicios higiénicos").count():
        s.add(SanitationZone(nombre="Servicios higiénicos", area="Áreas comunes"))
    s.add(SanitationZone(nombre="SS.HH. del comedor", area="Áreas comunes"))
    s.commit()
    zonas = zonas_fumigacion()
    assert zonas and not any("higi" in z.lower() or "ss.hh" in z.lower() for z in zonas)
    assert s.query(SanitationZone).filter_by(nombre="Servicios higiénicos").first().activo  # sigue para limpieza
    html = _cliente(app, "superv.calidad").get("/calidad/registro/nuevo/FUMIGACION").get_data(as_text=True)
    assert "Servicios higiénicos" not in html and "SS.HH. del comedor" not in html


def test_fumigacion_pasada_parcial_no_cambia_el_lote(app, s, U):
    from app.models import QualityRecord
    from app.services import quality as q
    lot = _lote(s)
    estado, fum = lot.estado, dict(lot.fumigacion or {})
    # V111: terminó hace más de 20 días, así que no activa el control de producto fumigado (ver tests/test_v111.py)
    ini, fin = date.today() - timedelta(days=30), date.today() - timedelta(days=27)
    rec = q.registrar_fumigacion_historica(U("superv.calidad"), lot, "PARCIAL", "40", ini.isoformat(), fin.isoformat(),
                                           "Contenedor de fumigación 1", "fumigación de noviembre")
    s.commit()
    s.refresh(lot)
    assert lot.estado == estado and dict(lot.fumigacion or {}) == fum  # sin cambio de estado ni control de 20 días
    assert rec.formato == "FUMIGACION" and rec.fecha == fin and rec.datos["registro_historico"]
    h = q.fumigaciones_de_lotes([lot])[lot.id]
    assert len(h) == 1 and h[0]["dias"] == 3 and h[0]["alcance"] == "PARCIAL" and h[0]["cantidad"] == 40
    q.registrar_fumigacion_historica(U("jefe.calidad"), lot, "TOTAL", None, fin.isoformat(), fin.isoformat())
    s.commit()
    h = q.fumigaciones_de_lotes([lot])[lot.id]
    assert len(h) == 2 and h[0]["cantidad"] == lot.cantidad and h[0]["dias"] == 0  # cuántas veces se fumigó
    assert s.query(QualityRecord).filter_by(formato="FUMIGACION", lot_id=lot.id).count() == 2


def test_validaciones_de_la_fumigacion_pasada(app, s, U):
    from app.services import quality as q
    lot = _lote(s)
    hoy = date.today()
    sc = U("superv.calidad")
    with pytest.raises(BusinessError, match="anterior a la de inicio"):
        q.registrar_fumigacion_historica(sc, lot, "TOTAL", None, hoy.isoformat(), (hoy - timedelta(days=1)).isoformat())
    with pytest.raises(BusinessError, match="ya realizadas"):
        q.registrar_fumigacion_historica(sc, lot, "TOTAL", None, hoy.isoformat(), (hoy + timedelta(days=2)).isoformat())
    with pytest.raises(BusinessError, match="cantidad fumigada"):
        q.registrar_fumigacion_historica(sc, lot, "PARCIAL", "", hoy.isoformat(), hoy.isoformat())
    with pytest.raises(BusinessError, match="fecha de inicio"):
        q.registrar_fumigacion_historica(sc, lot, "TOTAL", None, "", hoy.isoformat())
    with pytest.raises(BusinessError, match="la registra Calidad"):
        q.registrar_fumigacion_historica(U("coord.almacen"), lot, "TOTAL", None, hoy.isoformat(), hoy.isoformat())


def test_pantalla_de_stock(app, s, U):
    lot = _lote(s)
    hoy = date.today()
    c = _cliente(app, "jefe.calidad")
    r = c.post(f"/almacen/lote/{lot.id}/fumigacion-historica",
               data={"alcance": "TOTAL", "inicio": (hoy - timedelta(days=5)).isoformat(), "fin": (hoy - timedelta(days=2)).isoformat()})
    assert r.status_code == 302
    html = c.get(f"/almacen/stock?q={lot.lote}").get_data(as_text=True)
    assert "Fumigado 1 vez" in html and "Registrar fumigación pasada" in html and "3 días" in html
    # Almacén ve el historial, pero no registra fumigaciones (lo hace Calidad)
    html = _cliente(app, "coord.almacen").get(f"/almacen/stock?q={lot.lote}").get_data(as_text=True)
    assert "Fumigado 1 vez" in html and "Registrar fumigación pasada" not in html
    assert _cliente(app, "coord.almacen").post(f"/almacen/lote/{lot.id}/fumigacion-historica",
                                               data={"alcance": "TOTAL"}).status_code == 403
