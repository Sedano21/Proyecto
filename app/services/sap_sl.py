"""Conexión con SAP Business One mediante el Service Layer (ronda del 26-oct-2026).

El conector trae de SAP las órdenes de venta abiertas, los clientes, los artículos, las entregas (guías) y, con consultas
SQL guardadas en el Service Layer, el stock por lote y las liquidaciones de producción. Escritura en SAP (solo en las
bases de «sap_escritura_empresas»): las cotizaciones y, desde V10, las OV registradas en el módulo (crear, actualizar,
cancelar; ver push_order).

Los datos traídos se convierten al mismo formato de las exportaciones de SAP y pasan por el mismo flujo de las cargas:
validación, revisión y autorización (o autorización automática para los tipos configurados en `sap_autoconfirmar`),
con su auditoría y la conciliación de la marcha blanca.

Configuración en el servidor (variables de entorno; nunca en la base ni en el repositorio):
  SAP_SL_URL       https://servidor-sap:50000/b1s/v1   (o /b1s/v2)
  SAP_SL_COMPANY   base de datos de la empresa en SAP (CompanyDB)
  SAP_SL_USER      usuario de integración de SAP B1 (lectura; escribe OV y cotizaciones solo en bases autorizadas)
  SAP_SL_PASSWORD  su contraseña
  SAP_SL_CA        ruta del certificado de la CA del servidor SAP (si usa un certificado propio); SAP_SL_VERIFY=0 lo
                   desactiva (solo para pruebas internas)
  SAP_SYNC_USER    usuario del módulo con cuyo perfil se crean las cargas automáticas
  SAP_SYNC_MIN     minutos entre sincronizaciones automáticas (0 o vacío: solo manual)
Consultas SQL guardadas (SQLQueries del Service Layer) para lo que no tiene una entidad estándar:
  parámetro sap_consultas = {"STOCK": "<código de la consulta>", "LIQUIDACION": "<código>"} con columnas nombradas como
  en la exportación (Número de artículo, Lote, Almacén, Cantidad, Fecha de vencimiento…).
"""
import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from http.cookiejar import CookieJar

from .core import BusinessError, audit, param

TIPOS_SAP = {"OV": "Órdenes de venta abiertas", "CLIENTES": "Clientes", "PRODUCTOS": "Artículos",
             "DESPACHOS": "Entregas (guías)", "STOCK": "Stock por lote", "LIQUIDACION": "Liquidaciones de producción",
             "BOM": "Listas de materiales (recetas)"}
# V29: lecturas de SAP que no son cargas: facturas y notas de crédito, órdenes de fabricación ligadas a OV, órdenes de
# venta y de servicio del periodo (demanda) y balance de peso de las órdenes de fabricación
EXTRAS = {"FACTURAS": "Facturas y notas de crédito", "SERVICIOS": "Órdenes de fabricación ligadas a OV",
          "ORDENES": "Órdenes (abiertas y cerradas), guías y consumos desde julio", "BALANCE_OF": "Balance de peso de órdenes de fabricación",
          "RESERVAS": "Facturas de reserva sin entrega", "ACTUALIZAR": "Actualización con SAP (lo que cambió)"}
MAX_PAGINAS = 400


def _base_url(u):
    """V8 (S01): se acepta la dirección del servidor (https://servidor:50000/) y se completa la ruta del Service Layer."""
    u = (u or "").strip().rstrip("/")
    if u and "/b1s/" not in u + "/":
        u += "/b1s/v1"
    return u


def config():
    return {"url": _base_url(os.environ.get("SAP_SL_URL", "")), "company": os.environ.get("SAP_SL_COMPANY", "").strip(),
            "user": os.environ.get("SAP_SL_USER", "").strip(), "password": os.environ.get("SAP_SL_PASSWORD", ""),
            "ca": os.environ.get("SAP_SL_CA", "").strip(), "verify": os.environ.get("SAP_SL_VERIFY", "1") != "0",
            "huella": _huella(os.environ.get("SAP_SL_HUELLA", "")),
            "timeout": float(os.environ.get("SAP_SL_TIMEOUT", "60") or 60)}


def _huella(v):
    """SHA-256 del certificado del Service Layer (se aceptan «AB:CD:…», con o sin «sha256 Fingerprint=»)."""
    v = (v or "").strip().split("=")[-1].replace(":", "").replace(" ", "").lower()
    return v if len(v) == 64 and all(c in "0123456789abcdef" for c in v) else ""


def _opener_con_huella(huella):
    """08-nov-2026: el certificado propio del Service Layer suele estar vencido o emitido a otro nombre. En lugar de
    desactivar la verificación (SAP_SL_VERIFY=0), se FIJA el certificado: la conexión solo se acepta si el certificado
    presentado es exactamente ese (huella SHA-256), aunque esté vencido o el nombre no coincida."""
    import hashlib
    import http.client

    class _Conn(http.client.HTTPSConnection):
        def connect(self):
            super().connect()
            der = self.sock.getpeercert(binary_form=True) or b""
            if hashlib.sha256(der).hexdigest() != huella:
                self.sock.close()
                raise ssl.SSLError("El certificado de SAP no coincide con SAP_SL_HUELLA (¿cambió el certificado o no es el servidor SAP?)")

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # la validez la da la huella fijada (comprobada en cada conexión)

    class _Handler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(_Conn, req, context=ctx)

    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()), _Handler())


def configured():
    c = config()
    return bool(c["url"] and c["company"] and c["user"] and c["password"])


def explicar_error(msg):
    """V62: agrega qué revisar a los errores conocidos del Service Layer (el texto de SAP se conserva)."""
    m = msg or ""
    if "-5027" in m or "switch company" in m.lower():
        return (m + " · SAP no pudo abrir la empresa: el problema está en el servidor SAP (servidor de licencias, base "
                "de datos de la empresa o sesiones del Service Layer), no en el módulo. Lo registrado queda en cola y "
                "se envía solo al volver; si continúa, avise al soporte de SAP.")
    return m


class SapConnectionError(BusinessError):
    """SAP no responde (túnel o red caídos): lo pendiente queda en cola y se reintenta; no es un rechazo de SAP."""


class ServiceLayer:
    """Cliente mínimo del Service Layer (OData). opener: para pruebas, función (request, timeout) → respuesta."""

    def __init__(self, cfg=None, opener=None):
        self.cfg = cfg or config()
        if not (self.cfg["url"] and self.cfg["company"] and self.cfg["user"] and self.cfg["password"]):
            raise BusinessError("La conexión con SAP no está configurada en el servidor (SAP_SL_URL, SAP_SL_COMPANY, "
                                "SAP_SL_USER, SAP_SL_PASSWORD).")
        self._opener = opener
        self._manual_cookie = opener is not None  # con el opener propio, la sesión la lleva el CookieJar (incluye ROUTEID)
        if opener is not None:
            self._open = opener
        elif self.cfg.get("huella"):
            od = _opener_con_huella(self.cfg["huella"])
            self._open = lambda req, timeout: od.open(req, timeout=timeout)
        else:
            ctx = ssl.create_default_context(cafile=self.cfg["ca"] or None)
            if not self.cfg["verify"]:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            od = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()),
                                             urllib.request.HTTPSHandler(context=ctx))
            self._open = lambda req, timeout: od.open(req, timeout=timeout)
        self.session = None

    def _req(self, method, path, body=None, headers=None):
        if self._opener is None:  # conexión real (las pruebas inyectan su propio «opener»)
            from .simulacion import bloqueo_externo
            motivo = bloqueo_externo()
            if motivo:
                raise SapConnectionError(motivo)
        url = path if path.startswith("http") else f"{self.cfg['url']}/{path.lstrip('/')}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers=dict({"Content-Type": "application/json", "Accept": "application/json"},
                                                  **(headers or {})))
        if self.session and self._manual_cookie:
            req.add_header("Cookie", f"B1SESSION={self.session}")
        try:
            with self._open(req, self.cfg["timeout"]) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read().decode()).get("error", {}).get("message", {})
                msg = msg.get("value") if isinstance(msg, dict) else msg
            except Exception:  # noqa: BLE001
                msg = str(e)
            # V62: sesión vencida (se reutiliza entre revisiones): se vuelve a ingresar una vez y se repite la llamada
            if e.code == 401 and self.session and not getattr(self, "_reintento", False) and \
                    path not in ("Login", "Logout"):
                self._reintento = True
                try:
                    self.session = None
                    self.login()
                    return self._req(method, path, body, headers)
                finally:
                    self._reintento = False
            raise BusinessError(explicar_error(f"SAP respondió {e.code}: {msg}"))
        except (urllib.error.URLError, OSError) as e:
            raise SapConnectionError(f"No se pudo conectar con SAP: {e}")
        return json.loads(raw.decode() or "{}") if raw else {}

    def descargar(self, path):
        """V282: bytes de un archivo de SAP (p. ej. el PDF adjunto a una guía: Attachments2(n)/$value). Solo lectura."""
        if self._opener is None:
            from .simulacion import bloqueo_externo
            motivo = bloqueo_externo()
            if motivo:
                raise SapConnectionError(motivo)
        url = path if path.startswith("http") else f"{self.cfg['url']}/{path.lstrip('/')}"
        req = urllib.request.Request(url, method="GET", headers={"Accept": "*/*"})
        if self.session and self._manual_cookie:
            req.add_header("Cookie", f"B1SESSION={self.session}")
        try:
            with self._open(req, self.cfg["timeout"]) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            raise BusinessError(f"SAP no entregó el archivo ({e.code}).")
        except (urllib.error.URLError, OSError) as e:
            raise SapConnectionError(f"No se pudo conectar con SAP: {e}")

    def login(self, intentos=None, espera=None):
        """V65 (20-nov-2026): en la base productiva el primer ingreso suele fallar con «Switch company error: -5027» y el
        segundo entra bien (probado a mano). Se reintenta solo ese error, unas veces y con una pausa corta; cualquier otro
        error (clave, usuario, licencia) se informa de inmediato."""
        import time
        try:
            intentos = int(intentos if intentos is not None else (param("sap_login_reintentos", 3) or 1))
            espera = float(espera if espera is not None else (param("sap_login_espera_seg", 2) or 0))
        except Exception:  # sin base de datos (herramientas sueltas): valores por defecto
            intentos, espera = intentos or 3, 2.0 if espera is None else espera
        for n in range(1, max(intentos, 1) + 1):
            try:
                r = self._req("POST", "Login", {"CompanyDB": self.cfg["company"], "UserName": self.cfg["user"],
                                                 "Password": self.cfg["password"]})
                break
            except BusinessError as e:
                if "-5027" not in str(e) or n >= intentos:
                    raise
                time.sleep(espera)
        self.session = r.get("SessionId")
        if not self.session:
            raise BusinessError("SAP no devolvió la sesión (revise la empresa, el usuario y la contraseña).")
        return r

    def logout(self):
        if self.session:
            try:
                self._req("POST", "Logout")
            finally:
                self.session = None

    def get_all(self, path, params=None):
        """GET con paginación (odata.nextLink / @odata.nextLink)."""
        q = ("?" + urllib.parse.urlencode(params, safe="$,'() ")) if params else ""
        url, out = path + q, []
        for _ in range(MAX_PAGINAS):
            r = self._req("GET", url, headers={"Prefer": "odata.maxpagesize=500"})
            out += r.get("value", [])
            nxt = r.get("odata.nextLink") or r.get("@odata.nextLink")
            if not nxt:
                return out
            url = nxt  # relativo a la raíz del Service Layer (p. ej. «Orders?$skip=500»)
        raise BusinessError("La consulta a SAP devolvió demasiadas páginas.")

    def sql_query(self, code):
        """Consulta SQL guardada en el Service Layer (SQLQueries('código')/List)."""
        return self.get_all(f"SQLQueries('{code}')/List")

    def __enter__(self):
        self.login()
        return self

    def __exit__(self, *a):
        self.logout()
        return False


# ------------------------------------------------------------------ conversión a los formatos de exportación
def _d(v):
    if not v:
        return None
    return date.fromisoformat(str(v)[:10])


def _bp_index(sl, codes):
    """RUC, dirección y grupo de los socios de negocio citados."""
    out = {}
    codes = sorted({c for c in codes if c})
    for i in range(0, len(codes), 20):
        filtro = " or ".join(f"CardCode eq '{c}'" for c in codes[i:i + 20])
        for bp in sl.get_all("BusinessPartners", {"$select": "CardCode,CardName,FederalTaxID,GroupCode,Address,City,County",
                                                  "$filter": filtro}):
            out[bp["CardCode"]] = bp
    return out


