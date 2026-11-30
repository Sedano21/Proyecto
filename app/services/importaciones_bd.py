"""V87 (01-dic-2026): base de importaciones según el reporte RE001 «REPORTE DE IMPORTACIÓN» de Importaciones.

El Excel de Importaciones tiene una base (hoja **BD-IMPO**, un contrato por fila con 55 columnas) y reportes que salen
de ella. En el módulo la base vive en el seguimiento de importaciones (una fila por contrato, ítem y BL) y los
reportes se calculan solos:

| Hoja del Excel | En el módulo |
|---|---|
| BD-IMPO | Base de importaciones (todas las columnas; se carga el Excel y se puede descargar igual) |
| REPORTE DE LLEGADAS | Llegadas: lo que llega y lo que falta retirar, con la fecha máxima de retiro |
| PRIORIDADES DE PAGO | Prioridades de pago: lo pendiente de pago ordenado por el fin de los días libres |
| BD-RETIROS | Retiros: a qué almacén fue cada contenedor (1524, 1560, Trujillo, venta directa, Isabelita) |
| REPORTE-CONTABILIDAD | Contabilidad: liquidaciones entregadas o pendientes de recibir |
| MULTAS SENASA | Incidencias «Multa SENASA» del contrato |
| (columnas PFI) | PFI por vencer (aviso) |

Las fórmulas del Excel se repiten en el módulo:
- vencimiento del PFI = emisión + 89 días;
- bultos = toneladas × 1000 / peso del bulto;
- fecha de zarpe = llegada − 30 días (si no se indicó);
- fecha máxima de retiro = llegada + días libres;
- costo invoice por kg = precio por TM / 1000;
- costo aproximado en CP = costo invoice + 0,06 (parámetro «importaciones_costo_cp_adicional»);
- valor total = toneladas × precio por TM;
- pago final = valor total − (adelanto + descuento + pendiente con días de crédito).

No se cargan las hojas que no son de importaciones (REPORTE-EXPO es de exportaciones) ni las hojas de uso personal
(Hoja1, Hoja2, Hoja3) ni ANULADOS.
"""
import io
import unicodedata
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import ImportFollowup, now
from . import alerts
from .core import BusinessError, audit, has_perm, param

