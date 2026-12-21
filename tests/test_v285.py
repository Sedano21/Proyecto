"""V285: un choque al guardar (StaleDataError: otra persona o la actualización con SAP tocó el mismo lote) se reintenta
solo; el usuario no ve el fallo."""
from sqlalchemy.orm.exc import StaleDataError


def test_reintenta_solo_el_choque(app):
    from app.views.common import _con_reintento
    n = {"v": 0}

    def fn():
        n["v"] += 1
        if n["v"] < 2:
            raise StaleDataError("UPDATE statement on table 'stock_lots' expected to update 1 row(s); 0 were matched.")
        return "ok"
    with app.test_request_context():
        assert _con_reintento(fn) == "ok" and n["v"] == 2


def test_si_sigue_fallando_se_informa(app):
    import pytest
    from app.views.common import _con_reintento

    def fn():
        raise StaleDataError("x")
    with app.test_request_context(), pytest.raises(StaleDataError):
        _con_reintento(fn)