def rows_ov(sl):
    vend = {x["SalesEmployeeCode"]: x.get("SalesEmployeeName", "") for x in sl.get_all("SalesPersons")}
    campos = ("DocNum,DocDate,DocDueDate,CardCode,CardName,Comments,SalesPersonCode,Address2,"
              "DocCurrency,PaymentGroupCode,DocType,Series,DocumentLines")
    try:  # V243 (autorizado por el usuario): también la hora en que Comercial creó la OV en SAP
        ords = sl.get_all("Orders", {"$filter": "DocumentStatus eq 'bost_Open'", "$select": campos + ",DocTime"})
    except SapConnectionError:
        raise
    except Exception:  # noqa: BLE001  si SAP no acepta el campo, la carga sigue como antes (sin la hora)
        import logging
        logging.getLogger("operaciones").warning("SAP no devolvió DocTime de las OV: se cargan sin la hora")
        ords = sl.get_all("Orders", {"$filter": "DocumentStatus eq 'bost_Open'", "$select": campos})
    bps = _bp_index(sl, [o.get("CardCode") for o in ords])
    from .sap_v29 import clase_de, nombre_serie  # V29: orden de venta u orden de servicio (por el código de la serie)
    series = {}
    filas = []
    for o in ords:
        if o.get("DocType") == "dDocument_Service":
            continue  # V33: las órdenes de servicio no se preparan ni se despachan desde el almacén (van en el historial)
        bp = bps.get(o.get("CardCode"), {})
        clase, serie = clase_de(o, series), nombre_serie(o, series)
        for ln in o.get("DocumentLines") or []:
            qty = float(ln.get("Quantity") or 0)
            if not ln.get("ItemCode") or qty <= 0:
                continue  # V89: líneas de texto o sin cantidad no son producto a despachar (antes frenaban toda la carga)
            filas.append({"Número de documento": o.get("DocNum"), "Estado": "Abierto", "Fecha de Emisión": _d(o.get("DocDate")),
                          "Fecha de Vencimiento": _d(o.get("DocDueDate")), "Vendedor": vend.get(o.get("SalesPersonCode"), ""),
                          "Ruc": _ruc_de(bp) or bp.get("FederalTaxID") or o.get("CardCode"),
                          "Código de cliente": o.get("CardCode"), "Nombre de cliente": o.get("CardName"),
                          "Dirección": o.get("Address2") or bp.get("Address") or "", "Distrito": bp.get("County") or "",
                          "Provincia": bp.get("City") or "", "Código de Producto": ln.get("ItemCode"),
                          "Descripción de Producto": ln.get("ItemDescription"), "Solicitado": qty,
                          "Entregado": qty - float(ln.get("RemainingOpenQuantity") or 0),
                          "Unidad de medida": ln.get("UoMCode") or ln.get("MeasureUnit") or "",
                          "P. Unitario SOLES": ln.get("Price"), "Moneda": o.get("DocCurrency") or "",
                          "Comentarios": o.get("Comments") or "", "TaxCode": ln.get("TaxCode") or "",
                          "Clase": clase, "Serie": serie, "Hora de creación": o.get("DocTime") or ""})
    # V7: las OV cerradas recientemente se traen solo para cerrar en el módulo las que SAP ya atendió (no se importan)
    desde = (date.today() - timedelta(days=7)).isoformat()
    for o in sl.get_all("Orders", {"$filter": f"DocumentStatus eq 'bost_Close' and UpdateDate ge '{desde}'",
                                   "$select": "DocNum,DocDueDate,CardCode,CardName,DocumentLines"}):
        for ln in (o.get("DocumentLines") or [])[:1]:
            filas.append({"Número de documento": o.get("DocNum"), "Estado": "Cerrado",
                          "Fecha de Vencimiento": _d(o.get("DocDueDate")), "Ruc": o.get("CardCode"),
                          "Nombre de cliente": o.get("CardName"), "Código de Producto": ln.get("ItemCode"),
                          "Solicitado": float(ln.get("Quantity") or 0)})
    return filas


def _doc_extranjero(bp):
    """V16: identificación del cliente del extranjero: su FederalTaxID (letras y números) o, si no tiene, su código."""
    import re
    v = re.sub(r"[^A-Za-z0-9.\-]", "", str(bp.get("FederalTaxID") or "")).upper()
    return v if len(v) >= 3 else str(bp.get("CardCode") or "").upper()


def _ruc_de(bp):
    """RUC/DNI del socio de negocio: FederalTaxID (LicTradNum); si viene vacío o con otros caracteres, los dígitos del
    propio FederalTaxID o del código del cliente (en Perú es usual «C» + RUC, p. ej. C20123456789)."""
    import re
    for v in (bp.get("FederalTaxID"), bp.get("CardCode")):
        dig = re.sub(r"\D", "", str(v or ""))
        if len(dig) in (8, 11):
            return dig
    return str(bp.get("FederalTaxID") or "").strip()


def _direcciones_entrega(bp):
    """V139: direcciones de entrega («destinatario», bo_ShipTo) del socio de negocio en SAP: nombre, dirección (calle y
    número/urbanización), distrito (County) y provincia (City), sin repetir la misma dirección."""
    out, vistas = [], set()
    for a in bp.get("BPAddresses") or []:
        if a.get("AddressType") != "bo_ShipTo":
            continue
        dire = " ".join(x.strip() for x in (a.get("Street") or "", a.get("Block") or "") if x and x.strip())
        if not dire or dire.upper() in vistas:
            continue
        vistas.add(dire.upper())
        out.append({"Lugar de entrega": (a.get("AddressName") or "").strip(), "Dirección de entrega": dire,
                    "Distrito de entrega": (a.get("County") or "").strip(), "Provincia de entrega": (a.get("City") or "").strip()})
    return out


def _grupos_bp(sl):
    """V148: {código: nombre} de los grupos de socios de negocio de SAP (vacío si no se pueden leer)."""
    try:
        return {g.get("Code"): (g.get("Name") or "").strip().upper()
                for g in sl.get_all("BusinessPartnerGroups", {"$select": "Code,Name"})}
    except Exception:  # noqa: BLE001 - sin grupos, el cliente se trae igual
        return {}


def canales_clientes(sl=None, muestra=200):
    """V148 (solo lectura): «¿estás seguro que en SAP no está registrado un cliente para un canal?». Lee los grupos de
    clientes de SAP (cuántos clientes hay en cada uno) y, en una muestra de clientes, los campos propios de la empresa
    (U_…) con sus valores, para ver si alguno guarda el canal. No escribe nada en SAP."""
    from collections import Counter
    from .core import set_param
    propio = sl is None
    sl = sl or ServiceLayer()
    if propio:
        sl.login()
    try:
        grupos = _grupos_bp(sl)
        r = sl._req("GET", "BusinessPartners?" + urllib.parse.urlencode(
            {"$filter": "CardType eq 'cCustomer'", "$top": int(muestra)}, safe="$,'() "))
    finally:
        if propio:
            sl.logout()
    bps = r.get("value", []) if isinstance(r, dict) else []
    por_grupo = Counter(grupos.get(b.get("GroupCode"), str(b.get("GroupCode") or "")) for b in bps)
    campos = {}
    for b in bps:
        for k, v in b.items():
            if k.startswith("U_") and v not in (None, "", 0):
                campos.setdefault(k, Counter())[str(v)[:40]] += 1
    res = {"ts": datetime.now().isoformat(timespec="seconds"), "muestra": len(bps),
           "grupos": [{"grupo": g, "clientes": n} for g, n in por_grupo.most_common()],
           "campos": [{"campo": k, "con_valor": sum(c.values()), "valores": [v for v, _ in c.most_common(6)]}
                      for k, c in sorted(campos.items(), key=lambda x: -sum(x[1].values()))]}
    try:
        set_param("sap_canales_clientes", res)
    except BusinessError:
        pass
    return res


def rows_clientes(sl):
    """Una fila por cliente; V139: si el cliente tiene direcciones de entrega en SAP, una fila por cada una (con los
    mismos datos del cliente), y la carga crea en su ficha el lugar de entrega que aún no exista."""
    out = []
    grupos = _grupos_bp(sl)  # V148: el grupo de SAP del cliente (el canal se deduce del grupo)
    for bp in sl.get_all("BusinessPartners", {"$filter": "CardType eq 'cCustomer'",
                                              "$select": "CardCode,CardName,FederalTaxID,Address,City,County,Phone1,"
                                                         "EmailAddress,ContactPerson,Country,BPAddresses,GroupCode"}):
        pais = (bp.get("Country") or "").strip().upper()
        extranjero = pais not in ("", "PE")
        fila = {"RUC": _doc_extranjero(bp) if extranjero else _ruc_de(bp), "País": pais if extranjero else "",
                "Nombre de cliente": bp.get("CardName"), "Código de cliente": bp.get("CardCode"),
                "Dirección": bp.get("Address") or "", "Distrito": bp.get("County") or "", "Provincia": bp.get("City") or "",
                "Teléfono": bp.get("Phone1") or "", "Correo electrónico": bp.get("EmailAddress") or "",
                "Persona de contacto": bp.get("ContactPerson") or "",
                "Grupo de cliente": grupos.get(bp.get("GroupCode"), "")}
        for d in _direcciones_entrega(bp) or [{}]:
            out.append(dict(fila, **d))
    return out


def rows_productos(sl):
    return [{"Código de Producto": it.get("ItemCode"), "Descripción de Producto": it.get("ItemName"),
             "PPB": it.get("SalesUnitWeight")}
            for it in sl.get_all("Items", {"$select": "ItemCode,ItemName,SalesUnitWeight", "$filter": "Valid eq 'tYES'"})]


def _folio(doc):
    """Número legal del comprobante (serie-correlativo, p. ej. F001-123); si no tiene, el número interno de SAP."""
    return f"{doc.get('FolioPrefixString') or ''}-{doc.get('FolioNumber')}" if doc.get("FolioNumber") else str(doc.get("DocNum"))


def rows_despachos(sl, desde=None):
    # V21: por defecto, las entregas de los últimos «sap_despachos_dias» (30) días; antes solo las de hoy
    desde = desde or (date.today() - timedelta(days=int(param("sap_despachos_dias", 30) or 30)))
    out = []
    entregas = sl.get_all("DeliveryNotes", {"$filter": f"DocDate ge '{desde.isoformat()}'",
                                            "$select": "DocEntry,DocNum,DocDate,FolioPrefixString,FolioNumber,DocumentLines"})
    # V26/V27: la factura de cada guía, para conciliar guías y facturas. Tres formas en SAP:
    # factura basada en la entrega (15), factura basada en la OV (17) y factura de reserva con la entrega basada en ella (13)
    fact_de_entrega, fact_de_ov, fact_por_entry = {}, {}, {}
    try:
        desde_fact = desde - timedelta(days=60)  # la factura de reserva suele ser anterior a la guía
        for inv in sl.get_all("Invoices", {"$filter": f"DocDate ge '{desde_fact.isoformat()}' and Cancelled eq 'tNO'",
                                           "$select": "DocEntry,DocNum,FolioPrefixString,FolioNumber,DocumentLines"}):
            fact_por_entry[inv.get("DocEntry")] = _folio(inv)
            for ln in inv.get("DocumentLines") or []:
                if ln.get("BaseType") == 15 and ln.get("BaseEntry"):
                    fact_de_entrega[ln["BaseEntry"]] = _folio(inv)
                elif ln.get("BaseType") == 17 and ln.get("BaseEntry"):
                    fact_de_ov.setdefault(ln["BaseEntry"], set()).add(_folio(inv))
    except BusinessError:
        fact_de_entrega, fact_de_ov, fact_por_entry = {}, {}, {}  # sin permiso sobre facturas: las guías se traen igual
    # 10-nov-2026: el número de OV de las líneas se pide a SAP en grupos de 20 (antes una consulta por OV: con 30 días
    # de guías eran cientos de consultas por el túnel y la página se cortaba)
    reserva_ov = {}  # DocEntry de la factura de reserva → DocEntry de su OV
    reservas = sorted({ln["BaseEntry"] for dn in entregas for ln in (dn.get("DocumentLines") or [])
                       if ln.get("BaseType") == 13 and ln.get("BaseEntry")})
    if reservas:
        try:
            for k, inv in _docnums(sl, "Invoices", reservas).items():
                for ln in inv.get("DocumentLines") or []:
                    if ln.get("BaseType") == 17 and ln.get("BaseEntry"):
                        reserva_ov[k] = ln["BaseEntry"]
                        break
        except BusinessError:
            reserva_ov = {}
    bases = sorted({ln["BaseEntry"] for dn in entregas for ln in (dn.get("DocumentLines") or [])
                    if ln.get("BaseType") == 17 and ln.get("BaseEntry")} | set(reserva_ov.values()))
    ords = {}
    for i in range(0, len(bases), 20):
        grupo = bases[i:i + 20]
        filtro = " or ".join(f"DocEntry eq {int(b)}" for b in grupo)
        for o in sl.get_all("Orders", {"$filter": filtro, "$select": "DocEntry,DocNum"}):
            ords[o.get("DocEntry")] = o.get("DocNum")
    for dn in entregas:
        guia = f"{dn.get('FolioPrefixString') or ''}-{dn.get('FolioNumber')}" if dn.get("FolioNumber") else str(dn.get("DocNum"))
        for ln in dn.get("DocumentLines") or []:
            ov, fact = "", fact_de_entrega.get(dn.get("DocEntry"), "")
            if ln.get("BaseType") == 17 and ln.get("BaseEntry"):
                ov = ords.get(ln["BaseEntry"], "")
                fact = fact or ", ".join(sorted(fact_de_ov.get(ln["BaseEntry"], set())))
            elif ln.get("BaseType") == 13 and ln.get("BaseEntry"):  # entrega basada en una factura de reserva
                fact = fact or fact_por_entry.get(ln["BaseEntry"], "")
                ov = ov or ords.get(reserva_ov.get(ln["BaseEntry"]), "")
            out.append({"Número de OV": ov, "Número de guía": guia, "Fecha": _d(dn.get("DocDate")),
                        "Código de producto": ln.get("ItemCode"), "Cantidad": ln.get("Quantity"),
                        "Número de factura": fact})
    return out


