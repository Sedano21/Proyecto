"""V85 (30-nov-2026): observaciones de la capacitación con las gerencias. Solo datos ficticios."""
import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def test_aviso_incluye_confidencialidad(app):
    from app.services.core import param
    t = param("aviso_datos_texto", "")
    assert "Confidencialidad de la información" in t and param("aviso_datos_version") == "1.1-borrador"


def test_chat_solo_operativo(s, U, app):
    from app.services import chat
    from app.services.core import has_perm
    assert not has_perm(U("vendedor1"), "chat.usar") and not has_perm(U("gerente.general"), "chat.usar")
    assert has_perm(U("lider.almacen"), "chat.usar")
    nombres = {u.username for u in chat.contactos(U("lider.almacen"))}
    assert "jefe.logistica" in nombres and "vendedor1" not in nombres and "gerente.general" not in nombres
    with pytest.raises(BusinessError):
        chat.enviar(U("lider.almacen"), U("vendedor1").id, "hola")
    html = _cliente(app, "vendedor1").get("/").get_data(as_text=True)
    assert 'class="icon-btn chat-btn"' not in html
    assert _cliente(app, "vendedor1").get("/chat/").status_code == 403


def test_gerencia_finanzas_bandeja_e_informes(app):
    c = _cliente(app, "gerente.finanzas")
    home = c.get("/").get_data(as_text=True)
    assert "Bandeja de gerencia" in home and "Desempeño por persona" in home
    assert c.get("/alertas/gerencia").status_code == 200
    h = c.get("/informes/").get_data(as_text=True)
    for k in ("produccion", "comercial", "distribucion", "almacen", "reempaque"):
        assert f"/informes/{k}" in h, k


def test_actividades_por_rol(app, s):
    from app.actividades_rol import ACTIVIDADES
    from app.catalogs import ROLES
    from app.models import User
    eps = set(app.view_functions)
    faltan = {ep for acts in ACTIVIDADES.values() for _, ep in acts if ep not in eps}
    assert not faltan, faltan
    sin = [r[0] for r in ROLES if r[0] not in ACTIVIDADES]
    assert not sin, sin
    # cada usuario demo ve sus actividades en el Inicio (solo las pantallas que puede abrir)
    for username in ("lider.almacen", "vendedor1", "conductor1", "jefe.produccion", "gerente.finanzas"):
        c = _cliente(app, username)
        # V268 (regla cambiada por el usuario el 21-dic-2026): el chofer entra directo a «Mi ruta»; su Inicio se abre
        # con un parámetro en la dirección
        html = c.get("/?inicio=1" if username == "conductor1" else "/").get_data(as_text=True)
        assert "Mis actividades" in html, username
        import re
        for u in re.findall(r'<a href="([^"]+)"', re.findall(r'<ol class="act-lista">(.*?)</ol>', html, re.S)[0]):
            assert c.get(u).status_code == 200, (username, u)


def _gaf_activo():
    from app.services.core import set_param
    set_param("aprobacion_gerencia_finanzas", ["BAJO_COSTO", "CREDITO", "NOTA_CREDITO"])


def test_ov_bajo_costo_la_aprueba_gerencia_finanzas(s, U, new_order):
    from app.services import alert_actions as aa
    from app.services.costs import replace_costs
    from app.services.prices import approve_price
    from .conftest import alerts_of
    _gaf_activo()
    replace_costs([{"product_code": "PT-905", "costo": 50.0, "unidad": "UND"}], U("jefe.ventas"), "prueba")
    o = new_order([("PT-905", 10)], precio=40)
    a = alerts_of(s, "OV_PRECIO_BAJO_COSTO", o.id)[0]
    assert "Gerencia de Administración y Finanzas" in a.mensaje and "GERENTE_ADMIN_FINANZAS" in a.roles
    with pytest.raises(BusinessError, match="Administración y Finanzas"):
        approve_price(o, U("coord.ventas"), "Cliente estratégico")
    assert not aa.user_can_decide(U("coord.ventas"), a) and aa.user_can_decide(U("gerente.finanzas"), a)
    approve_price(o, U("gerente.finanzas"), "Cliente estratégico, se aprueba por volumen")
    s.commit()
    assert not o.retenida_precio and o.aprobacion_precio["rol"] == "GERENTE_ADMIN_FINANZAS"