# (clave, encabezado del Excel, tipo): F fecha, N número, T texto
COLUMNAS = [
    ("orden_agentes", "ORDEN AGENTES", "T"), ("agencia_aduanas", "AGENCIA DE ADUANAS", "T"),
    ("sobreestadia_paga", "SOBRRESTADÍA PAGA CP O AGENCIA", "T"),
    ("revision_pago_senasa", "REVISÍON DE PAGO DE SENASA-CP O AGENCIA DE ADUANAS", "T"),
    ("documentos_calidad", "DOCUMENTOS A CALIDAD", "T"), ("deposito_temporal", "DEPÓSITO TEMPORAL", "T"),
    ("file_importacion", "FILE DE IMPORTACIÓN", "T"), ("contrato", "CONTRATO", "T"),
    ("registrado_sistema", "REGISTRADO EN SISTEMA", "T"), ("liquidacion_contabilidad", "LIQUIDACIÓN A CONTABILIDAD", "T"),
    ("fecha_contrato", "FECHA DE CONTRATO", "F"), ("embarque_inicio", "FECHA DE EMBARQUE - INICIO", "F"),
    ("embarque_fin", "FECHA DE EMBARQUE-FINALIZADO", "F"), ("cumplimiento_contrato", "CUMPLMIENTO DE CONTRATO", "T"),
    ("cosecha", "COSECHA", "T"), ("permiso_importacion", "PERMISO DE IMPORTACIÓN", "T"),
    ("pfi_emision", "EMISIÓN DE PFI", "F"), ("pfi_vencimiento", "VENCIMIENTO DE PFI", "F"),
    ("pfi_extension", "SOLICITUD DE EXTENSIÓN PFI Y/O MODIFICACIÓN", "T"), ("proveedor", "PROVEEDOR", "T"),
    ("marca", "MARCA", "T"), ("condiciones", "CONDICIONES", "T"), ("sku", "SKU", "T"), ("item", "ITEM", "T"),
    ("calidad", "CALIDAD", "T"), ("pais_origen", "PAÍS DE ORIGEN", "T"), ("peso", "PESO", "N"),
    ("toneladas", "TONELADAS", "N"), ("bultos", "BULTOS", "N"), ("bl", "BL", "T"), ("puerto", "PUERTO DE LLEGADA", "T"),
    ("nave", "NAVE / VIAJE", "T"), ("contenedores", "CONTENEDORES", "N"), ("fecha_zarpe", "FECHA DE ZARPE", "F"),
    ("dias_transito", "DÍAS DE TRÁNSITO", "N"), ("fecha_llegada", "FECHA DE LLEGADA", "F"),
    ("semana_llegada", "SEMANA DE LLEGA", "T"), ("mes_llegada", "MES DE LLEGADA", "T"), ("dias_libres", "DÍAS LIBRES", "N"),
    ("fecha_max_retiro", "FECHA MÁXIMO DE RETIRO", "F"), ("fecha_retiro_real", "FECHA DE RETIRO REAL", "F"),
    ("status_senasa", "STATUS DE SENASA", "T"), ("status", "STATUS", "T"),
    ("almacen_recepcion", "INFORMACIÓN DEL ALMACÉN DE RECEPCIÓN", "T"), ("precio_tm", "PRECIO COMPRA X TN", "N"),
    ("costo_invoice_kg", "COSTO INVOICE X KG", "N"), ("costo_aprox_cp", "COSTO APROX EN CP", "N"),
    ("costo_real_kg", "COSTO REAL X KG", "N"), ("valor_total", "VALOR TOTAL", "N"),
    ("emision_bls", "FECHA DE EMISION DE BLS", "T"), ("adelanto", "ADELANTO AL INVOICE", "N"),
    ("descuento", "DESCUENTO", "N"), ("pendiente_credito", "PENDIENTE DE PAGO CON DÍAS DE CRÉDITO", "N"),
    ("pago_final", "PAGO FINAL (TESORERÍA)", "N"), ("status_pago", "STATUS DE PAGO", "T"),
]
ETIQUETA = {k: h for k, h, _ in COLUMNAS}
TIPO = {k: t for k, _, t in COLUMNAS}
DESTINOS_RETIRO = ["ALMACÉN 1524", "ALMACÉN 1560", "ALMACENERA TRUJILLO-ATSAC 1", "VENTA DIRECTA", "ALMACÉN ISABELITA"]


def _norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    return " ".join(t.replace("\n", " ").split())


_POR_NORMA = {_norm(h): k for k, h, _ in COLUMNAS}