_ESTADO_OF = {"boposPlanned": "Planificado", "boposReleased": "Liberado", "boposClosed": "Cerrado",
              "boposCancelled": "Cancelado"}


def rows_liquidacion(sl, desde=None):
    """V21: liquidaciones de producción con entidades estándar del Service Layer (sin consulta SQL): las entradas de
    mercancía por producción (InventoryGenEntries con líneas basadas en una orden de fabricación, BaseType 202) de los
    últimos «sap_liquidacion_dias» días, con su orden (ProductionOrders) y sus lotes. Una fila por orden y lote."""
    desde = desde or (date.today() - timedelta(days=int(param("sap_liquidacion_dias", 30) or 30)))
    ofs = {}

    def orden(entry):
        if entry not in ofs:
            ofs[entry] = sl._req("GET", f"ProductionOrders({entry})?$select=AbsoluteEntry,DocumentNumber,ItemNo,"
                                        "ProductDescription,PlannedQuantity,CompletedQuantity,ProductionOrderStatus,"
                                        "Warehouse,PostingDate,Remarks,InventoryUOM")
        return ofs[entry]
    out = []
    for ent in sl.get_all("InventoryGenEntries", {"$filter": f"DocDate ge '{desde.isoformat()}'",
                                                  "$select": "DocEntry,DocNum,DocDate,Comments,DocumentLines"}):
        for ln in ent.get("DocumentLines") or []:
            if ln.get("BaseType") != 202 or not ln.get("BaseEntry"):
                continue  # solo entradas por producción (no otras entradas de mercancía)
            of = orden(ln["BaseEntry"])
            lotes = ln.get("BatchNumbers") or [{"BatchNumber": "", "Quantity": ln.get("Quantity")}]
            for b in lotes:
                out.append({"Número de documento": of.get("DocumentNumber") or ln["BaseEntry"],
                            "Tipo de Operación": "Producción", "Almacén": ln.get("WarehouseCode") or of.get("Warehouse") or "",
                            "Fecha de creación": _d(ent.get("DocDate")), "Código de producto": ln.get("ItemCode"),
                            "Descripción de producto": ln.get("ItemDescription") or of.get("ProductDescription") or "",
                            "Cantidad Planificada": of.get("PlannedQuantity"), "Cantidad Completada": b.get("Quantity"),
                            "Unidad de medida": of.get("InventoryUOM") or ln.get("UoMCode") or "",
                            "Estado": _ESTADO_OF.get(of.get("ProductionOrderStatus"), of.get("ProductionOrderStatus") or ""),
                            "Realizado por": "", "Comentarios": (of.get("Remarks") or ent.get("Comments") or "")[:250],
                            "Lote": b.get("BatchNumber") or "", "Fecha de admisión": _d(b.get("ManufacturingDate") or b.get("AddmisionDate")),
                            "Fecha de vencimiento": _d(b.get("ExpiryDate")), "Entrada SAP": ent.get("DocNum")})
    return out


def rows_bom(sl):
    """V45: listas de materiales (recetas) de SAP: árboles de producto (ProductTrees) con sus componentes, en el formato
    de la carga «Lista de materiales» (una fila por componente)."""
    from sqlalchemy import select
    from ..db import db as _db
    from ..models import Product
    nombres = {p.code: p.descripcion for p in _db().execute(select(Product)).scalars()}
    out = []
    for t in sl.get_all("ProductTrees", {}):
        padre = t.get("TreeCode")
        if not padre:
            continue
        # V46: un mismo componente repetido en la receta se suma en una sola fila (la carga no admite duplicados) y,
        # si la línea no trae almacén, se usa el de la receta
        juntas = {}
        for ln in t.get("ProductTreeLines") or []:
            comp = ln.get("ItemCode")
            if not comp or comp == padre:
                continue
            if comp in juntas:
                juntas[comp]["Quantity"] = (juntas[comp].get("Quantity") or 0) + (ln.get("Quantity") or 0)
            else:
                juntas[comp] = dict(ln, Warehouse=ln.get("Warehouse") or t.get("Warehouse") or "")
        for i, ln in enumerate(juntas.values()):
            comp = ln.get("ItemCode")
            out.append({"Articulo Padre": padre,
                        "Descripcion Padre": t.get("ProductDescription") or nombres.get(padre) or padre,
                        "Tipo BOM": {"iProductionTree": "P", "iSalesTree": "V", "iAssemblyTree": "A",
                                     "iTemplateTree": "T"}.get(t.get("TreeType"), t.get("TreeType") or "P"),
                        "Cantidad BOM": t.get("Quantity") or 1, "Almacen PT": t.get("Warehouse") or "",
                        "Fecha Creacion": "", "Fecha Actualizacion": "", "Orden": "" if i == 0 else i,
                        "Articulo Componente": comp,
                        "Descripcion Componente": ln.get("ItemName") or nombres.get(comp) or comp,
                        "Cantidad Componente": ln.get("Quantity"), "Almacen Componente": ln.get("Warehouse") or "",
                        "UM": "", "Metodo Emision": {"im_Backflush": "B", "im_Manual": "M"}.get(
                            ln.get("IssueMethod"), str(ln.get("IssueMethod") or "")[:5])})
    return out


def rows_consulta(sl, tipo):
    code = (param("sap_consultas", {}) or {}).get(tipo)
    if not code:
        raise BusinessError(f"{TIPOS_SAP[tipo]}: SAP no tiene una entidad estándar para este dato; configure en "
                            f"sap_consultas la consulta SQL guardada en el Service Layer para «{tipo}».")
    return sl.sql_query(code)


SIN_LOTE = "SIN LOTE"


def rows_stock_sin_lote(sl):
    """V57: stock de los artículos que SAP no maneja por lote (p. ej. panetones): la consulta por lote (OBTQ) no los
    trae. Se leen de los artículos de inventario sin lote, por almacén (InStock), con el lote «SIN LOTE»."""
    out = []
    for it in sl.get_all("Items", {"$filter": "ManageBatchNumbers eq 'tNO' and InventoryItem eq 'tYES'",
                                   "$select": "ItemCode,ItemName,ItemWarehouseInfoCollection"}):
        for w in it.get("ItemWarehouseInfoCollection") or []:
            q = float(w.get("InStock") or 0)
            if q > 0:
                out.append({"ItemCode": it["ItemCode"], "ItemName": it.get("ItemName") or "", "DistNumber": SIN_LOTE,
                            "WhsCode": w.get("WarehouseCode") or "", "Quantity": q, "ExpDate": None, "MnfDate": None,
                            "InDate": None})
    return out


def rows_stock(sl):
    """Stock por lote (consulta guardada) más el stock de los artículos sin lote."""
    if not (param("sap_consultas", {}) or {}).get("STOCK"):
        return rows_consulta(sl, "STOCK")  # sin la consulta configurada: el mismo aviso de siempre
    return list(rows_consulta(sl, "STOCK")) + _sin_lote_cacheado(sl)


def _sin_lote_cacheado(sl):
    """V63: la lectura de los artículos sin lote (todos los artículos con sus almacenes) es pesada para SAP: se hace a lo
    más cada «sap_stock_sin_lote_min» minutos (60) y, entre tanto, se reutiliza la última."""
    from .core import set_param
    cache = param("sap_stock_sin_lote_cache", {}) or {}
    cada = int(param("sap_stock_sin_lote_min", 60) or 60)
    try:
        fresca = cache.get("ts") and (datetime.now() - datetime.fromisoformat(cache["ts"])).total_seconds() < cada * 60
    except ValueError:
        fresca = False
    if fresca:
        return list(cache.get("filas") or [])
    filas = rows_stock_sin_lote(sl)
    try:
        set_param("sap_stock_sin_lote_cache", {"ts": datetime.now().isoformat(timespec="seconds"), "filas": filas})
    except BusinessError:
        pass
    return filas


def fetch(tipo, sl):
    fn = {"OV": rows_ov, "CLIENTES": rows_clientes, "PRODUCTOS": rows_productos, "DESPACHOS": rows_despachos,
          "BOM": rows_bom, "STOCK": rows_stock}.get(tipo)
    if tipo == "LIQUIDACION" and not (param("sap_consultas", {}) or {}).get("LIQUIDACION"):
        fn = rows_liquidacion  # V21: sin consulta configurada, con las entidades estándar
    return fn(sl) if fn else rows_consulta(sl, tipo)


def _write_excel(tipo, filas, upload_dir):
    from openpyxl import Workbook
    from .uploads import SPECS
    spec = SPECS[tipo]
    cab = list(dict.fromkeys(k for f in filas for k in f)) or [v[0] for v in spec["cols"].values()]
    wb = Workbook()
    ws = wb.active
    ws.title = (spec.get("hojas") or ["SAP"])[0]
    ws.append(cab)
    for f in filas:
        ws.append([f.get(c) for c in cab])
    os.makedirs(upload_dir, exist_ok=True)
    nombre = f"SAP_SL_{tipo}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    path = os.path.join(upload_dir, nombre)
    wb.save(path)
    return path, nombre


def sync(tipo, user, upload_dir, sl=None, autoconfirmar=None, solo_si_cambia=False):
    """Trae un tipo de dato de SAP y crea la carga con el flujo normal (validación y autorización)."""
    from .uploads import SPECS, confirm, create_batch
    if tipo not in TIPOS_SAP:
        raise BusinessError("Tipo de dato de SAP no válido.")
    propio = sl is None
    sl = sl or ServiceLayer()
    try:
        if propio:
            sl.login()
        filas = fetch(tipo, sl)
    finally:
        if propio:
            sl.logout()
    if not filas:
        if tipo == "DESPACHOS":
            raise BusinessError(f"SAP no tiene entregas (guías) en los últimos {param('sap_despachos_dias', 30)} días "
                                "(parámetro «sap_despachos_dias»). No hay nada que traer.")
        if tipo == "LIQUIDACION":
            raise BusinessError(f"SAP no tiene entradas por producción (órdenes de fabricación) en los últimos "
                                f"{param('sap_liquidacion_dias', 30)} días (parámetro «sap_liquidacion_dias»).")
        raise BusinessError(f"SAP no devolvió datos de {TIPOS_SAP[tipo].lower()}.")
    # V8 (S07): con sincronización cada minuto no se crea una carga nueva si SAP no cambió nada desde la anterior
    import hashlib
    huella = hashlib.sha256(json.dumps(filas, sort_keys=True, default=str).encode()).hexdigest()
    from ..db import db
    from ..models import Param
    clave = f"sap_sync_huella_{tipo}"
    prev = db().get(Param, clave)
    if solo_si_cambia and prev is not None and (prev.valor or {}).get("v") == huella:
        # V120: si la última carga de este tipo quedó sin aplicar (p. ej. detenida por un error), se vuelve a traer y se
        # aplica aunque SAP no haya cambiado; si ya se aplicó, no hay nada nuevo
        from sqlalchemy import select
        from ..models import UploadBatch
        ultima = db().execute(select(UploadBatch).where(UploadBatch.tipo == tipo).order_by(UploadBatch.id.desc())
                              ).scalars().first()
        if not (param("sap_aplicar_siempre", True) and ultima is not None and ultima.estado != "CONFIRMADO"):
            return None
    if prev is None:
        prev = Param(key=clave, valor={"v": huella}, tipo="str", grupo="Integración SAP",
                     descripcion="Huella de la última sincronización (interno)", estado="DEFINIDO", fuente="Sistema")
        db().add(prev)
    else:
        prev.valor = {"v": huella}
    path, nombre = _write_excel(tipo, filas, upload_dir)
    b = create_batch(user, tipo, path, nombre)
    auto = autoconfirmar if autoconfirmar is not None else tipo in (param("sap_autoconfirmar", []) or [])
    if param("sap_aplicar_siempre", True):
        auto = True  # V120: lo que trae SAP se aplica solo, sin que un área lo valide (si no, el módulo queda desfasado)
    aplicar_siempre = bool(param("sap_aplicar_siempre", True))
    if auto and not aplicar_siempre and b.estado == "VALIDADO_CON_ERRORES" and tipo in ("BOM", "LIQUIDACION"):
        # V46: lo que SAP trae con algún dato que la carga no acepta se deja fuera (con su motivo, visible en la carga)
        # y se confirma el resto; antes no se confirmaba nada y la pantalla quedaba vacía
        from .uploads import validate_batch
        for r in b.rows:
            if r.errores and not r.excluida:
                r.excluida = True
                r.motivo_exclusion = ("Excluida al traer de SAP: " + "; ".join(r.errores))[:250]
        validate_batch(b)
    if auto and not aplicar_siempre and b.estado == "VALIDADO_CON_ERRORES" and tipo == "OV":
        # V89: una OV con un dato que la carga no acepta ya no frena a las demás: se deja fuera esa OV completa
        from .uploads import validate_batch
        malas = {str(r.datos.get("numero") or "") for r in b.rows if r.errores and not r.excluida}
        for r in b.rows:
            if not r.excluida and str(r.datos.get("numero") or "") in malas:
                r.excluida = True
                r.motivo_exclusion = ("OV con error al traer de SAP: " + "; ".join(
                    sorted({e for x in b.rows if str(x.datos.get("numero") or "") == str(r.datos.get("numero") or "")
                            for e in (x.errores or [])})))[:250]
        validate_batch(b)
    if auto and aplicar_siempre and SPECS[tipo]["confirm_perm"]:
        # V120: lo que trae SAP se aplica TAL CUAL, sin validación de un área: las filas con un dato observado se
        # incluyen igual (sus observaciones quedan registradas en la carga para auditoría); nada se deja fuera salvo
        # una fila sin sus datos clave o que no se pueda guardar (también registrada)
        if any(not r.excluida for r in b.rows):
            confirm(b, user, desde_sap=True)
            from .uploads import MOTIVO_SAP
            obs = [r for r in b.rows if (r.inclusion or {}).get("motivo") == MOTIVO_SAP or r.excluida]
            if obs:
                from . import alerts
                alerts.emit("SAP_DATOS_CON_ERRORES", f"SAP: {len(obs)} fila(s) de {TIPOS_SAP[tipo].lower()} con datos "
                                                     "observados (se cargaron tal cual)",
                            "Registro para auditoría; corregir en SAP si corresponde: " + "; ".join(
                                f"fila {r.fila}: " + ((r.motivo_exclusion or "") if r.excluida else
                                                      "; ".join(x for x in (r.advertencias or []) if "observación" in x))[:110]
                                for r in obs[:8]) + ("…" if len(obs) > 8 else "") + f" (carga #{b.id}).",
                            "UploadBatch", b.id, dedup_key=f"SAP_ERR:{tipo}:{b.id}")
    elif auto and b.estado != "VALIDADO_CON_ERRORES" and SPECS[tipo]["confirm_perm"] and any(not r.excluida for r in b.rows):
        confirm(b, user)
    audit(user, "SAP_SL_SINCRONIZADO", "UploadBatch", b.id, {"tipo": tipo, "filas": len(filas), "autoconfirmada": bool(auto)})
    return b


