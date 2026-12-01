"""V103 (02-dic-2026): solicitudes de traslado desde el módulo.

«Desde el sistema deberíamos poder manejar los traslados»: hoy Producción hace en SAP la Solicitud de traslado y llena
el código/nombre (socio de negocio), el artículo (la descripción sale sola), el almacén de origen y el de destino, la
cantidad, el tipo de operación (p. ej. 11) y, en «Vendedor», a quien hace el movimiento. Aquí se registra lo mismo y se
envía a SAP como Solicitud de traslado (InventoryTransferRequests). La transferencia de stock (y su guía) sigue
haciéndose en SAP con «Copiar a», como hoy; la solicitud se ve luego en «Solicitudes de traslado de SAP».

Escritura en SAP solo si «sap_escritura_traslados» está activado y la base está en «sap_escritura_empresas».
El campo de usuario de SAP donde va el tipo de operación se configura en «traslado_campo_tipo_operacion».
"""
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import ModuleTransferRequest, Product, now
from .core import BusinessError, audit, has_perm, param


def puede(user):
    return has_perm(user, "traslados.solicitar")


def _num(v):
    try:
        return float(str(v).replace(",", ".")) if str(v or "").strip() else None
    except ValueError:
        raise BusinessError(f"Cantidad no válida: {v}") from None


def _alm(v):
    return " ".join(str(v or "").split()).upper()[:20]


def lineas_de(form):
    """Líneas del formulario (artículo, cantidad, almacén origen y destino por línea; la descripción y la unidad salen
    del maestro de artículos)."""
    getl = form.getlist if hasattr(form, "getlist") else (lambda k: form.get(k) or [])
    cods, cants, oris, dess = getl("codigo"), getl("cantidad"), getl("linea_origen"), getl("linea_destino")
    out = []
    for i, c in enumerate(cods):
        code = str(c or "").strip().upper().split(" ")[0]
        cant = _num(cants[i] if i < len(cants) else "")
        if not code and cant is None:
            continue
        if not code:
            raise BusinessError(f"Línea {i + 1}: elija el artículo.")
        p = db().get(Product, code)
        if p is None:
            raise BusinessError(f"Línea {i + 1}: el artículo {code} no existe en el maestro.")
        if not cant or cant <= 0:
            raise BusinessError(f"Línea {i + 1}: indique la cantidad.")
        out.append({"codigo": code, "descripcion": p.descripcion, "cantidad": cant,
                    "um": "KILOGRAMO" if (p.um or "").upper().startswith("KILO") else (p.um or ""),
                    "origen": _alm(oris[i] if i < len(oris) else ""), "destino": _alm(dess[i] if i < len(dess) else "")})
    return out


def registrar(user, form):
    if not puede(user):
        raise BusinessError("Registran solicitudes de traslado Producción, Distribución y la Jefatura de Operaciones.")
    lineas = lineas_de(form)
    if not lineas:
        raise BusinessError("Agregue al menos un artículo con su cantidad.")
    origen, destino = _alm(form.get("origen")), _alm(form.get("destino"))
    for x in lineas:
        x["origen"] = x["origen"] or origen
        x["destino"] = x["destino"] or destino
        if not x["origen"] or not x["destino"]:
            raise BusinessError(f"{x['codigo']}: indique el almacén de origen y el de destino.")
        if x["origen"] == x["destino"]:
            raise BusinessError(f"{x['codigo']}: el almacén de origen y el de destino son el mismo.")
    cardcode = (form.get("cardcode") or param("traslado_cardcode", "") or "").strip()[:30]
    if not cardcode:
        raise BusinessError("Indique el código del socio de negocio (Código / RUC).")
    try:
        fecha = date.fromisoformat(form.get("fecha")) if form.get("fecha") else date.today()
    except ValueError:
        raise BusinessError("Fecha no válida.") from None
    s = ModuleTransferRequest(fecha=fecha, cardcode=cardcode,
                              cardname=(form.get("cardname") or param("traslado_cardname", "") or "").strip()[:200],
                              origen=origen or lineas[0]["origen"], destino=destino or lineas[0]["destino"], lineas=lineas,
                              tipo_operacion=(form.get("tipo_operacion") or param("traslado_tipo_operacion", "11") or "").strip()[:10],
                              vendedor=(form.get("vendedor") or user.nombre).strip()[:120],
                              comentarios=(form.get("comentarios") or "").strip()[:250], estado="REGISTRADA", sap={},
                              user_id=user.id)
    db().add(s)
    db().flush()
    audit(user, "TRASLADO_SOLICITUD_MODULO", "ModuleTransferRequest", s.id,
          {"lineas": lineas, "origen": s.origen, "destino": s.destino, "vendedor": s.vendedor})
    return s


