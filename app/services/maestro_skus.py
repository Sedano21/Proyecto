"""V86 (30-nov-2026): maestro de SKUs de Comercial (diccionario de códigos por cliente) dentro del módulo.

Flujo para registrar OV desde la OC del cliente con ayuda de una IA:
1. Comercial carga (o actualiza) el maestro en Excel: hoja DICCIONARIO (RUC, cliente, SKU interno, descripción SAP,
   último precio, última compra, afectación, código del cliente, descripción en la OC, estado, notas) o la hoja
   IMPORTAR_CODIGOS con los códigos nuevos confirmados.
2. Para una OC, descarga el diccionario **solo de ese cliente** (Excel) y copia el prompt (parámetro «prompt_ia_oc»).
3. Envía a la IA el Excel, la OC en PDF y el prompt; la IA devuelve el archivo OV_SUBIR (N° OC, cliente, RUC, SKU
   interno, descripción, cantidad, precio, total, TAX, estado, notas) con lo dudoso en rojo y amarillo.
4. Sube ese archivo en «Carga de OV»: el módulo lo reconoce, separa IGV y exonerado en OV distintas, no acepta líneas
   en estado REVISAR sin SKU y deja cada OV «por validar» por una persona antes de enviarla a SAP.
La IA no se conecta al módulo: el archivo siempre pasa por una persona."""
import io
from datetime import date, datetime

from sqlalchemy import select

from ..db import db
from ..models import ClientSkuCode, Customer, SalesOrder, now
from .core import BusinessError, audit, has_perm, param

COLUMNAS = ["RUC", "Cliente (SAP)", "SKU interno", "Descripción SAP", "Último precio SAP", "Última compra SAP",
            "Afectación (SAP)", "Código cliente", "Descripción en la OC", "Estado", "Notas"]
_CAB = {"RUC": "ruc", "CLIENTE (SAP)": "cliente", "CLIENTE": "cliente", "SKU INTERNO": "product_code",
        "DESCRIPCIÓN SAP": "descripcion_sap", "DESCRIPCION SAP": "descripcion_sap", "ÚLTIMO PRECIO SAP": "ultimo_precio",
        "ULTIMO PRECIO SAP": "ultimo_precio", "ÚLTIMA COMPRA SAP": "ultima_compra", "ULTIMA COMPRA SAP": "ultima_compra",
        "AFECTACIÓN (SAP)": "afectacion", "AFECTACION (SAP)": "afectacion", "CÓDIGO CLIENTE": "codigo_cliente",
        "CODIGO CLIENTE": "codigo_cliente", "DESCRIPCIÓN EN LA OC": "descripcion_oc", "DESCRIPCION EN LA OC": "descripcion_oc",
        "ESTADO": "estado", "NOTAS": "notas"}


def _req(user):
    if not (has_perm(user, "ov.crear") or has_perm(user, "precios.editar")):
        raise BusinessError("El maestro de códigos lo mantiene Comercial.")


def _afect(v):
    t = str(v or "").strip().upper()
    if t.startswith("IGV") or t.startswith("AFEC"):
        return "IGV"
    if t.startswith(("EXO", "INAF")):
        return "EXO"
    return ""


def importar(user, path):
    """Carga o actualiza el diccionario desde el Excel (hoja DICCIONARIO o IMPORTAR_CODIGOS). Clave: RUC + SKU interno;
    lo que viene vacío no borra lo que ya había. Devuelve {nuevos, actualizados, omitidos}."""
    _req(user)
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    hoja = next((wb[n] for n in ("DICCIONARIO", "IMPORTAR_CODIGOS") if n in wb.sheetnames), wb.worksheets[0])
    filas = hoja.iter_rows(values_only=True)
    cab = [str(c or "").strip().upper() for c in next(filas, [])]
    idx = {_CAB[c]: i for i, c in enumerate(cab) if c in _CAB}
    if "ruc" not in idx or "product_code" not in idx:
        raise BusinessError("El Excel debe tener las columnas RUC y SKU interno (hoja DICCIONARIO del maestro).")
    existentes = {(x.ruc, x.product_code): x for x in db().execute(select(ClientSkuCode)).scalars()}
    nuevos = act = omit = 0
    for r in filas:
        v = {k: (r[i] if i < len(r) else None) for k, i in idx.items()}
        ruc = str(v.get("ruc") or "").strip().split(".")[0]
        code = str(v.get("product_code") or "").strip().upper()
        if not ruc or not code:
            omit += 1
            continue
        datos = {"cliente": str(v.get("cliente") or "").strip()[:200],
                 "descripcion_sap": str(v.get("descripcion_sap") or "").strip()[:200],
                 "codigo_cliente": str(v.get("codigo_cliente") or "").strip().split(".0")[0][:60],
                 "descripcion_oc": str(v.get("descripcion_oc") or "").strip()[:250],
                 "afectacion": _afect(v.get("afectacion")), "estado": str(v.get("estado") or "").strip().upper()[:20],
                 "notas": str(v.get("notas") or "").strip()[:250]}
        try:
            datos["ultimo_precio"] = float(v["ultimo_precio"]) if v.get("ultimo_precio") not in (None, "") else None
        except (TypeError, ValueError):
            datos["ultimo_precio"] = None
        uc = v.get("ultima_compra")
        datos["ultima_compra"] = uc.date() if isinstance(uc, datetime) else (uc if isinstance(uc, date) else None)
        x = existentes.get((ruc, code))
        if x is None:
            x = ClientSkuCode(ruc=ruc, product_code=code, user_id=user.id, **{k: w for k, w in datos.items() if w not in (None, "")})
            db().add(x)
            existentes[(ruc, code)] = x
            nuevos += 1
            continue
        cambio = False
        for k, w in datos.items():
            if w not in (None, "") and getattr(x, k) != w:
                setattr(x, k, w)
                cambio = True
        if cambio:
            x.ts, x.user_id = now(), user.id
            act += 1
    db().flush()
    audit(user, "MAESTRO_SKUS_CARGADO", "ClientSkuCode", "", {"nuevos": nuevos, "actualizados": act, "omitidos": omit})
    return {"nuevos": nuevos, "actualizados": act, "omitidos": omit}


