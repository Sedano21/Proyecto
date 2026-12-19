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


def test_supervisor_pide_y_jefe_aprueba(app, s, U):
    r = _registro(s, U)
    rid = r.id
    c = _cliente(app, "superv.calidad")
    url = f"/calidad/registro/{rid}"
    assert "Solicitar eliminación" in c.get(url).get_data(as_text=True)
    rv = c.post(f"{url}/eliminar", data={"_csrf": csrf(c, url), "accion": "solicitar", "motivo": "se registró dos veces"})
    assert rv.status_code == 302
    s.expire_all()
    assert s.get(QualityRecord, rid) is not None and ce.pendiente(s.get(QualityRecord, rid))
    a = s.query(Alert).filter_by(type_code="CALIDAD_ELIMINAR_REGISTRO").one()
    assert a.roles == ["JEFE_CALIDAD"]
    j = _cliente(app, "jefe.calidad")
    html = j.get(url).get_data(as_text=True)
    assert "Eliminación solicitada" in html and "se registró dos veces" in html
    rv = j.post(f"{url}/eliminar", data={"_csrf": csrf(j, url), "accion": "aprobar"})
    assert rv.status_code == 302
    s.expire_all()
    assert s.get(QualityRecord, rid) is None
    log = s.query(AuditLog).filter_by(accion="CALIDAD_REGISTRO_ELIMINADO").one()
    assert log.detalle["registro"]["lote"] == "L-CAL-257" and "dos veces" in log.detalle["motivo"]


def test_rechazo_y_permisos(s, U):
    r = _registro(s, U)
    with pytest.raises(BusinessError):
        ce.solicitar(U("asist.calidad"), r, "no corresponde")  # el asistente no elimina
    ce.solicitar(U("superv.calidad"), r, "datos de otro lote")
    with pytest.raises(BusinessError, match="Aprueba"):
        ce.resolver(U("superv.calidad"), r, True)
    with pytest.raises(BusinessError, match="por qué"):
        ce.resolver(U("jefe.calidad"), r, False, "")
    assert ce.resolver(U("jefe.calidad"), r, False, "el registro está bien") == "RECHAZADA"
    s.commit()
    assert s.get(QualityRecord, r.id) is not None and ce.pendiente(r) is None


def test_jefe_elimina_directo_con_motivo(s, U):
    r = _registro(s, U)
    rid = r.id
    assert ce.solicitar(U("jefe.calidad"), r, "registro de prueba") == "ELIMINADO"
    s.commit()
    assert s.get(QualityRecord, rid) is None