def test_credito_lo_aprueba_gerencia_finanzas(s, U):
    from app.services import finance as fin
    from .test_ronda_23oct import _cliente_nuevo
    _gaf_activo()
    c = _cliente_nuevo(s, U)
    fin.request_condition(c, U("vendedor1"), "CREDITO", 20000, 30,
                          {"FICHA_RUC": "a.pdf", "REPORTE_TRIBUTARIO": "b.pdf", "RESUMEN_EJECUTIVO": "c.pdf"})
    s.commit()
    with pytest.raises(BusinessError, match="Administración y Finanzas"):
        fin.resolve_condition(c, U("coord.finanzas"), "APROBADA")
    fin.resolve_condition(c, U("gerente.finanzas"), "APROBADA")
    s.commit()
    assert c.condicion_estado == "APROBADA"


def test_nota_de_credito_pasa_por_gerencia_finanzas(s, U, new_order):
    from app.services import alert_actions as aa
    from app.services import finance as fin
    from .conftest import alerts_of
    _gaf_activo()
    o = new_order([("PT-901", 2)])
    a = fin.request_credit_note(o, U("coord.ventas"), "Producto observado por el cliente", 120)
    s.commit()
    assert a.type_code == "NOTA_CREDITO_POR_APROBAR" and not alerts_of(s, "NOTA_CREDITO_SOLICITADA", o.id)
    assert not aa.user_can_decide(U("coord.finanzas"), a)
    aa.decide(a, U("gerente.finanzas"), True, "Procede")
    s.commit()
    assert alerts_of(s, "NOTA_CREDITO_SOLICITADA", o.id)  # recién ahora le llega a Facturación
    b = fin.request_credit_note(o, U("coord.ventas"), "Otro motivo", 10)
    s.commit()
    with pytest.raises(BusinessError):
        aa.decide(b, U("gerente.finanzas"), False, "")  # desaprobar exige motivo
    aa.decide(b, U("gerente.finanzas"), False, "No corresponde")
    s.commit()
    assert alerts_of(s, "NOTA_CREDITO_RESUELTA", o.id)


def test_estiba_obligatoria_en_la_ov(app, s, U):
    from app.services.core import set_param
    set_param("ov_estiba_obligatoria", True)
    s.commit()
    c = _cliente(app, "coord.ventas")
    assert 'name="requiere_estiba" value="0" required' in c.get("/ov/nueva").get_data(as_text=True)


def test_mapa_de_seguimiento_e_historial(app, s, U, new_order):
    from app.services import seguimiento_ov as so
    o = new_order([("PT-901", 2)])
    pasos = so.pasos(o)
    nombres = [p["paso"] for p in pasos]
    assert nombres[0] == "Registrada" and "Despacho con guía" in nombres and nombres[-1] == "Cobrada"
    assert pasos[0]["estado"] == "hecho" and sum(1 for p in pasos if p["estado"] == "actual") == 1
    h = so.historial(o)
    assert h and h[-1]["accion"] == "Registró la OV" and h[-1]["persona"] and h[-1]["perfil"]
    html = _cliente(app, "vendedor1").get(f"/ov/{o.id}").get_data(as_text=True)
    assert "Seguimiento de la OV" in html and "Quién gestionó la OV" in html


