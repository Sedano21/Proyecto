"""V219 (17-dic-2026): datos de la guía de remisión que hoy la asistente de distribución escribe a mano en SAP.

Según la capacitación (transcripción del 16/17-dic-2026) y las respuestas del usuario:
- Tipo de operación: 01 venta; 13 muestra (el 92 ya no se usa).
- Serie:
  - T001: venta que despachamos nosotros; el número lo pone SAP;
  - 001: guía interna cuando el cliente recoge; el número es manual. El módulo lleva el correlativo: una sola serie para
    todos, así dos personas no sacan el mismo número;
  - T003: traslado a otro lado (entre almacenes o locales propios);
  - 07: devolución.
- Motivo de traslado: venta o muestra.
- Transporte: privado con la flota propia; público cuando va un transportista externo. El indicador solo va si es público.
- Fecha de inicio del traslado: la de la guía, editable (se reprograma).
- OC (si falta, se escribe), nombre del cliente y comentario.
- Conductor y vehículo: de la ruta que sube Distribución.
La pre-guía propone todo esto; Distribución lo revisa y, al validar, la guía se crea en SAP con esos datos (autorizado
por el usuario el 17-dic-2026). Las muestras quedan pendientes: el usuario definirá luego sus campos en SAP."""
import re
from ..db import db
from ..models import Route
from .core import BusinessError, audit, param, set_param

SERIES = {"T001": "Venta (la despachamos nosotros; número de SAP)", "0001": "Guía interna (el cliente recoge; número correlativo)",
          "T003": "Traslado a otro lado (almacenes o locales propios)", "07": "Devolución"}
TIPOS_OPERACION = {"01": "Venta", "11": "Salida por transferencia entre almacenes", "13": "Muestra"}
# V330: «para tipo de operación 01 solo va T001, 001 y la de devolución (07)»; «11 es salida por transferencia entre
# almacenes, su motivo de traslado 04 y serie 003 (T003)». El 13 (muestra) sin restricción por ahora.
SERIES_POR_TIPO = {"01": ("T001", "0001", "07"), "11": ("T003",)}
MOTIVO_CODIGO_POR_TIPO = {"01": "01", "11": "04", "13": "13"}
# V332: «faltan estos campos para la pre-guía»: motivo de traslado (01 venta —también el recojo—, 13 muestra, 04 entre
# almacenes), tipo de documento de Finanzas (09 guía de remisión remitente, 07 nota de crédito), motivo «otros» (texto),
# UM del peso bruto siempre KGM e indicador de vehículo M1/L (con indicador = público; sin indicador = nuestras unidades)
# V340: la misma lista de SAP (EXX_MOTTRA); «13 es Otros, como SAP»
MOTIVOS_TRASLADO = {"01": "Venta", "02": "Compra", "04": "Traslado entre establecimientos de la misma empresa",
                    "08": "Importación", "09": "Exportación", "13": "Otros", "14": "Venta sujeta a confirmación del comprador",
                    "18": "Traslado emisor itinerante CP", "19": "Traslado a zona primaria"}
TIPOS_DOCUMENTO = {"09": "Guía de remisión – remitente", "07": "Nota de crédito"}
MOTIVO_POR_TIPO = {"11": "Traslado entre establecimientos de la misma empresa"}
MOTIVOS = ("Venta", "Muestra", "Traslado entre establecimientos de la misma empresa", "Devolución")
# V387: la guía interna en SAP es la serie «0001» (Nro SUNAT 0001-28790, como la deja la encargada); antes «001»
SERIE_INTERNA = "0001"
SERIES_ALIAS = {"001": "0001"}  # lo guardado antes con «001»
TRANSPORTES = {"publico": "Transporte público", "privado": "Transporte privado"}  # V387: solo estas dos
CAMPOS_VEHICULO = ("placa", "marca", "conductor_nombre", "licencia")


def es_muestra(order):
    return "MUESTRA" in (order.tipo_venta or "").upper()


def _transporte(order):
    from .guides import _stop
    st = _stop(order)
    r = db().get(Route, st.route_id) if st is not None else None
    if r is None:
        return {}
    v, d = r.vehicle, r.driver
    externo = bool((v is not None and not v.propio) or (d is not None and (d.empresa or "").strip()) or r.requiere_externo)
    return {"modalidad": "publico" if externo else "privado",
            "placa": v.placa if v is not None else "", "marca": (v.marca if v is not None else "") or "",
            "conductor_nombre": d.nombre if d is not None else "", "licencia": (d.licencia if d is not None else "") or "",
            "transportista_nombre": (d.empresa if d is not None else "") or "", "ruta_id": r.id}