def test_connection(sl=None):
    sl = sl or ServiceLayer()
    r = sl.login()
    sl.logout()
    if connection_state().get("ok") is False:  # V16: si respondió, se quita al momento el aviso de SAP sin conexión
        _set_state(True)
    return {"version": r.get("Version", ""), "timeout_min": r.get("SessionTimeout")}


def listas_precios(sl=None, muestra=30):
    """V139 (solo lectura): «el precio mínimo… lo manejan en ese excel… no sé si lo suben al SAP, tendrías que fijarte».
    Lee las listas de precios de SAP (nombre, lista base y factor) y, en una muestra de artículos vigentes, cuántos tienen
    precio cargado en cada lista y la fecha de la última modificación de esos artículos. No escribe nada en SAP; el
    resultado queda guardado para verlo en la pantalla de SAP."""
    from .core import set_param
    propio = sl is None
    sl = sl or ServiceLayer()
    if propio:
        sl.login()
    try:
        listas = sl.get_all("PriceLists", {"$select": "PriceListNo,PriceListName,BasePriceList,Factor"})
        r = sl._req("GET", "Items?" + urllib.parse.urlencode(
            {"$select": "ItemCode,ItemName,UpdateDate,ItemPrices", "$filter": "Valid eq 'tYES' and SalesItem eq 'tYES'",
             "$orderby": "UpdateDate desc", "$top": int(muestra)}, safe="$,'() "))
    finally:
        if propio:
            sl.logout()
    items = r.get("value", []) if isinstance(r, dict) else []
    con, ejemplo = {}, {}
    for it in items:
        for pr in it.get("ItemPrices") or []:
            n, v = pr.get("PriceList"), float(pr.get("Price") or 0)
            if v > 0:
                con[n] = con.get(n, 0) + 1
                ejemplo.setdefault(n, f"{it.get('ItemCode')}: {v:g} {pr.get('Currency') or ''}".strip())
    filas = [{"numero": x.get("PriceListNo"), "nombre": x.get("PriceListName") or "", "base": x.get("BasePriceList"),
              "factor": x.get("Factor"), "con_precio": con.get(x.get("PriceListNo"), 0), "ejemplo": ejemplo.get(x.get("PriceListNo"), "")}
             for x in listas]
    fechas = sorted(str(it.get("UpdateDate") or "")[:10] for it in items if it.get("UpdateDate"))
    res = {"ts": datetime.now().isoformat(timespec="seconds"), "muestra": len(items), "listas": filas,
           "ultima_modificacion": fechas[-1] if fechas else ""}
    try:
        set_param("sap_listas_precios", res)
    except BusinessError:
        pass
    return res


# ------------------------------------------------------------------ V15: estado de la conexión con SAP
def connection_state():
    """{ok, desde, error, ts}: lo actualiza la sincronización automática."""
    return param("sap_estado_conexion", {}) or {}


def _set_state(ok, error="", ahora=None):
    from ..db import db
    from ..models import Param
    from . import alerts
    ahora = ahora or datetime.now()
    prev = connection_state()
    estado = {"ok": ok, "ts": ahora.isoformat(timespec="minutes"), "error": (error or "")[:240],
              "desde": prev.get("desde") if (prev.get("ok") is False and not ok) else ahora.isoformat(timespec="minutes")}
    p = db().get(Param, "sap_estado_conexion")
    if p is None:
        p = Param(key="sap_estado_conexion", valor={"v": estado}, tipo="dict", grupo="Integración SAP",
                  descripcion="Estado de la conexión con SAP (lo actualiza la sincronización automática).", estado="DEFINIDO",
                  fuente="V15")
        db().add(p)
    else:
        p.valor = {"v": estado}
    from sqlalchemy import func, select
    from ..models import SalesOrder
    if not ok and prev.get("ok") is not False:
        cola = db().execute(select(func.count(SalesOrder.id)).where(SalesOrder.origen == "MODULO",
                                                                     SalesOrder.sap_docentry.is_(None))).scalar() or 0
        alerts.emit("SAP_SIN_CONEXION", "SAP sin conexión: lo registrado queda en cola",
                    f"{error}. Las OV y guías se guardan en el módulo y se envían solas al volver la conexión "
                    f"(OV sin número de SAP: {cola}). Revise el túnel a SAP.", "Param", "sap_estado_conexion",
                    prioridad="ALTA", dedup_key="SAP_SIN_CONEXION")
    elif ok and prev.get("ok") is False:
        alerts.close_by_system("SAP_SIN_CONEXION", f"Conexión con SAP restablecida ({ahora:%d/%m %H:%M})")
    return estado


def scheduled_sync(ahora=None):
    """Sincronización automática (SAP_SYNC_MIN) de los tipos de `sap_sync_tipos` con el perfil de SAP_SYNC_USER."""
    from flask import current_app
    from sqlalchemy import select
    from ..db import db
    from ..models import UploadBatch, User
    minutos = int(os.environ.get("SAP_SYNC_MIN", "0") or 0)
    if minutos <= 0 or not configured():
        return 0
    from .sap_vigia import vivo
    if vivo():  # V32: el vigilante de SAP (servicio aparte) ya sincroniza cada minuto
        return 0
    ahora = ahora or datetime.now()
    horario = (param("sap_sync_horario", "06:00-21:00") or "").strip()  # V8 (S07): cada minuto de 06:00 a 21:00
    if horario and "-" in horario:
        ini, fin = [x.strip() for x in horario.split("-", 1)]
        if not (ini <= f"{ahora:%H:%M}" <= fin):
            return 0
    try:  # V15: primero se comprueba la conexión (túnel); si no hay, todo queda en cola y no se generan más alertas
        test_connection()
        _set_state(True, ahora=ahora)
    except SapConnectionError as e:
        _set_state(False, str(e), ahora)
        return 0
    except BusinessError as e:  # SAP respondió pero rechazó el ingreso (usuario, clave o base)
        _set_state(False, str(e), ahora)
        return 0
    try:  # V10: primero se envían a SAP las OV del módulo (y, V12, las guías validadas); luego se trae lo que cambió en SAP
        push_pending_orders(ahora)
        push_pending_guides()
    except SapConnectionError as e:
        _set_state(False, str(e), ahora)
        return 0
    except BusinessError as e:
        from . import alerts
        alerts.emit("CARGA_SAP_DESACTUALIZADA", "No se pudo enviar las OV a SAP", str(e), "UploadBatch", "",
                    dedup_key=f"SAP_SL_PUSH:{ahora:%Y%m%d%H}")
    u = db().execute(select(User).where(User.username == os.environ.get("SAP_SYNC_USER", ""))).scalars().first()
    if u is None:
        return 0
    n = 0
    tipos = list(param("sap_sync_tipos", []) or [])
    if param("balance_of_automatico", True) and "BALANCE_OF" not in tipos:
        tipos.append("BALANCE_OF")  # V29: el balance de peso de las OF se revisa solo (pedido de la empresa)
    if param("sap_reservas_automatico", True) and "RESERVAS" not in tipos:
        tipos.insert(0, "RESERVAS")  # V30: antes de las OV, para no cerrar las que tienen factura de reserva por entregar
    if param("sap_historial_automatico", True) and "ORDENES" not in tipos:
        tipos.append("ORDENES")  # V31: órdenes abiertas y cerradas, guías y consumos desde julio (solo lo que cambió)
    for tipo in tipos:
        if tipo in EXTRAS:  # V29: lecturas que no son cargas, con el mismo intervalo
            j = job_state(tipo)
            try:
                if j.get("fin") and (ahora - datetime.fromisoformat(j["fin"])).total_seconds() < minutos * 60:
                    continue
            except ValueError:
                pass
            ini = ahora.isoformat(timespec="seconds")
            try:
                res = sync_extra(tipo, u)
                _job_set(tipo, {"estado": "OK", "inicio": ini, "fin": datetime.now().isoformat(timespec="seconds"),
                                "usuario": u.nombre, "resumen": res})
                n += 1
            except SapConnectionError as e:
                _set_state(False, str(e), ahora)
                break
            except BusinessError as e:
                from . import alerts
                alerts.emit("CARGA_SAP_DESACTUALIZADA", f"Sincronización con SAP fallida: {EXTRAS[tipo]}", str(e),
                            "UploadBatch", "", dedup_key=f"SAP_SL_ERR:{tipo}:{ahora:%Y%m%d%H}")
            continue
        ult = db().execute(select(UploadBatch).where(UploadBatch.archivo.like(f"SAP_SL_{tipo}_%"))
                           .order_by(UploadBatch.id.desc())).scalars().first()
        if ult is not None and ult.ts and (ahora - ult.ts).total_seconds() < minutos * 60:
            continue
        try:
            if sync(tipo, u, current_app.config["UPLOAD_DIR"], solo_si_cambia=True) is not None:
                n += 1
        except SapConnectionError as e:
            _set_state(False, str(e), ahora)
            break
        except BusinessError as e:
            from . import alerts
            alerts.emit("CARGA_SAP_DESACTUALIZADA", f"Sincronización con SAP fallida: {TIPOS_SAP.get(tipo, tipo)}", str(e),
                        "UploadBatch", "", dedup_key=f"SAP_SL_ERR:{tipo}:{ahora:%Y%m%d%H}")
    return n


# ------------------------------------------------------------------ cotizaciones (ofertas de venta) – V7
def pull_quotes(user, sl=None, dias=90):
    """Trae de SAP las ofertas de venta (Quotations) de los últimos días y las registra como cotizaciones del módulo
    (origen SAP), sin duplicar: se identifican por su número de documento de SAP. Solo lectura en SAP."""
    from sqlalchemy import select
    from ..db import db
    from ..models import Customer, Product, Quote
    from .core import has_perm
    if not (has_perm(user, "oportunidades.registrar") or has_perm(user, "oportunidades.ver_todas")):
        raise BusinessError("Su rol no gestiona cotizaciones.")
    desde = (date.today() - timedelta(days=dias)).isoformat()
    own = sl is None
    sl = sl or ServiceLayer()
    if own:
        sl.login()
    try:
        docs = sl.get_all("Quotations", {"$filter": f"DocDate ge '{desde}'",
                                         "$select": "DocNum,DocDate,DocDueDate,CardCode,CardName,Comments,DocumentStatus,"
                                                    "DocTotal,DocumentLines"})
        bps = _bp_index(sl, [d.get("CardCode") for d in docs])
    finally:
        if own:
            sl.logout()
    nuevas = actualizadas = sin_cliente = 0
    for d in docs:
        bp = bps.get(d.get("CardCode"), {})
        ruc = bp.get("FederalTaxID") or ""
        c = db().execute(select(Customer).where(Customer.ruc == ruc)).scalars().first() if ruc else None
        if c is None:
            c = db().execute(select(Customer).where(Customer.codigo_sap == d.get("CardCode"))).scalars().first()
        if c is None:
            sin_cliente += 1
            continue
        filas = []
        for ln in d.get("DocumentLines") or []:
            p = db().get(Product, ln.get("ItemCode") or "")
            filas.append({"product_code": ln.get("ItemCode"), "descripcion": (p.descripcion if p else ln.get("ItemDescription")) or "",
                          "cantidad": float(ln.get("Quantity") or 0), "precio": float(ln.get("Price") or 0),
                          "um": ln.get("UoMCode") or ""})
        num = str(d.get("DocNum"))
        q = db().execute(select(Quote).where(Quote.sap_docnum == num, Quote.origen == "SAP")).scalars().first()
        estado = "EMITIDA" if d.get("DocumentStatus") in (None, "bost_Open") else "ACEPTADA"
        if q is None:
            q = Quote(numero=f"SAP-{num}", customer_id=c.id, fecha=_d(d.get("DocDate")) or date.today(),
                      vigencia=_d(d.get("DocDueDate")), lineas=filas, total=float(d.get("DocTotal") or 0),
                      observacion=d.get("Comments") or "", user_id=user.id, origen="SAP", sap_docnum=num, estado=estado)
            db().add(q)
            db().flush()
            nuevas += 1
        else:
            q.lineas, q.total, q.vigencia = filas, float(d.get("DocTotal") or 0), _d(d.get("DocDueDate"))
            if q.estado == "EMITIDA":
                q.estado = estado
            actualizadas += 1
    audit(user, "SAP_COTIZACIONES", "Quote", "", {"nuevas": nuevas, "actualizadas": actualizadas, "sin_cliente": sin_cliente})
    return {"nuevas": nuevas, "actualizadas": actualizadas, "sin_cliente": sin_cliente}