def _fecha(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    return None


def _num(v):
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def _texto(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, datetime):
        return v.date().isoformat()
    return " ".join(str(v).replace("\xa0", " ").split())


def _req(user):
    if not has_perm(user, "importaciones.seguimiento"):
        raise BusinessError("La base de importaciones la cargan la Coordinación o la Asistencia de Importaciones.")


def clave(contrato, item, bl):
    return "|".join(_norm(x) for x in (contrato, item, bl))[:250]


# ------------------------------------------------------------------ fórmulas del Excel
def calcular(bd):
    """Completa las columnas calculadas del Excel cuando vienen vacías. Devuelve el mismo dict."""
    f = {k: _fecha(bd.get(k)) for k, t in TIPO.items() if t == "F"}
    n = {k: _num(bd.get(k)) for k, t in TIPO.items() if t == "N"}
    if f["pfi_emision"] and not f["pfi_vencimiento"]:
        bd["pfi_vencimiento"] = (f["pfi_emision"] + timedelta(days=89)).isoformat()
    if n["toneladas"] and n["peso"] and not n["bultos"]:
        bd["bultos"] = round(n["toneladas"] * 1000 / n["peso"], 2)
    if f["fecha_llegada"]:
        if not f["fecha_zarpe"]:
            bd["fecha_zarpe"] = (f["fecha_llegada"] - timedelta(days=int(n["dias_transito"] or 30))).isoformat()
        if n["dias_libres"] is not None and not f["fecha_max_retiro"]:
            bd["fecha_max_retiro"] = (f["fecha_llegada"] + timedelta(days=int(n["dias_libres"]))).isoformat()
        if not bd.get("semana_llegada"):
            bd["semana_llegada"] = f"SEMANA {f['fecha_llegada'].isocalendar()[1]}"
        if not bd.get("mes_llegada"):
            bd["mes_llegada"] = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")[
                f["fecha_llegada"].month - 1]
    if n["precio_tm"] is not None:
        if n["costo_invoice_kg"] is None:
            bd["costo_invoice_kg"] = round(n["precio_tm"] / 1000, 6)
        if n["costo_aprox_cp"] is None:
            bd["costo_aprox_cp"] = round(n["precio_tm"] / 1000 + float(param("importaciones_costo_cp_adicional", 0.06) or 0), 6)
        if n["valor_total"] is None and n["toneladas"] is not None:
            bd["valor_total"] = round(n["toneladas"] * n["precio_tm"], 2)
    vt = _num(bd.get("valor_total"))
    if vt is not None and n["pago_final"] is None:
        bd["pago_final"] = round(vt - ((n["adelanto"] or 0) + (n["descuento"] or 0) + (n["pendiente_credito"] or 0)), 2)
    return bd


# ------------------------------------------------------------------ lectura del Excel
def _hoja(wb, nombre, claves):
    if nombre in wb.sheetnames:
        return wb[nombre]
    for ws in wb.worksheets:
        for r in ws.iter_rows(max_row=5, max_col=80, values_only=True):
            cab = {_norm(c) for c in r if c}
            if all(k in cab for k in claves):
                return ws
    return None


def leer(path):
    """Filas de la hoja BD-IMPO como dicts con las claves de COLUMNAS (vacías fuera)."""
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = _hoja(wb, "BD-IMPO", ("CONTRATO", "PROVEEDOR", "ITEM"))
    if ws is None:
        raise BusinessError("No se encontró la hoja BD-IMPO (con las columnas CONTRATO, PROVEEDOR e ITEM).")
    filas, idx, out = ws.iter_rows(max_col=80, values_only=True), None, []
    for r in filas:
        cab = [_norm(c) for c in r]
        if "CONTRATO" in cab and "PROVEEDOR" in cab:
            idx = {_POR_NORMA[c]: i for i, c in enumerate(cab) if c in _POR_NORMA}
            break
    if idx is None:
        raise BusinessError("La hoja BD-IMPO no tiene la fila de encabezados.")
    vacias = 0
    for r in filas:
        if not any(v not in (None, "") for v in r):
            vacias += 1
            if vacias > 50:  # el Excel declara un millón de filas: se corta tras 50 vacías seguidas
                break
            continue
        vacias = 0
        d = {}
        for k, i in idx.items():
            v = r[i] if i < len(r) else None
            if TIPO[k] == "F":
                fv = _fecha(v)
                d[k] = fv.isoformat() if fv else _texto(v)  # algunas celdas de fecha traen texto («21.08-TENTATIVO»)
            elif TIPO[k] == "N":
                nv = _num(v)
                d[k] = nv if nv is not None else _texto(v)
            else:
                d[k] = _texto(v)
        if not (d.get("contrato") or d.get("item")):
            continue
        out.append(calcular(d))
    return out, wb


