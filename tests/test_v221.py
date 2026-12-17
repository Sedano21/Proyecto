"""V221 (17-dic-2026): rastreo de navieras por BL (DCSA Track & Trace), ETA y roleo con alertas, registro manual.
Datos ficticios (BL, nave y fechas inventados)."""
import json
from datetime import date, timedelta

import pytest

from app.models import Alert, ImportFollowup
from app.services import navieras as nv
from app.services.core import BusinessError, set_param

from .test_v64 import _cliente


def _imp(s, eta):
    f = ImportFollowup(contrato="CT-FICT-221", proveedor="PROVEEDOR FICTICIO", item="LENTEJA FICTICIA",
                       fecha_llegada=eta, estado="EN_TRANSITO", naviera="MSC", bl_numero="BLFICT221")
    s.add(f)
    s.commit()
    return f


def _ev(eta, nave, clase="EST"):
    return [{"eventType": "TRANSPORT", "transportEventTypeCode": "DEPA", "eventClassifierCode": "ACT",
             "eventDateTime": "2026-11-20T10:00:00Z", "transportCall": {"vessel": {"vesselName": nave}}},
            {"eventType": "TRANSPORT", "transportEventTypeCode": "ARRI", "eventClassifierCode": "PLN",
             "eventDateTime": "2026-12-20T10:00:00Z", "transportCall": {}},
            {"eventType": "TRANSPORT", "transportEventTypeCode": "ARRI", "eventClassifierCode": clase,
             "eventDateTime": f"{eta.isoformat()}T08:00:00Z", "transportCall": {}}]


def test_lee_eventos_dcsa():
    eta = date(2027, 1, 5)
    x = nv.leer_eventos(_ev(eta, "NAVE FICTICIA I"))
    assert x["eta"] == eta and x["nave"] == "NAVE FICTICIA I" and not x["llego"]


def test_cambio_de_eta_y_roleo_avisan(s, U, monkeypatch):
    f = _imp(s, date(2027, 1, 2))
    f.nave = "NAVE FICTICIA I"
    s.commit()
    set_param("navieras_api", {"MSC": {"base": "https://api.naviera-ficticia.test/dcsa"}}, U("sistemas"))
    monkeypatch.setenv("NAVIERA_MSC_HEADERS", json.dumps({"X-Clave": "ficticia"}))
    llamadas = []
    monkeypatch.setattr(nv, "_http_get", lambda url, h, timeout=25: (llamadas.append((url, h)),
                                                                     _ev(date(2027, 1, 9), "NAVE FICTICIA II"))[1])
    r = nv.actualizar(forzar=True)
    s.commit()
    assert r["consultadas"] == 1 and r["cambios"] == 1 and r["roleos"] == 1
    assert "transportDocumentReference=BLFICT221" in llamadas[0][0] and llamadas[0][1] == {"X-Clave": "ficticia"}
    assert f.fecha_llegada == date(2027, 1, 9) and f.nave == "NAVE FICTICIA II"
    assert f.rastreo["eta_original"] == "2027-01-02"
    tipos = {a.type_code for a in s.query(Alert).filter(Alert.entidad_id == str(f.id))}
    assert {"IMPORT_ETA_CAMBIADA", "IMPORT_ROLEO"} <= tipos
    # dentro de las 12 horas no se vuelve a consultar
    assert nv.actualizar()["consultadas"] == 0


def test_sin_api_se_registra_a_mano(app, s, U):
    f = _imp(s, date(2027, 2, 1))
    f.naviera = "EGLV"
    s.commit()
    assert not nv.conectada("EGLV")
    with pytest.raises(BusinessError, match="URL del API"):
        nv.consultar(f)
    from app.models import User
    from app.services.core import has_perm
    usuario = next(x for x in s.query(User).filter(User.activo.is_(True)) if has_perm(x, "importaciones.gestionar"))
    res = nv.registrar_manual(usuario, f, date(2027, 2, 6), "NAVE FICTICIA III", "portal")
    s.commit()
    assert res["cambio_eta"] and f.fecha_llegada == date(2027, 2, 6)
    x = next(x for x in nv.tablero() if x["f"].id == f.id)
    assert x["dif"] == 5 and x["semaforo"] == "err"
    html = _cliente(app, usuario.username).get("/gestion/importaciones/rastreo").get_data(as_text=True)
    assert "Rastreo de navieras" in html and "BLFICT221" in html


def test_sin_dato_avisa(s):
    f = _imp(s, date(2027, 3, 1))
    assert nv.avisar_sin_dato() >= 1
    assert s.query(Alert).filter(Alert.type_code == "IMPORT_NAVIERA_SIN_DATO", Alert.entidad_id == str(f.id)).count() == 1
