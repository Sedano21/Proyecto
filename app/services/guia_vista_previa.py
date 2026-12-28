"""V295 (21-dic-2026): «me puedes generar una vista como si estuviera generando una guía desde el módulo para el SAP,
para poder revisarlo sin necesidad de mandarlo a SAP, porque puedo hacerlo mal».

Arma lo MISMO que se enviaría a SAP al validar la pre-guía (sap_sl.delivery_body + guia_datos.propuesta), lo muestra
como la guía y como la lista de datos para SAP, y avisa lo que haría que SAP la rechace. No escribe nada en SAP. Si la
conexión está configurada, lee de SAP (solo lectura) los campos de la localización que se agregarían."""
from ..db import db
from ..models import Product
from . import guia_datos as gd
from .core import BusinessError, param

NOMBRES_UDF = {"Series": "Serie (código interno de SAP)", "NumAtCard": "N.° de referencia del cliente (OC)",
               "FolioPrefixString": "Serie del folio", "FolioNumber": "N.° del folio"}


def armar(o, leer_sap=True):
    from . import lote_por_liquidar as lpl
    from .sap_sl import configured, delivery_body, write_enabled
    pg = o.preguia or {}
    buscada = ""
    if (not o.sap_docentry or "sap_oc" not in pg) and configured():  # V329: «en SAP sí está la OV»: se busca por su número y cliente (lectura)
        from .sap_sl import ServiceLayer, docnum_de, ubicar_ov
        try:
            sl = ServiceLayer()
            sl.login()
            try:
                pg = dict(pg)
                ubicar_ov(o, pg, sl)
            finally:
                sl.logout()
            buscada = "encontrada" if o.sap_docentry else f"no se encontró la OV {docnum_de(o) or o.numero} en SAP"
        except Exception as e:  # noqa: BLE001  (SAP no responde: solo se avisa)
            buscada = f"no se pudo consultar SAP ({str(e)[:120]})"
    errores, avisos = [], []
    try:
        body, lines = delivery_body(o, pg)
    except BusinessError as e:  # V346: una línea que en SAP está cerrada se avisa, sin romper la vista
        errores.append(str(e))
        body, lines = {"CardCode": (o.customer.codigo_sap if o.customer else "") or "", "Comments": "", "DocumentLines": []}, []
    d = gd.propuesta(o, pg)
    if not o.sap_docentry:
        errores.append("La OV aún no está registrada en SAP: SAP no puede crear la guía (se basa en la OV de SAP)."
                       + (f" Búsqueda por su número: {buscada}." if buscada else ""))
    if not (o.customer and o.customer.codigo_sap):
        errores.append("El cliente no tiene código de SAP.")
    if not lines:
        errores.append("La pre-guía no tiene cantidades preparadas.")
    if not pg.get("fecha_guia"):
        errores.append("Falta la fecha de la guía.")
    bloqueo = lpl.bloquea_guia(o)
    if bloqueo:
        errores.append(bloqueo)
    if d["tipo_operacion"] == "13":
        errores.append("Guía de muestra: sus campos en SAP aún no están definidos (se registra en SAP como hoy).")
    if d["serie"] == gd.SERIE_INTERNA:
        # V387: «ella busca con un query el Nro SUNAT que sigue»: se lee de SAP la última guía interna y se propone la
        # siguiente (serie y número), para que la encargada la verifique o corrija antes de enviar
        sl2 = None
        try:
            if leer_sap and configured():
                from .sap_sl import ServiceLayer
                sl2 = ServiceLayer()
                sl2.login()
            leido = gd.leer_interna_sap(sl2)
            if not d.get("numero"):
                d["numero_sugerido"] = gd.proximo_interna(sl2, leido)
            if leido.get("docnum"):  # V391: el número de documento de SAP que sigue en la serie de la guía interna
                d["docnum_sugerido"] = leido["docnum"] + 1
        except BusinessError as e:
            errores.append(str(e))
        except Exception as e:  # noqa: BLE001  (SAP no responde: se usa el contador del módulo)
            try:
                if not d.get("numero"):
                    d["numero_sugerido"] = gd.proximo_interna(None)
            except BusinessError:
                errores.append(f"No se pudo leer de SAP el último Nro SUNAT de la guía interna ({str(e)[:80]}): escríbalo.")
        finally:
            if sl2 is not None:
                try:
                    sl2.logout()
                except Exception:  # noqa: BLE001
                    pass
    if d["serie"] != gd.SERIE_INTERNA and d.get("transporte") == "privado" and not (d.get("placa") and d.get("conductor_nombre")):
        avisos.append("Transporte privado sin placa o sin conductor: revise la ruta del día.")
    # V339: con transporte público no se envía nada del transportista (ya no se avisa)
    filas = []
    prep = {x["codigo"]: x for x in pg.get("items") or []}
    pos_linea = {}
    pos = 0
    for l in o.lines:
        if not l.activa or l.cantidad <= 0:
            continue
        pos_linea[pos] = l
        pos += 1
    for dl in lines:
        l = pos_linea.get(dl["BaseLine"])
        x = prep.get(l.product_code) if l is not None else None
        p = db().get(Product, l.product_code) if l is not None else None
        lotes = [{"lote": b.get("lote"), "cantidad": b.get("cantidad"), "fp": b.get("fp"), "fv": b.get("fv")}
                 for b in (x or {}).get("lotes") or [] if b.get("lote")]
        suma = round(sum(float(b["cantidad"] or 0) for b in lotes), 3)
        if not lotes:
            avisos.append(f"{l.product_code}: sin lote. Si el producto se maneja por lotes en SAP, la rechazará.")
        elif abs(suma - float(dl["Quantity"])) > 1e-6:
            errores.append(f"{l.product_code}: la suma de los lotes ({suma:g}) no es igual a la cantidad ({dl['Quantity']:g}).")
        pend = (l.cantidad or 0) - (l.despachado or 0)
        if dl["Quantity"] > pend + 1e-6:
            errores.append(f"{l.product_code}: se despacharían {dl['Quantity']:g} y en la OV solo quedan {pend:g}.")
        filas.append({"linea_ov": dl["BaseLine"] + 1, "codigo": l.product_code if l is not None else "",
                      "descripcion": (p.descripcion if p is not None else "") or "", "um": (p.um if p is not None else "") or "",
                      "cantidad": dl["Quantity"], "lotes": lotes})
    udf, udf_nota = {}, ""
    if leer_sap and configured() and o.sap_docentry and d["tipo_operacion"] != "13":
        try:  # solo lectura: qué campos de la localización se agregarían
            from .sap_sl import ServiceLayer
            sl = ServiceLayer()
            sl.login()
            try:
                cab, _lin, _ = gd.campos_sap(sl, o, pg)
            finally:
                sl.logout()
            udf = {k: v for k, v in cab.items() if v not in (None, "")}
            from .guias_sunat import ULTIMA_LECTURA_METAS as _um
            if _um.get("error"):
                udf_nota = f"No se pudo leer de SAP la lista de campos de la guía (UserFieldsMD de ODLN): {_um['error']}"
            elif not _um.get("n"):
                udf_nota = "SAP no devolvió ningún campo de usuario de la guía (UserFieldsMD de ODLN)."
            else:
                udf_nota = (f"SAP tiene {_um['n']} campos de usuario en la guía: " + "; ".join(_um.get("campos") or [])
                            )[:2000]
        except BusinessError as e:
            udf_nota = f"No se pudieron leer de SAP los campos de la localización: {e}"
        except Exception as e:  # noqa: BLE001 - la vista previa no debe caerse si SAP no responde
            udf_nota = f"SAP no respondió al leer los campos de la localización ({type(e).__name__})."
    else:
        udf_nota = ("Los campos de la localización (tipo de operación, motivo, transporte…) se leen de SAP al enviar."
                    if not configured() else "")
    escritura = write_enabled()
    if escritura:
        avisos.append("Hoy la escritura en SAP está desactivada: al validar, la guía quedaría pendiente de registrar en SAP. "
                      f"({escritura})")
    datos = [("Cliente (código SAP)", body.get("CardCode") or "—"),
             ("Cliente", d.get("cliente") or "—"),
             ("OV en SAP (base de la guía)", o.sap_docnum or "— (no está en SAP)"),
             ("Fecha del documento y contabilización (hoy)", body.get("DocDate") or "—"),
             ("Inicio del traslado", d.get("fecha_traslado") or "—"),
             ("Fecha de entrega", d.get("fecha_entrega") or "—"),
             ("Serie", f"{d['serie']} · {gd.SERIES.get(d['serie'], '')}"),
             ("Número", d.get("numero") or ("lo pone SAP" if d["serie"] != gd.SERIE_INTERNA else "siguiente del módulo")),
             ("Tipo de operación", f"{d['tipo_operacion']} · {gd.TIPOS_OPERACION.get(d['tipo_operacion'], '')}"),
             ("Motivo del traslado", d.get("motivo") or "—"),
             ("Transporte", {"privado": "Privado (flota propia)", "publico": "Público (transportista externo)"}.get(
                 d.get("transporte"), d.get("transporte") or "—")),
             ("Placa", d.get("placa") or "—"), ("Conductor", d.get("conductor_nombre") or "—"),
             ("Licencia", d.get("licencia") or "—")]
    if d.get("transporte") == "publico":
        datos.append(("Transportista", d.get("transportista_nombre") or "—"))
    datos += [("Orden de compra (OC)", d.get("oc") or "—"), ("Comentario", body.get("Comments") or "—")]
    return {"body": body, "datos": datos, "filas": filas, "errores": errores, "avisos": avisos, "udf": udf,
            "udf_nombres": NOMBRES_UDF, "udf_nota": udf_nota, "gd": d, "ok": not errores}