def _leer_retiros(wb):
    """Hoja BD-RETIROS: {contrato normalizado: [{fecha, destinos {destino: contenedores}, cliente, comentarios}]}."""
    ws = _hoja(wb, "BD-RETIROS", ("CONTRATO", "FECHA DE RETIRO"))
    out = defaultdict(list)
    if ws is None:
        return out
    idx = None
    for r in ws.iter_rows(max_col=20, values_only=True):
        cab = [_norm(c) for c in r]
        if idx is None:
            if "CONTRATO" in cab and "FECHA DE RETIRO" in cab:
                idx = {c: i for i, c in enumerate(cab) if c}
            continue
        if not any(v not in (None, "") for v in r):
            continue
        g = lambda c: r[idx[c]] if c in idx and idx[c] < len(r) else None  # noqa: E731
        contrato = _texto(g("CONTRATO"))
        if not contrato:
            continue
        dest = {d: _num(g(_norm(d))) for d in DESTINOS_RETIRO if _num(g(_norm(d)))}
        f = _fecha(g("FECHA DE RETIRO"))
        out[_norm(contrato)].append({"fecha": f.isoformat() if f else "", "destinos": dest,
                                     "cliente": _texto(g("CLIENTE")), "comentarios": _texto(g("COMENTARIOS"))})
    return out


def _leer_multas(wb):
    ws = _hoja(wb, "MULTAS SENASA", ("EXPEDIENTE", "CONTRATO"))
    out = []
    if ws is None:
        return out
    idx = None
    for r in ws.iter_rows(max_col=12, values_only=True):
        cab = [_norm(c) for c in r]
        if idx is None:
            if "EXPEDIENTE" in cab and "CONTRATO" in cab:
                idx = {c: i for i, c in enumerate(cab) if c}
            continue
        if not any(v not in (None, "") for v in r):
            continue
        g = lambda c: _texto(r[idx[c]]) if c in idx and idx[c] < len(r) else ""  # noqa: E731
        out.append({"expediente": g("EXPEDIENTE"), "contrato": g("CONTRATO"), "proveedor": g("PROVEEDOR"),
                    "item": g("ITEM"), "motivo": g("MOTIVO"), "anio": g("ANO"), "status": g("STATUS")})
    return out


def _leer_pagos(wb):
    """Hoja PRIORIDADES DE PAGO: {contrato normalizado: estado de pago} (PAGADO, PENDIENTE…)."""
    ws = _hoja(wb, "PRIORIDADES DE PAGO", ("CONTRATO", "PROVEEDOR"))
    out = {}
    if ws is None:
        return out
    idx = None
    for r in ws.iter_rows(max_col=14, values_only=True):
        cab = [_norm(c) for c in r]
        if idx is None:
            if "CONTRATO" in cab:
                idx = {c: i for i, c in enumerate(cab) if c}
            continue
        contrato = _texto(r[idx["CONTRATO"]]) if idx["CONTRATO"] < len(r) else ""
        if not contrato:
            continue
        estado = ""
        for c, i in idx.items():  # la columna del estado cambia de nombre («SEMANA 23», «STATUS»)
            v = _texto(r[i]) if i < len(r) else ""
            if v.upper() in ("PAGADO", "PENDIENTE", "PARCIAL", "PAGO PARCIAL") and (c.startswith("SEMANA") or c == "STATUS"):
                estado = v.upper()
        if estado:
            out[_norm(contrato)] = estado
    return out


# ------------------------------------------------------------------ carga
def _estado(bd):
    st = (bd.get("status") or "").upper()
    if "RETIRADO" in st:
        return "RETIRADO"
    fl = _fecha(bd.get("fecha_llegada"))
    return "EN_PUERTO" if fl and fl <= date.today() else "EN_TRANSITO"


