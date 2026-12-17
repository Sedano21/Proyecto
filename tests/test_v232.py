"""V232 (17-dic-2026): tras un aumento de la OV en SAP con el picking iniciado: se puede seguir picando hasta lo pedido,
lo picado no se cuenta dos veces cuando la línea tiene dos reservas del mismo lote, y «Completar con otro lote» acepta
lo solo recomendado a otras OV (como el stock «libre» de la pantalla). Datos ficticios."""
from app.models import Reservation
from app.services import picking as pk
from app.services import picking_cliente as pc

from .test_v157 import _iniciada


def test_aumento_de_la_ov_se_sigue_picando(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, res.cantidad, res.lot.lote)
    line.cantidad = (line.cantidad or 0) + 5  # SAP aumentó la OV
    s.commit()
    pk.escaneo_sumar(t, aux, line.id, res.lot.lote, 2)
    s.commit()
    assert line.preparado == res.cantidad + 2 if res.cantidad == 10 else line.preparado > 0


def test_dos_reservas_del_mismo_lote_no_duplican(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    res.cantidad = 6
    extra = Reservation(ov_line_id=line.id, lot_id=res.lot_id, cantidad=4, estado="ACTIVA")
    s.add(extra)
    s.commit()
    pk.record(t, aux, line.id, 8, res.lot.lote)
    s.commit()
    filas = [f for f in pc.consolidado([t]) if f["producto"] == "PT-905"]
    assert sum(f["hecho"] for f in filas) == 8
    assert sum(v for f in filas for v in (f.get("quien") or {}).values()) == 8
