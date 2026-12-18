"""V234 (18-dic-2026): el mismo lote con fechas distintas en el sticker va en filas separadas en la pre-guía y se ve en
la lista del picking. Datos ficticios."""
from datetime import date

from app.services import guides
from app.services import picking as pk
from app.services import picking_cliente as pc

from .test_v157 import _iniciada


def test_mismo_lote_dos_fechas(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 4, res.lot.lote)
    pk.record(t, aux, line.id, 6, res.lot.lote, fecha_produccion=date(2026, 9, 2), fecha_venc=date(2027, 9, 2))
    s.commit()
    f = next(x for x in pc.consolidado([t]) if x["producto"] == "PT-905")
    assert "02/09/2026 / 02/09/2027" in (f.get("fechas_sticker") or {})
    pg = guides.generate(o)
    lotes = pg["items"][0]["lotes"]
    fvs = {x["fv"]: x["cantidad"] for x in lotes if x["lote"] == res.lot.lote}
    assert fvs.get("2027-09-02") == 6 and sum(fvs.values()) == 10