def test_informe_incidencias_de_ruta(app, s, U, new_order, tmp_path):
    import io
    import zipfile
    from datetime import datetime, timedelta
    from app.models import Incident, Route, RouteStop
    from app.services import informe_incidencias_ruta as iir
    o = new_order([("PT-901", 2)])
    o.hora_cita = "08:00"
    r = Route(fecha=o.fecha_compromiso, estado="EN_RUTA", hora_salida_prog="06:00")
    s.add(r)
    s.flush()
    base = datetime.combine(r.fecha, datetime.min.time())
    r.salida_ts = base + timedelta(hours=7)  # 1 h tarde
    st = RouteStop(route_id=r.id, order_id=o.id, orden=1, estado="ENTREGADO", llegada_ts=base + timedelta(hours=9),
                   hitos={"atencion": {"ts": (base + timedelta(hours=9, minutes=30)).isoformat()},
                          "impedimentos": [{"ts": (base + timedelta(hours=9, minutes=5)).isoformat(), "nota": "Sin pase de ingreso"}]},
                   foto_path="evidencia_demo.jpg")
    s.add(st)
    s.flush()
    s.add(Incident(tipo="LLEGADA_TARDE", grupo="LOGISTICA", route_id=r.id, stop_id=st.id, order_id=o.id,
                   descripcion="Tráfico por obra en la vía (dato ficticio)"))
    s.commit()
    d = iir.informe(r)
    p = d["paradas"][0]
    assert d["salida_tarde"] == 60 and p["tarde"] == 60 and p["espera"] == 30
    assert any("salió 60 min tarde" in m for m in p["motivos"]) and any("Sin pase" in m for m in p["motivos"])
    assert any("Tráfico" in m for m in p["motivos"]) and d["resumen"]["evidencias"] == 1
    c = _cliente(app, "coord.distribucion")
    html = c.get(f"/distribucion/ruta/{r.id}/incidencias").get_data(as_text=True)
    assert "Por qué llegó tarde" in html and "Descargar evidencias" in html
    z = c.get(f"/distribucion/ruta/{r.id}/incidencias?formato=zip")
    assert z.status_code == 200 and "indice.txt" in zipfile.ZipFile(io.BytesIO(z.data)).namelist()
    assert _cliente(app, "vendedor1").get(f"/distribucion/ruta/{r.id}/incidencias").status_code == 200


def test_codigo_unico_de_reporte_y_monitoreo_sap(app, s, U):
    from app.models import ReportIssue, SalesOrder
    c = _cliente(app, "gerente.general")
    html = c.get("/informes/produccion").get_data(as_text=True)
    assert "Código de reporte" in html and "Indicadores de producción" in html
    ri = s.query(ReportIssue).order_by(ReportIssue.id.desc()).first()
    assert ri is not None and ri.codigo in html and ri.user_id == U("gerente.general").id
    pdf = c.get("/informes/produccion?formato=pdf")
    assert pdf.status_code == 200 and pdf.headers.get("X-Codigo-Reporte")
    ri2 = s.query(ReportIssue).filter_by(codigo=pdf.headers["X-Codigo-Reporte"]).one()
    assert ri2.formato == "PDF" and len(ri2.huella) == 64
    import io
    r = c.post("/auditoria/reportes", data={"codigo": ri2.codigo, "archivo": (io.BytesIO(pdf.data), "x.pdf")},
               content_type="multipart/form-data")
    assert "idéntico" in r.get_data(as_text=True)
    r = c.post("/auditoria/reportes", data={"codigo": ri2.codigo, "archivo": (io.BytesIO(pdf.data + b"x"), "x.pdf")},
               content_type="multipart/form-data")
    assert "NO coincide" in r.get_data(as_text=True)
    assert _cliente(app, "vendedor1").get("/auditoria/reportes").status_code == 403
    # monitoreo de SAP: lo que quedó sin enviar
    o = s.query(SalesOrder).filter_by(origen="MODULO").first()
    if o is not None:
        o.sap_envio = {"estado": "ERROR", "error": "Rechazo de prueba (ficticio)"}
        s.commit()
    h = c.get("/sistemas/monitoreo-sap").get_data(as_text=True)
    assert "Lo que se trae de SAP" in h and "Lo que no llegó a SAP" in h
    if o is not None:
        assert "Rechazo de prueba" in h
    assert _cliente(app, "sistemas").get("/sistemas/monitoreo-sap").status_code == 200