def propuesta(order, pg=None):
    """Lo que la pre-guía propone (lo ya revisado manda)."""
    pg = pg or (order.preguia or {})
    ya = dict(pg.get("guia") or {})
    muestra = es_muestra(order)
    tr = _transporte(order)
    base = {
        "tipo_operacion": "13" if muestra else "01",
        "serie": SERIE_INTERNA if (order.modalidad_entrega or "").upper() == "RECOJO" else "T001",
        "motivo": pg.get("motivo") or ("Muestra" if muestra else "Venta"),
        # V387: solo transporte público o privado (la guía interna del recojo va como público, como la deja la encargada)
        "transporte": "publico" if (order.modalidad_entrega or "").upper() == "RECOJO" else (tr.get("modalidad") or "privado"),
        "fecha_traslado": pg.get("fecha_guia") or (order.fecha_compromiso.isoformat() if order.fecha_compromiso else ""),
        "oc": pg.get("sap_oc") or order.oc_numero or "",  # V334: la OC de la OV en SAP (Referencia Serie / N.°)
        "cliente": order.customer.nombre if order.customer else "",
        "placa": tr.get("placa", ""), "marca": tr.get("marca", ""), "conductor_nombre": tr.get("conductor_nombre", ""),
        "licencia": tr.get("licencia", ""), "transportista_nombre": tr.get("transportista_nombre", ""),
        "numero": "",
    }
    # V335: «si no se escribe, envía vacío»: lo que Distribución ya guardó manda, también si lo dejó vacío (placa,
    # conductor…); antes un campo vacío volvía a tomar el dato de la ruta
    base.update({k: v for k, v in ya.items() if v is not None})
    base["serie"] = SERIES_ALIAS.get(base["serie"], base["serie"])
    if base.get("transporte") not in TRANSPORTES:  # V387: lo guardado como «sin transporte» pasa a público
        base["transporte"] = "publico"
    if base["transporte"] == "publico":  # V403: «deben salir las casillas pero en blanco» (no las de nuestras rutas)
        for k in CAMPOS_VEHICULO:
            if k not in ya:
                base[k] = ""
    if base["tipo_operacion"] in SERIES_POR_TIPO and base["serie"] not in SERIES_POR_TIPO[base["tipo_operacion"]]:
        base["serie"] = SERIES_POR_TIPO[base["tipo_operacion"]][0]
    if base["tipo_operacion"] in MOTIVO_POR_TIPO and not ya.get("motivo"):
        base["motivo"] = MOTIVO_POR_TIPO[base["tipo_operacion"]]
    base["motivo_codigo"] = ya.get("motivo_codigo") or MOTIVO_CODIGO_POR_TIPO.get(base["tipo_operacion"], "")
    # V335: «solo debe haber una casilla de motivo de traslado (select)»: el texto del motivo sale del código elegido
    if base["motivo_codigo"] in MOTIVOS_TRASLADO:
        base["motivo"] = {"04": "Traslado entre establecimientos de la misma empresa"}.get(
            base["motivo_codigo"], MOTIVOS_TRASLADO[base["motivo_codigo"]])
    base["tipo_documento"] = ya.get("tipo_documento") or "09"
    # V387: «en motivo de traslado / otros siempre debe ir escrito VENTA, pero que se pueda modificar» (si lo vaciaron, vacío)
    base["motivo_otros"] = ya["motivo_otros"] if "motivo_otros" in ya else "VENTA"
    # V387: «Peso neto / carga total KG — falta»: la suma en kg de lo preparado (se puede corregir)
    base["peso"] = ya["peso"] if "peso" in ya else _peso_total(pg)
    base["peso_um"] = "KGM"
    # V333: «FEX GR fecha entrega: también falta como campo»: por defecto la fecha de despacho de la OV
    # «son iguales, pero por si acaso en campos distintos»: por defecto, la misma fecha del inicio del traslado
    base["fecha_entrega"] = ya.get("fecha_entrega") or base.get("fecha_traslado") or (
        order.fecha_compromiso.isoformat() if order.fecha_compromiso else "")
    base["indicador"] = base.get("transporte") == "publico"  # «esto cuando es público es un indicador; si no, no»
    return base


