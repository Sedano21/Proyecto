"""V85 (30-nov-2026): código único por cada informe (pedido de la auditoría de sistemas).

Cada vez que se abre o se descarga un informe (Informes, Cómo va la empresa y los demás tableros de gestión, nivel de
servicio, OEE, control de producción, expediente de la OV e informe de incidencias de la ruta) se le asigna un código
único, por ejemplo «RPT-20261130-7F3A9C». El código aparece al pie del informe (también en el PDF impreso) y queda
registrado con quién lo generó, cuándo, qué informe, con qué filtros y la huella SHA-256 del archivo entregado. En
«Auditoría de reportes» se busca el código y se comprueba si un archivo es el mismo que se entregó."""
import hashlib
import secrets
from datetime import datetime

from flask import g, request

from ..db import db
from ..models import ReportIssue

# endpoints (o prefijos terminados en «.») que se consideran informes
INFORMES = ("rep.", "v24.", "seg.service", "seg.performance", "seg.people_performance", "prod.oee_dashboard",
            "prod.control", "alm.indicators", "com.order_file", "dist.route_incident_report", "dist.folio",
            "v22.area_spending", "v22.funnel", "v23.demand", "com.margin_report")
EXCLUIR = ("rep.home",)


def es_informe(endpoint):
    if not endpoint or endpoint in EXCLUIR:
        return False
    return any(endpoint == x or (x.endswith(".") and endpoint.startswith(x)) for x in INFORMES)


def nuevo_codigo():
    return f"RPT-{datetime.now():%Y%m%d}-{secrets.token_hex(3).upper()}"


def antes():
    """before_request: reserva un código para la respuesta (se registra solo si el informe se entrega bien)."""
    if request.method == "GET" and getattr(g, "user", None) is not None and es_informe(request.endpoint):
        g.codigo_reporte = nuevo_codigo()
        g.codigo_reporte_ts = f"{datetime.now():%d/%m/%Y %H:%M}"


def despues(resp):
    """after_request: registra el informe entregado con su huella."""
    codigo = getattr(g, "codigo_reporte", None)
    if not codigo or resp.status_code != 200:
        return resp
    try:
        if resp.direct_passthrough and resp.mimetype != "text/html":
            resp.direct_passthrough = False  # archivo generado en memoria (send_file): se lee para la huella
        datos = b"" if resp.direct_passthrough else resp.get_data()
        fmt = {"application/pdf": "PDF", "application/zip": "ZIP", "text/csv": "CSV"}.get(resp.mimetype) or (
            "XLSX" if "spreadsheet" in (resp.mimetype or "") else "PPTX" if "presentation" in (resp.mimetype or "")
            else "HTML")
        titulo = ""
        if fmt == "HTML":
            txt = datos[:6000].decode("utf-8", "ignore")
            i = txt.find("<h1")
            if i >= 0:
                import re
                titulo = re.sub(r"<[^>]+>", "", txt[txt.find(">", i) + 1:txt.find("</h1>", i)]).strip()[:160]
        # sesión aparte: el registro no confirma ni deshace nada de la sesión de la pantalla
        from sqlalchemy.orm import Session
        with Session(bind=db().get_bind()) as aparte:
            aparte.add(ReportIssue(codigo=codigo, user_id=g.user.id, endpoint=request.endpoint or "", titulo=titulo,
                                   url=request.full_path.rstrip("?")[:500], formato=fmt,
                                   huella=hashlib.sha256(datos).hexdigest() if datos and fmt != "HTML" else ""))
            aparte.commit()
        resp.headers["X-Codigo-Reporte"] = codigo
    except Exception:  # noqa: BLE001 — el registro nunca impide entregar el informe
        pass
    return resp


def buscar(codigo):
    return db().query(ReportIssue).filter_by(codigo=(codigo or "").strip().upper()).first()


def verificar_archivo(ri, contenido):
    return bool(ri and ri.huella and hashlib.sha256(contenido).hexdigest() == ri.huella)