def push_quote(q, user, sl=None):
    """Registra en SAP una cotización del módulo (POST Quotations). Es ESCRITURA en SAP: solo funciona si el parámetro
    «sap_escritura_cotizaciones» fue habilitado con la autorización de la empresa; por defecto está deshabilitado."""
    if not param("sap_escritura_cotizaciones", False):
        raise BusinessError("La escritura de cotizaciones en SAP no está autorizada (parámetro «sap_escritura_cotizaciones»).")
    empresas = [e.strip().upper() for e in (param("sap_escritura_empresas", []) or [])]
    if (sl.cfg if sl is not None else config())["company"].upper() not in empresas:  # V8 (S06): solo la base autorizada
        raise BusinessError("La escritura en SAP solo está autorizada en la base de pruebas indicada en "
                            "«sap_escritura_empresas».")
    if q.origen == "SAP" or q.sap_docnum:
        raise BusinessError("La cotización ya está en SAP.")
    card = q.customer.codigo_sap
    if not card:
        raise BusinessError("El cliente no tiene código de SAP.")
    body = {"CardCode": card, "DocDate": q.fecha.isoformat(), "DocDueDate": (q.vigencia or q.fecha).isoformat(),
            "Comments": f"Cotización {q.numero} del módulo. {q.observacion or ''}"[:250],
            "DocumentLines": [{"ItemCode": f["product_code"], "Quantity": f["cantidad"], "UnitPrice": f["precio"]}
                              for f in q.lineas]}
    own = sl is None
    sl = sl or ServiceLayer()
    if own:
        sl.login()
    try:
        r = sl._req("POST", "Quotations", body)
    finally:
        if own:
            sl.logout()
    q.sap_docnum = str(r.get("DocNum") or "")
    audit(user, "SAP_COTIZACION_ENVIADA", "Quote", q.numero, {"sap_docnum": q.sap_docnum})
    return q.sap_docnum


# ------------------------------------------------------------------ OV del módulo → SAP (V10, 28-oct-2026)
# Lo registrado en el módulo debe quedar en SAP: la OV se crea en SAP (POST Orders), sus cambios se envían (PATCH) y su
# cancelación también (Cancel). Es ESCRITURA en SAP: solo en las bases de «sap_escritura_empresas» (hoy, solo la de
# pruebas) y con «sap_escritura_ov» activo. Se procesa en la sincronización automática, no al guardar: si SAP no
# responde, la OV queda pendiente y se reintenta, sin perder nada en el módulo.
OV_NO_SE_ENVIAN = ("BORRADOR", "BLOQUEADA", "REGULARIZADA", "REGULARIZADA_CERRADA", "REGULARIZACION_OBSERVADA")
OV_SE_ACTUALIZAN = ("REGISTRADA", "EVALUADA", "EN_PREPARACION", "PREPARADA")
REINTENTO_MIN = 10


def write_enabled(cfg=None):
    """None si se puede escribir OV en SAP; si no, el motivo."""
    if not param("sap_escritura_ov", False):
        return "La creación de OV en SAP está desactivada (parámetro «sap_escritura_ov»)."
    cfg = cfg or config()
    empresas = [e.strip().upper() for e in (param("sap_escritura_empresas", []) or [])]
    if (cfg.get("company") or "").upper() not in empresas:
        return f"La escritura en SAP no está autorizada para la base «{cfg.get('company') or '-'}» («sap_escritura_empresas»)."
    return None


def order_payload(o):
    lines = []
    for l in o.lines:
        if not l.activa or l.cantidad <= 0:
            continue
        d = {"ItemCode": l.product_code, "Quantity": round(l.cantidad, 6), "UnitPrice": round(l.precio_unitario or 0, 6)}
        bruto = l.cantidad * (l.precio_unitario or 0)
        if (l.descuento or 0) > 0 and bruto > 0:  # en el módulo el descuento es un importe; SAP lo recibe en %
            d["DiscountPercent"] = round(100 * l.descuento / bruto, 4)
        if l.tax_code:
            d["TaxCode"] = l.tax_code
        lines.append(d)
    body = {"CardCode": o.customer.codigo_sap or "", "DocDate": (o.fecha_emision or date.today()).isoformat(),
            "DocDueDate": o.fecha_compromiso.isoformat(), "NumAtCard": (o.oc_numero or "")[:100],
            "Comments": f"OV {o.numero} del módulo de operaciones. {o.comentarios or ''}".strip()[:254],
            "DocumentLines": lines}
    if o.direccion:
        body["Address2"] = ", ".join(x for x in (o.direccion, o.distrito, o.provincia) if x)[:254]
    return body


