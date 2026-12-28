"""V357 (23-dic-2026): liquidación automática en SAP desde el parte de producción, como la hace la Asistente de Producción.

Pedido del usuario (con video del procedimiento): «con las partes que se registren de producción, al momento que se
termine, debería poder generar las liquidaciones… revísalo detalladamente… hazlo según el video». Autorizado el
23-dic-2026: «te autorizo que en SAP se haga la liquidación».

Lo que hace la asistente en SAP (video) y que aquí se arma con los datos del parte:
1. Orden de fabricación (ProductionOrders): producto, cantidad planificada = unidades del parte, almacén del producto;
   los componentes de la lista de materiales multiplicados (cantidad TEÓRICA, como en el video); los empaques por
   unidad se redondean hacia arriba (31,5 → 32); la mano de obra = horas reales del parte; si el almacén de un
   componente no tiene stock suficiente se usa el que sí tiene (como la lámina → ALM-012). Campos de usuario: registrado
   por, turno, cantidad de operarios, cantidad de horas, recurso de producción y proceso. Se crea y se LIBERA.
2. Emisión para producción (InventoryGenExits) basada en la orden, con el lote de la MP del parte y, para los demás
   artículos con lote, el que vence primero (o el que elija la asistente). Tipo de operación 10.
3. Recibo de producción (InventoryGenEntries) basado en la orden: el producto con el lote PT del parte y su fecha de
   vencimiento. Tipo de operación 19.
4. La orden se CIERRA y su número queda en el parte (LIQUIDADO).
Si un paso falla, lo ya creado queda anotado en el parte y al reintentar se sigue desde ahí (no se duplica)."""
import math
import re
import unicodedata
import urllib.parse
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import Product, StockLot, now
from .core import BusinessError, audit, param

TIPO_OPERACION_SALIDA = "10"
TIPO_OPERACION_ENTRADA = "19"