def importar(user, path, nombre=""):
    """Carga (o actualiza) la base desde el Excel RE001. Clave: contrato + ítem + BL. Devuelve el resumen."""
    _req(user)
    filas, wb = leer(path)
    retiros, multas, pagos = _leer_retiros(wb), _leer_multas(wb), _leer_pagos(wb)
    existentes = {x.clave_bd: x for x in db().execute(select(ImportFollowup).where(ImportFollowup.clave_bd != "")).scalars()}
    por_contrato = {}
    nuevos = act = 0
    for d in filas:
        k = clave(d.get("contrato"), d.get("item"), d.get("bl"))
        nc = _norm(d.get("contrato"))
        if nc in retiros:
            d["retiros"] = retiros[nc]
        if not d.get("status_pago") and nc in pagos:
            d["status_pago"] = pagos[nc]
        f = existentes.get(k)
        if f is None:
            f = ImportFollowup(clave_bd=k, contrato=d.get("contrato") or "(sin contrato)", proveedor=d.get("proveedor") or "",
                               item=d.get("item") or "", user_id=user.id, gastos=[], incidencias=[], documentos=[],
                               informe_calidad={}, historial_status=[], retrasos=[])
            db().add(f)
            existentes[k] = f
            nuevos += 1
        else:
            act += 1
        antes = {"senasa": f.status_senasa, "estado": f.estado}
        f.bd = d
        f.contrato = (d.get("contrato") or f.contrato)[:60]
        f.proveedor = (d.get("proveedor") or f.proveedor)[:160]
        f.item = (d.get("item") or f.item)[:160]
        f.codigo_sap = (d.get("sku") or "POR CONFIRMAR")[:40]
        f.pais_origen = (d.get("pais_origen") or "")[:60]
        f.contenedores = int(_num(d.get("contenedores")) or 0)
        f.kg = round(_num(d.get("toneladas")) * 1000, 3) if _num(d.get("toneladas")) is not None else None
        f.fecha_llegada = _fecha(d.get("fecha_llegada"))
        f.dias_libres = int(_num(d.get("dias_libres")) or 0)
        f.status_senasa = (d.get("status_senasa") or "PENDIENTE")[:60]
        fr = _fecha(d.get("fecha_retiro_real"))
        f.retiro_fecha, f.retiro_real = fr, fr is not None or "RETIRADO" in (d.get("status") or "").upper()
        f.almacen_info = (d.get("almacen_recepcion") or ("RETIRADO" if f.retiro_real else "PENDIENTE"))[:160]
        f.precio, f.moneda, f.um = _num(d.get("precio_tm")), "USD", "TM"
        f.estado = _estado(d) if f.estado != "CERRADO" else f.estado
        if antes["senasa"] and antes["senasa"] != f.status_senasa:
            f.historial_status = list(f.historial_status or []) + [{"campo": "SENASA", "de": antes["senasa"], "a": f.status_senasa,
                                                                    "ts": now().isoformat(timespec="minutes"), "user": user.nombre}]
        por_contrato.setdefault(nc, []).append(f)
    db().flush()
    # multas SENASA: incidencia del contrato (una sola vez por expediente)
    multas_sin = []
    for m in multas:
        fs = por_contrato.get(_norm(m["contrato"])) or list(db().execute(select(ImportFollowup).where(
            ImportFollowup.contrato == m["contrato"])).scalars())
        if not fs:
            multas_sin.append(m)
            continue
        f = fs[0]
        if any(i.get("expediente") == m["expediente"] for i in f.incidencias or []):
            continue
        f.incidencias = list(f.incidencias or []) + [{"tipo": "MULTA SENASA", "expediente": m["expediente"],
                                                      "detalle": f"{m['motivo']} ({m['anio']}) · {m['status']}",
                                                      "fecha": date.today().isoformat(), "user": user.nombre}]
    res = {"filas": len(filas), "nuevos": nuevos, "actualizados": act, "retiros": sum(len(v) for v in retiros.values()),
           "multas": len(multas), "multas_sin_contrato": len(multas_sin), "archivo": nombre}
    audit(user, "IMPORTACIONES_BD_CARGADA", "ImportFollowup", "", res)
    return res