def almacenes_salida():
    """V387: almacenes habilitados para elegir de dónde sale la guía (por defecto, el de la OV en SAP)."""
    from sqlalchemy import select as _sel
    from ..models import Warehouse
    return list(db().execute(_sel(Warehouse).where(Warehouse.habilitado.is_(True))
                             .order_by(Warehouse.prioridad, Warehouse.code)).scalars())


def _peso_total(pg):
    from ..models import Product
    tot = 0.0
    for it in (pg or {}).get("items") or []:
        q = it.get("preparado") or 0
        p = db().get(Product, it.get("codigo")) if it.get("codigo") else None
        if not q or p is None:
            continue
        tot += q if (p.um or "").upper().startswith("K") else q * (p.peso_kg or 0)
    return f"{round(tot, 2):g}" if tot else ""


CAMPOS = ("tipo_operacion", "serie", "motivo", "transporte", "fecha_traslado", "oc", "cliente", "placa", "marca",
          "conductor_nombre", "licencia", "transportista_nombre", "comentario",  # V329: comentario editable
          "motivo_codigo", "tipo_documento", "motivo_otros", "fecha_entrega",  # V332, V333
          "numero", "peso", "almacen",  # V387: Nro SUNAT de la guía interna, peso neto y almacén de salida
          "docnum")  # V391: número de documento de SAP de la guía interna (solo si la encargada lo cambió)


def guardar(pg, form):
    """Lo que Distribución revisa en la pre-guía (formulario de revisión)."""
    g = dict(pg.get("guia") or {})
    for k in CAMPOS:
        if k in form:
            g[k] = (form.get(k) or "").strip()[:250 if k == "comentario" else 160]
    if g.get("serie"):
        g["serie"] = SERIES_ALIAS.get(g["serie"], g["serie"])
    if g.get("transporte") and g["transporte"] not in TRANSPORTES:
        raise BusinessError("Transporte: solo público o privado.")
    if "docnum" in form:  # V391: el número propuesto no se guarda; solo si lo cambiaron (si no, lo pone SAP)
        if (form.get("docnum") or "").strip() == (form.get("docnum_sugerido") or "").strip():
            g["docnum"] = ""
        elif g.get("docnum") and not g["docnum"].isdigit():
            raise BusinessError("El número de documento de la guía interna debe ser solo números.")
    if g.get("numero") and not g["numero"].isdigit():
        raise BusinessError("El Nro SUNAT de la guía interna debe ser solo números.")
    if g.get("peso"):
        try:
            float(g["peso"])
        except ValueError:
            raise BusinessError("Peso neto / carga total: escriba solo el número de kg.") from None
    if g.get("serie") and g["serie"] not in SERIES:
        raise BusinessError("Serie de guía no válida.")
    if g.get("tipo_operacion") and g["tipo_operacion"] not in TIPOS_OPERACION:
        raise BusinessError("Tipo de operación no válido (01 venta, 11 transferencia entre almacenes, 13 muestra).")
    if g.get("motivo_codigo") and g["motivo_codigo"] not in MOTIVOS_TRASLADO:
        raise BusinessError("Motivo de traslado no válido (01 venta, 13 muestra, 04 entre almacenes).")
    if g.get("tipo_documento") and g["tipo_documento"] not in TIPOS_DOCUMENTO:
        raise BusinessError("Tipo de documento no válido (09 guía de remisión remitente, 07 nota de crédito).")
    tipo, serie = g.get("tipo_operacion") or "", g.get("serie") or ""
    if tipo in MOTIVO_CODIGO_POR_TIPO and "motivo_codigo" not in form:
        g["motivo_codigo"] = MOTIVO_CODIGO_POR_TIPO[tipo]
    if tipo == "11":  # V346 (QA): «11 … su motivo de traslado 04»
        g["motivo_codigo"] = "04"
    if tipo in SERIES_POR_TIPO and serie and serie not in SERIES_POR_TIPO[tipo]:
        raise BusinessError(f"El tipo de operación {tipo} ({TIPOS_OPERACION[tipo]}) solo va con la serie "
                            + " o ".join(SERIES_POR_TIPO[tipo]) + f", no con {serie}.")
    if tipo in MOTIVO_POR_TIPO and not (form.get("motivo") or "").strip():
        g["motivo"] = MOTIVO_POR_TIPO[tipo]
    pg["guia"] = g
    return pg


