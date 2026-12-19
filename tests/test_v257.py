"""V257 (19-dic-2026): la Supervisión de Calidad pide eliminar un registro con motivo; le llega al Jefe de Calidad y con
su aprobación se elimina (queda copiado en el historial). Datos ficticios."""
import pytest

from app.models import Alert, AuditLog, QualityRecord
from app.services import calidad_eliminar as ce
from app.services.core import BusinessError

from .test_v64 import _cliente
from .test_web import csrf


def _registro(s, U):
    r = QualityRecord(formato="FUMIGACION", codigo_formato="REG-BPM-CAL-005", product_code="GR-901", lote="L-CAL-257",
                      datos={"zona": "Demo"}, user_id=U("asist.calidad").id)
    s.add(r)
    s.commit()
    return r


def test_supervisor_elimina_directo_con_motivo(app, s, U):
    """V262 (regla cambiada por el usuario): ya no se pide autorización al Jefe; el Supervisor elimina con motivo."""
    r = _registro(s, U)
    rid = r.id
    c = _cliente(app, "superv.calidad")
    url = f"/calidad/registro/{rid}"
    html = c.get(url).get_data(as_text=True)
    assert "siempre con un motivo" in html and "lo aprueba el Jefe de Calidad" not in html
    rv = c.post(f"{url}/eliminar", data={"_csrf": csrf(c, url), "accion": "solicitar", "motivo": ""})
    s.expire_all()
    assert s.get(QualityRecord, rid) is not None  # sin motivo no se elimina
    rv = c.post(f"{url}/eliminar", data={"_csrf": csrf(c, url), "accion": "solicitar", "motivo": "se registró dos veces"})
    assert rv.status_code == 302
    s.expire_all()
    assert s.get(QualityRecord, rid) is None
    assert not s.query(Alert).filter_by(type_code="CALIDAD_ELIMINAR_REGISTRO").all()  # sin solicitud al Jefe
    log = s.query(AuditLog).filter_by(accion="CALIDAD_REGISTRO_ELIMINADO").one()
    assert log.detalle["registro"]["lote"] == "L-CAL-257" and "dos veces" in log.detalle["motivo"]


def test_permisos_y_solicitud_pendiente_la_autoriza_el_supervisor(s, U):
    r = _registro(s, U)
    with pytest.raises(BusinessError):
        ce.solicitar(U("asist.calidad"), r, "no corresponde")  # el asistente no elimina
    # una solicitud que quedó pendiente (de antes) la puede autorizar el Supervisor, con motivo
    r.datos = dict(r.datos, _eliminacion={"estado": "SOLICITADA", "motivo": "duplicado", "user": "X", "user_id": 0,
                                          "ts": "2026-12-19T10:00:00"})
    s.commit()
    with pytest.raises(BusinessError, match="por qué"):
        ce.resolver(U("superv.calidad"), r, False, "")
    assert ce.resolver(U("superv.calidad"), r, True) == "ELIMINADO"


def test_jefe_elimina_directo_con_motivo(s, U):
    r = _registro(s, U)
    rid = r.id
    assert ce.solicitar(U("jefe.calidad"), r, "registro de prueba") == "ELIMINADO"
    s.commit()
    assert s.get(QualityRecord, rid) is None