def _hash(body):
    import hashlib
    return hashlib.sha1(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def pending_action(o):
    """Qué falta hacer en SAP con la OV: CREAR, ACTUALIZAR, CANCELAR o None."""
    if o.origen != "MODULO" or o.estado in OV_NO_SE_ENVIAN or o.retenida_precio:
        return None
    env = o.sap_envio or {}
    if env.get("conflicto"):  # V15: cambió en SAP; no se pisa hasta que alguien decida
        return None
    if env.get("por_validar") and not o.sap_docentry:  # V64: OV de la carga masiva: Comercial la revisa antes de SAP
        return None
    if o.estado == "CANCELADA":
        return "CANCELAR" if o.sap_docentry and not env.get("cancelada") else None
    if o.estado == "CERRADA":  # V64: cierre registrado en el módulo (no el que viene de SAP): se cierra también en SAP
        return "CERRAR" if (o.sap_docentry and (o.cierre or {}).get("origen") == "MODULO"
                            and not env.get("cerrada")) else None
    if not o.sap_docentry:
        return "CREAR"
    if o.estado in OV_SE_ACTUALIZAN and env.get("hash") != _hash(order_payload(o)):
        return "ACTUALIZAR"
    return None


def _find_existing(sl, o):
    """OV ya creada en SAP por un envío anterior (se marca en Comentarios con «OV <número> del módulo»)."""
    marca = f"OV {o.numero} del módulo".replace("'", "''")
    try:
        r = sl._req("GET", "Orders?" + urllib.parse.urlencode(
            {"$filter": f"startswith(Comments,'{marca}') and CardCode eq '{(o.customer.codigo_sap or '').replace(chr(39), '')}'",
             "$select": "DocEntry,DocNum"}, safe="$,'() "))
    except SapConnectionError:
        raise
    except BusinessError:  # el filtro no está disponible en esta versión: se crea normalmente
        return None
    vals = r.get("value") or []
    return vals[0] if vals else None


def _sap_stamp(sl, docentry):
    """Marca de la última modificación de la OV en SAP (para detectar cambios hechos en SAP)."""
    if not docentry:
        return None
    try:
        r = sl._req("GET", f"Orders({docentry})?$select=UpdateDate,UpdateTime,DocumentStatus,Cancelled")
    except SapConnectionError:
        raise
    except BusinessError:
        return None
    return {k: r.get(k) for k in ("UpdateDate", "UpdateTime", "DocumentStatus", "Cancelled")}


def _sap_conflict(sl, o, env):
    actual = _sap_stamp(sl, o.sap_docentry)
    if not actual:
        return None
    if actual.get("Cancelled") == "tYES":
        return "La OV fue cancelada en SAP."
    if actual.get("DocumentStatus") == "bost_Close":
        return "La OV ya está cerrada en SAP (entregada o facturada)."
    previo = env.get("sap_stamp")
    if previo and (previo.get("UpdateDate"), previo.get("UpdateTime")) != (actual.get("UpdateDate"), actual.get("UpdateTime")):
        return f"La OV fue modificada en SAP ({actual.get('UpdateDate', '')[:10]} {actual.get('UpdateTime') or ''})."
    return None


def push_order(o, user=None, sl=None, forzar=False):
    """Crea, actualiza o cancela en SAP la OV del módulo. Devuelve la acción realizada (o None si no había nada)."""
    from . import alerts
    if forzar and (o.sap_envio or {}).get("conflicto"):  # decisión humana: se envía lo del módulo pese al cambio en SAP
        env0 = dict(o.sap_envio)
        env0.pop("conflicto", None)
        env0["estado"] = "PENDIENTE"
        o.sap_envio = env0
    accion = pending_action(o)
    if accion is None:
        return None
    motivo = write_enabled(sl.cfg if sl is not None else None)
    if motivo:
        raise BusinessError(motivo)
    body = order_payload(o)
    env = dict(o.sap_envio or {})
    env.update({"ts": datetime.now().isoformat(timespec="seconds"), "accion": accion})
    own = sl is None
    try:
        if accion not in ("CANCELAR", "CERRAR"):
            if not body["CardCode"]:
                raise BusinessError(f"El cliente {o.customer.nombre} no tiene código de SAP: créelo en SAP o registre su código.")
            if not body["DocumentLines"]:
                raise BusinessError("La OV no tiene líneas activas.")
        sl = sl or ServiceLayer()
        if own:
            sl.login()
        try:
            if accion == "CREAR":
                # V15: si un envío anterior llegó a SAP pero se cortó la respuesta (túnel caído), la OV ya existe:
                # se enlaza en lugar de crear un duplicado
                previo = _find_existing(sl, o)
                if previo:
                    r = previo
                else:
                    r = sl._req("POST", "Orders", body)
                o.sap_docentry = int(r.get("DocEntry")) if r.get("DocEntry") is not None else None
                o.sap_docnum = str(r.get("DocNum") or "")
            else:
                # V15: si en SAP la OV cambió (otra persona la editó, se cerró o se canceló) desde nuestro último
                # envío, no se sobrescribe: queda en conflicto para que Comercial o Sistemas decida
                motivo = None if forzar else _sap_conflict(sl, o, env)
                if motivo:
                    env.update({"conflicto": motivo, "estado": "CONFLICTO", "ts": datetime.now().isoformat(timespec="seconds")})
                    o.sap_envio = env
                    alerts.emit("SAP_OV_ERROR", f"OV {o.numero}: cambió en SAP; no se sobrescribió", motivo + " Revise la OV y "
                                "decida en su ficha («Enviar a SAP de todos modos» o ajustar el módulo).", "SalesOrder", o.id,
                                prioridad="ALTA", extra_users=[o.creado_por] if o.creado_por else None,
                                dedup_key=f"SAP_OV_CONF:{o.id}")
                    return None
                if accion == "ACTUALIZAR":
                    sl._req("PATCH", f"Orders({o.sap_docentry})", body, headers={"B1S-ReplaceCollectionsOnPatch": "true"})
                elif accion == "CERRAR":
                    sl._req("POST", f"Orders({o.sap_docentry})/Close")
                    env["cerrada"] = True
                else:
                    sl._req("POST", f"Orders({o.sap_docentry})/Cancel")
                    env["cancelada"] = True
            env["sap_stamp"] = _sap_stamp(sl, o.sap_docentry)
            env.pop("conflicto", None)
        finally:
            if own:
                sl.logout()
    except SapConnectionError as e:  # V15: sin conexión, la OV queda en cola sin alerta por OV (hay una alerta general)
        env.update({"estado": "EN_COLA", "error": str(e)[:300]})
        o.sap_envio = env
        raise
    except BusinessError as e:
        env.update({"estado": "ERROR", "error": str(e)[:300], "intentos": int(env.get("intentos") or 0) + 1})
        o.sap_envio = env
        alerts.emit("SAP_OV_ERROR", f"OV {o.numero} no se pudo {'crear' if accion == 'CREAR' else 'actualizar'} en SAP",
                    f"{e}. Se reintenta automáticamente cada {REINTENTO_MIN} minutos.", "SalesOrder", o.id,
                    prioridad="ALTA", extra_users=[o.creado_por] if o.creado_por else None,
                    dedup_key=f"SAP_OV_ERR:{o.id}")
        raise
    if env.get("estado") == "CONFLICTO" and env.get("conflicto"):
        return None
    env.update({"estado": {"CANCELAR": "CANCELADA", "CERRAR": "CERRADA"}.get(accion, "ENVIADA"), "error": "", "intentos": 0,
                "hash": _hash(body)})
    alerts.close_by_system(f"SAP_OV_CONF:{o.id}", "Resuelto")
    o.sap_envio = env
    alerts.close_by_system(f"SAP_OV_ERR:{o.id}", f"OV registrada en SAP ({o.sap_docnum})")
    audit(user, f"SAP_OV_{accion}", "SalesOrder", o.numero, {"sap_docnum": o.sap_docnum, "docentry": o.sap_docentry})
    return accion


def preflight_order(o, sl=None):
    """V21: verificación previa con SAP antes de crear la OV (no escribe nada): conexión, base autorizada, cliente con
    código y activo en SAP, artículos existentes, de venta y activos, y códigos de impuesto. Devuelve (problemas, avisos)."""
    problemas, avisos = [], []
    motivo = write_enabled(sl.cfg if sl is not None else None)
    if motivo:
        problemas.append(motivo)
    body = order_payload(o)
    if not body["CardCode"]:
        problemas.append(f"El cliente {o.customer.nombre} no tiene código de SAP (créelo en SAP o regístrelo en su ficha).")
    if not body["DocumentLines"]:
        problemas.append("La OV no tiene líneas activas.")
    if problemas and not body["CardCode"]:
        return problemas, avisos
    own = sl is None
    sl = sl or ServiceLayer()
    if own:
        sl.login()
    try:
        try:
            bp = sl._req("GET", f"BusinessPartners('{body['CardCode'].replace(chr(39), chr(39) * 2)}')"
                                "?$select=CardCode,CardName,CardType,Valid,Frozen")
            if bp.get("CardType") not in ("cCustomer", "C"):
                problemas.append(f"{body['CardCode']} no es un cliente en SAP ({bp.get('CardType')}).")
            if bp.get("Frozen") == "tYES" or bp.get("Valid") == "tNO":
                problemas.append(f"El cliente {body['CardCode']} está inactivo o bloqueado en SAP.")
        except SapConnectionError:
            raise
        except BusinessError:
            problemas.append(f"El cliente {body['CardCode']} no existe en esta base de SAP ({sl.cfg.get('company')}).")
        for ln in body["DocumentLines"]:
            code = ln["ItemCode"]
            try:
                it = sl._req("GET", f"Items('{code.replace(chr(39), chr(39) * 2)}')?$select=ItemCode,SalesItem,Valid,Frozen")
                if it.get("SalesItem") == "tNO":
                    problemas.append(f"El artículo {code} no es de venta en SAP.")
                if it.get("Frozen") == "tYES" or it.get("Valid") == "tNO":
                    problemas.append(f"El artículo {code} está inactivo en SAP.")
            except SapConnectionError:
                raise
            except BusinessError:
                problemas.append(f"El artículo {code} no existe en esta base de SAP.")
            if not ln.get("TaxCode"):
                avisos.append(f"{code}: sin código de impuesto en el módulo; SAP usará el del cliente o artículo.")
            if not ln.get("UnitPrice"):
                avisos.append(f"{code}: precio 0.")
    finally:
        if own:
            sl.logout()
    return problemas, avisos


def push_pending_orders(ahora=None, sl=None):
    """Envía a SAP las OV del módulo pendientes (las que fallaron se reintentan cada REINTENTO_MIN minutos)."""
    from sqlalchemy import or_, select
    from ..db import db
    from ..models import SalesOrder
    if write_enabled(sl.cfg if sl is not None else None) or (sl is None and not configured()):
        return 0
    ahora = ahora or datetime.now()
    cand = []
    for o in db().execute(select(SalesOrder).where(SalesOrder.origen == "MODULO",
                                                   SalesOrder.estado.notin_(OV_NO_SE_ENVIAN),
                                                   or_(SalesOrder.sap_docentry.is_(None),
                                                       SalesOrder.estado.in_(OV_SE_ACTUALIZAN + ("CANCELADA", "CERRADA"))))).scalars():
        env = o.sap_envio or {}
        if env.get("estado") == "ERROR" and env.get("ts") and \
                (ahora - datetime.fromisoformat(env["ts"])).total_seconds() < REINTENTO_MIN * 60:
            continue
        if pending_action(o):
            cand.append(o)
    if not cand:
        return 0
    own = sl is None
    sl = sl or ServiceLayer()
    if own:
        sl.login()
    n = 0
    try:
        for o in cand:
            try:
                if push_order(o, None, sl):
                    n += 1
            except SapConnectionError:
                break  # SAP no responde: el resto queda en cola para el próximo intento
            except BusinessError:
                continue
    finally:
        if own:
            sl.logout()
    return n


def push_order_now(o, user, forzar=False):
    """Envío manual (o reintento) de una OV a SAP desde su ficha."""
    from .core import has_perm
    if not (has_perm(user, "ov.modificar") or has_perm(user, "usuarios.administrar")):
        raise BusinessError("Envían la OV a SAP el Coordinador o el Jefe Comercial, o Sistemas.")
    if forzar and (o.sap_envio or {}).get("conflicto"):  # V15: decisión humana ante un cambio hecho en SAP
        env = dict(o.sap_envio)
        env.pop("conflicto", None)
        env["estado"] = "PENDIENTE"
        o.sap_envio = env
        audit(user, "SAP_OV_CONFLICTO_FORZADO", "SalesOrder", o.numero, {})
        return push_order(o, user, forzar=True)
    if pending_action(o) is None:
        raise BusinessError("La OV no tiene nada pendiente de enviar a SAP." if o.sap_docnum or o.estado == "CANCELADA" else
                            "Esta OV no se envía a SAP en su estado actual (borrador, bloqueada, retenida por precio, "
                            "regularización o cargada desde SAP).")
    if not configured():
        raise BusinessError("La conexión con SAP no está configurada en el servidor.")
    return push_order(o, user)


# ------------------------------------------------------------------ guía (entrega) en SAP – V12, 29-oct-2026
def push_delivery(o, preguia, sl=None):
    """Crea en SAP la entrega (DeliveryNotes) basada en la OV ya registrada en SAP, con lo preparado y sus lotes.
    BaseLine es la posición de la línea en la OV enviada por el módulo (mismo orden que order_payload)."""
    motivo = write_enabled(sl.cfg if sl is not None else None)
    if motivo:
        raise BusinessError(motivo)
    own0 = sl is None
    if not o.sap_docentry or not (preguia or {}).get("sap_lineas") or "sap_oc" not in (preguia or {}):
        # V329: la OV nació en SAP (o se cargó de SAP): se busca su DocEntry y sus líneas por número y cliente (lectura)
        sl0 = sl or ServiceLayer()
        if own0:
            sl0.login()
        try:
            ubicar_ov(o, preguia, sl0)
        finally:
            if own0:
                sl0.logout()
    if not o.sap_docentry:
        raise BusinessError("La OV aún no está registrada en SAP: la guía se registrará cuando se cree la OV en SAP.")
    body, lines = delivery_body(o, preguia)
    if not lines:
        raise BusinessError("La pre-guía no tiene cantidades preparadas.")
    own = sl is None
    sl = sl or ServiceLayer()
    if own:
        sl.login()
    try:
        # V219: lo que la asistente escribe a mano en SAP (serie, tipo de operación, motivo, transporte, conductor,
        # placa, fecha de traslado, OC), propuesto por la pre-guía y revisado por Distribución
        from .guia_datos import campos_sap
        cab, lin, datos = campos_sap(sl, o, preguia)
        for k, v in cab.items():
            if v not in (None, ""):
                body[k] = v
        for k, v in lin.items():
            for d in lines:
                d.setdefault(k, v)
        body["Comments"] = _con_comentario_ov(sl, o, body.get("Comments") or "", datos.get("oc", ""))
        r = sl._req("POST", "DeliveryNotes", body)
        r = dict(r or {})
        r["_serie"], r["_folio"] = datos.get("serie"), body.get("FolioNumber")
        # V343: la serie y número de SUNAT que SAP le puso (p. ej. T001-36515), además del número interno (DocNum)
        if r.get("FolioNumber"):
            r["_folio_txt"] = f"{r.get('FolioPrefixString') or datos.get('serie') or ''}-{r.get('FolioNumber')}"
        # V338: qué campos de usuario se mandaron (para revisar si SAP los recibió)
        from .guias_sunat import ULTIMA_LECTURA_METAS as _um
        r["_campos"] = {k: v for k, v in cab.items() if str(k).startswith("U_")}
        r["_metas"] = {"n": _um.get("n"), "error": _um.get("error")}
        r["_verif"] = _verificar_campos(sl, r.get("DocEntry"), r["_campos"])
    finally:
        if own:
            sl.logout()
    audit(None, "SAP_GUIA_CREADA", "SalesOrder", o.numero, {"docnum": r.get("DocNum"), "campos": r.get("_campos"),
                                                            "metas": r.get("_metas")})
    return r


def _con_comentario_ov(sl, o, actual, oc=""):
    """V415: «todos esos comentarios debe traerlo para la guía»: el comentario de la OV en SAP (p. ej. el campamento) se
    lee al enviar y se suma al «Basado en Pedidos de cliente N.» si no estaba ya (aunque la OV haya llegado solo por la
    actualización con SAP). Si Distribución escribió otro comentario, se respeta."""
    from .guias_v86 import comentario_guia
    base = comentario_guia(o, oc=oc)
    if not actual.startswith(base) or not o.sap_docentry:
        return actual
    try:
        com = ((sl._req("GET", f"Orders({int(o.sap_docentry)})") or {}).get("Comments") or "").strip()
    except Exception:  # noqa: BLE001  (sin lectura: va lo que ya tiene)
        return actual
    if com and " ".join(com.split()) not in " ".join(actual.split()):
        actual = " ".join(f"{actual} {com}".split())[:254]
    return actual


def _igual(a, b):
    """¿SAP guardó el valor enviado? Fechas: SAP devuelve «2026-12-29T00:00:00Z» para «2026-12-29»; números: «120.0»
    para «120». (Revisión 30-dic: antes «1» y «10» o un texto cortado a 10 letras contaban como iguales.)"""
    a, b = ("" if a is None else str(a)).strip(), ("" if b is None else str(b)).strip()
    if a == b:
        return True
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", b):
        return a[:10] == b and (len(a) == 10 or a[10:11] in ("T", " "))
    if a.isdigit() and b.isdigit():  # códigos como «0001» y «1» son distintos
        return False
    try:
        return a != "" and b != "" and float(a) == float(b)
    except ValueError:
        return False


def _verificar_campos(sl, docentry, campos):
    """V414: «no está completando los campos» (la guía quedó en SAP con motivo, modalidad, fechas e indicador vacíos):
    tras crearla se lee de vuelta y lo que SAP no guardó se completa con un PATCH de esos mismos campos (autorizado:
    completar en SAP los campos de la guía). Devuelve qué quedó, para mostrarlo en pantalla."""
    out = {"enviados": len(campos), "faltaban": [], "completados": [], "error": ""}
    if not docentry:
        return out
    if not campos:
        out["error"] = ("No se enviaron campos de la guía de remisión: no se pudieron leer de SAP "
                        "(revise «Leer de SAP los campos de la localización»).")
        return out
    try:
        d = sl._req("GET", f"DeliveryNotes({int(docentry)})") or {}
        falta = {k: v for k, v in campos.items() if not _igual(d.get(k), v)}
        out["faltaban"] = sorted(falta)
        if falta:
            sl._req("PATCH", f"DeliveryNotes({int(docentry)})", falta)
            d2 = sl._req("GET", f"DeliveryNotes({int(docentry)})") or {}
            out["completados"] = sorted(k for k, v in falta.items() if _igual(d2.get(k), v))
    except Exception as e:  # noqa: BLE001  (la guía ya está creada: solo se informa)
        out["error"] = str(e)[:300]
    return out


def patch_delivery_fields(o, preguia, docentry, sl=None):
    """V341 (autorizado por el usuario el 22-dic-2026: «sí, agrega el botón para corregir en SAP»): completa en una guía
    YA creada en SAP los campos de la guía de remisión (U_…), la OC (Referencia) y el comentario. No cambia número,
    serie, fechas del documento, cantidades ni lotes."""
    motivo = write_enabled(sl.cfg if sl is not None else None)
    if motivo:
        raise BusinessError(motivo)
    own = sl is None
    sl = sl or ServiceLayer()
    if own:
        sl.login()
    try:
        from .guia_datos import campos_sap
        cab, _lin, datos = campos_sap(sl, o, preguia)
        body0, _l = delivery_body(o, preguia)
        cambio = {k: v for k, v in cab.items() if str(k).startswith("U_") and v not in (None, "")}
        if datos.get("oc"):
            cambio["NumAtCard"] = datos["oc"][:100]
        if body0.get("Comments"):
            cambio["Comments"] = body0["Comments"]
        if not cambio:
            raise BusinessError("No hay campos para corregir.")
        sl._req("PATCH", f"DeliveryNotes({int(docentry)})", cambio)
    finally:
        if own:
            sl.logout()
    audit(None, "SAP_GUIA_CORREGIDA", "SalesOrder", o.numero, {"docentry": docentry, "campos": cambio})
    return cambio


def docnum_de(o):
    n = (o.sap_docnum or "").strip() or (o.numero or "").strip()
    return n if n.isdigit() else ""


def ubicar_ov(o, preguia, sl):
    """V329 (solo lectura): «en SAP sí está la OV». Las OV que se crearon en SAP no guardaban su DocEntry (solo las que
    envió el módulo), y la guía se basa en él. Se busca la OV por su número (y el código del cliente, porque el mismo
    número puede repetirse en otra serie) y se guarda su DocEntry y la línea de SAP de cada producto (BaseLine)."""
    import urllib.parse
    n = docnum_de(o)
    if not n:
        return None
    r = sl._req("GET", "Orders?" + urllib.parse.urlencode(
        {"$filter": f"DocNum eq {int(n)}",
         "$select": "DocEntry,DocNum,CardCode,DocumentStatus,Cancelled,NumAtCard,DocumentLines"},
        safe="$,'() "))
    docs = [d for d in (r.get("value", []) if isinstance(r, dict) else []) if d.get("Cancelled") != "tYES"]
    cod = (o.customer.codigo_sap if o.customer else "") or ""
    if cod:  # V346 (QA): con el cliente conocido, nunca la OV de otro cliente con el mismo número
        docs = [d for d in docs if (d.get("CardCode") or "") == cod]
    if len(docs) != 1:
        if len(docs) > 1:
            raise BusinessError(f"Hay {len(docs)} OV {n} en SAP para este cliente: no se puede saber en cuál basar la guía.")
        return None
    d = docs[0]
    o.sap_docentry = int(d["DocEntry"])
    o.sap_docnum = o.sap_docnum or str(d.get("DocNum") or n)
    lineas = {}
    for ln in d.get("DocumentLines") or []:  # V346 (QA): todas las líneas abiertas de cada artículo (puede repetirse)
        if ln.get("ItemCode") and ln.get("LineStatus", "bost_Open") != "bost_Close":
            lineas.setdefault(ln["ItemCode"], []).append(ln.get("LineNum", 0))
    if preguia is not None:
        preguia["sap_lineas"] = lineas
        # V334: «Referencia Serie / N.° — allí sale la OC: búscalo siempre del SAP»
        preguia["sap_oc"] = str(d.get("NumAtCard") or "").strip()
        o.preguia = dict(preguia)
    return d


def delivery_body(o, preguia):
    """V295: el cuerpo de la entrega (sin los campos de la localización, que se leen de SAP al enviar). Lo usan el envío
    real y la vista previa «cómo quedaría en SAP» (que no envía nada)."""
    prep = {x["codigo"]: x for x in (preguia or {}).get("items") or []}
    alm_salida = (((preguia or {}).get("guia") or {}).get("almacen") or "").strip()
    lines = []
    pos = 0
    usadas = {}
    for l in o.lines:
        if not l.activa or l.cantidad <= 0:
            continue
        x = prep.get(l.product_code)
        if x and x["preparado"] > 0:
            # V329: la línea de la OV en SAP (si se leyó de SAP); si no, su posición (OV enviada por el módulo)
            sl_map = (preguia or {}).get("sap_lineas")
            if sl_map is None:
                base_line = pos
            else:  # V346 (QA): con las líneas de SAP leídas, nunca la posición (podría ser OTRO producto)
                v = sl_map.get(l.product_code)
                usadas.setdefault(l.product_code, 0)
                if isinstance(v, list):
                    if usadas[l.product_code] >= len(v):
                        raise BusinessError(f"{l.product_code}: su línea en la OV de SAP está cerrada o no existe; "
                                            "revise la OV en SAP antes de enviar la guía.")
                    base_line = v[usadas[l.product_code]]
                    usadas[l.product_code] += 1
                elif v is not None:
                    base_line = v
                else:
                    raise BusinessError(f"{l.product_code}: no está abierto en la OV de SAP; revise la OV en SAP antes "
                                        "de enviar la guía.")
            d = {"BaseType": 17, "BaseEntry": o.sap_docentry, "BaseLine": base_line, "Quantity": x["preparado"]}
            if alm_salida:  # V387: «al generar la guía sí se puede cambiar el almacén» (p. ej. el AB salió de EXT-002)
                d["WarehouseCode"] = alm_salida
            lotes = [{"BatchNumber": b["lote"], "Quantity": b["cantidad"]} for b in x.get("lotes") or [] if b.get("lote")]
            if lotes:
                d["BatchNumbers"] = lotes
            lines.append(d)
        pos += 1
    from .guia_datos import propuesta as _prop
    # V336: «la encargada hace en SAP guías para otro día sin problema»: como ella, la fecha de contabilización y del
    # documento son las de HOY (SAP toma el tipo de cambio del día); la fecha de la guía (p. ej. mañana) va solo en
    # «Fecha inicio traslado» y «FEX GR fecha entrega». Antes iba como fecha del documento y SAP pedía el tipo de cambio
    hoy = date.today().isoformat()
    # V415: «no está jalando el comentario completo… también debería jalar los campamentos»: al «Basado en Pedidos de
    # cliente N.» se le suma el comentario de la OV (p. ej. el campamento). Lo guardado igual al texto anterior (sin el
    # comentario de la OV) se toma como no editado
    from .guias_v86 import comentario_guia as _cg
    pr = _prop(o, preguia)
    base = _cg(o, oc=pr.get("oc", ""))
    completo = _cg(o, oc=pr.get("oc", ""), extra=(o.comentarios or "").strip())
    guardado = (pr.get("comentario") or "").strip()
    body = {"CardCode": o.customer.codigo_sap or "", "DocDate": hoy, "TaxDate": hoy,
            "Comments": guardado if guardado and guardado != base else completo,
            "DocumentLines": lines}  # V86: OC primero y la OV al final, como lo escribe Distribución
    return body, lines


def patch_delivery_date(docentry, fecha, sl=None):
    motivo = write_enabled(sl.cfg if sl is not None else None)
    if motivo:
        raise BusinessError(motivo)
    own = sl is None
    sl = sl or ServiceLayer()
    if own:
        sl.login()
    try:
        sl._req("PATCH", f"DeliveryNotes({docentry})", {"DocDate": fecha, "TaxDate": fecha})
    finally:
        if own:
            sl.logout()


def push_pending_guides(sl=None):
    """Reintento de las guías validadas que aún no están en SAP (o con un cambio de fecha pendiente)."""
    from sqlalchemy import select
    from ..db import db
    from ..models import SalesOrder
    from .guides import try_push
    if write_enabled(sl.cfg if sl is not None else None) or (sl is None and not configured()):
        return 0
    n = 0
    for o in db().execute(select(SalesOrder).where(SalesOrder.sap_docentry.isnot(None))).scalars():
        sap = (o.preguia or {}).get("sap") or {}
        # V329: las POR_ENVIAR esperan a que Distribución complete los datos y toque «Enviar a SAP»
        manual = param("guia_envio_sap_manual", True)
        nueva_sin_enviar = manual and not sap.get("docentry") and not sap.get("enviado_por")
        if (o.preguia or {}).get("estado") == "VALIDADA" and not nueva_sin_enviar and (
                sap.get("estado") == "PENDIENTE" or sap.get("fecha_pendiente")):
            if try_push(o, None, sl).get("estado") == "ENVIADA":
                n += 1
    return n


# ------------------------------------------------------------------ V15: diagnóstico antes de pasar a la base real
def diagnostics():
    """Líneas de texto para revisar la integración: configuración, ingreso, lectura de maestros y documentos,
    almacenes habilitados que no existen en SAP, permiso de escritura y la cola de OV del módulo."""
    from sqlalchemy import select
    from ..db import db
    from ..models import SalesOrder, Warehouse
    out = []
    cfg = config()
    out.append(f"Service Layer: {cfg['url'] or '(sin configurar)'} · base: {cfg['company'] or '-'} · usuario: {cfg['user'] or '-'}")
    motivo = write_enabled(cfg)
    out.append("Escritura de OV en SAP: " + ("PERMITIDA en esta base" if not motivo else f"NO ({motivo})"))
    est = connection_state()
    if est:
        out.append(f"Último estado de la conexión: {'OK' if est.get('ok') else 'CAÍDA desde ' + str(est.get('desde'))} ({est.get('ts')})")
    try:
        sl = ServiceLayer()
        r = sl.login()
    except BusinessError as e:
        out.append(f"INGRESO A SAP: FALLA → {e}")
        return out
    out.append(f"Ingreso a SAP: OK (versión {r.get('Version', '-')}, sesión de {r.get('SessionTimeout', '-')} min)")
    try:
        for nombre, ruta in (("Clientes", "BusinessPartners/$count?$filter=CardType%20eq%20'cCustomer'"),
                             ("Artículos válidos", "Items/$count?$filter=Valid%20eq%20'tYES'"),
                             ("OV abiertas", "Orders/$count?$filter=DocumentStatus%20eq%20'bost_Open'"),
                             ("Entregas (guías) del mes", f"DeliveryNotes/$count?$filter=DocDate%20ge%20'{date.today().replace(day=1).isoformat()}'")):
            try:
                out.append(f"  {nombre}: {sl._req('GET', ruta)}")
            except BusinessError as e:
                out.append(f"  {nombre}: no se pudo leer → {e}")
        try:
            sap_whs = {w.get("WarehouseCode") for w in sl.get_all("Warehouses", {"$select": "WarehouseCode"})}
            hab = [w.code for w in db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True))).scalars()]
            faltan = [c for c in hab if c not in sap_whs]
            out.append(f"  Almacenes en SAP: {len(sap_whs)} · habilitados en el módulo: {len(hab)}"
                       + (f" · NO existen en SAP: {', '.join(faltan)}" if faltan else " · todos existen en SAP"))
        except BusinessError as e:
            out.append(f"  Almacenes: no se pudo leer → {e}")
        try:
            sin = [c for c in (bp.get("FederalTaxID") for bp in sl.get_all("BusinessPartners", {
                "$filter": "CardType eq 'cCustomer'", "$select": "CardCode,FederalTaxID"}))
                   if not (str(c or "").strip())]
            out.append(f"  Clientes sin RUC en SAP (FederalTaxID vacío): {len(sin)} (el módulo usa los dígitos del código si son 8 u 11)")
        except BusinessError as e:
            out.append(f"  RUC de clientes: no se pudo leer → {e}")
    finally:
        try:
            sl.logout()
        except BusinessError:
            pass
    ovs = list(db().execute(select(SalesOrder).where(SalesOrder.origen == "MODULO")).scalars())
    cola = [o for o in ovs if pending_action(o)]
    conf = [o for o in ovs if (o.sap_envio or {}).get("conflicto")]
    err = [o for o in ovs if (o.sap_envio or {}).get("estado") == "ERROR"]
    out.append(f"OV del módulo: {len(ovs)} · en cola para SAP: {len(cola)} · con error: {len(err)} · en conflicto: {len(conf)}")
    for o in err[:5]:
        out.append(f"  OV {o.numero}: {(o.sap_envio or {}).get('error', '')}")
    for o in conf[:5]:
        out.append(f"  OV {o.numero}: {(o.sap_envio or {}).get('conflicto', '')}")
    return out


