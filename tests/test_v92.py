"""V92 (01-dic-2026): eliminar los registros de prueba anteriores al inicio de la marcha blanca. Solo datos ficticios."""
from datetime import date, datetime, timedelta

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def test_elimina_solo_lo_anterior_al_corte_con_respaldo(app, s, U, monkeypatch, tmp_path):
    from app.models import Alert, MoveRequest, Observation, Ticket
    from app.services import inicio_marcha_blanca as imb
    from app.services import respaldo
    monkeypatch.setattr(respaldo, "carpeta", lambda: str(tmp_path))
    antes = datetime(2026, 11, 20, 10, 0)
    hoy = datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=9)
    corte = date.today()
    u = U("sistemas")
    viejos = [Ticket(destino="MANTENIMIENTO", categoria="PRUEBA", descripcion="ticket demo", ts=antes),
              Ticket(destino="SISTEMAS", categoria="PRUEBA", descripcion="ticket demo 2", ts=antes),
              Observation(comentario="observación demo", ts=antes),
              MoveRequest(origen="A1", destino="B2", ts=antes)]
    nuevos = [Ticket(destino="SISTEMAS", categoria="PRUEBA", descripcion="ticket de hoy", ts=hoy),
              MoveRequest(origen="A1", destino="B2", ts=hoy)]
    s.add_all(viejos + nuevos)
    s.flush()
    al = Alert(type_code=s.query(Alert.type_code).first()[0] if s.query(Alert).first() else "STOCK_PENDIENTE_REVISION",
               titulo="alerta demo", prioridad="MEDIA", area="Sistemas", entidad="Ticket", entidad_id=str(viejos[0].id))
    s.add(al)
    s.commit()
    r = {x["clave"]: x["n"] for x in imb.resumen(corte)}
    assert r["tickets"] >= 2 and r["observaciones"] >= 1 and r["movimientos"] >= 1
    with pytest.raises(BusinessError, match="ELIMINAR"):
        imb.limpiar(u, ["tickets"], corte, "si")
    with pytest.raises(BusinessError):
        imb.limpiar(U("vendedor1"), ["tickets"], corte, "ELIMINAR")
    res = imb.limpiar(u, ["tickets", "observaciones", "movimientos"], corte, "ELIMINAR")
    s.commit()
    assert res["tickets"] >= 2
    assert s.get(Ticket, nuevos[0].id) is not None and s.get(MoveRequest, nuevos[1].id) is not None
    assert all(s.get(type(x), x.id) is None for x in viejos)
    assert s.get(Alert, al.id).estado == "RECONOCIDA"
    assert list(tmp_path.glob("respaldo_*.zip"))  # respaldo antes de eliminar
    html = _cliente(app, "sistemas").get("/sistemas/inicio-marcha-blanca").get_data(as_text=True)
    assert "Eliminar registros de prueba" in html