# ------------------------------------------------------------------ reportes
def filas(estado="", q="", proveedor="", item=""):
    qy = select(ImportFollowup).where(ImportFollowup.clave_bd != "")
    rows = list(db().execute(qy.order_by(ImportFollowup.fecha_llegada.desc(), ImportFollowup.id)).scalars())
    if estado:
        rows = [f for f in rows if f.estado == estado]
    if proveedor:
        rows = [f for f in rows if f.proveedor == proveedor]
    if item:
        rows = [f for f in rows if f.item == item]
    q = _norm(q)
    if q:
        rows = [f for f in rows if q in _norm(" ".join(str(v) for v in (f.bd or {}).values() if not isinstance(v, list)))]
    return rows


def _n(f, k):
    return _num((f.bd or {}).get(k)) or 0.0


def resumen(rows=None, hoy=None):
    hoy = hoy or date.today()
    rows = filas() if rows is None else rows
    pfi = pfi_por_vencer(rows, hoy=hoy)
    pend_pago = [f for f in rows if (f.bd or {}).get("status_pago", "").upper() != "PAGADO" and _n(f, "pago_final") > 0
                 and f.estado != "RETIRADO"]
    return {"contratos": len({f.contrato for f in rows}), "filas": len(rows),
            "contenedores": int(sum(_n(f, "contenedores") for f in rows)), "toneladas": round(sum(_n(f, "toneladas") for f in rows), 2),
            "valor_usd": round(sum(_n(f, "valor_total") for f in rows), 2),
            "por_retirar": sum(1 for f in rows if f.estado != "RETIRADO"),
            "senasa_pendiente": sum(1 for f in rows if "PENDIENTE" in (f.status_senasa or "").upper()),
            "docs_calidad_pendientes": sum(1 for f in rows if (f.bd or {}).get("documentos_calidad", "").upper() == "PENDIENTE"),
            "liquidacion_pendiente": sum(1 for f in rows if "PENDIENTE" in (f.bd or {}).get("liquidacion_contabilidad", "").upper()),
            "no_registrado_sap": sum(1 for f in rows if (f.bd or {}).get("registrado_sistema", "").upper() == "NO"),
            "pfi_por_vencer": len(pfi), "pendiente_pago_usd": round(sum(_n(f, "pago_final") for f in pend_pago), 2)}


def llegadas(rows=None, hoy=None):
    """Reporte de llegadas: lo que no se retira, por fecha de llegada, con la fecha máxima de retiro."""
    hoy = hoy or date.today()
    rows = filas() if rows is None else rows
    out = []
    for f in rows:
        if f.estado == "RETIRADO":
            continue
        fmax = _fecha((f.bd or {}).get("fecha_max_retiro")) or (
            f.fecha_llegada + timedelta(days=f.dias_libres) if f.fecha_llegada else None)
        out.append({"f": f, "fmax": fmax, "dias": (fmax - hoy).days if fmax else None})
    return sorted(out, key=lambda x: (x["f"].fecha_llegada or date.max))


def prioridades_pago(rows=None, hoy=None):
    """Lo pendiente de pago ordenado por el fin de los días libres (como «PRIORIDADES DE PAGO»). Sin estado de pago
    registrado, lo ya retirado se toma como pagado."""
    hoy = hoy or date.today()
    rows = filas() if rows is None else rows
    out = []
    for f in rows:
        bd = f.bd or {}
        if bd.get("status_pago", "").upper() == "PAGADO" or _n(f, "pago_final") <= 0:
            continue
        if f.estado == "RETIRADO" and not bd.get("status_pago"):
            continue  # la columna «STATUS DE PAGO» suele venir vacía: lo ya retirado se toma como pagado
        fin = _fecha(bd.get("fecha_max_retiro")) or (f.fecha_llegada + timedelta(days=f.dias_libres) if f.fecha_llegada else None)
        out.append({"f": f, "fin": fin, "dias": (fin - hoy).days if fin else None, "valor": _n(f, "valor_total"),
                    "pago_final": _n(f, "pago_final"), "condiciones": bd.get("condiciones", ""),
                    "semana": f"SEMANA {fin.isocalendar()[1]}" if fin else ""})
    return sorted(out, key=lambda x: (x["fin"] or date.max))