def escritura_habilitada(cfg):
    if not param("sap_escritura_traslados", False):
        return "El envío de solicitudes de traslado a SAP está desactivado (parámetro «sap_escritura_traslados»)."
    empresas = [e.strip().upper() for e in (param("sap_escritura_empresas", []) or [])]
    if (cfg.get("company") or "").upper() not in empresas:
        return f"La escritura en SAP no está autorizada para la base «{cfg.get('company') or '-'}» («sap_escritura_empresas»)."
    return None


def _vendedor_sap(sl, nombre):
    """Código del empleado de ventas de SAP con ese nombre (el «Vendedor» de la solicitud), si existe."""
    n = (nombre or "").replace("'", "''").strip()
    if not n:
        return None
    try:
        filas = sl.get_all("SalesPersons", {"$select": "SalesEmployeeCode,SalesEmployeeName",
                                            "$filter": f"SalesEmployeeName eq '{n}'"})
    except Exception:  # noqa: BLE001 — sin el código, SAP usa su valor por defecto
        return None
    return filas[0].get("SalesEmployeeCode") if filas else None


def payload(s, slp=None):
    body = {"CardCode": s.cardcode, "DocDate": s.fecha.isoformat(), "DueDate": s.fecha.isoformat(),
            "TaxDate": s.fecha.isoformat(), "FromWarehouse": s.origen, "ToWarehouse": s.destino,
            "Comments": (s.comentarios or f"Solicitud de traslado desde el módulo #{s.id}")[:254],
            "StockTransferLines": [{"ItemCode": x["codigo"], "Quantity": x["cantidad"], "FromWarehouseCode": x["origen"],
                                    "WarehouseCode": x["destino"]} for x in s.lineas]}
    if slp is not None:
        body["SalesPersonCode"] = slp
    campo = (param("traslado_campo_tipo_operacion", "") or "").strip()
    if campo and s.tipo_operacion:
        body[campo] = s.tipo_operacion
    return body


def enviar(user, s, sl=None):
    """Crea la solicitud en SAP. Si SAP la rechaza queda en ERROR con el mensaje, para corregir y reenviar."""
    from . import sap_sl
    if not puede(user):
        raise BusinessError("Envían la solicitud de traslado Producción, Distribución y la Jefatura de Operaciones.")
    if s.estado == "EN_SAP":
        raise BusinessError("La solicitud ya está en SAP.")
    propio = sl is None
    sl = sl or sap_sl.ServiceLayer()
    try:
        if propio:
            sl.login()
        motivo = escritura_habilitada(sl.cfg)
        if motivo:
            raise BusinessError(motivo)
        r = sl._req("POST", "InventoryTransferRequests", payload(s, _vendedor_sap(sl, s.vendedor)))
    except BusinessError as e:
        s.estado = "ERROR"
        s.sap = {"error": str(e)[:500], "ts": now().isoformat(timespec="minutes")}
        audit(user, "TRASLADO_SOLICITUD_ERROR", "ModuleTransferRequest", s.id, s.sap)
        return s
    finally:
        if propio:
            try:
                sl.logout()
            except BusinessError:
                pass
    s.estado = "EN_SAP"
    s.sap = {"docentry": r.get("DocEntry"), "docnum": r.get("DocNum"), "ts": now().isoformat(timespec="minutes"),
             "user": user.nombre}
    audit(user, "TRASLADO_SOLICITUD_SAP", "ModuleTransferRequest", s.id, s.sap)
    return s


def listar(limite=100):
    return list(db().execute(select(ModuleTransferRequest).order_by(ModuleTransferRequest.id.desc()).limit(limite)).scalars())