# ------------------------------------------------------------------ V15: consulta guardada para el stock por lote
STOCK_SQL_CODE = "CPOPS_STOCK_LOTE"
STOCK_SQL = ('SELECT T0."ItemCode", T2."ItemName", T1."DistNumber", T0."WhsCode", T0."Quantity", T1."ExpDate", '
             'T1."MnfDate", T1."InDate" FROM OBTQ T0 INNER JOIN OBTN T1 ON T1."ItemCode" = T0."ItemCode" AND '
             'T1."SysNumber" = T0."SysNumber" INNER JOIN OITM T2 ON T2."ItemCode" = T0."ItemCode" WHERE T0."Quantity" > 0')


def create_stock_query(user=None):
    """Crea (o reutiliza) en el Service Layer la consulta guardada del stock por lote y almacén y la registra en
    «sap_consultas». Solo guarda la consulta en SAP; no modifica datos del negocio."""
    from .core import set_param
    with ServiceLayer() as sl:
        try:
            sl._req("GET", f"SQLQueries('{STOCK_SQL_CODE}')")
            existe = True
        except SapConnectionError:
            raise
        except BusinessError:
            existe = False
        try:
            if not existe:
                sl._req("POST", "SQLQueries", {"SqlCode": STOCK_SQL_CODE, "SqlName": "Stock por lote (módulo de operaciones)",
                                               "SqlText": STOCK_SQL})
            filas = sl.sql_query(STOCK_SQL_CODE)
        except SapConnectionError:
            raise
        except BusinessError as e:
            if "403" in str(e) or "not permitted" in str(e).lower():
                raise BusinessError(
                    f"{e}. El usuario de SAP «{sl.cfg.get('user')}» no tiene autorización para lo que usa la consulta "
                    "(datos maestros de artículos y números de lote) o para crear consultas guardadas. En SAP, con un "
                    "usuario administrador: Gestión → Inicialización sistema → Autorizaciones → Autorizaciones generales; "
                    "a ese usuario déle «Solo lectura» en Inventario → Datos maestros de artículos y en los informes/"
                    "transacciones de números de lote, y «Autorización total» en Informes → Generador de consultas "
                    "(o que un administrador cree la consulta CPOPS_STOCK_LOTE). Luego repita este comando.") from None
            raise
    cfg = dict(param("sap_consultas", {}) or {})
    cfg["STOCK"] = STOCK_SQL_CODE
    set_param("sap_consultas", cfg, user)
    return {"creada": not existe, "filas": len(filas), "ejemplo": filas[0] if filas else None}



# ------------------------------------------------------------------ 10-nov-2026: «Traer de SAP» en segundo plano
JOB_MAX_MIN = 20  # una carga «en curso» por más de esto se considera interrumpida (p. ej. reinicio del servidor)


