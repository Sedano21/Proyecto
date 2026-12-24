"""V31 (13-nov-2026): historial de SAP desde julio («sap_historial_desde»), solo lectura.

- Órdenes de venta y de servicio ABIERTAS Y CERRADAS (con sus líneas, lo entregado y la clase), para la conciliación por
  mes y la ejecución de la demanda.
- Guías (entregas) con su OV y su factura, y consumos de producción (emisiones a órdenes de fabricación), para la
  conciliación y la rotación (venta y producción).

La primera lectura trae todo desde julio; las siguientes, solo lo creado o modificado en SAP desde la última lectura
(con un día de margen): así el botón «Actualizar con SAP» trae únicamente lo que falta.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select

from ..db import db
from ..models import SapMovement, SapOrderLine, now
from .core import audit, param, set_param


def historial_desde():
    v = param("sap_historial_desde", "2026-07-01") or "2026-07-01"
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return date(2026, 7, 1)


HASTA_ABIERTO = date(2099, 12, 31)
# V33: al cambiar lo que se guarda (p. ej. las órdenes de servicio), la siguiente lectura vuelve a traer todo una vez
HISTORIAL_VERSION = 6  # V380: relectura completa (entregado viejo de OV con guía parcial); V42: ingresos de producción; V55: valor de las líneas de OV; V58: valor de las guías


def _f(v):
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def _folio(d):
    return f"{d.get('FolioPrefixString') or ''}-{d.get('FolioNumber')}" if d.get("FolioNumber") else str(d.get("DocNum") or "")


# ------------------------------------------------------------------ órdenes (abiertas y cerradas)
def rows_ordenes(sl, desde, cambios_desde=None, docnums=None):
    from .sap_v29 import clase_de, nombre_serie
    filtro = f"(DocDate ge '{desde.isoformat()}' or DocDueDate ge '{desde.isoformat()}')"
    if cambios_desde:
        filtro += f" and UpdateDate ge '{cambios_desde.isoformat()}'"
    if docnums:  # V201: releer órdenes puntuales (las que el módulo tiene abiertas y SAP ya no)
        filtro = "(" + " or ".join(f"DocNum eq {int(n)}" for n in docnums) + ")"
    out = []
    campo = campo_canal(sl)  # V326: el canal de la orden (campo de SAP)
    canales = {}
    for o in sl.get_all("Orders", {"$filter": filtro,
                                   "$select": "DocNum,DocDate,DocDueDate,CardName,DocumentStatus,Cancelled,DocType,Series,"
                                              "Comments,DocumentLines" + ("," + campo if campo else "")}):
        if campo and str(o.get(campo) or "").strip():
            canales[str(o.get("DocNum"))] = str(o.get(campo)).strip().upper()[:60]
        estado = "CANCELADA" if o.get("Cancelled") == "tYES" else ("CERRADA" if o.get("DocumentStatus") == "bost_Close"
                                                                    else "ABIERTA")
        clase, serie = clase_de(o), nombre_serie(o)
        lineas = o.get("DocumentLines") or []
        servicio = o.get("DocType") == "dDocument_Service"
        for ln in lineas or [{}]:
            q = float(ln.get("Quantity") or 0)
            pend = float(ln.get("RemainingOpenQuantity") or 0)
            if servicio or not ln.get("ItemCode"):
                # V33: las órdenes de SERVICIO de SAP no tienen artículo (la línea es un servicio con su cuenta): se
                # guardan como «SERVICIO» con su descripción; se dan por atendidas cuando la línea o la orden se cierra
                q = q or 1.0
                cerrada = ln.get("LineStatus") == "bost_Close" or estado == "CERRADA"
                out.append({"docnum": str(o.get("DocNum")), "clase": "SERVICIO" if servicio else clase, "serie": serie[:40],
                            "fecha": str(o.get("DocDate") or "")[:10], "fecha_entrega": str(o.get("DocDueDate") or "")[:10],
                            "cliente": (o.get("CardName") or "")[:200], "estado": estado, "producto": "SERVICIO",
                            "descripcion": (ln.get("ItemDescription") or o.get("Comments") or "Servicio")[:200],
                            "cantidad": q, "entregado": q if cerrada and estado != "CANCELADA" else 0.0,
                            "linea_cerrada": cerrada, "total": float(ln.get("LineTotal") or 0),
                            "igv": float(ln.get("TaxTotal") or 0)})
                continue
            out.append({"docnum": str(o.get("DocNum")), "clase": clase, "serie": serie[:40],
                        "fecha": str(o.get("DocDate") or "")[:10], "fecha_entrega": str(o.get("DocDueDate") or "")[:10],
                        "cliente": (o.get("CardName") or "")[:200], "estado": estado,
                        "producto": (ln.get("ItemCode") or "")[:30], "descripcion": (ln.get("ItemDescription") or "")[:200],
                        "cantidad": q, "entregado": max(q - pend, 0.0) if estado != "CANCELADA" else 0.0,
                        "linea_cerrada": ln.get("LineStatus") == "bost_Close", "total": float(ln.get("LineTotal") or 0),
                        "igv": float(ln.get("TaxTotal") or 0)})
    if canales:
        guardar_canales(canales)
    return out


def campo_canal(sl):
    """V326: «esa información la tienes en cada orden del SAP, ahí se coloca canal». El nombre técnico del campo se toma
    del parámetro «sap_campo_canal_ov»; si está vacío, se busca en una muestra de órdenes un campo cuyo nombre contenga
    «CANAL» (de preferencia uno de usuario U_…) y se recuerda. Solo lectura en SAP."""
    import urllib.parse
    from .core import set_param
    campo = (param("sap_campo_canal_ov", "") or "").strip()
    if campo:
        return campo
    try:
        r = sl._req("GET", "Orders?" + urllib.parse.urlencode({"$top": 20, "$orderby": "DocEntry desc"}, safe="$,'() "))
    except Exception:  # noqa: BLE001  (sin muestra: sin canal de la orden)
        return ""
    docs = r.get("value", []) if isinstance(r, dict) else []
    cand = {}
    for d in docs:
        for k, v in d.items():
            if "CANAL" in k.upper() and not isinstance(v, (dict, list)):
                cand[k] = cand.get(k, 0) + (1 if str(v or "").strip() else 0)
    if not cand:
        return ""
    campo = sorted(cand, key=lambda k: (-cand[k], not k.startswith("U_"), k))[0]
    try:
        set_param("sap_campo_canal_ov", campo)
    except Exception:  # noqa: BLE001
        pass
    return campo


def rellenar_canales(sl, desde):
    if param("sap_canal_ov_relleno", False):  # V346 (QA): bandera propia (antes, con un canal ya guardado no rellenaba)
        return 0
    campo = campo_canal(sl)
    if not campo:
        return 0
    filtro = f"(DocDate ge '{desde.isoformat()}' or DocDueDate ge '{desde.isoformat()}')"
    canales = {str(o.get("DocNum")): str(o.get(campo)).strip().upper()[:60]
               for o in sl.get_all("Orders", {"$filter": filtro, "$select": "DocNum," + campo}) if str(o.get(campo) or "").strip()}
    if canales:
        guardar_canales(canales)
    try:
        set_param("sap_canal_ov_relleno", True)
    except Exception:  # noqa: BLE001
        pass
    return len(canales)


def guardar_canales(canales):
    from .core import set_param
    d = dict(param("sap_canal_ov", {}) or {})
    if all(d.get(k) == v for k, v in canales.items()):
        return  # V346 (QA): sin cambios no se vuelve a guardar todo el mapa
    d.update(canales)
    try:
        set_param("sap_canal_ov", d)
    except Exception:  # noqa: BLE001
        pass


def revisar_abiertas(sl, desde, ya_leidas=()):
    """V201: «hay muchas órdenes que están cerradas en SAP» y en el módulo seguían abiertas: SAP no siempre cambia la
    fecha de actualización de la orden al cerrarla (por la entrega o a mano), y la lectura incremental no la traía. Se
    pide a SAP solo el número de las órdenes abiertas; las que el módulo tiene abiertas y SAP no, se releen completas
    (quedan cerradas o anuladas con sus entregas). Solo lectura."""
    filtro = (f"DocumentStatus eq 'bost_Open' and Cancelled eq 'tNO' and "
              f"(DocDate ge '{desde.isoformat()}' or DocDueDate ge '{desde.isoformat()}')")
    abiertas_sap = {str(o.get("DocNum")) for o in sl.get_all("Orders", {"$filter": filtro, "$select": "DocNum,DocumentStatus,Cancelled"})
                    if (o.get("DocumentStatus") or "bost_Open") == "bost_Open" and (o.get("Cancelled") or "tNO") != "tYES"}
    locales = {}
    for docnum, serie in db().execute(select(SapOrderLine.docnum, SapOrderLine.serie)
                                      .where(SapOrderLine.estado == "ABIERTA")).all():
        locales.setdefault(docnum, serie)
    viejas = sorted(n for n in locales if n not in abiertas_sap and n not in set(ya_leidas) and str(n).isdigit())
    out = []
    for i in range(0, len(viejas), 20):
        grupo = viejas[i:i + 20]
        for f in rows_ordenes(sl, desde, docnums=grupo):
            # el mismo número puede existir en otra serie: solo la de esta orden
            if f["docnum"] in locales and (not locales[f["docnum"]] or f["serie"] == locales[f["docnum"]]):
                out.append(f)
    return out


def guardar_ordenes(filas, completo):
    s = db()
    if completo:
        s.execute(delete(SapOrderLine))
    else:
        docs = {f["docnum"] for f in filas}
        for i in range(0, len(docs), 500):
            s.execute(delete(SapOrderLine).where(SapOrderLine.docnum.in_(list(docs)[i:i + 500])))
    for f in filas:
        if not f["producto"]:
            continue
        s.add(SapOrderLine(docnum=f["docnum"], clase=f["clase"], serie=f["serie"], fecha=_f(f["fecha"]),
                           fecha_entrega=_f(f["fecha_entrega"]), cliente=f["cliente"], estado=f["estado"],
                           product_code=f["producto"], descripcion=f["descripcion"], cantidad=f["cantidad"],
                           entregado=f["entregado"], linea_cerrada=bool(f["linea_cerrada"]),
                           total=f.get("total") or 0.0, igv=f.get("igv") or 0.0))
    s.flush()


# ------------------------------------------------------------------ guías y consumos de producción
def rows_guias(sl, desde, cambios_desde=None):
    from .sap_v29 import _por_entry
    filtro = f"DocDate ge '{desde.isoformat()}' and Cancelled eq 'tNO'"
    if cambios_desde:
        filtro += f" and UpdateDate ge '{cambios_desde.isoformat()}'"
    sel = "DocEntry,DocNum,FolioPrefixString,FolioNumber,DocDate,CardName,DocumentLines"
    try:  # V327: también CancelStatus: el DOCUMENTO DE CANCELACIÓN de una guía anulada no es un despacho
        docs = sl.get_all("DeliveryNotes", {"$filter": filtro, "$select": sel + ",CancelStatus"})
    except Exception:  # noqa: BLE001  (versión de SAP sin ese campo)
        docs = sl.get_all("DeliveryNotes", {"$filter": filtro, "$select": sel})
    docs = [d for d in docs if d.get("CancelStatus") not in ("csCancellation", "csYes", "C", "Y")]
    # V70: una guía también puede salir de una factura (BaseType 13, p. ej. una factura de reserva): su OV es la de la
    # factura y la factura queda enlazada a la guía
    facts = _por_entry(sl, "Invoices", [l.get("BaseEntry") for d in docs for l in d.get("DocumentLines") or []
                                        if l.get("BaseType") == 13],
                       "DocEntry,DocNum,FolioPrefixString,FolioNumber,DocumentLines")
    ovs = _por_entry(sl, "Orders", [l.get("BaseEntry") for d in docs for l in d.get("DocumentLines") or []
                                    if l.get("BaseType") == 17]
                     + [fl.get("BaseEntry") for f in facts.values() for fl in f.get("DocumentLines") or []
                        if fl.get("BaseType") == 17], "DocEntry,DocNum")
    out = []
    for d in docs:
        for ln in d.get("DocumentLines") or []:
            if not ln.get("ItemCode"):
                continue
            ov = ovs.get(ln.get("BaseEntry"), {}).get("DocNum") if ln.get("BaseType") == 17 else ""
            factura = ""
            if ln.get("BaseType") == 13 and ln.get("BaseEntry") in facts:
                fd = facts[ln["BaseEntry"]]
                factura = _folio(fd)
                base_ov = next((fl.get("BaseEntry") for fl in fd.get("DocumentLines") or [] if fl.get("BaseType") == 17), None)
                ov = ovs.get(base_ov, {}).get("DocNum") if base_ov else ov
            out.append({"clave": f"GUIA:{d['DocEntry']}:{ln.get('LineNum', 0)}", "tipo": "GUIA", "docentry": d["DocEntry"],
                        "documento": _folio(d), "fecha": str(d.get("DocDate") or "")[:10], "ov": str(ov or ""),
                        "of": "", "factura": factura, "cliente": (d.get("CardName") or "")[:200], "producto": ln["ItemCode"][:30],
                        "cantidad": float(ln.get("Quantity") or 0), "total": float(ln.get("LineTotal") or 0),
                        "igv": float(ln.get("TaxTotal") or 0)})
    return out


def rows_traslados(sl, desde, cambios_desde=None):
    """V278: transferencias de stock entre almacenes CON guía (serie-número de SUNAT, p. ej. T003-836), para ver «todas
    las guías» aunque no sean de una OV. Solo lectura."""
    filtro = f"DocDate ge '{desde.isoformat()}'"
    if cambios_desde:
        filtro += f" and UpdateDate ge '{cambios_desde.isoformat()}'"
    out = []
    for d in sl.get_all("StockTransfers", {"$filter": filtro, "$select": "DocEntry,DocNum,DocDate,FolioPrefixString,"
                                                                         "FolioNumber,FromWarehouse,ToWarehouse,CardName,"
                                                                         "StockTransferLines"}):
        if not d.get("FolioNumber"):
            continue  # sin guía (traslado interno sin documento SUNAT)
        ruta = f"{d.get('FromWarehouse') or ''} → {d.get('ToWarehouse') or ''}"
        for ln in d.get("StockTransferLines") or []:
            if not ln.get("ItemCode"):
                continue
            ruta_l = f"{ln.get('FromWarehouseCode') or d.get('FromWarehouse') or ''} → {ln.get('WarehouseCode') or d.get('ToWarehouse') or ''}"
            out.append({"clave": f"TRASLADO:{d['DocEntry']}:{ln.get('LineNum', 0)}", "tipo": "TRASLADO",
                        "docentry": d["DocEntry"], "documento": _folio(d), "fecha": str(d.get("DocDate") or "")[:10],
                        "ov": "", "of": "", "factura": "",
                        "cliente": (f"Traslado {ruta_l or ruta}" + (f" · {d.get('CardName')}" if d.get("CardName") else ""))[:200],
                        "producto": ln["ItemCode"][:30], "cantidad": float(ln.get("Quantity") or 0)})
    return out


def rows_consumos(sl, desde, cambios_desde=None):
    """Emisiones para producción: salidas de mercancía con líneas basadas en una orden de fabricación (BaseType 202)."""
    filtro = f"DocDate ge '{desde.isoformat()}'"
    if cambios_desde:
        filtro += f" and UpdateDate ge '{cambios_desde.isoformat()}'"
    out = []
    for d in sl.get_all("InventoryGenExits", {"$filter": filtro, "$select": "DocEntry,DocNum,DocDate,DocumentLines"}):
        for ln in d.get("DocumentLines") or []:
            if ln.get("BaseType") != 202 or not ln.get("ItemCode"):
                continue
            out.append({"clave": f"CONSUMO:{d['DocEntry']}:{ln.get('LineNum', 0)}", "tipo": "CONSUMO", "docentry": d["DocEntry"],
                        "documento": str(d.get("DocNum") or ""), "fecha": str(d.get("DocDate") or "")[:10], "ov": "",
                        "of": str(ln.get("BaseEntry") or ""), "factura": "", "cliente": "", "producto": ln["ItemCode"][:30],
                        "cantidad": float(ln.get("Quantity") or 0)})
    return out


def rows_producciones(sl, desde, cambios_desde=None):
    """V42: liquidaciones de SAP: entradas de mercancía con líneas basadas en una orden de fabricación (BaseType 202),
    es decir, el producto que la producción ingresó al almacén."""
    filtro = f"DocDate ge '{desde.isoformat()}'"
    if cambios_desde:
        filtro += f" and UpdateDate ge '{cambios_desde.isoformat()}'"
    out = []
    for d in sl.get_all("InventoryGenEntries", {"$filter": filtro, "$select": "DocEntry,DocNum,DocDate,DocumentLines"}):
        for ln in d.get("DocumentLines") or []:
            if ln.get("BaseType") != 202 or not ln.get("ItemCode"):
                continue
            out.append({"clave": f"PRODUCCION:{d['DocEntry']}:{ln.get('LineNum', 0)}", "tipo": "PRODUCCION",
                        "docentry": d["DocEntry"], "documento": str(d.get("DocNum") or ""),
                        "fecha": str(d.get("DocDate") or "")[:10], "ov": "", "of": str(ln.get("BaseEntry") or ""),
                        "factura": "", "cliente": "", "producto": ln["ItemCode"][:30],
                        "cantidad": float(ln.get("Quantity") or 0)})
    return out


def guias_anuladas(sl, desde):
    """V327: DocEntry de las guías anuladas (Cancelled = tYES) y de los documentos de cancelación que SAP crea al anular
    (CancelStatus = csCancellation): ninguno es un despacho. Solo el número: lectura liviana."""
    out = set()
    for d in sl.get_all("DeliveryNotes", {"$filter": f"DocDate ge '{desde.isoformat()}' and Cancelled eq 'tYES'",
                                          "$select": "DocEntry,Cancelled"}):
        if d.get("Cancelled") == "tYES":  # se comprueba también aquí: nunca quitar una guía vigente
            out.add(int(d["DocEntry"]))
    try:
        for d in sl.get_all("DeliveryNotes", {"$filter": f"DocDate ge '{desde.isoformat()}' and CancelStatus eq 'csCancellation'",
                                              "$select": "DocEntry,CancelStatus"}):
            if d.get("CancelStatus") == "csCancellation":
                out.add(int(d["DocEntry"]))
    except Exception:  # noqa: BLE001  (versión de SAP sin ese campo)
        pass
    return out


def quitar_guias(entries):
    if not entries:
        return 0
    s, n = db(), 0
    lst = sorted(entries)
    for i in range(0, len(lst), 500):
        n += s.execute(delete(SapMovement).where(SapMovement.tipo == "GUIA",
                                                 SapMovement.docentry.in_(lst[i:i + 500]))).rowcount or 0
    s.flush()
    return n


def guardar_movimientos(filas, completo, tipos=("GUIA", "CONSUMO")):
    s = db()
    if completo:
        s.execute(delete(SapMovement).where(SapMovement.tipo.in_(tipos)))
    else:
        for t in tipos:
            docs = sorted({f["docentry"] for f in filas if f["tipo"] == t})
            for i in range(0, len(docs), 500):
                s.execute(delete(SapMovement).where(SapMovement.tipo == t, SapMovement.docentry.in_(docs[i:i + 500])))
    for f in filas:
        s.add(SapMovement(clave=f["clave"][:50], tipo=f["tipo"], docentry=int(f["docentry"]), documento=f["documento"][:40],
                          fecha=_f(f["fecha"]), ov_numero=f["ov"][:30], orden_fabricacion=f["of"][:30],
                          factura=f["factura"][:40], cliente=f["cliente"], product_code=f["producto"],
                          cantidad=f["cantidad"], total=f.get("total") or 0.0, igv=f.get("igv") or 0.0))
    s.flush()


def entregado_cerradas():
    """V381: «OV con despacho 6 MM, pero despachado + por despachar no suma; dices que de los 6 MM salieron 5 MM»: al
    CERRAR una OV o una línea en SAP sin entregarla completa, su cantidad pendiente queda en 0 y el módulo contaba
    pedido − pendiente = TODO como entregado (lo cerrado sin entregar salía como despachado y el «perdido» en 0). En las
    líneas cerradas, lo entregado es lo que dicen sus GUÍAS (repartido entre las líneas del mismo producto de la OV;
    primero las abiertas, que traen lo entregado de SAP). Las órdenes de servicio no cambian."""
    from collections import defaultdict
    s = db()
    guiado = defaultdict(float)
    for ov, prod, q in s.execute(select(SapMovement.ov_numero, SapMovement.product_code, SapMovement.cantidad)
                                 .where(SapMovement.tipo == "GUIA", SapMovement.ov_numero != "")):
        guiado[(str(ov), prod)] += q or 0
    grupos = defaultdict(list)
    for ln in s.execute(select(SapOrderLine).where(SapOrderLine.clase != "SERVICIO", SapOrderLine.estado != "CANCELADA",
                                                   SapOrderLine.product_code != "SERVICIO")).scalars():
        grupos[(ln.docnum, ln.product_code)].append(ln)
    n = 0
    for k, lns in grupos.items():
        cerradas = [x for x in lns if x.linea_cerrada or x.estado != "ABIERTA"]
        if not cerradas:
            continue
        resto = guiado.get(k, 0.0) - sum(x.entregado or 0 for x in lns if x not in cerradas)
        for x in sorted(cerradas, key=lambda y: y.id):
            nuevo = round(max(min(x.cantidad or 0, resto), 0.0), 6)
            resto -= nuevo
            if abs((x.entregado or 0) - nuevo) > 1e-9:
                x.entregado = nuevo
                n += 1
    s.flush()
    return n


# ------------------------------------------------------------------ lectura completa o incremental
def sync_historial(user, sl=None, completo=False):
    """Órdenes, guías y consumos de SAP desde julio. Incremental (solo lo creado o modificado desde la última lectura)
    salvo la primera vez, si se pide completo o si cambió la fecha de inicio del historial."""
    from .sap_sl import ServiceLayer
    desde = historial_desde()
    ult = param("sap_ordenes_ultimo", {}) or {}
    previo = _f(ult.get("desde"))
    completo = (completo or not ult.get("ts") or previo != desde or not ult.get("historial")
                or ult.get("version") != HISTORIAL_VERSION)
    cambios = None
    if not completo:
        try:
            cambios = datetime.fromisoformat(ult["ts"]).date() - timedelta(days=1)
        except (KeyError, ValueError):
            completo, cambios = True, None
    propio = sl is None
    sl = sl or ServiceLayer()
    try:
        if propio:
            sl.login()
        ordenes = rows_ordenes(sl, desde, cambios)
        try:  # V326: la primera vez, el canal de TODAS las órdenes del periodo (solo número y canal: lectura liviana)
            rellenar_canales(sl, desde)
        except Exception:  # noqa: BLE001  (sin canal: lo demás se guarda igual)
            pass
        abiertas_err, releidas = "", 0
        if not completo:  # V201: cerrar en el módulo lo que SAP ya cerró aunque no haya cambiado su fecha de actualización
            try:
                extra = revisar_abiertas(sl, desde, {f["docnum"] for f in ordenes})
                releidas = len({f["docnum"] for f in extra})
                ordenes += extra
            except Exception as e:  # noqa: BLE001  (lo demás se guarda igual)
                abiertas_err = str(e)[:200]
        movs = rows_guias(sl, desde, cambios)
        if not completo:
            # V380: «guiado 3 MM abajo y 4.5 arriba»: al hacer una guía PARCIAL SAP no siempre cambia la fecha de
            # actualización de la OV, y la lectura incremental dejaba su «entregado» viejo (por despachar y atrasado
            # inflados, fill rate bajo). Las OV de las guías nuevas se releen completas (solo lectura)
            try:
                leidas = {f["docnum"] for f in ordenes}
                con_guia = sorted({m["ov"] for m in movs if m.get("ov") and str(m["ov"]).isdigit()} - leidas)
                for i in range(0, len(con_guia), 20):
                    ordenes += rows_ordenes(sl, desde, docnums=con_guia[i:i + 20])
            except Exception:  # noqa: BLE001  (lo demás se guarda igual)
                pass
        try:  # V327: guías anuladas (y sus documentos de cancelación) que el módulo tenga guardadas
            anuladas = guias_anuladas(sl, desde)
        except Exception:  # noqa: BLE001
            anuladas = set()
        try:
            movs += rows_consumos(sl, desde, cambios)
            consumo_err = ""
        except Exception as e:  # noqa: BLE001  (sin permiso de lectura de salidas: las guías y órdenes se guardan igual)
            consumo_err = str(e)[:200]
        try:
            movs += rows_producciones(sl, desde, cambios)
            prod_err = ""
        except Exception as e:  # noqa: BLE001  (sin lectura de entradas: lo demás se guarda igual)
            prod_err = str(e)[:200]
        tras_err = ""
        try:  # V278: traslados con guía; la primera vez se leen todos los del período (aún no hay ninguno guardado)
            from ..db import db as _db
            hay = _db().execute(select(SapMovement.id).where(SapMovement.tipo == "TRASLADO").limit(1)).first() is not None
            movs += rows_traslados(sl, desde, cambios if hay else None)
        except Exception as e:  # noqa: BLE001  (sin lectura de traslados: lo demás se guarda igual)
            tras_err = str(e)[:200]
        extras_err = ""
        try:  # V88: comentarios y campos internos de las guías (panel «Guía de remisión» de SAP)
            from .sap_doc_extras import sync as _sync_extras
            if param("sap_leer_datos_internos", True):
                filtro_g = f"DocDate ge '{desde.isoformat()}' and Cancelled eq 'tNO'"
                if cambios:
                    filtro_g += f" and UpdateDate ge '{cambios.isoformat()}'"
                _sync_extras(sl, "GUIA", filtro_g)
        except Exception as e:  # noqa: BLE001  (lo demás se guarda igual)
            extras_err = str(e)[:200]
    finally:
        if propio:
            sl.logout()
    guardar_ordenes(ordenes, completo)
    tipos = ("GUIA",) + (() if consumo_err else ("CONSUMO",)) + (() if prod_err else ("PRODUCCION",)) + \
        (() if tras_err else ("TRASLADO",))
    guardar_movimientos(movs, completo, tipos)
    quitadas = quitar_guias(anuladas)
    entregado_cerradas()  # V381
    res = {"desde": desde.isoformat(), "hasta": HASTA_ABIERTO.isoformat(), "historial": True, "version": HISTORIAL_VERSION,
           "modo": "completa" if completo else f"cambios desde {cambios:%d/%m/%Y}", "guias_anuladas_quitadas": quitadas,
           "ordenes": len({f["docnum"] for f in ordenes}), "lineas": len(ordenes),
           "servicio": len({f["docnum"] for f in ordenes if f["clase"] == "SERVICIO"}),
           "guias": len({m["docentry"] for m in movs if m["tipo"] == "GUIA"}),
           "consumos": len({m["docentry"] for m in movs if m["tipo"] == "CONSUMO"}),
           "producciones": len({m["docentry"] for m in movs if m["tipo"] == "PRODUCCION"}),
           "traslados": len({m["docentry"] for m in movs if m["tipo"] == "TRASLADO"})}
    if not completo:
        res["abiertas_releidas"] = releidas
        if abiertas_err:
            res["abiertas_error"] = abiertas_err
    if consumo_err:
        res["consumos_error"] = consumo_err
    if prod_err:
        res["producciones_error"] = prod_err
    if extras_err:
        res["datos_internos_error"] = extras_err
    from .guias_sunat import conciliar_con_sap  # V35: guías SUNAT del módulo que ya están en SAP
    res["guias_sunat_en_sap"] = conciliar_con_sap()
    # V54: la OV del módulo toma el estado de SAP (guías, cierre, anulación)
    from .ov_sap import sincronizar as _sinc, reactivar_bloqueadas as _react
    r54 = _sinc(None)
    res["ov_desde_sap"] = {k: len(v) for k, v in r54.items()}
    res["ov_reactivadas"] = len(_react(None))
    from .picking import programar_pendientes  # V202: las OV que se pueden picar y aún no tienen picking
    res["picking_programado"] = programar_pendientes(None)
    from .compras_ov import revisar  # V53: compras por OV ya atendidas (guías, OV cerrada o anulada)
    res["compras_ov"] = revisar(user)
    set_param("sap_ordenes_ultimo", dict(res, ts=now().isoformat(timespec="minutes")), user)
    audit(user, "SAP_HISTORIAL", "SapOrderLine", "", res)
    return res


def necesita_relectura():
    """V55: la última lectura del historial es de una versión anterior (le faltan datos nuevos, p. ej. el valor de las
    líneas de OV): el vigilante la relee completa sin esperar a que cambie algo en SAP."""
    ult = param("sap_ordenes_ultimo", {}) or {}
    return bool(ult.get("ts")) and ult.get("version") != HISTORIAL_VERSION


def tiene_historial():
    return bool((param("sap_ordenes_ultimo", {}) or {}).get("historial")) and \
        db().execute(select(SapOrderLine.id).limit(1)).first() is not None