def _n(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip()


def _q(path, params):
    return path + "?" + urllib.parse.urlencode(params, safe="$,'() ")


def campos_usuario(sl, tabla):
    """Campos de usuario (UDF) de una tabla de SAP con su descripción y valores válidos (solo lectura)."""
    try:
        filas = sl.get_all("UserFieldsMD", {"$filter": f"TableName eq '{tabla}'"})
    except Exception:  # noqa: BLE001  (sin permiso: se envía sin esos campos)
        return []
    return [{"nombre": "U_" + f.get("Name", ""), "descripcion": f.get("Description") or "",
             "valores": [(str(v.get("Value")), v.get("Description") or str(v.get("Value")))
                         for v in (f.get("ValidValuesMD") or [])]} for f in filas if isinstance(f, dict)]


def _campo(campos, *claves):
    return next((c for c in campos if all(k in _n(c["descripcion"]) for k in claves)), None)


def _valor_lista(campo, texto):
    """El valor válido cuya descripción coincide mejor con el texto (todas sus palabras aparecen en el texto)."""
    if campo is None or not campo["valores"]:
        return None
    t = " " + _n(texto) + " "
    mejor, largo = None, -1
    for v, d in campo["valores"]:
        palabras = [p for p in _n(d).split() if p not in ("seleccionar",)]
        if palabras and all(f" {p} " in t for p in palabras) and len(palabras) > largo:
            mejor, largo = v, len(palabras)
    return mejor


def _horas_reales(parte, form):
    """V397: «empezó a las 7:30, recién subieron la data a las 10:15 y lo cerraron a los 3 min»: quien liquida puede poner
    la hora real de inicio y de fin; las horas de la orden (y la mano de obra) salen de esas horas menos el refrigerio.
    Sin cambios, las horas del parte."""
    from datetime import timedelta as _td
    from .parte import _dt, parse_hora
    hi, hf = (form.get("hora_inicio") or "").strip(), (form.get("hora_fin") or "").strip()
    if not (hi or hf):
        return parte.horas
    ini = _dt(parte.fecha, parse_hora(hi, "Hora de inicio")) if hi else (parte.inicio_ts or _dt(parte.fecha, parte.hora_inicio))
    fin = _dt(ini.date() if ini else parte.fecha, parse_hora(hf, "Hora de fin")) if hf else (
        parte.fin_ts or _dt(parte.fecha, parte.hora_fin))
    if not ini or not fin:
        return parte.horas
    if fin < ini:
        fin += _td(days=1)
    return round(max((fin - ini).total_seconds() / 60.0 - float(parte.refrigerio_min or 0), 0) / 60.0, 2)


def _texto_linea(parte):
    """V396: el texto con el que se busca el recurso y el proceso en las listas de SAP: el nombre completo de la línea
    (p. ej. «RAUMAK 1 (envasado automático R1)», «SEL. MANUAL (selección manual)»), su máquina y su tipo. Antes solo
    «R1», que no coincidía con «RAUMAK 1»."""
    from .lineas_prod import lineas
    nombre = next((x[1] for x in lineas() if x[0] == parte.linea), "")
    t = f"{parte.tipo} {parte.linea} {parte.maquina or ''} {nombre}"
    m = (parte.maquina or "").upper()
    if "R1" in m and "R2" in m:  # RAUMAK 1 y 2 juntas (combinada)
        t += " raumak 1 y 2"
    if parte.tipo == "SELECCION" and "manual" not in _n(t):
        t += " seleccion automatica"
    if parte.tipo == "ENVASADO" and "manual" not in _n(t) and "automatic" not in _n(t):
        t += " envasado automatico"
    return t.replace(".", " ")


def _turno(campo, turno):
    if campo is None:
        return None
    dig = re.findall(r"\d+", str(turno or ""))
    if not dig:
        return None
    n = int(dig[0])
    for v, d in campo["valores"]:
        nums = re.findall(r"\d+", d)
        if nums and int(nums[-1]) == n:
            return v
    return None


def _operarios(campo, n):
    if campo is None or not n:
        return None
    for v, d in campo["valores"]:
        if re.findall(r"\d+", d) and int(re.findall(r"\d+", d)[0]) == int(n):
            return v
    return f"{int(n):02d}"


def _item(sl, code, cache):
    if code not in cache:
        try:
            cache[code] = sl._req("GET", f"Items('{code}')?$select=ItemCode,ItemName,ManageBatchNumbers,InventoryUOM,"
                                         "ItemWarehouseInfoCollection") or {}
        except Exception:  # noqa: BLE001
            cache[code] = {}
    return cache[code]


def _disponible(item, almacen):
    for w in item.get("ItemWarehouseInfoCollection") or []:
        if w.get("WarehouseCode") == almacen:
            return float(w.get("InStock") or 0) - float(w.get("Committed") or 0)
    return 0.0


def _almacenes(item, *siempre):
    """V393: «en la receta se puede cambiar el almacén de donde viene» (como «Artículo por almacén» de SAP): los almacenes
    con stock del componente, con disponible, en stock y comprometido; también los indicados aunque no tengan stock."""
    out = []
    for w in item.get("ItemWarehouseInfoCollection") or []:
        cod = w.get("WarehouseCode") or ""
        st, com = float(w.get("InStock") or 0), float(w.get("Committed") or 0)
        if cod and (st > 1e-9 or cod in siempre):
            out.append({"codigo": cod, "disponible": round(st - com, 3), "stock": round(st, 3), "comprometido": round(com, 3)})
    for cod in siempre:
        if cod and not any(x["codigo"] == cod for x in out):
            out.append({"codigo": cod, "disponible": 0.0, "stock": 0.0, "comprometido": 0.0})
    return sorted(out, key=lambda x: x["codigo"])


def _mejor_almacen(item, almacen, necesario):
    """El de la lista de materiales si alcanza; si no, el que tiene más disponible (como en el video)."""
    if _disponible(item, almacen) >= necesario - 1e-9:
        return almacen
    opciones = [(float(w.get("InStock") or 0) - float(w.get("Committed") or 0), w.get("WarehouseCode"))
                for w in item.get("ItemWarehouseInfoCollection") or []]
    opciones = [o for o in opciones if o[0] > 1e-9]
    if not opciones:
        return almacen
    alcanzan = [o for o in opciones if o[0] >= necesario - 1e-9]
    return (max(alcanzan) if alcanzan else max(opciones))[1]


def _lotes_fefo(code, almacen, necesario):
    """Lotes del módulo (leídos de SAP) en ese almacén, el que vence primero."""
    lots = sorted((x for x in db().execute(select(StockLot).where(StockLot.product_code == code,
                                                                 StockLot.warehouse_code == almacen,
                                                                 StockLot.cantidad > 0)).scalars()),
                  key=lambda x: (x.fecha_venc or date.max, x.id))
    out, resto = [], necesario
    for x in lots:
        if resto <= 1e-9:
            break
        q = min(float(x.cantidad or 0), resto)
        out.append({"lote": x.lote, "cantidad": round(q, 6), "fv": x.fecha_venc})
        resto -= q
    return out, [{"lote": x.lote, "cantidad": float(x.cantidad or 0), "fv": x.fecha_venc} for x in lots]


def cantidad_parte(parte):
    return float(parte.unidades or 0) if parte.unidades else float(parte.granel_kg or 0)


def armar(parte, sl, form=None, usuario=None):
    """La liquidación que se crearía en SAP (solo lectura). form: lo que la asistente cambió (almacén y lote por línea,
    recurso, proceso…)."""
    form = form or {}
    errores, avisos = [], []
    qty = cantidad_parte(parte)
    try:  # V362: lo que la asistente corrige en la misma pantalla (se guarda en el parte al enviar)
        if (form.get("unidades") or "").strip():
            qty = float(form["unidades"])
    except ValueError:
        errores.append("Unidades no válidas.")
    horas_reales = _horas_reales(parte, form)  # V397
    lote_pt = (form.get("lote_pt") or parte.lote_pt or "").strip()
    lote_mp = (form.get("lote_mp") or parte.lote or "").strip()
    fv_pt = parte.fv_pt
    if (form.get("fv_pt") or "").strip():
        try:
            fv_pt = date.fromisoformat(form["fv_pt"].strip()[:10])
        except ValueError:
            errores.append("Vencimiento del PT no válido.")
    if qty <= 0:
        errores.append("El parte no tiene unidades producidas.")
    prod = db().get(Product, parte.product_code)
    try:
        arbol = sl._req("GET", f"ProductTrees('{parte.product_code}')") or {}
    except Exception as e:  # noqa: BLE001
        arbol = {}
        errores.append(f"No se pudo leer de SAP la lista de materiales de {parte.product_code}: {str(e)[:150]}")
    base = float(arbol.get("Quantity") or 1) or 1
    almacen_pt = form.get("almacen_pt") or arbol.get("Warehouse") or ""
    cache = {}
    lineas = []
    for i, ln in enumerate(arbol.get("ProductTreeLines") or []):
        code = ln.get("ItemCode")
        if not code:
            continue
        recurso = ln.get("ItemType") == "pit_Resource"
        teorica = float(ln.get("Quantity") or 0) * qty / base
        cant = teorica
        nombre = ln.get("ItemName") or ""
        item = {} if recurso else _item(sl, code, cache)
        nombre = nombre or item.get("ItemName") or ""
        if recurso and "mano de obra" in _n(nombre) and horas_reales:
            cant = float(horas_reales)  # «mano de obra = horas reales del parte» (video: 1,5 h); V397: o las corregidas
        p = db().get(Product, code)
        um = (item.get("InventoryUOM") or (p.um if p else "") or "").upper()
        if not recurso and um.startswith("UNID") and abs(cant - round(cant)) > 1e-9:
            cant = math.ceil(cant - 1e-9)  # empaques por unidad: hacia arriba (31,5 → 32)
        if (form.get(f"cant_{i}") or "").strip():  # V362: cantidad corregida por la asistente
            try:
                cant = float(form[f"cant_{i}"])
            except ValueError:
                errores.append(f"{code}: cantidad no válida.")
        alm_bom = ln.get("Warehouse") or ""
        elegido_alm = (form.get(f"alm_{i}") or "").strip()
        alm = elegido_alm or (alm_bom if recurso else _mejor_almacen(item, alm_bom, cant))
        if not recurso and alm != alm_bom and not elegido_alm:
            avisos.append(f"{code}: el almacén {alm_bom} no tiene stock suficiente; se usa {alm} (como en el video).")
        f = {"i": i, "code": code, "nombre": nombre, "recurso": recurso, "teorica": round(teorica, 6),
             "cantidad": round(cant, 6), "um": um, "almacen": alm, "almacen_bom": alm_bom,
             "disponible": None if recurso else round(_disponible(item, alm), 3),
             "con_lote": (item.get("ManageBatchNumbers") == "tYES"), "lotes": [], "opciones": [],
             "almacenes": [] if recurso else _almacenes(item, alm, alm_bom)}
        if f["con_lote"]:
            elegido = (form.get(f"lote_{i}") or "").strip()
            if code == (parte.mp_codigo or "") and lote_mp and not elegido:
                elegido = lote_mp  # el lote de MP del parte (video: 001537BA)
            fefo, opciones = _lotes_fefo(code, alm, cant)
            f["opciones"] = opciones
            if elegido:
                f["lotes"] = [{"lote": elegido, "cantidad": f["cantidad"]}]
            else:
                f["lotes"] = fefo
                if sum(x["cantidad"] for x in fefo) < f["cantidad"] - 1e-6:
                    errores.append(f"{code}: no hay lotes con stock suficiente en {alm} "
                                   f"({sum(x['cantidad'] for x in fefo):g} de {f['cantidad']:g}).")
        if not recurso and f["disponible"] is not None and f["disponible"] < f["cantidad"] - 1e-6:
            errores.append(f"{code}: en {alm} solo hay {f['disponible']:g} disponibles de {f['cantidad']:g}.")
        lineas.append(f)
    if arbol and not lineas:
        errores.append(f"{parte.product_code} no tiene componentes en su lista de materiales de SAP.")
    # V386: los datos del parte ya no son obligatorios al finalizar: lo que falte se pide aquí, antes de enviar
    faltan = []
    if not lote_pt:
        faltan.append("lote_pt")
        errores.append("Falta el lote PT (el recibo de producción lo necesita): escríbalo en «Datos del parte».")
    if fv_pt is None:
        faltan.append("fv_pt")
        errores.append("Falta el vencimiento del PT: escríbalo en «Datos del parte».")
    if not lote_mp and parte.mp_codigo:
        faltan.append("lote_mp")
        avisos.append("No se indicó el lote MP: se usará el que vence primero (puede cambiarlo en «Datos del parte» o en la "
                      "tabla de lotes).")
    # campos de usuario de la orden (video: registrado por, turno, operarios, horas, recurso, proceso)
    cw = campos_usuario(sl, "OWOR")
    udf = {}
    texto = _texto_linea(parte)
    # V396: «lo que ya se registró en el parte debe venir, para no escribir lo mismo al liquidar»: quien registró el parte
    # (si está en la lista de SAP; si no, quien liquida)
    from ..models import User
    autor = db().get(User, parte.user_id) if parte.user_id else None
    quien = autor.nombre if autor is not None else ""
    reg = (_valor_lista(_campo(cw, "registrado"), quien) if quien else None) or \
        _valor_lista(_campo(cw, "registrado"), usuario.nombre if usuario else "")
    for claves, valor in ((("registrado",), reg),
                          (("turno",), _turno(_campo(cw, "turno"), parte.turno)),
                          (("operarios",), _operarios(_campo(cw, "operarios"), parte.operarios)),
                          (("cantidad", "horas"), round(float(horas_reales), 2) if horas_reales else None),
                          (("recurso",), _valor_lista(_campo(cw, "recurso"), texto)),
                          (("proceso",), _valor_lista(_campo(cw, "proceso"), texto))):
        c = _campo(cw, *claves)
        if c is None:
            continue
        v = form.get(c["nombre"]) or valor
        if v not in (None, ""):
            udf[c["nombre"]] = v
    for c in cw:  # V393: los demás campos del panel de la orden (desmedros, motivo de desmontaje, resumen de calidad…)
        v = (form.get(c["nombre"]) or "").strip()
        if c["nombre"] not in udf and v and "no usar" not in _n(c["descripcion"]):
            if c["valores"] and v not in {str(x) for x, _d in c["valores"]}:
                errores.append(f"«{c['descripcion']}»: elija una opción de la lista de SAP.")
            else:
                udf[c["nombre"]] = v
    c_turno = _campo(cw, "turno")
    if c_turno is not None and not udf.get(c_turno["nombre"]):
        faltan.append(c_turno["nombre"])
        errores.append("Falta el turno: elíjalo en «Datos de la orden».")
    for clave, etiqueta in (("recurso", "Recurso de producción"), ("proceso", "Proceso")):
        c = _campo(cw, clave)
        if c is not None and not udf.get(c["nombre"]):
            errores.append(f"Elija «{etiqueta}» (no se pudo deducir de la línea del parte).")
    c_sal = _campo(campos_usuario(sl, "OIGE"), "tipo", "oper")
    c_ent = _campo(campos_usuario(sl, "OIGN"), "tipo", "oper")
    hoy = date.today().isoformat()
    orden = {"ItemNo": parte.product_code, "PlannedQuantity": qty, "Warehouse": almacen_pt,
             "ProductionOrderType": "bopotStandard", "PostingDate": hoy, "StartDate": hoy, "DueDate": hoy,
             "Remarks": f"Liquidación desde el módulo · parte #{parte.id} · lote PT {lote_pt or '-'}"[:254],
             "ProductionOrderLines": [{"ItemNo": f["code"], "PlannedQuantity": f["cantidad"], "Warehouse": f["almacen"],
                                       "ProductionOrderIssueType": "im_Manual",
                                       "ItemType": "pit_Resource" if f["recurso"] else "pit_Item"} for f in lineas]}
    orden.update(udf)
    return {"parte": parte, "cantidad": qty, "producto": prod, "almacen_pt": almacen_pt, "lineas": lineas, "udf": udf,
            "campos_orden": cw, "orden": orden, "errores": errores, "avisos": avisos,
            "campo_tipo_salida": c_sal["nombre"] if c_sal else "", "campo_tipo_entrada": c_ent["nombre"] if c_ent else "",
            "lote_pt": lote_pt, "fv_pt": fv_pt, "lote_mp": lote_mp, "fecha": hoy, "faltan": faltan,
            "horas": horas_reales, "corto": None if (form.get("hora_inicio") or form.get("hora_fin")) else __import__(
                "app.services.parte", fromlist=["x"]).duracion_corta(parte)}


def _guardar_paso(parte, paso, datos):
    ind = dict(parte.indicadores or {})
    liq = dict(ind.get("liq_auto") or {})
    liq[paso] = datos
    liq["ts"] = now().isoformat(timespec="minutes")
    ind["liq_auto"] = liq
    parte.indicadores = ind
    db().flush()


def _aplicar_cambios(user, parte, form):
    """V362: «poder validar si hay algo mal que se vaya a enviar, cambiar y subir la modificación»: lo corregido del
    parte en la pantalla de liquidación (unidades, lote PT, vencimiento, lote MP) queda guardado en el parte."""
    antes, despues = {}, {}
    for campo, clave in (("lote_pt", "lote_pt"), ("lote", "lote_mp")):
        nuevo = (form.get(clave) or "").strip()
        if nuevo and nuevo != (getattr(parte, campo) or ""):
            antes[campo], despues[campo] = getattr(parte, campo), nuevo
            setattr(parte, campo, nuevo[:60])
    if (form.get("fv_pt") or "").strip():
        try:
            f = date.fromisoformat(form["fv_pt"].strip()[:10])
        except ValueError:
            raise BusinessError("Vencimiento del PT no válido.")
        if f != parte.fv_pt:
            antes["fv_pt"], despues["fv_pt"] = parte.fv_pt.isoformat() if parte.fv_pt else None, f.isoformat()
            parte.fv_pt = f
    hi, hf = (form.get("hora_inicio") or "").strip(), (form.get("hora_fin") or "").strip()
    if (hi and hi != (parte.hora_inicio or "")) or (hf and hf != (parte.hora_fin or "")):  # V397: horas reales
        from .parte import _editar_horas, compute
        antes["horas"] = f"{parte.hora_inicio or ''}–{parte.hora_fin or ''}"
        _editar_horas(parte, hi if hi != (parte.hora_inicio or "") else "", hf if hf != (parte.hora_fin or "") else "")
        compute(parte)
        despues["horas"] = f"{parte.hora_inicio or ''}–{parte.hora_fin or ''}"
    if (form.get("unidades") or "").strip():
        try:
            u = float(form["unidades"])
        except ValueError:
            raise BusinessError("Unidades no válidas.")
        campo = "unidades" if parte.unidades else "granel_kg"
        if abs(u - float(getattr(parte, campo) or 0)) > 1e-9:
            antes[campo], despues[campo] = getattr(parte, campo), u
            setattr(parte, campo, u)
            from .parte import compute
            compute(parte)
    if despues:
        audit(user, "PARTE_CORREGIDO_EN_LIQUIDACION", "ProductionReport", parte.id, {"antes": antes, "despues": despues})
        db().flush()


def crear(user, parte, form=None, sl=None):
    """Crea en SAP la liquidación completa (orden, liberar, emisión, recibo, cerrar). Se puede reintentar: lo ya creado
    no se vuelve a crear."""
    from . import sap_sl
    if not param("liquidacion_sap_automatica", True):
        raise BusinessError("La liquidación automática en SAP está desactivada («liquidacion_sap_automatica»).")
    motivo = sap_sl.write_enabled(sl.cfg if sl is not None else None)
    if motivo:
        raise BusinessError(motivo)
    if not parte.fin_ts:
        raise BusinessError("Primero termine el parte.")
    hecho = dict((parte.indicadores or {}).get("liq_auto") or {})
    if (hecho.get("cerrada") or {}).get("ok"):
        raise BusinessError(f"Este parte ya se liquidó en SAP (OF {hecho.get('orden', {}).get('docnum')}).")
    propio = sl is None
    sl = sl or sap_sl.ServiceLayer()
    if propio:
        sl.login()
    try:
        _aplicar_cambios(user, parte, form or {})
        v = armar(parte, sl, form, user)
        if v["errores"] and not (hecho.get("orden") or {}).get("entry"):
            raise BusinessError("No se puede liquidar: " + "; ".join(v["errores"]))
        # 1. orden de fabricación
        if not (hecho.get("orden") or {}).get("entry"):
            r = sl._req("POST", "ProductionOrders", v["orden"]) or {}
            hecho["orden"] = {"entry": r.get("AbsoluteEntry"), "docnum": r.get("DocumentNumber"),
                              "lineas": [{"code": f["code"], "linea": ln.get("LineNumber", k), "almacen": f["almacen"],
                                          "cantidad": f["cantidad"], "recurso": f["recurso"], "lotes": f["lotes"]}
                                         for k, (f, ln) in enumerate(zip(v["lineas"], r.get("ProductionOrderLines")
                                                                         or [{}] * len(v["lineas"])))]}
            _guardar_paso(parte, "orden", hecho["orden"])
            audit(user, "SAP_OF_CREADA", "ProductionReport", parte.id, {"of": hecho["orden"]["docnum"]})
        o = hecho["orden"]
        # 2. liberar
        if not (hecho.get("liberada") or {}).get("ok"):
            sl._req("PATCH", f"ProductionOrders({int(o['entry'])})", {"ProductionOrderStatus": "boposReleased"})
            hecho["liberada"] = {"ok": True}
            _guardar_paso(parte, "liberada", hecho["liberada"])
        # 3. emisión para producción (tipo de operación 10)
        if not (hecho.get("emision") or {}).get("entry"):
            body = {"DocDate": v["fecha"], "Comments": f"Emisión OF {o['docnum']} · parte #{parte.id}"[:254],
                    "DocumentLines": []}
            for x in o["lineas"]:
                d = {"BaseType": 202, "BaseEntry": int(o["entry"]), "BaseLine": x["linea"], "Quantity": x["cantidad"],
                     "WarehouseCode": x["almacen"]}
                if x.get("lotes"):
                    d["BatchNumbers"] = [{"BatchNumber": b["lote"], "Quantity": b["cantidad"]} for b in x["lotes"]]
                body["DocumentLines"].append(d)
            if v["campo_tipo_salida"]:
                body[v["campo_tipo_salida"]] = TIPO_OPERACION_SALIDA
            r = sl._req("POST", "InventoryGenExits", body) or {}
            hecho["emision"] = {"entry": r.get("DocEntry"), "docnum": r.get("DocNum")}
            _guardar_paso(parte, "emision", hecho["emision"])
        # 4. recibo de producción (tipo de operación 19) con el lote PT y su vencimiento
        if not (hecho.get("recibo") or {}).get("entry"):
            lote = {"BatchNumber": v["lote_pt"], "Quantity": v["cantidad"]}
            if v["fv_pt"]:
                lote["ExpiryDate"] = v["fv_pt"].isoformat()
            if parte.fecha:
                lote["ManufacturingDate"] = parte.fecha.isoformat()
            body = {"DocDate": v["fecha"], "Comments": f"Recibo OF {o['docnum']} · parte #{parte.id}"[:254],
                    "DocumentLines": [{"BaseType": 202, "BaseEntry": int(o["entry"]), "Quantity": v["cantidad"],
                                       "WarehouseCode": v["almacen_pt"], "TransactionType": "botrntComplete",
                                       "BatchNumbers": [lote]}]}
            if v["campo_tipo_entrada"]:
                body[v["campo_tipo_entrada"]] = TIPO_OPERACION_ENTRADA
            r = sl._req("POST", "InventoryGenEntries", body) or {}
            hecho["recibo"] = {"entry": r.get("DocEntry"), "docnum": r.get("DocNum")}
            _guardar_paso(parte, "recibo", hecho["recibo"])
        # 5. cerrar la orden
        if not (hecho.get("cerrada") or {}).get("ok"):
            sl._req("PATCH", f"ProductionOrders({int(o['entry'])})", {"ProductionOrderStatus": "boposClosed"})
            hecho["cerrada"] = {"ok": True}
            _guardar_paso(parte, "cerrada", hecho["cerrada"])
    except BusinessError as e:
        ind = dict(parte.indicadores or {})
        liq = dict(ind.get("liq_auto") or {})
        liq["error"] = str(e)[:400]
        ind["liq_auto"] = liq
        parte.indicadores = ind
        raise
    finally:
        if propio:
            try:
                sl.logout()
            except Exception:  # noqa: BLE001
                pass
    # el parte queda liquidado con su OF (como la columna OF / LIQUIDADO del Excel)
    antes = {"of": parte.of, "estado": parte.estado}
    parte.of = str(hecho["orden"]["docnum"] or parte.of or "")
    parte.estado = "LIQUIDADO"
    ind = dict(parte.indicadores or {})
    liq = dict(ind.get("liq_auto") or {})
    liq.pop("error", None)
    ind["liq_auto"] = liq
    ind["liq_sap"] = {"of": parte.of, "entrada": hecho["recibo"].get("docnum"), "ts": now().isoformat(timespec="minutes"),
                      "con_hora": True, "minutos": int((now() - parte.fin_ts).total_seconds() // 60) if parte.fin_ts else None,
                      "cantidad": cantidad_parte(parte), "revisado": now().isoformat(timespec="minutes"), "desde_modulo": True}
    parte.indicadores = ind
    audit(user, "SAP_LIQUIDACION_DESDE_PARTE", "ProductionReport", parte.id, {"antes": antes, "of": parte.of, "pasos": hecho})
    return hecho