def _job_key(tipo):
    return f"sap_trabajo_{tipo}"


def job_state(tipo):
    """Estado del último «Traer de SAP» de ese tipo: {estado EN_CURSO/OK/ERROR, inicio, fin, usuario, carga, error}."""
    from ..db import db
    from ..models import Param
    p = db().get(Param, _job_key(tipo))
    j = dict((p.valor or {}).get("v") or {}) if p is not None else {}
    if j.get("estado") == "EN_CURSO":
        try:
            if (datetime.now() - datetime.fromisoformat(j["inicio"])).total_seconds() > JOB_MAX_MIN * 60:
                j["estado"], j["error"] = "ERROR", "Se interrumpió (el servidor se reinició o SAP no respondió). Vuelva a intentarlo."
        except (KeyError, ValueError):
            pass
    return j


def _job_set(tipo, datos):
    from ..db import db
    from ..models import Param
    s = db()
    p = s.get(Param, _job_key(tipo))
    if p is None:
        p = Param(key=_job_key(tipo), valor={"v": datos}, tipo="dict", grupo="Integración SAP",
                  descripcion="Estado del último «Traer de SAP» (interno)", estado="DEFINIDO", fuente="Sistema")
        s.add(p)
    else:
        p.valor = {"v": datos}
    s.commit()


def sync_background(app, tipo, user, upload_dir):
    """Trae el dato de SAP en un hilo aparte: la página responde enseguida y muestra «Trayendo…» hasta que termina
    (las guías o el stock de varios días pueden tardar minutos por el túnel)."""
    import threading
    if tipo not in TIPOS_SAP and tipo not in EXTRAS:
        raise BusinessError("Tipo de dato de SAP no válido.")
    if job_state(tipo).get("estado") == "EN_CURSO":
        raise BusinessError(f"Ya se están trayendo {TIPOS_SAP.get(tipo, 'esos datos').lower()} de SAP; espere a que termine.")
    inicio = datetime.now().isoformat(timespec="seconds")
    uid, nombre = user.id, user.nombre
    _job_set(tipo, {"estado": "EN_CURSO", "inicio": inicio, "usuario": nombre})

    def _run():
        from ..db import SessionLocal, db
        from ..models import User
        with app.app_context():
            try:
                u = db().get(User, uid)
                if tipo in EXTRAS:
                    res = actualizar_todo(u, upload_dir) if tipo == "ACTUALIZAR" else sync_extra(tipo, u)
                    db().commit()
                    _job_set(tipo, {"estado": "OK", "inicio": inicio, "fin": datetime.now().isoformat(timespec="seconds"),
                                    "usuario": u.nombre, "resumen": res})
                    return
                # V46: las recetas pedidas con el botón se confirman solas (lo que no pasa la validación queda excluido)
                b = sync(tipo, u, upload_dir, autoconfirmar=True) if tipo == "BOM" else sync(tipo, u, upload_dir)
                db().commit()
                if tipo == "LIQUIDACION":  # V29: con las liquidaciones se revisa también el balance de peso de las OF
                    try:
                        _job_set("BALANCE_OF", {"estado": "OK", "inicio": inicio, "usuario": u.nombre,
                                                "fin": datetime.now().isoformat(timespec="seconds"),
                                                "resumen": sync_extra("BALANCE_OF", u)})
                        db().commit()
                    except (BusinessError, SapConnectionError):
                        db().rollback()
                _job_set(tipo, {"estado": "OK", "inicio": inicio, "fin": datetime.now().isoformat(timespec="seconds"),
                                "usuario": u.nombre, "carga": b.id if b is not None else None})
            except Exception as e:  # noqa: BLE001  (el error se muestra en la pantalla de Integración SAP)
                db().rollback()
                _job_set(tipo, {"estado": "ERROR", "inicio": inicio, "fin": datetime.now().isoformat(timespec="seconds"),
                                "usuario": nombre, "error": str(e)[:500]})
            finally:
                SessionLocal.remove()

    if app.config.get("TESTING") and not app.config.get("SAP_SEGUNDO_PLANO"):
        _run()  # en las pruebas, en el mismo hilo (resultado inmediato)
    else:
        threading.Thread(target=_run, name=f"sap-{tipo}", daemon=True).start()



# ------------------------------------------------------------------ V26 (11-nov-2026): facturas y notas de crédito
def _docnums(sl, entidad, entries):
    """DocEntry → (DocNum, líneas) de documentos de SAP, pedidos en grupos de 20."""
    out = {}
    entries = sorted({int(e) for e in entries if e})
    for i in range(0, len(entries), 20):
        filtro = " or ".join(f"DocEntry eq {e}" for e in entries[i:i + 20])
        for d in sl.get_all(entidad, {"$filter": filtro, "$select": "DocEntry,DocNum,DocumentLines"}):
            out[d["DocEntry"]] = d
    return out


def rows_facturas(sl, desde=None):
    """Facturas y notas de crédito de clientes de SAP de los últimos «sap_facturas_dias» días, en el formato de la carga
    de Finanzas (número, tipo, RUC, cliente, OV, fechas, moneda, monto, saldo, referencia). Las anuladas no se traen."""
    desde = desde or (date.today() - timedelta(days=int(param("sap_facturas_dias", 60) or 60)))
    sel = ("DocEntry,DocNum,FolioPrefixString,FolioNumber,CardCode,CardName,DocDate,DocDueDate,DocCurrency,DocTotal,"
           "DocTotalFc,PaidToDate,PaidToDateFC,Comments,DocumentLines")
    docs = []
    for tipo, ent in (("NOTA_CREDITO", "CreditNotes"), ("FACTURA", "Invoices")):
        for d in sl.get_all(ent, {"$filter": f"DocDate ge '{desde.isoformat()}' and Cancelled eq 'tNO'", "$select": sel}):
            docs.append((tipo, d))
    # OV de cada documento: directa (líneas basadas en la OV) o a través de la guía (líneas basadas en la entrega)
    entregas = _docnums(sl, "DeliveryNotes", [ln.get("BaseEntry") for _, d in docs for ln in d.get("DocumentLines") or []
                                              if ln.get("BaseType") == 15])
    ov_entries = [ln.get("BaseEntry") for _, d in docs for ln in d.get("DocumentLines") or [] if ln.get("BaseType") == 17]
    ov_entries += [ln.get("BaseEntry") for e in entregas.values() for ln in e.get("DocumentLines") or [] if ln.get("BaseType") == 17]
    ovs = {k: v.get("DocNum") for k, v in _docnums(sl, "Orders", ov_entries).items()}
    folio_fact = {d["DocEntry"]: _folio(d) for t, d in docs if t == "FACTURA"}
    bps = _bp_index(sl, [d.get("CardCode") for _, d in docs])
    filas = []
    for tipo, d in docs:
        ov, ref = "", ""
        for ln in d.get("DocumentLines") or []:
            bt, be = ln.get("BaseType"), ln.get("BaseEntry")
            if bt == 17 and be in ovs:
                ov = ov or ovs[be]
            elif bt == 15 and be in entregas:
                for l2 in entregas[be].get("DocumentLines") or []:
                    if l2.get("BaseType") == 17 and l2.get("BaseEntry") in ovs:
                        ov = ov or ovs[l2["BaseEntry"]]
            elif bt == 13 and be in folio_fact:
                ref = ref or folio_fact[be]
        local = (d.get("DocCurrency") or "").upper() in ("", "S/", "SOL", "SOLES", "PEN", "##")
        total = float(d.get("DocTotal") or 0) if local or not d.get("DocTotalFc") else float(d.get("DocTotalFc") or 0)
        pagado = float(d.get("PaidToDate") or 0) if local or not d.get("DocTotalFc") else float(d.get("PaidToDateFC") or 0)
        bp = bps.get(d.get("CardCode"), {})
        filas.append({"tipo": tipo, "numero": _folio(d), "ruc": _ruc_de(bp) if bp else d.get("CardCode"),
                      "cliente": d.get("CardName") or "", "ov": str(ov or ""), "fecha": _d(d.get("DocDate")),
                      "vencimiento": _d(d.get("DocDueDate")), "moneda": "SOLES" if local else (d.get("DocCurrency") or "USD").upper(),
                      "monto": round(total, 2), "saldo": round(max(total - pagado, 0.0), 2) if tipo == "FACTURA" else None,
                      "referencia": ref})
    return filas


def sync_facturas(user, sl=None, desde=None):
    """Registra en Finanzas las facturas y notas de crédito de SAP (crea las nuevas y actualiza monto y saldo de las
    existentes: SAP es la fuente oficial). Primero las notas de crédito y después las facturas, para que el saldo final
    de cada factura sea el de SAP. Devuelve el resumen."""
    from .finance import register_invoice
    propio = sl is None
    sl = sl or ServiceLayer()
    try:
        if propio:
            sl.login()
        filas = rows_facturas(sl, desde)
        try:  # V29: notas de crédito sobre OV por despachar (si falla, las facturas se registran igual)
            from .sap_v29 import rows_nc_ov
            nc_ov, nc_error = rows_nc_ov(sl, desde), ""
        except BusinessError as e:
            nc_ov, nc_error = [], str(e)
    finally:
        if propio:
            sl.logout()
    ok, errores = 0, []
    from ..db import db
    for f in filas:
        try:
            with db().begin_nested():
                register_invoice(user, f, origen="SAP")
            ok += 1
        except BusinessError as e:
            errores.append(str(e))
    audit(user, "FACTURAS_SAP", "CustomerInvoice", "", {"leidas": len(filas), "registradas": ok, "errores": len(errores)})
    from .notas_credito_ov import aplicar
    nc = aplicar(user, nc_ov)
    if nc_error:
        nc["error"] = nc_error[:300]
    return {"leidas": len(filas), "registradas": ok, "errores": errores[:50], "notas_credito_ov": nc}


# ------------------------------------------------------------------ V27 (11-nov-2026): órdenes de servicio (maquila)
def rows_servicios(sl, desde=None):
    """Órdenes de fabricación/servicio de SAP ligadas a una OV (origen = la OV): para contrastar las OV de maquila, que
    se atienden con una orden y no solo con guías. Últimos «sap_servicios_dias» (90) días."""
    desde = desde or (date.today() - timedelta(days=int(param("sap_servicios_dias", 90) or 90)))
    est = {"boposPlanned": "PLANIFICADA", "boposReleased": "LIBERADA", "boposClosed": "CERRADA", "boposCancelled": "CANCELADA"}
    out = []
    for po in sl.get_all("ProductionOrders", {"$filter": f"PostingDate ge '{desde.isoformat()}'",
                                              "$select": "AbsoluteEntry,DocumentNumber,ItemNo,ProductDescription,PlannedQuantity,"
                                                         "CompletedQuantity,ProductionOrderStatus,ProductionOrderType,"
                                                         "ProductionOrderOriginNumber,ProductionOrderOriginEntry,DueDate"}):
        if not po.get("ProductionOrderOriginNumber"):
            continue
        out.append({"ov": str(po.get("ProductionOrderOriginNumber")), "orden": po.get("DocumentNumber"),
                    "producto": po.get("ItemNo"), "descripcion": po.get("ProductDescription") or "",
                    "planificado": float(po.get("PlannedQuantity") or 0), "completado": float(po.get("CompletedQuantity") or 0),
                    "estado": est.get(po.get("ProductionOrderStatus"), po.get("ProductionOrderStatus") or ""),
                    "tipo": "Especial" if po.get("ProductionOrderType") == "bopotSpecial" else "Estándar",
                    "vence": str(po.get("DueDate") or "")[:10]})
    return out


def sync_servicios(user, sl=None):
    """Guarda la última lectura de órdenes de servicio/fabricación (para la pantalla OV abiertas vs guías)."""
    from .core import set_param
    propio = sl is None
    sl = sl or ServiceLayer()
    try:
        if propio:
            sl.login()
        filas = rows_servicios(sl)
    finally:
        if propio:
            sl.logout()
    set_param("sap_servicios_ultimo", {"ts": datetime.now().isoformat(timespec="minutes"), "filas": filas}, user)
    return {"leidas": len(filas)}


def sync_extra(tipo, user, sl=None):
    """V29: ejecuta una lectura de EXTRAS y devuelve su resumen."""
    if tipo == "FACTURAS":
        return sync_facturas(user, sl)
    if tipo == "SERVICIOS":
        return sync_servicios(user, sl)
    if tipo == "ORDENES":  # V31: historial desde julio, incremental
        from .sap_v31 import sync_historial
        return sync_historial(user, sl)
    if tipo == "BALANCE_OF":
        from .balance_of import sync as sync_balance
        return sync_balance(user, sl)
    if tipo == "RESERVAS":
        from .facturas_reserva import sync as sync_reservas
        return sync_reservas(user, sl)
    raise BusinessError("Tipo de dato de SAP no válido.")


def actualizar_todo(user, upload_dir):
    """V31/V32: botón «Actualizar con SAP» cuando el vigilante no está corriendo: la misma revisión que hace el vigilante
    (solo lo que cambió), forzada."""
    from sqlalchemy import select as _sel
    from ..db import db
    from ..models import User
    from .sap_vigia import ciclo
    u = db().execute(_sel(User).where(User.username == os.environ.get("SAP_SYNC_USER", ""))).scalars().first() or user
    return ciclo(u, upload_dir, forzar=True)