def pfi_por_vencer(rows=None, dias=None, hoy=None):
    hoy = hoy or date.today()
    dias = int(param("importaciones_pfi_aviso_dias", 30) if dias is None else dias)
    rows = filas() if rows is None else rows
    out = []
    for f in rows:
        v = _fecha((f.bd or {}).get("pfi_vencimiento"))
        if v and f.estado != "RETIRADO" and v <= hoy + timedelta(days=dias):
            out.append({"f": f, "vence": v, "dias": (v - hoy).days})
    return sorted(out, key=lambda x: x["vence"])


def contabilidad(rows=None):
    rows = filas() if rows is None else rows
    return [f for f in rows if f.estado == "RETIRADO" or (f.bd or {}).get("liquidacion_contabilidad")]


def retiros(rows=None):
    """Contenedores retirados por destino (como «BD-RETIROS»)."""
    rows = filas() if rows is None else rows
    tot = OrderedDict((d, 0.0) for d in DESTINOS_RETIRO)
    det = []
    for f in rows:
        for r in (f.bd or {}).get("retiros") or []:
            for d, n in (r.get("destinos") or {}).items():
                tot[d] = tot.get(d, 0) + (n or 0)
            det.append({"f": f, **r})
    return {"total": tot, "detalle": sorted(det, key=lambda x: x.get("fecha") or "", reverse=True)}


def agrupar(rows=None, por="proveedor"):
    rows = filas() if rows is None else rows
    acc = defaultdict(lambda: {"filas": 0, "contenedores": 0.0, "toneladas": 0.0, "valor": 0.0})
    for f in rows:
        k = f.proveedor if por == "proveedor" else (f.item if por == "item" else (f.bd or {}).get(por, "") or "—")
        a = acc[k]
        a["filas"] += 1
        a["contenedores"] += _n(f, "contenedores")
        a["toneladas"] += _n(f, "toneladas")
        a["valor"] += _n(f, "valor_total")
    return sorted(({"clave": k, **{kk: round(v, 2) if isinstance(v, float) else v for kk, v in a.items()}}
                   for k, a in acc.items()), key=lambda x: -x["toneladas"])


def excel(rows=None):
    """La base con las mismas columnas del Excel BD-IMPO."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    rows = filas() if rows is None else rows
    wb = Workbook()
    ws = wb.active
    ws.title = "BD-IMPO"
    ws.append([h for _, h, _ in COLUMNAS])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    for f in rows:
        bd = f.bd or {}
        fila = []
        for k, _, t in COLUMNAS:
            v = bd.get(k)
            if t == "F":
                v = _fecha(v) or (v or None)
            fila.append(v if v not in ("",) else None)
        ws.append(fila)
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def check_alerts(hoy=None):
    """Tarea programada: aviso de PFI por vencer (una vez por fila y fecha de vencimiento)."""
    n = 0
    for x in pfi_por_vencer(hoy=hoy):
        f = x["f"]
        alerts.emit("IMPORTACION_PFI_POR_VENCER", f"PFI por vencer: contrato {f.contrato} ({f.item})",
                    f"{f.proveedor}. El PFI vence el {x['vence']:%d/%m/%Y} ({x['dias']} días) y la importación aún no se "
                    "retira: solicite la extensión o modificación si hace falta.", "ImportFollowup", f.id,
                    dedup_key=f"PFI:{f.id}:{x['vence'].isoformat()}")
        n += 1
    return n