class _G:
    """Adaptador para reutilizar los campos de la guía de remisión de la localización (guias_sunat, V48)."""
    def __init__(self, d):
        from datetime import date
        # V403: placa, marca, conductor y licencia: con transporte público vienen en blanco (no las de nuestras rutas);
        # lo que se escriba sí se envía; las casillas vacías no se envían
        self.placa = d.get("placa") or ""
        self.motivo = d.get("motivo") or ""
        try:
            self.fecha_traslado = date.fromisoformat(d.get("fecha_traslado")) if d.get("fecha_traslado") else None
        except ValueError:
            self.fecha_traslado = None
        self.transporte = {"modalidad": d.get("transporte") or "",
                           "conductor_nombre": d.get("conductor_nombre") or "",
                           "licencia": d.get("licencia") or "",
                           "marca": d.get("marca") or "",
                           "transportista_nombre": d.get("transportista_nombre") or "",
                           "motivo_codigo": d.get("motivo_codigo") or "",  # V330/V332
                           "peso_um": "KGM",  # V332: la UM del peso bruto siempre es KGM
                           "peso_bruto": d.get("peso") or ""}  # V387: «Peso neto / carga total KG»
        # V339: «cuando es transporte privado va todo (el transportista somos nosotros, fijo); cuando es público no se
        # rellena nada de ello»
        if (d.get("transporte") or "") == "privado":
            from .core import param as _p
            t = _p("guia_transportista_propio", {}) or {}
            self.transporte.update({"transportista_codigo": t.get("codigo", ""), "transportista_nombre": t.get("nombre", ""),
                                    "transportista_ruc": t.get("ruc", ""), "transportista_direccion": t.get("direccion", "")})
        else:
            for k in ("transportista_nombre", "transportista_ruc", "transportista_direccion", "transportista_codigo"):
                self.transporte[k] = ""
        self.motivo_otros = d.get("motivo_otros") or ""
        try:
            self.fecha_entrega = date.fromisoformat(d.get("fecha_entrega")) if d.get("fecha_entrega") else None
        except ValueError:
            self.fecha_entrega = None


def campos_sap(sl, order, pg):
    """Campos de la entrega en SAP: serie, campos de la localización (tipo de operación y los que la asistente deja en
    sus entregas de esa serie) y los de la guía de remisión (transporte, conductor, placa, motivo, fecha)."""
    from .guias_sunat import _metas_entrega, campos_de_entregas, campos_guia_remision
    d = propuesta(order, pg)
    if d["tipo_operacion"] == "13":
        raise BusinessError("Guía de muestra: sus campos en SAP aún no están definidos; regístrela en SAP como hoy "
                            "(pendiente de definir con el usuario).")
    cab, lin = {}, {}
    udf = campos_de_entregas(sl, d["serie"])
    cab.update(udf.get("cabecera", {}))
    lin.update(udf.get("lineas", {}))
    if udf.get("series"):
        cab["Series"] = udf["series"]
    cab.update(campos_guia_remision(_G(d), _metas_entrega(sl)))
    if d.get("tipo_documento"):  # V332: «Finanzas → tipo de documento»: 09 guía de remisión remitente / 07 nota de crédito
        cab["Indicator"] = d["tipo_documento"]
    # V330: el tipo de operación elegido manda sobre el que se copió de las últimas entregas (mismo formato que en SAP)
    for k in list(cab):
        if re.search(r"TIPOOPER", k, re.I) and d.get("tipo_operacion"):
            v0 = cab[k]
            cab[k] = int(d["tipo_operacion"]) if isinstance(v0, int) else (
                d["tipo_operacion"] if len(str(v0)) == 2 else str(int(d["tipo_operacion"])))
    # la fecha de contabilización y del documento las pone SAP; la de inicio del traslado va en el campo de la guía
    if d.get("oc"):
        cab["NumAtCard"] = d["oc"][:100]  # referencia del cliente (la OC) en SAP
    if d["serie"] == SERIE_INTERNA:
        cab["FolioPrefixString"] = SERIE_INTERNA
        cab["FolioNumber"] = int(d.get("numero") or 0) or proximo_interna(sl)
        if str(d.get("docnum") or "").isdigit():  # V391: la encargada cambió el número de documento
            cab["DocNum"] = int(d["docnum"])
    return cab, lin, d


def ultimo_interna_sap(sl):
    """V387: «busca la última guía interna emitida para tener el número que sigue»: el mayor Nro SUNAT de las entregas de
    SAP con la serie 0001 (solo lectura). None si no se pudo leer."""
    return (leer_interna_sap(sl) or {}).get("folio")