def clientes():
    """[(ruc, cliente, n códigos, n con código del cliente)] para elegir a quién descargar."""
    acc = {}
    for x in db().execute(select(ClientSkuCode).order_by(ClientSkuCode.cliente)).scalars():
        a = acc.setdefault(x.ruc, [x.cliente, 0, 0])
        a[1] += 1
        a[2] += 1 if x.codigo_cliente else 0
    return [(r, *v) for r, v in sorted(acc.items(), key=lambda kv: kv[1][0])]


def exportar(ruc):
    """Excel con el diccionario de un solo cliente (hoja DICCIONARIO) y el prompt (hoja PROMPT) para la IA."""
    from openpyxl import Workbook
    filas = list(db().execute(select(ClientSkuCode).where(ClientSkuCode.ruc == ruc).order_by(ClientSkuCode.product_code)).scalars())
    if not filas:
        raise BusinessError("Ese cliente no tiene códigos en el maestro.")
    wb = Workbook()
    ws = wb.active
    ws.title = "DICCIONARIO"
    ws.append(COLUMNAS)
    for x in filas:
        ws.append([x.ruc, x.cliente, x.product_code, x.descripcion_sap, x.ultimo_precio, x.ultima_compra, x.afectacion,
                   x.codigo_cliente, x.descripcion_oc, x.estado, x.notas])
    ws.auto_filter.ref = ws.dimensions
    p = wb.create_sheet("PROMPT")
    p.append([param("prompt_ia_oc", "") or ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), filas[0].cliente


def sku_de(ruc, codigo_cliente):
    """El SKU nuestro para el código del cliente (diccionario del módulo; si no, la homologación por parámetro)."""
    cod = str(codigo_cliente or "").strip()
    if not cod:
        return ""
    x = db().execute(select(ClientSkuCode).where(ClientSkuCode.ruc == ruc, ClientSkuCode.codigo_cliente == cod)).scalars().first()
    if x is not None:
        return x.product_code
    return str(((param("homologacion_sku_cliente", {}) or {}).get(ruc) or {}).get(cod) or "").upper()


# ------------------------------------------------------------------ estiba sugerida (con validación humana)
def sugerir_estiba(customer, ultimas=10):
    """(True/False/None, motivo): si la entrega suele requerir estiba según las últimas OV del cliente y las rutas con
    gasto de estiba; si no hay historial, lo de la ficha del cliente. Es una sugerencia: la persona confirma Sí o No."""
    if customer is None:
        return None, ""
    ovs = list(db().execute(select(SalesOrder).where(SalesOrder.customer_id == customer.id,
                                                     SalesOrder.estado.notin_(("CANCELADA", "BORRADOR")))
                            .order_by(SalesOrder.id.desc()).limit(ultimas)).scalars())
    if len(ovs) >= 3:
        si = sum(1 for o in ovs if o.requiere_estiba)
        return si * 2 > len(ovs), f"{si} de sus últimas {len(ovs)} OV llevaron estiba"
    if customer.requiere_estiba:
        return True, "la ficha del cliente indica que requiere estiba"
    return (False, "la ficha del cliente no indica estiba") if ovs else (None, "sin historial: decida con el cliente")


def sugerencias_estiba(ultimas=10):
    """{customer_id: (sugerido, motivo)} para todos los clientes en una sola consulta (formulario de la OV)."""
    from collections import defaultdict
    hist = defaultdict(list)
    for cid, est in db().execute(select(SalesOrder.customer_id, SalesOrder.requiere_estiba)
                                 .where(SalesOrder.estado.notin_(("CANCELADA", "BORRADOR")))
                                 .order_by(SalesOrder.id.desc())).all():
        if len(hist[cid]) < ultimas:
            hist[cid].append(bool(est))
    out = {}
    for c in db().execute(select(Customer)).scalars():
        h = hist.get(c.id, [])
        if len(h) >= 3:
            si = sum(h)
            out[c.id] = (si * 2 > len(h), f"{si} de sus últimas {len(h)} OV llevaron estiba")
        elif c.requiere_estiba:
            out[c.id] = (True, "la ficha del cliente indica que requiere estiba")
        else:
            out[c.id] = (None, "sin historial suficiente: confirme con el cliente")
    return out