def leer_interna_sap(sl):
    """V391: «solo debes buscar las series de la última guía interna»: la última guía interna 0001 de SAP (la de mayor Nro
    SUNAT; solo lectura): su Nro SUNAT y su número de documento. Se proponen los dos + 1 para que la encargada los valide
    o cambie. {"folio": int|None, "docnum": int|None}; {} si no se pudo leer."""
    if sl is None:
        return {}
    try:
        docs = sl.get_all("DeliveryNotes", {"$filter": f"FolioPrefixString eq '{SERIE_INTERNA}'",
                                            "$select": "DocEntry,DocNum,FolioNumber", "$orderby": "FolioNumber desc",
                                            "$top": "1"})
    except Exception:  # noqa: BLE001  (sin lectura: se usa el contador del módulo)
        return {}
    docs = [x for x in docs[:5] if isinstance(x, dict) and str(x.get("FolioNumber") or "").isdigit()]
    if not docs:
        return {"folio": None, "docnum": None}
    ult = max(docs, key=lambda x: int(x["FolioNumber"]))
    return {"folio": int(ult["FolioNumber"]),
            "docnum": int(ult["DocNum"]) if str(ult.get("DocNum") or "").isdigit() else None}


_CACHE_INTERNA = {"ts": 0.0, "dato": None}


def sugerencias_interna(leer_sap=True):
    """V399: con una lectura reciente de SAP (menos de 60 s) no se vuelve a consultar: abrir la pre-guía no espera a SAP
    cada vez."""
    import time
    if leer_sap and _CACHE_INTERNA["dato"] and time.time() - _CACHE_INTERNA["ts"] < 60:
        return dict(_CACHE_INTERNA["dato"])
    out = _sugerencias_interna(leer_sap)
    if leer_sap and not out.get("error"):
        _CACHE_INTERNA.update(ts=time.time(), dato=dict(out))
    return out


def _sugerencias_interna(leer_sap=True):
    """V399: los dos números que siguen a la última guía interna 0001 de SAP (documento y Nro SUNAT), para la pre-guía y
    la vista de SAP (antes solo la vista de SAP los leía; la pre-guía salía vacía). Solo lectura.
    {"numero": int|None, "docnum": int|None, "error": str}"""
    from .sap_sl import ServiceLayer, configured
    out = {"numero": None, "docnum": None, "error": ""}
    sl = None
    try:
        leido = {}
        if leer_sap and configured():
            sl = ServiceLayer()
            sl.login()
            leido = leer_interna_sap(sl)
            if not leido.get("folio"):
                out["error"] = "SAP no devolvió guías internas con Nro SUNAT 0001."
        elif leer_sap:
            out["error"] = "La conexión con SAP no está configurada."
        out["numero"] = proximo_interna(None, leido)
        out["docnum"] = (leido["docnum"] + 1) if leido.get("docnum") else None
    except BusinessError as e:
        out["error"] = out["error"] or str(e)
    except Exception as e:  # noqa: BLE001  (SAP no responde: se dice por qué)
        out["error"] = f"SAP no respondió ({str(e)[:100]})."
        try:
            out["numero"] = proximo_interna(None, {})
        except BusinessError:
            pass
    finally:
        if sl is not None:
            try:
                sl.logout()
            except Exception:  # noqa: BLE001
                pass
    return out


def proximo_interna(sl=None, leido=None):
    """El siguiente Nro SUNAT de la guía interna: el mayor entre lo último de SAP y el contador del módulo, + 1."""
    ult = param("guia_interna_ultimo", None)
    sap = (leido or {}).get("folio") if leido is not None else ultimo_interna_sap(sl)
    cands = [int(x) for x in (ult, sap) if x not in (None, "")]
    if not cands:
        raise BusinessError("No se pudo saber el último Nro SUNAT de la guía interna 0001 (ni de SAP ni del módulo): "
                            "escríbalo en la guía.")
    return max(cands) + 1


def confirmar_interna(numero, user=None):
    """Tras crear la guía en SAP: el contador de la serie 0001 avanza (V399: y se olvida la lectura guardada de SAP) (no se gastan números si SAP rechaza)."""
    _CACHE_INTERNA.update(ts=0.0, dato=None)
    ult = param("guia_interna_ultimo", None)
    if numero and (ult in (None, "") or int(numero) > int(ult)):
        set_param("guia_interna_ultimo", int(numero), user)
        audit(user, "GUIA_INTERNA_NUMERO", "Param", "guia_interna_ultimo", {"numero": int(numero)})
