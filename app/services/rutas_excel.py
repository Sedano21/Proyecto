"""V80 (28-nov-2026): el Coordinador de Distribución sube su programación de rutas en Excel.

Pedido del usuario: «está bien que el sistema genere la propuesta de rutas, pero también le debería dejar hacer su
planificación si él la quiere subir por Excel hasta que se acostumbre con el sistema, con chofer, auxiliar, etc.»; a
veces se programa un día antes del despacho.

- La plantilla se descarga para una fecha de despacho y viene llena: las OV por despachar de esa fecha y, si el sistema
  ya propuso rutas, la ruta, la placa y el chofer de esa propuesta. El coordinador solo corrige o completa.
  Trae listas desplegables de placas, choferes y auxiliares (hoja «Datos»).
- Las filas con el mismo valor en «Ruta» forman una ruta (si «Ruta» está vacía, se agrupa por placa).
- Cada ruta se crea con las mismas reglas de la ruta manual (vehículo y chofer libres ese día, SOAT, ausencias, auxiliares
  de despacho activos, OV programables). La OV que estaba en una propuesta del sistema pasa a la ruta del Excel.
- Primero se revisa (nada se guarda) y se ve qué filas tienen problemas; luego se crean las rutas que están bien.
"""
import io
import os
import re
import unicodedata
from collections import OrderedDict
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Driver, Route, RouteStop, SalesOrder, Transfer, User, Vehicle
from . import alerts
from .core import BusinessError, audit, has_perm

COLUMNAS = ["Fecha despacho", "Ruta", "Orden", "OV", "Traslado", "Cliente (referencia)", "Distrito (referencia)",
            "Peso kg (referencia)", "Placa", "Chofer", "Auxiliar 1", "Auxiliar 2", "Hora salida", "Zona",
            "Transporte", "Costo tercero S/", "Proveedor tercero"]
_ALIAS = {
    "fecha": ("FECHA DESPACHO", "FECHA", "FECHA DE DESPACHO", "FECHA ENTREGA"),
    "ruta": ("RUTA", "N° RUTA", "NRO RUTA", "GRUPO", "VIAJE"),
    "orden": ("ORDEN", "SECUENCIA", "PARADA", "N° PARADA"),
    "ov": ("OV", "N° OV", "NRO OV", "ORDEN DE VENTA", "PEDIDO"),
    "traslado": ("TRASLADO", "N° TRASLADO"),
    "placa": ("PLACA", "UNIDAD", "VEHICULO", "VEHÍCULO"),
    "chofer": ("CHOFER", "CONDUCTOR"),
    "aux1": ("AUXILIAR 1", "AUXILIAR", "AUXILIARES", "AUXILIAR(ES)", "AYUDANTE"),
    "aux2": ("AUXILIAR 2", "AYUDANTE 2"),
    "hora": ("HORA SALIDA", "HORA DE SALIDA", "SALIDA", "HR SALIDA PROG", "HR SALIDA", "HORA SALIDA PROGRAMADA",
             "HR SALIDA PROGRAMADA"),
    "zona": ("ZONA",),
    "transporte": ("TRANSPORTE", "TIPO TRANSPORTE"),
    "costo": ("COSTO TERCERO S/", "COSTO TERCERO", "COSTO"),
    "proveedor": ("PROVEEDOR TERCERO", "PROVEEDOR", "TRANSPORTISTA"),
    # V107: datos de referencia que sirven para las entregas sin OV (p. ej. «MUCHAS» en la columna OV)
    "cliente": ("CLIENTE (REFERENCIA)", "CLIENTE", "RAZON SOCIAL"),
    "peso": ("PESO KG (REFERENCIA)", "PESO KG", "PESO", "KG"),
    "destino": ("DISTRITO (REFERENCIA)", "DISTRITO", "DIRECCION", "DESTINO"),
    # V109: viaje de la unidad (1er, 2do…): entre viajes vuelve a la base
    "viaje": ("VIAJE", "N° VIAJE", "Nº VIAJE", "Nª VIAJE", "NRO VIAJE", "NRO. VIAJE", "N. VIAJE", "VUELTA"),
}


def _n(v):
    t = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode()
    return " ".join(t.strip().upper().split())


def _placa(v):
    return _n(v).replace("-", "").replace(" ", "")


def puede(user):
    # V113: también los perfiles que editan rutas cargadas (Coordinador y Asistente de Distribución, Jefe de Operaciones)
    return has_perm(user, "distribucion.programar") or has_perm(user, "distribucion.ruta_editar")


# ------------------------------------------------------------------ catálogos para la plantilla y la lectura
def _vehiculos():
    return list(db().execute(select(Vehicle).where(Vehicle.baja.is_(False)).order_by(Vehicle.placa)).scalars())


def _choferes():
    return list(db().execute(select(Driver).where(Driver.disponible.is_(True)).order_by(Driver.nombre)).scalars())


def _auxiliares():
    return list(db().execute(select(User).where(User.role_code == "AUX_DESPACHO", User.activo.is_(True))
                             .order_by(User.nombre)).scalars())


def _buscar(nombre, lista, campos):
    """Busca por nombre exacto (sin tildes ni mayúsculas); si no, el único que contiene todas las palabras."""
    q = _n(nombre)
    if not q:
        return None
    # V306: «está con otro apodo»: el apodo registrado (Configuración → apodos_personal) es esa persona
    from .core import param as _param
    apodos = {_n(k): v for k, v in (_param("apodos_personal", {}) or {}).items() if k and v}
    if q in apodos:
        q = _n(apodos[q])
    exactos = [x for x in lista if any(_n(getattr(x, c, "")) == q for c in campos)]
    if len(exactos) == 1:
        return exactos[0]
    palabras = q.split()
    parecidos = [x for x in lista if any(all(p in _n(getattr(x, c, "")) for p in palabras) for c in campos)]
    if len(parecidos) == 1:
        return parecidos[0]
    if len(parecidos) > 1 or len(exactos) > 1:
        raise BusinessError(f"«{nombre}» coincide con varias personas: escriba el nombre completo")
    raise BusinessError(f"«{nombre}» no está registrado")


# ------------------------------------------------------------------ plantilla
ESTADOS_PROGRAMABLES = ("REGISTRADA", "APROBADA", "EVALUADA", "EN_PREPARACION", "PREPARADA")


# V121: en la columna OV, «MUCHOS» (o «VARIAS») = varias OV del cliente para esa fecha
VARIAS_OV = {"MUCHOS", "MUCHAS", "VARIAS", "VARIOS", "VARIAS OV", "VARIOS OV"}


def ov_por_programar(fecha):
    """OV abiertas con entrega hasta la fecha que aún no están en una ruta activa, o solo en una propuesta del sistema
    (que el Excel puede tomar). Se programan aunque el picking no haya
    terminado: el coordinador suele programar un día antes)."""
    from .distribution import orders_in_active_route, priority_key
    from .rutas_manual import automatic_proposal
    usados = orders_in_active_route()
    # V96: lo subido prima: también las OV que están en rutas aún no confirmadas (se pasan a la ruta subida)
    en_propuesta = {st.order_id for st in db().execute(select(RouteStop).join(Route).where(Route.estado == "PROPUESTA")).scalars()}
    out = [o for o in db().execute(select(SalesOrder).where(SalesOrder.estado.in_(ESTADOS_PROGRAMABLES))).scalars()
           if (o.id not in usados or o.id in en_propuesta or automatic_proposal(o) is not None)
           and o.modalidad_entrega != "RECOJO"
           and (o.fecha_compromiso is None or o.fecha_compromiso <= fecha)]
    return sorted(out, key=priority_key)


def plantilla(fecha):
    """Excel de programación para la fecha: OV por despachar, propuesta del sistema si la hay y listas desplegables."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    from .orders import order_weight_kg
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(COLUMNAS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="007A3D")
    filas = []
    # lo que el sistema ya propuso para la fecha (para corregirlo en lugar de empezar de cero)
    from .rutas_manual import automatic_proposal
    for o in ov_por_programar(fecha):
        st = automatic_proposal(o)
        r = st.route if st is not None and st.route.fecha == fecha else None
        if r is not None:
            filas.append((f"R{r.id}", st.orden, o, r.vehicle.placa if r.vehicle else "", r.driver.nombre if r.driver else "",
                          [u.nombre for u in (db().get(User, i) for i in (r.auxiliares or [])) if u][:2],
                          r.hora_salida_prog or "", r.zona or ""))
        else:
            filas.append(("", None, o, "", "", [], "", ""))
    filas.sort(key=lambda f: (f[0] == "", f[0], f[1] or 0))
    for ruta, orden, o, placa, chofer, auxs, hora, zona in filas:
        ws.append([fecha, ruta, orden, o.numero, None, o.customer.nombre if o.customer else "",
                   o.distrito or (o.customer.distrito if o.customer else "") or "", round(order_weight_kg(o)[0], 1),
                   placa, chofer, auxs[0] if auxs else "", auxs[1] if len(auxs) > 1 else "", hora, zona, "", None, ""])
    for row in ws.iter_rows(min_row=2, min_col=1, max_col=1):
        row[0].number_format = "DD/MM/YYYY"
    anchos = [14, 8, 7, 14, 9, 34, 18, 10, 11, 28, 24, 24, 10, 16, 11, 12, 22]
    for i, w in enumerate(anchos):
        ws.column_dimensions[chr(65 + i)].width = w
    ws.freeze_panes = "A2"
    # hoja de datos con las listas desplegables
    dt = wb.create_sheet("Datos")
    dt.append(["Placa", "Capacidad kg", "Flota", "Chofer", "Auxiliar", "Transporte"])
    veh, cho, aux = _vehiculos(), _choferes(), _auxiliares()
    n = max(len(veh), len(cho), len(aux), 2)
    tipos = ["CHOFER", "TERCERO"]
    for i in range(n):
        v = veh[i] if i < len(veh) else None
        dt.append([v.placa if v else None, v.capacidad_kg if v else None, ("Propia" if v.propio else "Tercero") if v else None,
                   cho[i].nombre if i < len(cho) else None, aux[i].nombre if i < len(aux) else None,
                   tipos[i] if i < len(tipos) else None])
    ultimo = 1000
    for col, letra, cuantos in (("I", "A", len(veh)), ("J", "D", len(cho)), ("K", "E", len(aux)), ("L", "E", len(aux)),
                                ("O", "F", 2)):
        if cuantos:
            dv = DataValidation(type="list", formula1=f"=Datos!${letra}$2:${letra}${cuantos + 1}", allow_blank=True,
                                showErrorMessage=False)
            ws.add_data_validation(dv)
            dv.add(f"{col}2:{col}{ultimo}")
    ins = wb.create_sheet("Instrucciones")
    for t in ["Una fila por OV (o por traslado). Las filas con el mismo valor en «Ruta» forman una ruta; si «Ruta» está "
              "vacía, se agrupan por placa.",
              "Placa, Chofer y Auxiliares: elija de la lista (hoja «Datos») o escriba el nombre tal como está en el sistema.",
              "Fecha despacho: dd/mm/aaaa. Puede programar días antes del despacho, no fechas pasadas.",
              "Orden: el orden de visita (1, 2, 3…). Hora salida: 7:30, 0730 o 07:30.",
              "Transporte: CHOFER (unidad y chofer de la empresa, por defecto) o TERCERO (indique costo y proveedor).",
              "Cliente, distrito y peso son solo de referencia: el sistema usa los de la OV.",
              "Si una OV estaba en una ruta propuesta por el sistema, pasa a la ruta del Excel. Las rutas ya confirmadas no "
              "se tocan: modifíquelas en el módulo.",
              "Al subir el archivo, primero se revisa y se muestran los problemas por fila; nada se guarda hasta confirmar."]:
        ins.append([t])
    ins.column_dimensions["A"].width = 120
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ lectura
# V105: «1ER VIAJE», «2DO VIAJE», «3er viaje», «VIAJE 2»: es el viaje (vuelta) de la unidad, no un número de ruta
_VIAJE = re.compile(r"^(\d+)\s*(?:ER|ERO|DO|RO|TO|VO|MO|NO|O|°|º|\.)?\s*VIAJE$|^VIAJE\s*(\d+)$")


# V109: también en palabras («SEGUNDO VIAJE», «TERCER VIAJE», «VIAJE CUARTO»)
_ORDINALES = {"PRIMER": 1, "PRIMERO": 1, "SEGUNDO": 2, "TERCER": 3, "TERCERO": 3, "CUARTO": 4, "QUINTO": 5,
              "SEXTO": 6, "SEPTIMO": 7, "SETIMO": 7, "OCTAVO": 8}
_VIAJE_PAL = re.compile(r"^(" + "|".join(_ORDINALES) + r")\s+VIAJE$|^VIAJE\s+(" + "|".join(_ORDINALES) + r")$")


def _viaje(v):
    """Número de viaje («1ER VIAJE», «2° VIAJE», «SEGUNDO VIAJE» → 1, 2, 2) o None si el texto no es un viaje."""
    t = " ".join(_n(v).replace("°", "").replace("º", "").split()) if v is not None else ""
    if isinstance(v, int) and not isinstance(v, bool):
        return v if v > 0 else None
    m = _VIAJE.match(t) or _VIAJE.match(_n(v))
    if m:
        return int(m.group(1) or m.group(2))
    m = _VIAJE_PAL.match(t)
    return _ORDINALES[m.group(1) or m.group(2)] if m else None


def _con_combinadas(ws, max_row=None):
    """Filas de la hoja con el valor de cada celda combinada repetido en todas sus celdas (p. ej. la unidad que abarca
    todas las filas de sus viajes). Solo se completan las celdas vacías."""
    filas = [list(r) for r in ws.iter_rows(values_only=True, max_row=max_row)]
    for rng in ws.merged_cells.ranges:
        v = ws.cell(rng.min_row, rng.min_col).value
        for rr in range(rng.min_row, min(rng.max_row, len(filas)) + 1):
            fila = filas[rr - 1]
            for cc in range(rng.min_col, rng.max_col + 1):
                if cc - 1 < len(fila) and fila[cc - 1] is None:
                    fila[cc - 1] = v
    return filas


def _fecha(v, defecto=None):
    if v in (None, ""):
        if defecto is None:
            raise BusinessError("falta la fecha de despacho")
        return defecto
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = str(v).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    raise BusinessError(f"fecha no válida «{t}» (use dd/mm/aaaa)")


def _txt(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if hasattr(v, "strftime") and not isinstance(v, (date, datetime)):  # hora de Excel
        return v.strftime("%H:%M")
    return str(v).strip()


def fecha_del_archivo(path):
    """V305: «la carga de unidades no coincide con el cuadro de despacho»: la programación del 22/12 (lo dice el Excel en
    sus primeras filas: «MARTES · 22/12/2026») se subió el 21/12 y la pantalla usaba la fecha de hoy: las rutas quedaron
    del 21/12. La fecha que trae el archivo (en sus primeras 4 filas, antes del encabezado) manda. None si no trae."""
    import re
    from datetime import datetime as _dt
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".xlsx", ".xlsm"):
        return None
    try:
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=True, read_only=True)
        ws = wb["Programacion"] if "Programacion" in wb.sheetnames else wb.worksheets[0]
        filas = [r for _, r in zip(range(4), ws.iter_rows(values_only=True))]
        wb.close()
    except Exception:  # noqa: BLE001
        return None
    for r in filas:
        for v in r or ():
            if isinstance(v, _dt):
                return v.date()
            if isinstance(v, date):
                return v
            m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", str(v or ""))
            if m:
                try:
                    return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
                except ValueError:
                    continue
    return None


def leer(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        import csv
        with open(path, "rb") as f:
            texto = f.read().decode("utf-8-sig", errors="replace")
        dial = csv.Sniffer().sniff(texto[:2000], delimiters=",;\t") if texto.strip() else csv.excel
        filas = list(csv.reader(io.StringIO(texto), dial))
    else:
        from openpyxl import load_workbook
        try:
            wb = load_workbook(path, data_only=True)
        except Exception:  # noqa: BLE001 - archivo dañado o de otro tipo
            raise BusinessError("No se pudo leer el archivo: use la plantilla en Excel (.xlsx) o CSV.") from None
        ws = wb["Programacion"] if "Programacion" in wb.sheetnames else wb.worksheets[0]
        filas = _con_combinadas(ws)
        wb.close()
    # la cabecera puede no estar en la primera fila (títulos arriba): se busca en las primeras 10
    cab_i, idx = None, {}
    for i, r in enumerate(filas[:10]):
        cab = [_n(h) for h in r]
        if "CLIENTE" in cab and "PERSONAL" in cab:
            break  # V105: es el formato de programación de la empresa (aunque traiga OV y UNIDAD/PLACA): se lee aparte
        m = {}
        for clave, nombres in _ALIAS.items():
            for nom in nombres:
                if _n(nom) in cab:
                    m[clave] = cab.index(_n(nom))
                    break
        # V114: variantes de encabezado («Nª VIAJE», «AUXILIAR(ES)», «HR SALIDA PROG»): se reconocen por la palabra clave
        usadas = set(m.values())
        for clave, palabra in (("viaje", "VIAJE"), ("aux1", "AUXILIAR"), ("hora", "SALIDA")):
            if clave not in m:
                j = next((j for j, h in enumerate(cab) if palabra in h and j not in usadas), None)
                if j is not None:
                    m[clave] = j
                    usadas.add(j)
        if "placa" in m and ("ov" in m or "traslado" in m):
            cab_i, idx = i, m
            break
    if cab_i is None:
        raise BusinessError("No se encontraron las columnas «OV» y «Placa». Use la plantilla del módulo.")
    out = []
    for n, r in enumerate(filas[cab_i + 1:], start=cab_i + 2):
        d = {k: (r[i] if i < len(r) else None) for k, i in idx.items()}
        if not _txt(d.get("ov")) and not _txt(d.get("traslado")) and not _txt(d.get("cliente")):
            continue
        out.append({"fila": n, **d})
    if not out:
        raise BusinessError("El archivo no tiene filas con OV o traslado.")
    return out


# ------------------------------------------------------------------ revisión y creación
def _agrupar(filas, fecha_defecto):
    veh = {_placa(v.placa): v for v in _vehiculos()}
    cho, aux = _choferes(), _auxiliares()
    grupos, errores = OrderedDict(), []
    vistos_ov = {}
    viaje_actual = {}  # V109/V111: viaje vigente de cada unidad (las filas sin viaje siguen en el anterior)
    for r in filas:
        try:
            fecha = _fecha(r.get("fecha"), fecha_defecto)
            placa = _placa(r.get("placa"))
            ruta_txt = _txt(r.get("ruta"))
            viaje = _viaje(ruta_txt)
            if viaje is not None and placa:  # V105: «1ER VIAJE» es la vuelta de la unidad, no una ruta entre unidades
                ruta_txt = ""
            if viaje is None:
                viaje = _viaje(r.get("viaje"))
            clave = (fecha, _n(ruta_txt) or f"PLACA {placa}" if placa or ruta_txt else None)
            if clave[1] is None:
                raise BusinessError("indique la ruta o la placa")
            # V109: las filas sin viaje escrito siguen en el viaje anterior de la misma unidad (el 1ro al empezar)
            viaje = viaje or viaje_actual.get(clave, 1)
            viaje_actual[clave] = viaje
            # V111: cada viaje de la unidad es una ruta propia (su revisión de carga y su salida)
            g = grupos.setdefault(clave + (viaje,), {"fecha": fecha, "ruta": ruta_txt or placa, "filas": [], "ov": [],
                                                     "traslados": [], "orden": [], "placa": "", "chofer": "", "aux": [],
                                                     "hora": "", "zona": "", "transporte": "", "costo": "", "proveedor": "",
                                                     "errores": [], "avisos": [], "viajes": [viaje], "libre": [],
                                                     "viaje_de": {}, "seq": 0, "pos_de": {}, "viaje": viaje,
                                                     "unidad": clave})
            g["filas"].append(r["fila"])
            for k, campo in (("placa", "placa"), ("chofer", "chofer"), ("hora", "hora"), ("zona", "zona"),
                             ("transporte", "transporte"), ("costo", "costo"), ("proveedor", "proveedor")):
                v = _txt(r.get(campo))
                if not v:
                    continue
                if g[k] and _n(g[k]) != _n(v) and (k != "placa" or _placa(g[k]) != _placa(v)):
                    # V112: no se detiene la carga: se usa el primero y se avisa
                    aviso = f"Fila {r['fila']}: la ruta «{g['ruta']}» tiene dos valores de {k} («{g[k]}» y «{v}»): se usa «{g[k]}»."
                    if aviso not in g["avisos"]:
                        g["avisos"].append(aviso)
                    continue
                g[k] = v
            for k in ("aux1", "aux2"):
                for nom in [x.strip() for x in _txt(r.get(k)).replace(";", ",").replace("/", ",").split(",") if x.strip()]:
                    if _n(nom) not in [_n(a) for a in g["aux"]]:
                        g["aux"].append(nom)
            ovn = _txt(r.get("ov"))
            o = _ov_por_numero(ovn) if ovn else None  # V107: también por el número de SAP
            if ovn and o is None and _n(ovn) in VARIAS_OV and _txt(r.get("cliente")):
                # V121: «MUCHOS» en la columna OV = varias OV del cliente: se toman sus OV con despacho para esa fecha
                # (la programación se hace un día antes) que aún no estén en otra ruta del archivo
                cli = _n(r.get("cliente"))
                cand = [x for x in ov_por_programar(fecha) if x.customer is not None and x.id not in vistos_ov
                        and (x.fecha_compromiso is None or x.fecha_compromiso == fecha)
                        and (cli in _n(x.customer.nombre) or (_n(x.customer.nombre) in cli and len(_n(x.customer.nombre)) >= 4))]
                if cand:
                    for x in cand:
                        vistos_ov[x.id] = (r["fila"], clave + (viaje,))
                        g["seq"] += 1
                        g["viaje_de"][x.id], g["pos_de"][x.id] = viaje, g["seq"]
                        g["ov"].append((999, len(g["ov"]), x))
                    g["avisos"].append(f"Fila {r['fila']}: «{ovn}» para {_txt(r.get('cliente'))}: se tomaron sus OV con despacho "
                                       f"el {fecha:%d/%m/%Y}: " + ", ".join(x.numero for x in cand) + ". Revíselas.")
                    continue
            if not _txt(r.get("traslado")) and ((ovn and o is None) or (not ovn and _txt(r.get("cliente")))):
                # V107: OV que no está en el módulo (p. ej. «MUCHAS») o fila sin OV: entrega sin OV; la OV se asigna después
                cli = _txt(r.get("cliente"))
                if not ovn and any(oo.customer is not None and _n(cli) and _n(cli) in _n(oo.customer.nombre)
                                   for _, _, oo in g["ov"]):
                    continue  # otra fila (otro producto) de un cliente cuya OV ya está en la ruta
                try:
                    kg = float(str(r.get("peso")).replace(",", ".")) if r.get("peso") not in (None, "") else 0.0
                except ValueError:
                    kg = 0.0
                desc = " · ".join(x for x in ((f"OV {ovn}" if ovn else ""), cli) if x) or "Entrega sin OV"
                g["seq"] += 1
                g["libre"].append({"descripcion": desc, "destino": _txt(r.get("destino")), "kg": round(kg, 2) or "",
                                   "sin_ov": True, "viaje": viaje, "pos": g["seq"],
                                   **({"ov_num": ovn, "motivo": MOTIVO_NO_LLEGO} if ovn and ovn.isdigit() else {})})
                if ovn:
                    g["avisos"].append(f"Fila {r['fila']}: «{ovn}» no es una OV del módulo: va como entrega sin OV "
                                       "(asígnele la OV después en la ruta).")
                continue
            if o is not None and o.estado in YA_DESPACHADA and not _txt(r.get("traslado")):
                if any(x.get("saldo_de") == o.id for x in g["libre"]):
                    continue  # otra fila (otro producto) del mismo saldo
                try:
                    kg = float(str(r.get("peso")).replace(",", ".")) if r.get("peso") not in (None, "") else 0.0
                except ValueError:
                    kg = 0.0
                _saldo(g, ovn, o, _txt(r.get("cliente")), round(kg, 2), _txt(r.get("destino")), r["fila"])
                g["seq"] += 1
                g["libre"][-1].update(viaje=viaje, pos=g["seq"])
                continue
            if o is not None:
                if o.id in vistos_ov:
                    if vistos_ov[o.id][1] == clave + (viaje,):
                        continue  # V107: otra fila (otro producto) de la misma OV en la misma unidad: una sola parada
                    if vistos_ov[o.id][1][:-1] == clave:
                        # V111: parte de la OV va en otro viaje de la misma unidad: se lleva como entrega sin OV
                        if not any(x.get("parte_de") == o.id for x in g["libre"]):
                            try:
                                kg = float(str(r.get("peso")).replace(",", ".")) if r.get("peso") not in (None, "") else 0.0
                            except ValueError:
                                kg = 0.0
                            g["seq"] += 1
                            g["libre"].append({"descripcion": f"OV {ovn} (parte) · {_txt(r.get('cliente')) or (o.customer.nombre if o.customer else '')}".strip(" ·"),
                                               "destino": _txt(r.get("destino")), "kg": round(kg, 2) or "", "sin_ov": True,
                                               "viaje": viaje, "pos": g["seq"], "parte_de": o.id})
                            g["avisos"].append(f"Fila {r['fila']}: la OV {ovn} también va en otro viaje de la unidad: esta "
                                               "parte se lleva como entrega sin OV (regularícela en la ruta).")
                        continue
                    # V112: la misma OV en otra unidad: aquí va como entrega sin OV, con aviso (no detiene la carga)
                    g["seq"] += 1
                    g["libre"].append({"descripcion": f"OV {ovn} · {_txt(r.get('cliente')) or (o.customer.nombre if o.customer else '')}".strip(" ·"),
                                       "destino": _txt(r.get("destino")), "kg": "", "sin_ov": True, "viaje": viaje,
                                       "pos": g["seq"]})
                    g["avisos"].append(f"Fila {r['fila']}: la OV {ovn} está en dos rutas del archivo (también en la fila "
                                       f"{vistos_ov[o.id][0]}): aquí va como entrega sin OV.")
                    continue
                vistos_ov[o.id] = (r["fila"], clave + (viaje,))
                g["seq"] += 1
                g["viaje_de"][o.id], g["pos_de"][o.id] = viaje, g["seq"]
                try:
                    orden = float(_txt(r.get("orden")) or 0)
                except ValueError:
                    orden = 0
                g["ov"].append((orden or 999, len(g["ov"]), o))
            trn = _txt(r.get("traslado")).lstrip("#")
            if trn:
                t = db().get(Transfer, int(trn)) if trn.isdigit() else None
                if t is None:  # V112: aviso, no detiene la carga
                    g["avisos"].append(f"Fila {r['fila']}: el traslado {trn} no existe: queda fuera de la ruta.")
                else:
                    g["traslados"].append(t)
        except BusinessError as e:
            errores.append({"fila": r["fila"], "texto": str(e)})
    _viajes_por_unidad(grupos)
    # validaciones entre rutas (cada ruta se revisa sola, así que se cruzan aquí)
    usados_v, usados_d = {}, {}
    for g in grupos.values():
        try:
            # V107: la placa puede venir con la marca («MITSUBISHI AWT 415» → AWT-415)
            g["vehicle"] = (veh.get(_placa(g["placa"])) or _vehiculo_de(g["placa"], veh)) if g["placa"] else None
            if g["vehicle"] is None and (es_externo(g["placa"]) or es_externo(g["transporte"])):
                g["externo"] = True  # V108: transporte externo: la placa y el chofer se regularizan después
                g["avisos"].append("Transporte externo: registre la placa, el chofer y el costo cuando se los den.")
            elif g["placa"] and g["vehicle"] is None:  # V112: aviso; la ruta se carga sin unidad
                g["avisos"].append(f"La placa {g['placa']} no está en Flota: la ruta se carga sin unidad (regístrela y "
                                   "asígnela en la ruta).")
            try:
                g["driver"] = _buscar(g["chofer"], cho, ("nombre", "documento", "licencia")) if g["chofer"] else None
            except BusinessError:  # V107: el chofer se completa después en la ruta
                g["driver"] = None
                g["avisos"].append(f"Chofer «{g['chofer']}» no está registrado como conductor en Flota: asígnelo en la ruta.")
            # V105: el auxiliar puede completarse después: si no está registrado, se avisa y la ruta se carga igual
            g["aux_ids"], encontrados = [], []
            for a in g["aux"]:
                try:
                    x = _buscar(a, aux, ("nombre", "username"))
                    if x.id not in g["aux_ids"]:
                        g["aux_ids"].append(x.id)
                        encontrados.append(x.nombre)
                except BusinessError:
                    g["avisos"].append(f"Auxiliar «{a}» no está registrado como auxiliar de despacho: asígnelo después en la ruta.")
            g["aux"] = encontrados
            if g["vehicle"] is not None:
                k = (g["fecha"], g["vehicle"].id, g.get("viaje") or 1)
                if k in usados_v:  # V112: la segunda queda sin unidad, con aviso
                    g["avisos"].append(f"La placa {g['vehicle'].placa} está en dos rutas del archivo ({usados_v[k]} y "
                                       f"{g['ruta']}): esta se carga sin unidad (asígnela o indique el n.° de viaje).")
                    g["vehicle"] = None
                else:
                    usados_v[k] = g["ruta"]
            if g["driver"] is not None:
                k = (g["fecha"], g["driver"].id, g.get("viaje") or 1)
                if k in usados_d:  # V112: la segunda queda sin chofer, con aviso
                    g["avisos"].append(f"{g['driver'].nombre} está en dos rutas del archivo ({usados_d[k]} y {g['ruta']}): "
                                       "esta se carga sin chofer.")
                    g["driver"] = None
                else:
                    usados_d[k] = g["ruta"]
        except BusinessError as e:
            g["errores"].append(str(e))
    return grupos, errores


def _viajes_por_unidad(grupos):
    """V111: los viajes de una misma unidad son rutas propias. Los que no repiten la placa, el chofer o el auxiliar
    toman los del viaje anterior de la unidad, y cada uno lleva su n.° de viaje en el nombre y un aviso."""
    from .ruta_puntos import texto_viaje
    por_unidad = OrderedDict()
    for g in grupos.values():
        por_unidad.setdefault(g.get("unidad") or id(g), []).append(g)
    for gs in por_unidad.values():
        if len(gs) < 2:
            continue
        gs.sort(key=lambda x: x.get("viaje") or 1)
        base = gs[0]
        nombre = base["ruta"]
        for g in gs:
            g["n_viajes"] = len(gs)
            for k in ("placa", "chofer", "transporte", "proveedor"):
                if not g.get(k) and base.get(k):
                    g[k] = base[k]
            if not g.get("aux") and base.get("aux"):
                g["aux"] = list(base["aux"])
            g["ruta"] = f"{nombre} · {texto_viaje(g.get('viaje') or 1)}"
            g["avisos"].insert(0, f"{texto_viaje(g.get('viaje') or 1).capitalize()} de {len(gs)} de la unidad: es una ruta "
                                  "propia, con su revisión de carga y su salida (al terminar vuelve a la base).")


def _sin_bloqueos(g, res, formato):
    """V112: «permite subir la ruta y solo alerta los errores, no bloquees la carga». Antes de crear la ruta se revisa
    cada parte por separado y lo que no se puede usar se deja de lado con un aviso (la ruta se crea igual):
    - OV que no se puede programar (ya está en otra ruta activa, en borrador, bloqueada…) → entrega sin OV;
    - unidad o chofer que ya tienen otra ruta ese día (mismo viaje) → la ruta queda sin unidad o sin chofer;
    - auxiliar no disponible ese día → sin ese auxiliar; traslado que no se puede llevar → fuera de la ruta."""
    from .rutas_manual import _auxiliares as _aux_ok, _driver_free, _orders_ok, _transfers_ok, _vehicle_free, peso_ov
    fecha, viaje = g["fecha"], (g.get("viaje") or 1) if (g.get("n_viajes") or 1) > 1 else None

    def _aviso(t):
        if t not in res["avisos"]:
            res["avisos"].append(t)
    quedan = []
    for t in sorted(g["ov"], key=lambda x: (x[0], x[1])):
        o = t[2]
        try:
            _orders_ok([o.id])
            quedan.append(t)
        except BusinessError as e:
            cli = o.customer.nombre if o.customer else ""
            kg = round(peso_ov(o) or 0, 2)
            item = {"descripcion": f"OV {o.numero} · {cli}".strip(" ·"), "destino": o.distrito or "", "kg": kg or "",
                    "sin_ov": True, "orden": t[0], "pos": (g.get("pos_de") or {}).get(o.id, t[0]),
                    "ov_num": o.numero, "motivo": str(e).rstrip("."),
                    "viaje": (g.get("viaje_de") or {}).get(o.id) or g.get("viaje")}
            g["libre"].append(item)
            res["libre"].append(f"{item['descripcion']}" + (f" · {kg} kg" if kg else ""))
            _aviso(f"{str(e).rstrip('.')}: va como entrega sin OV (regularícela en la ruta).")
    if len(quedan) != len(g["ov"]):
        g["ov"] = quedan
        res["ov"] = [o.numero for _, _, o in quedan]
    if g.get("vehicle") is not None:
        try:
            _vehicle_free(g["vehicle"], fecha, viaje=viaje)
        except BusinessError as e:
            _aviso(f"{str(e).rstrip('.')}. La ruta se carga sin unidad: asígnela en la ruta (o indique el n.° de viaje).")
            g["vehicle"] = None
    if g.get("driver") is not None:
        try:
            _driver_free(g["driver"], fecha, viaje=viaje)
        except BusinessError as e:
            _aviso(f"{str(e).rstrip('.')}. La ruta se carga sin chofer: asígnelo en la ruta.")
            g["driver"] = None
    ok_aux = []
    for a in g.get("aux_ids") or []:
        try:
            ok_aux += _aux_ok([a], fecha)
        except BusinessError as e:
            _aviso(f"{str(e).rstrip('.')}: la ruta se carga sin ese auxiliar.")
    g["aux_ids"] = ok_aux
    ok_tr = []
    for t in g.get("traslados") or []:
        try:
            _transfers_ok([t.id])
            ok_tr.append(t)
        except BusinessError as e:
            _aviso(f"{str(e).rstrip('.')}: queda fuera de la ruta.")
    g["traslados"] = ok_tr


def _datos(g):
    tipo = _n(g["transporte"]) or "CHOFER"
    tipo = "TERCERO" if tipo.startswith("TERC") or tipo.startswith("EXTER") else "CHOFER"
    libre = g.get("libre") or []
    return {"vehicle_id": g["vehicle"].id if g.get("vehicle") else "", "driver_id": g["driver"].id if g.get("driver") else "",
            "tipo_transportista": tipo, "costo_tercero": g["costo"], "proveedor_tercero": g["proveedor"],
            "hora_salida": g["hora"], "zona": g["zona"], "externo_pendiente": bool(g.get("externo")),
            "viaje": (g.get("viaje") or 1) if (g.get("n_viajes") or 1) > 1 else "",
            # V90: clientes del formato de la empresa sin OV: carga sin OV (qué se lleva, a dónde y kg)
            "libre_desc": [(x["descripcion"] + (f" · cita {x['cita']}" if x.get("cita") else ""))[:200] for x in libre],
            "libre_destino": [x.get("destino", "")[:200] for x in libre],
            "libre_kg": [str(x.get("kg") or "") for x in libre]}


def procesar(user, path, fecha_defecto=None, aplicar=False, nombre_archivo=""):
    """Revisa (aplicar=False: no guarda nada) o crea las rutas del archivo. Devuelve el resumen por ruta y por fila."""
    if not puede(user):
        raise BusinessError("La programación de rutas la sube Distribución.")
    from .rutas_manual import create_manual
    omitidos = []
    from . import rutas_imagen
    if rutas_imagen.es_imagen(path):  # V91: foto o captura de la programación (formato de la empresa)
        grupos, errores, omitidos = _agrupar_empresa(rutas_imagen.leer(path), fecha_defecto)
        formato = "imagen"
    else:
        grupos = None
    try:
        if grupos is None:
            grupos, errores = _agrupar(leer(path), fecha_defecto)
            formato = "plantilla"
    except BusinessError as e:
        if "No se encontraron las columnas" not in str(e):
            raise
        grupos, errores, omitidos = _agrupar_empresa(leer_empresa(path), fecha_defecto)  # V90: formato de la empresa
        formato = "empresa"
    rutas, creadas = [], []
    for g in grupos.values():
        res = {"ruta": g["ruta"], "fecha": g["fecha"], "filas": g["filas"], "placa": g["vehicle"].placa if g.get("vehicle") else g["placa"],
               "chofer": g["driver"].nombre if g.get("driver") else g["chofer"], "auxiliares": g["aux"],
               "ov": [o.numero for _, _, o in sorted(g["ov"], key=lambda x: (x[0], x[1]))],
               "traslados": [t.id for t in g["traslados"]], "hora": g["hora"], "errores": list(g["errores"]), "id": None,
               "peso": 0.0, "avisos": list(g.get("avisos") or []), "viajes": [], "viaje": g.get("viaje") or 1,
               "libre": [f"{x['descripcion']}" + (f" ({x['destino']})" if x.get("destino") else "")
                         + (f" · {x['kg']} kg" if x.get("kg") else "") + (f" · cita {x['cita']}" if x.get("cita") else "")
                         for x in g.get("libre") or []]}
        if not res["errores"]:
            sp = db().begin_nested()
            try:
                # V96: lo que se sube en Excel o imagen prima: reemplaza las rutas aún no confirmadas de ese día que
                # proponía el sistema (o que venían de una carga anterior) con la misma unidad o el mismo chofer
                reemplazadas = _reemplazar(user, g, {x.id for x in creadas})
                if reemplazadas:
                    res["avisos"].append("Reemplaza la(s) ruta(s) " + ", ".join(f"#{i}" for i in reemplazadas)
                                         + " programada(s) antes (lo subido prima; las que ya salieron no se tocan).")
                _sin_bloqueos(g, res, formato)  # V112: lo que impedía crear la ruta pasa a ser un aviso
                ords = [o.id for _, _, o in sorted(g["ov"], key=lambda x: (x[0], x[1]))]
                # V107: lo subido se carga aunque falte la unidad o el chofer (se completan en la ruta)
                from .ruta_puntos import num_viaje
                vde = {k: num_viaje(v) for k, v in (g.get("viaje_de") or {}).items()}
                vlib = [num_viaje(x.get("viaje")) for x in g.get("libre") or []]
                con_viajes = len(set(vde.values()) | set(vlib)) > 1
                r = create_manual(user, g["fecha"], _datos(g), ords, [t.id for t in g["traslados"]], g["aux_ids"],
                                  sin_unidad_ok=True, viajes={"ov": vde, "libre": vlib} if con_viajes else None)
                if formato in ("empresa", "imagen"):  # V99: el orden de las filas del archivo, con y sin OV
                    pos = {o.id: p for p, _, o in g["ov"]}
                    for st in r.stops:
                        st.orden = pos.get(st.order_id, st.orden)
                    libre_g = g.get("libre") or []
                    r.carga_libre = [dict(x, orden=libre_g[i]["orden"], sin_ov=True,
                                          **({"cita": libre_g[i]["cita"]} if libre_g[i].get("cita") else {}))
                                     if i < len(libre_g) else x for i, x in enumerate(r.carga_libre or [])]
                    db().flush()
                if formato == "plantilla" and not con_viajes and g.get("libre") and g.get("pos_de") \
                        and all(t[0] == 999 for t in g["ov"]):
                    # V117: el orden de visita es el de las filas del Excel (con y sin OV intercaladas), salvo que el
                    # archivo traiga la columna «Orden»; antes las paradas con OV iban primero
                    from .ruta_puntos import renumerar
                    pos_de, libre_g = g["pos_de"], g["libre"]
                    for st in r.stops:
                        st.orden = pos_de.get(st.order_id, st.orden)
                    r.carga_libre = [dict(x, orden=libre_g[i].get("pos", 1000 + i)) if i < len(libre_g) else x
                                     for i, x in enumerate(r.carga_libre or [])]
                    renumerar(r)
                    db().flush()
                if con_viajes:  # V109: primero el 1er viaje, luego el 2do… (vuelve a la base entre viajes)
                    from .ruta_puntos import renumerar, viajes as _viajes_ruta
                    if formato == "plantilla":
                        pos_de, libre_g = g.get("pos_de") or {}, g.get("libre") or []
                        for st in r.stops:
                            st.orden = pos_de.get(st.order_id, st.orden)
                        r.carga_libre = [dict(x, orden=libre_g[i].get("pos", 1000 + i)) if i < len(libre_g) else x
                                         for i, x in enumerate(r.carga_libre or [])]
                    renumerar(r)
                    db().flush()
                    res["viajes"] = [{"texto": v["texto"], "kg": v["kg"], "excede": v["excede"],
                                      "clientes": [("OV " + p["ov"]) if p["ov"] else p["cliente"] for p in v["puntos"]]}
                                     for v in _viajes_ruta(r)]
                if r.vehicle is not None:  # V107: el SOAT no bloquea, pero se pide registrarlo
                    from .fleet import soat_status
                    ok_soat, txt_soat = soat_status(r.vehicle, r.fecha)
                    if not ok_soat:
                        aviso_soat = f"Registre el SOAT de {r.vehicle.placa} en Flota ({txt_soat})."
                        if aviso_soat not in res["avisos"]:
                            res["avisos"].append(aviso_soat)
                if reemplazadas:  # V150: lo que el chofer y Almacén ya registraron pasa a la ruta nueva
                    from .rutas_traspaso import elegir_anterior, traspasar
                    anterior = elegir_anterior(reemplazadas, r)
                    if anterior is not None:
                        pasado = traspasar(user, anterior, r)
                        if pasado:
                            res["avisos"].append(f"Se conservó lo registrado en la ruta #{anterior.id}: "
                                                 + ", ".join(pasado) + ".")
                _marcar_libres(r, g.get("libre") or [])  # V123: por qué va sin OV y qué OV esperar
                res["peso"] = round(r.peso_total or 0, 1)
                res["avisos"] += [a for a in (r.advertencias or []) if a not in res["avisos"]]
                if con_viajes:  # V109: con varios viajes la capacidad se compara con cada viaje
                    for v in res.get("viajes") or []:
                        if v["excede"]:
                            res["avisos"].append(f"Sobrecarga en el {v['texto']}: {v['kg']:,.0f} kg en {r.vehicle.placa} "
                                                 f"({r.vehicle.capacidad_kg:,.0f} kg).")
                elif r.vehicle and r.vehicle.capacidad_kg and (r.peso_total or 0) > r.vehicle.capacidad_kg + 1e-9:
                    res["avisos"].append(f"Sobrecarga: {r.peso_total:,.0f} kg en {r.vehicle.placa} ({r.vehicle.capacidad_kg:,.0f} kg).")
                if aplicar:
                    r.advertencias = list(r.advertencias or []) + [(f"Programada desde la imagen {nombre_archivo or ''}" if formato == "imagen"
                                                                        else f"Programada desde el Excel {nombre_archivo or ''}").strip()]
                    for o in g.get("saldos") or []:  # V108: saldo de una OV ya despachada: se avisa para regularizarla
                        alerts.emit("DIST_PROGRAMACION", f"OV {o.numero} ({o.estado.lower().replace('_', ' ')}) programada otra vez: saldo pendiente",
                                    f"La ruta #{r.id} del {r.fecha:%d/%m/%Y} lleva un saldo de la OV {o.numero}"
                                    + (f" ({o.customer.nombre})" if o.customer else "") + " como entrega sin OV. "
                                    "Verifique el despacho parcial y regularice la OV (o su nueva OV) en la ruta.",
                                    "Route", r.id, dedup_key=f"SALDO_OV:{o.id}:{r.fecha.isoformat()}", creado_por=user)
                    sp.commit()
                    res["id"] = r.id
                    creadas.append(r)
                else:
                    sp.rollback()
            except BusinessError as e:
                sp.rollback()
                res["errores"].append(str(e))
        rutas.append(res)
    if aplicar and creadas:
        fechas = sorted({r.fecha for r in creadas})
        for f in fechas:
            rs = [r for r in creadas if r.fecha == f]
            alerts.emit("DIST_PROGRAMACION", f"Programación de distribución {f:%d/%m/%Y}: {len(rs)} ruta(s) cargadas por Excel",
                        "; ".join(f"Ruta #{r.id} {r.vehicle.placa if r.vehicle else '-'} "
                                  f"{r.driver.nombre if r.driver else ''} ({len(r.stops)} OV, {r.peso_total or 0:,.0f} kg)"
                                  for r in rs), "Route", rs[0].id, creado_por=user)
        for r in creadas:  # V96: a cada chofer y auxiliar le llega su ruta
            avisar_personal(user, r)
        audit(user, "RUTAS_EXCEL", "Route", nombre_archivo or "excel",
              {"rutas": [r.id for r in creadas], "errores": errores[:50]})
    return {"rutas": rutas, "errores": errores, "creadas": [r.id for r in creadas], "formato": formato,
            "omitidos": omitidos,
            "ok": sum(1 for x in rutas if not x["errores"]), "con_error": sum(1 for x in rutas if x["errores"])}



# ------------------------------------------------------------------ V90: formato de programación de la empresa
"""V90 (01-dic-2026): «en la parte de suba su programación debe poder subirse en ese formato en Excel, para que lo
reconozca, y no pedir obligatorio placa ni OV sino permitir subir el archivo».

Formato que Distribución usa a diario: columna TRANSPORTE (la unidad, p. ej. «HYUNDAI CBB883», en celdas combinadas que
abarcan sus filas) y, por cada día (uno al lado del otro), un bloque con el día y la fecha arriba y las columnas
CLIENTE · PESO · DIRECCIÓN · HR CITA · HR SALIDA PROGRAMADA · PERSONAL. Cada unidad de cada día es una ruta:
- la placa se toma del texto de TRANSPORTE si está en Flota (si no, la ruta queda sin unidad, con aviso);
- PERSONAL: el primer nombre que coincide con un chofer es el chofer y los que coinciden con auxiliares de despacho son
  los auxiliares; los que no están registrados se avisan (no impiden la carga);
- CLIENTE: si el cliente tiene una OV por despachar ese día, se agrega la OV; si no, va como carga sin OV con su dirección,
  peso y hora de cita (no se exige OV);
- «UT DISPONIBLE» (unidad libre) no es una parada; los días anteriores a hoy no se cargan (no se registran rutas pasadas).
"""
_EMP = {"cliente": ("CLIENTE",), "peso": ("PESO", "PESO KG", "KG"), "direccion": ("DIRECCION", "DIRECCIÓN", "DESTINO"),
        "cita": ("HR CITA", "HORA CITA", "CITA"), "salida": ("HR SALIDA PROGRAMADA", "HORA SALIDA PROGRAMADA", "HR SALIDA",
                                                              "HORA SALIDA"),
        "personal": ("PERSONAL", "CHOFER Y AUXILIARES"),
        # V105: columnas opcionales del mismo formato: la OV de cada fila y el viaje (1er, 2do, 3er…) de la unidad
        "ov": ("OV", "N° OV", "NRO OV", "ORDEN DE VENTA", "PEDIDO"), "viaje": ("VIAJE", "N° VIAJE", "VUELTA"),
        # V289: el formato con CHÓFER y AUXILIAR(ES) en columnas separadas (en vez de PERSONAL)
        "chofer": ("CHOFER", "CHÓFER", "CONDUCTOR"), "auxiliares": ("AUXILIAR(ES)", "AUXILIARES", "AUXILIAR"),
        "traslado": ("TRASLADO", "N° TRASLADO")}  # V290: traslados entre almacenes en la programación
_UNIDAD = ("TRANSPORTE", "UNIDAD", "PLACA", "VEHICULO", "VEHÍCULO")


def _es_fecha_celda(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = _txt(v)
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    return None


def leer_empresa(path):
    """Bloques [{fecha, transporte, filas: [{fila, cliente, peso, direccion, cita, salida, personal}]}] del formato de la
    empresa (todas las hojas que lo tengan)."""
    if os.path.splitext(path)[1].lower() == ".csv":
        raise BusinessError("No se encontraron las columnas «OV» y «Placa» ni el formato de programación de la empresa "
                            "(TRANSPORTE · CLIENTE · PESO · DIRECCIÓN · HR CITA · HR SALIDA PROGRAMADA · PERSONAL).")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(path, data_only=True)
    except Exception:  # noqa: BLE001
        raise BusinessError("No se pudo leer el archivo: use Excel (.xlsx).") from None
    bloques = []
    for ws in wb.worksheets:
        # valores de las celdas combinadas en todas sus celdas (la unidad abarca varias filas y viajes)
        filas = _con_combinadas(ws, max_row=3000)
        cab_i = None
        for i, r in enumerate(filas[:30]):
            cab = [_n(h) for h in r]
            if "CLIENTE" in cab and ("PERSONAL" in cab or "CHOFER" in cab) and any(c in ("DIRECCION", "DESTINO") for c in cab):
                cab_i = i
                break
        if cab_i is None:
            continue
        cab = [_n(h) for h in filas[cab_i]]
        col_t = next((j for i in range(0, cab_i + 1) for j, h in enumerate(filas[i]) if "TRANSPORTE" in _n(h)), None)
        if col_t is None:  # V105: la columna de la unidad también puede llamarse UNIDAD, PLACA o VEHÍCULO
            col_t = next((j for j, h in enumerate(cab) if h in [_n(x) for x in _UNIDAD]), 0)
        inicios = [j for j, h in enumerate(cab) if h == "CLIENTE"]
        for k, c0 in enumerate(inicios):
            c1 = inicios[k + 1] if k + 1 < len(inicios) else len(cab)
            cols = {}
            # V105: la columna OV suele ir justo antes de CLIENTE (fuera del rango del bloque)
            if c0 > 0 and c0 - 1 != col_t and cab[c0 - 1] in [_n(x) for x in _EMP["ov"]]:
                cols["ov"] = c0 - 1
            # V290: OV y TRASLADO también pueden ir antes de CLIENTE (entre la placa y el cliente)
            for j in range(max(c0 - 3, 0), c0):
                if j == col_t:
                    continue
                for clave in ("ov", "traslado"):
                    if clave not in cols and cab[j] in [_n(x) for x in _EMP[clave]]:
                        cols[clave] = j
            for j in range(c0, c1):
                for clave, noms in _EMP.items():
                    if clave not in cols and cab[j] in [_n(x) for x in noms]:
                        cols[clave] = j
            fecha = None
            for rango in (range(c0, c1), range(max(c0 - 1, 0), c0)):  # la fecha del día está arriba de su bloque
                for i in range(cab_i - 1, -1, -1):
                    for j in rango:
                        if j < len(filas[i]):
                            fecha = _es_fecha_celda(filas[i][j])
                            if fecha:
                                break
                    if fecha:
                        break
                if fecha:
                    break
            actual = None
            viaje_actual = ""
            for n, r in enumerate(filas[cab_i + 1:], start=cab_i + 2):
                def v(clave):
                    j = cols.get(clave)
                    return r[j] if j is not None and j < len(r) else None
                t = _txt(r[col_t] if col_t < len(r) else None)
                if t and (actual is None or t != actual["transporte"]):
                    actual = {"fecha": fecha, "transporte": t, "filas": [], "hoja": ws.title}
                    bloques.append(actual)
                    viaje_actual = ""
                # V105: el viaje se escribe en algunas filas; las vacías siguen en el viaje anterior de la misma unidad
                vj = _txt(v("viaje"))
                if vj:
                    viaje_actual = vj
                cli = _txt(v("cliente"))
                ovn = _txt(v("ov"))
                trn = _txt(v("traslado"))
                if not (cli or ovn or trn) or actual is None:
                    continue
                actual["filas"].append({"fila": n, "cliente": cli, "peso": v("peso"), "direccion": _txt(v("direccion")),
                                        "cita": _txt(v("cita")), "salida": _txt(v("salida")),
                                        "personal": _txt(v("personal")) or ", ".join(
                                            p for p in (_txt(v("chofer")), _txt(v("auxiliares")))
                                            if p and _n(p) not in ("POR DEFINIR", "-", "—")),
                                        "ov": ovn, "viaje": viaje_actual, "traslado": trn})
    wb.close()
    bloques = [b for b in bloques if b["filas"]]
    if not bloques:
        raise BusinessError("No se encontraron las columnas «OV» y «Placa» (plantilla del módulo) ni el formato de "
                            "programación de la empresa (TRANSPORTE · CLIENTE · PESO · DIRECCIÓN · HR CITA · HR SALIDA "
                            "PROGRAMADA · PERSONAL).")
    return bloques


def _ov_por_numero(numero):
    """V105: OV por su número del módulo o por el número que le dio SAP (la programación usa el de SAP)."""
    t = _txt(numero)
    if not t:
        return None
    o = db().execute(select(SalesOrder).where(SalesOrder.numero == t)).scalars().first()
    return o or db().execute(select(SalesOrder).where(SalesOrder.sap_docnum == t)).scalars().first()


# V108: estados en que la OV ya salió: si se vuelve a programar es el saldo (parcial) pendiente: aviso y alerta, sin bloquear
YA_DESPACHADA = ("DESPACHADA", "EN_RUTA", "ENTREGA_PARCIAL", "ENTREGADA")
MOTIVO_NO_LLEGO = "la OV aún no está en el módulo (no llegó de SAP)"
_RE_VARIAS = re.compile(r"^OV ([^\d·]+?) · (.+)$")
_RE_OV = re.compile(r"^OV (\d{4,})\b(?! \(saldo)")


def _marcar_libres(r, libre_g):
    """V123: cada línea sin OV de la programación guarda por qué va sin OV y, si trae un n.° de OV, cuál es: así se ve en
    todas las pantallas de la ruta y la OV se vincula sola cuando llega de SAP o ya se puede programar."""
    out = []
    for i, x in enumerate(r.carga_libre or []):
        li = libre_g[i] if i < len(libre_g) else {}
        extra = {k: li[k] for k in ("ov_num", "motivo") if li.get(k)}
        if "ov_num" not in extra and "saldo_de" not in li:
            m = _RE_OV.match(x.get("descripcion") or "")
            if m:
                extra["ov_num"] = m.group(1)
        mv = _RE_VARIAS.match(x.get("descripcion") or "")
        if mv and _n(mv.group(1)) in VARIAS_OV:  # V126: «MUCHOS»: las OV se identifican con las guías de SAP del día
            extra["varias_cli"] = mv.group(2).strip()
            extra["motivo"] = (f"«{mv.group(1)}»: varias OV de {mv.group(2).strip()}; se identifican con las guías de SAP "
                               "del día de la ruta")
        out.append(dict(x, **extra))
    r.carga_libre = out


class _Sistema:
    id = None
    nombre = "Sistema"


def seguimiento_programacion():
    """V123/V126: paso de las verificaciones: OV en espera que ya llegaron y OV de «MUCHOS» según las guías de SAP."""
    return vincular_ov_pendientes() + trazar_varias_por_guias()


def trazar_varias_por_guias():
    """V126: «MUCHOS» en la OV de la programación = varias OV de ese cliente para ese día. Se contrasta con las guías de
    SAP (entregas) del día de la ruta para saber qué OV de ese cliente salieron, y queda registrado en la línea de la
    ruta (trazabilidad). Devuelve cuántas líneas se actualizaron."""
    from ..models import Route, SapMovement
    from .rutas_manual import _log
    n = 0
    rutas = db().execute(select(Route).where(Route.estado != "ANULADA", Route.fecha >= date.today() - timedelta(days=7),
                                             Route.fecha <= date.today())).scalars()
    for r in rutas:
        libres = list(r.carga_libre or [])
        for x in libres:  # rutas cargadas antes de V126: el cliente de «MUCHOS» se lee de la descripción
            mv = _RE_VARIAS.match(x.get("descripcion") or "")
            if not x.get("varias_cli") and mv and _n(mv.group(1)) in VARIAS_OV:
                x["varias_cli"] = mv.group(2).strip()
        if not any(x.get("varias_cli") for x in libres):
            continue
        guias = list(db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA", SapMovement.fecha == r.fecha)).scalars())
        cambio = False
        for x in libres:
            cli = _n(x.get("varias_cli"))
            if not cli:
                continue
            ovs = sorted({g.ov_numero for g in guias if g.ov_numero and g.cliente
                          and (cli in _n(g.cliente) or (len(_n(g.cliente)) >= 4 and _n(g.cliente) in cli))})
            if ovs and ovs != (x.get("ovs_guia") or []):
                _log(r, _Sistema, f"OV de «{x.get('descripcion', '')}» según guías de SAP", ", ".join(x.get("ovs_guia") or []) or "-",
                     ", ".join(ovs), f"Guías de SAP del {r.fecha:%d/%m/%Y}")
                x["ovs_guia"] = ovs
                cambio, n = True, n + 1
        if cambio:
            r.carga_libre = [dict(x) for x in libres]
            audit(None, "RUTA_VARIAS_OV_GUIAS", "Route", r.id, {"lineas": [x for x in libres if x.get("ovs_guia")]})
    return n


def vincular_ov_pendientes():
    """V123: «la programación no leía todas las OV». Las OV de la programación que no estaban en el módulo (aún no
    llegaban de SAP) o que no se podían programar quedan en la ruta como «carga sin OV» con su número. En cuanto la OV
    llega o ya se puede programar, pasa sola a ser parada de la ruta (en su viaje y su lugar) si la ruta aún no sale.
    Devuelve cuántas OV se vincularon."""
    from ..models import Route, RouteStop
    from .rutas_manual import EDITABLES, _log, _orders_ok, _recalc, _take_from_proposal, peso_ov
    from .ruta_puntos import renumerar
    n = 0
    rutas = db().execute(select(Route).where(Route.estado.in_(EDITABLES), Route.fecha >= date.today() - timedelta(days=7))).scalars()
    for r in rutas:
        libres = list(r.carga_libre or [])
        quedan, cambio = [], False
        for x in libres:
            num = x.get("ov_num")
            o = _ov_por_numero(num) if num else None
            ya = next((st for st in r.stops if o is not None and st.order_id == o.id), None)
            if ya is not None and (ya.viaje or 1) == (x.get("viaje") or 1):
                cambio = True  # otra fila (otro producto) de la misma OV, que ya es parada en ese viaje
                continue
            if o is None or ya is not None or o.estado in NO_PROGRAMABLE:
                quedan.append(x)
                continue
            try:
                _orders_ok([o.id], r)
            except BusinessError:
                quedan.append(x)
                continue
            _take_from_proposal(o, _Sistema, r)
            r.stops.append(RouteStop(order_id=o.id, orden=x.get("orden", len(r.stops) + 1000), peso_kg=peso_ov(o),
                                     viaje=x.get("viaje")))
            _log(r, _Sistema, "OV vinculada sola a la carga sin OV", x.get("descripcion", ""), o.numero,
                 "La OV ya está en el módulo y se puede programar")
            audit(None, "RUTA_OV_VINCULADA", "Route", r.id, {"ov": o.numero, "linea": x.get("descripcion")})
            cambio, n = True, n + 1
        if cambio:
            r.carga_libre = quedan
            db().flush()
            renumerar(r)
            _recalc(r)
    return n
NO_PROGRAMABLE = YA_DESPACHADA + ("CANCELADA", "BORRADOR", "BLOQUEADA", "CERRADA", "REGULARIZADA_CERRADA")


def es_externo(texto):
    """V108: «EXTERNO» (o «TERCERO», «EXTERNO - …») en la unidad: transporte externo cuya placa y chofer se dan después."""
    t = _n(texto)
    return t.startswith("EXTERNO") or t.startswith("TERCERO") or t.startswith("TRANSPORTE EXTERNO")


def _saldo(g, ovn, o, cli, kg, destino, fila=None):
    """V108: OV ya despachada en la programación: es un saldo (parcial) pendiente. Va como entrega sin OV con aviso y,
    al crear la ruta, alerta a Distribución para regularizarla."""
    g["libre"].append({"descripcion": f"OV {ovn} (saldo pendiente) · {cli or (o.customer.nombre if o.customer else '')}".strip(" ·"),
                       "destino": destino or "", "kg": kg or "", "sin_ov": True, "saldo_de": o.id,
                       "motivo": f"saldo de la OV {ovn}, que ya está {o.estado.lower().replace('_', ' ')}"})
    g.setdefault("saldos", []).append(o)
    aviso = (f"{'Fila ' + str(fila) + ': ' if fila else ''}La OV {ovn} ya está {o.estado.lower().replace('_', ' ')}: se programa "
             "como saldo pendiente (entrega sin OV) y se alerta a Distribución para regularizarla.")
    if aviso not in g["avisos"]:
        g["avisos"].append(aviso)


def _vehiculo_de(texto, veh):
    t = _placa(texto)
    hallados = [v for k, v in veh.items() if k and k in t]
    return hallados[0] if len(hallados) == 1 else None


def _bloques_por_viaje(bloques):
    """V111: separa el bloque de cada unidad por viaje (las filas antes del «2DO VIAJE» son el 1ro). El PERSONAL de la
    unidad (chofer y auxiliares) vale para todos sus viajes; se cambia después en cada ruta si hace falta."""
    from .ruta_puntos import num_viaje
    out = []
    for b in bloques:
        nums = sorted({num_viaje(x.get("viaje")) for x in b["filas"]}) or [1]
        if len(nums) == 1:
            out.append(dict(b, viaje=nums[0], n_viajes=1))
            continue
        # el PERSONAL de la unidad (chofer primero y luego auxiliares) vale para todos sus viajes
        personal = ", ".join(x["personal"] for x in b["filas"] if (x.get("personal") or "").strip())
        for n in nums:
            filas = [dict(x) for x in b["filas"] if num_viaje(x.get("viaje")) == n]
            out.append(dict(b, filas=filas, viaje=n, n_viajes=len(nums), personal_unidad=personal))
    return out


def _agrupar_empresa(bloques, fecha_defecto):
    """Mismos grupos que _agrupar (una ruta por unidad y día), sin exigir placa ni OV."""
    hoy = date.today()
    veh = {_placa(v.placa): v for v in _vehiculos()}
    cho, aux = _choferes(), _auxiliares()
    grupos, errores, omitidos = OrderedDict(), [], []
    usadas = set()
    por_fecha = {}
    bloques = _bloques_por_viaje(bloques)  # V111: cada viaje de la unidad es una ruta propia
    for b in bloques:
        fecha = b["fecha"] or fecha_defecto
        if fecha is None:
            errores.append({"fila": b["filas"][0]["fila"], "texto": f"{b['transporte']}: no se encontró la fecha del día"})
            continue
        filas = [x for x in b["filas"] if "DISPONIBLE" not in _n(x["cliente"])]
        if not filas:
            continue
        if fecha < hoy:
            omitidos.append({"fecha": fecha, "transporte": b["transporte"], "filas": len(filas)})
            continue
        clave = (fecha, b["hoja"], b["transporte"], b.get("viaje") or 1)
        from .ruta_puntos import texto_viaje
        g = grupos.setdefault(clave, {"fecha": fecha, "viaje": b.get("viaje") or 1, "n_viajes": b.get("n_viajes", 1),
                                      "ruta": b["transporte"] + (f" · {texto_viaje(b['viaje'])}" if b.get("n_viajes", 1) > 1 else ""),
                                      "filas": [], "ov": [], "traslados": [],
                                      "placa": "", "chofer": "", "aux": [], "hora": "", "zona": "", "transporte": "",
                                      "costo": "", "proveedor": "", "errores": [], "avisos": [], "libre": [],
                                      "aux_ids": [], "vehicle": None, "driver": None})
        g["vehicle"] = g["vehicle"] or _vehiculo_de(b["transporte"], veh)
        g["placa"] = g["vehicle"].placa if g["vehicle"] else ""
        if g["vehicle"] is None and es_externo(b["transporte"]):
            if not g.get("externo"):
                g["externo"] = True  # V108
                g["avisos"].append("Transporte externo: registre la placa, el chofer y el costo cuando se los den.")
        elif g["vehicle"] is None:
            g["avisos"].append(f"«{b['transporte']}» no coincide con una placa de Flota: la ruta queda sin unidad.")
        if fecha not in por_fecha:
            por_fecha[fecha] = ov_por_programar(fecha)
        nombres = []
        for x in filas:
            g["filas"].append(x["fila"])
            g["hora"] = g["hora"] or x["salida"]
            for nom in [p.strip() for p in (b.get("personal_unidad") or x["personal"]).replace(";", ",").replace("/", ",").split(",") if p.strip()]:
                if _n(nom) not in [_n(p) for p in nombres]:
                    nombres.append(nom)
            # V290: la fila es un traslado entre almacenes (número del traslado del módulo)
            trn = _txt(x.get("traslado")).lstrip("#").upper().replace("TR-", "").replace("TR", "").strip()
            if trn:
                t = db().get(Transfer, int(trn)) if trn.isdigit() else None
                if t is None:
                    g["avisos"].append(f"Fila {x['fila']}: el traslado {trn} no existe: queda fuera de la ruta.")
                elif t not in g["traslados"]:
                    g["traslados"].append(t)
                continue
            # V105: la fila trae el número de OV: se usa esa OV (las varias filas de una OV, una por producto, son una
            # sola parada); si la OV no se puede programar ese día, la fila va como carga sin OV con un aviso
            ovn = _txt(x.get("ov"))
            if ovn:
                o = _ov_por_numero(ovn)
                if o is not None and any(oo.id == o.id for _, _, oo in g["ov"]):
                    g.setdefault("viaje_de", {}).setdefault(o.id, x.get("viaje") or "")
                    continue  # otra fila (otro producto) de la misma OV
                if o is not None and o.estado in YA_DESPACHADA:  # V108: saldo pendiente de una OV ya despachada
                    if not any(xx.get("saldo_de") == o.id for xx in g["libre"]):
                        try:
                            kg = float(str(x["peso"]).replace(",", ".")) if x["peso"] not in (None, "") else 0.0
                        except ValueError:
                            kg = 0.0
                        _saldo(g, ovn, o, x["cliente"], round(kg, 2), x["direccion"])
                        g["libre"][-1].update(orden=len(g["ov"]) + len(g["libre"]), cita=x["cita"],
                                              **({"viaje": x["viaje"]} if x.get("viaje") else {}))
                    continue
                # V290: «puede que a una OV no le cambiaron la fecha de despacho: el coordinador la elige igual»: la OV
                # nombrada en la fila se programa aunque su fecha de despacho sea otra (si se puede programar), con aviso
                otra_fecha = False
                if o is not None and o.id not in usadas and not any(p.id == o.id for p in por_fecha[fecha]):
                    if "_todas" not in por_fecha:
                        por_fecha["_todas"] = ov_por_programar(date(9999, 12, 31))
                    otra_fecha = any(p.id == o.id for p in por_fecha["_todas"])
                if o is not None and o.id not in usadas and (otra_fecha or any(p.id == o.id for p in por_fecha[fecha])):
                    usadas.add(o.id)
                    g["ov"].append((len(g["ov"]) + len(g["libre"]) + 1, len(g["ov"]), o))
                    g.setdefault("viaje_de", {})[o.id] = x.get("viaje") or ""
                    if otra_fecha and o.fecha_compromiso:
                        g["avisos"].append(f"OV {ovn}: su fecha de despacho era el {o.fecha_compromiso:%d/%m/%Y}; va en "
                                           "esta ruta (avise a Comercial si hay que cambiarla).")
                    continue
                motivo = ("no está en el módulo (aún no se trajo de SAP)" if o is None else
                          "ya está en otra ruta de este archivo" if o.id in usadas else
                          f"no se puede programar para el {fecha:%d/%m/%Y} (estado {o.estado}"
                          + (f", entrega {o.fecha_compromiso:%d/%m/%Y}" if o.fecha_compromiso else "") + ")")
                aviso = f"OV {ovn} {motivo}: va como entrega sin OV."
                if aviso not in g["avisos"]:
                    g["avisos"].append(aviso)
            # el cliente con OV por despachar ese día: se agrega la OV; si no, va como carga sin OV
            q = _n(x["cliente"])
            if not ovn and q and any(o.customer is not None and (q in _n(o.customer.nombre) or (
                    _n(o.customer.nombre) in q and len(_n(o.customer.nombre)) >= 4)) for _, _, o in g["ov"]):
                continue  # V105: otra fila (otro producto) de un cliente cuya OV ya está en la ruta: no se duplica
            ovs = [o for o in por_fecha[fecha] if o.id not in usadas and o.customer is not None and not ovn
                   and (q in _n(o.customer.nombre) or (_n(o.customer.nombre) in q and len(_n(o.customer.nombre)) >= 4))
                   and (o.fecha_compromiso is None or o.fecha_compromiso == fecha)]
            if ovs and len({o.customer_id for o in ovs}) == 1:
                for o in ovs:  # V99: el orden de visita es el de las filas (con OV y sin OV intercaladas)
                    usadas.add(o.id)
                    g["ov"].append((len(g["ov"]) + len(g["libre"]) + 1, len(g["ov"]), o))
            else:
                desc = x["cliente"]
                try:
                    kg = float(str(x["peso"]).replace(",", ".")) if x["peso"] not in (None, "") else 0.0
                except ValueError:  # p. ej. «6 PALLETS»: se conserva en la descripción
                    kg = 0.0
                    desc = f"{desc} ({x['peso']})"
                if ovn:
                    desc = f"OV {ovn} · {desc}" if desc else f"OV {ovn}"
                g["libre"].append({"descripcion": desc, "destino": x["direccion"], "kg": round(kg, 2) or "",
                                   "cita": x["cita"], "sin_ov": True, "orden": len(g["ov"]) + len(g["libre"]) + 1,
                                   **({"viaje": x["viaje"]} if x.get("viaje") else {})})
        viajes = []
        for x in filas:
            if x.get("viaje") and x["viaje"] not in viajes:
                viajes.append(x["viaje"])
        from .ruta_puntos import num_viaje
        nums = sorted({num_viaje(x.get("viaje")) for x in filas})  # V109: las filas antes del «2DO VIAJE» son el 1ro
        if b.get("n_viajes", 1) > 1 and not any("de la unidad: es una ruta propia" in a for a in g["avisos"]):
            # V111: cada viaje es una ruta propia (su revisión de carga y su salida); al terminar vuelve a la base
            g["avisos"].insert(0, f"{texto_viaje(g['viaje']).capitalize()} de {b['n_viajes']} de la unidad: es una ruta "
                                  "propia, con su revisión de carga y su salida (al terminar vuelve a la base).")
        elif len(nums) > 1:  # V105: varios viajes en un mismo bloque
            g["avisos"].append(f"{b['transporte']}: {len(nums)} viajes ({', '.join(viajes)}); al terminar cada viaje "
                               "vuelve a la base y sale con el siguiente.")
        # V97: PERSONAL como lo escribe Distribución: el primero es el chofer y los siguientes son los auxiliares
        for k, nom in enumerate(nombres):
            if k == 0 and g["driver"] is None:
                try:
                    d = _buscar(nom, cho, ("nombre", "documento", "licencia"))
                    g["driver"], g["chofer"] = d, d.nombre
                except BusinessError:
                    g["chofer"] = nom
                    g["avisos"].append(f"Chofer «{nom}» (primero en PERSONAL) no está registrado como conductor en Flota: "
                                       "regístrelo o asígnelo en la ruta con el lápiz.")
                continue
            if k == 0:
                continue
            try:
                a = _buscar(nom, aux, ("nombre", "username"))
                if a.id not in g["aux_ids"]:
                    g["aux_ids"].append(a.id)
                    g["aux"].append(a.nombre)
            except BusinessError:
                g["avisos"].append(f"Auxiliar «{nom}» no está registrado como auxiliar de despacho: asígnelo en la ruta.")
        if g["driver"] is None and not g["chofer"]:
            g["avisos"].append("Sin chofer: complételo en la ruta antes de confirmarla.")
    usados_v, usados_d = {}, {}
    for g in grupos.values():
        for obj, usados, txt in ((g["vehicle"], usados_v, "la placa"), (g["driver"], usados_d, "el chofer")):
            if obj is None:
                continue
            k = (g["fecha"], obj.id, g.get("viaje") or 1)  # V111: viajes distintos de la misma unidad sí
            if k in usados:  # V112: la segunda queda sin esa unidad o chofer, con aviso (no detiene la carga)
                g["vehicle" if txt == "la placa" else "driver"] = None
                g["avisos"].append(f"{txt} {getattr(obj, 'placa', None) or obj.nombre} está en dos rutas del archivo "
                                   f"({usados[k]} y {g['ruta']}): esta se carga sin {'unidad' if txt == 'la placa' else 'chofer'}.")
            else:
                usados[k] = g["ruta"]
    return grupos, errores, omitidos



# ------------------------------------------------------------------ V96: lo subido prima y le llega al personal
def _reemplazar(user, g, nuevas_ids):
    """Lo subido prima (V96). V112: «el Excel reemplaza cualquier ruta anterior programada»:
    - se anulan las rutas aún no salidas (PROPUESTA o CONFIRMADA) del mismo día con la misma unidad o el mismo chofer
      (mismo viaje) o que venían de una carga anterior de Excel o imagen;
    - las OV de la carga que estén en otra ruta aún no salida (de cualquier día) pasan a la ruta subida; si esa ruta
      queda vacía, se anula.
    Una ruta que ya salió (en ruta) no se toca. Devuelve los ids anulados."""
    from .rutas_manual import _log
    no_salidas = ("PROPUESTA", "CONFIRMADA")
    ids = {o.id for _, _, o in g["ov"]}
    viaje = (g.get("viaje") or 1) if (g.get("n_viajes") or 1) > 1 else None
    out = []

    def _anular(r):
        antes = r.estado
        r.estado = "ANULADA"
        r.advertencias = list(r.advertencias or []) + ["Anulada: la reemplazó la programación subida (Excel o imagen)."]
        _log(r, user, "ruta anulada", antes, "ANULADA", "Reemplazada por la programación subida")
        out.append(r.id)
    for r in db().execute(select(Route).where(Route.fecha == g["fecha"], Route.estado.in_(no_salidas))).scalars():
        if r.id in nuevas_ids:
            continue
        de_carga = any("desde el Excel" in str(a) or "desde la imagen" in str(a) for a in (r.advertencias or []))
        mismo_viaje = viaje is None or (r.viaje or 1) == viaje or de_carga
        misma = mismo_viaje and ((g.get("vehicle") is not None and r.vehicle_id == g["vehicle"].id) or
                                 (g.get("driver") is not None and r.driver_id == g["driver"].id))
        if de_carga or misma:
            _anular(r)
    if ids:  # las OV de la carga que sigan en otra ruta aún no salida (de cualquier día) pasan a la ruta subida
        for st in list(db().execute(select(RouteStop).join(Route).where(RouteStop.order_id.in_(ids),
                                                                         Route.estado.in_(no_salidas))).scalars()):
            r = st.route
            if r.id in nuevas_ids or r.id in out:
                continue
            _log(r, user, "OV pasada a la programación subida", st.order.numero, "-", "Lo subido prima")
            r.stops.remove(st)
            db().delete(st)
            db().flush()
            if not r.stops and not (r.carga_libre or []):
                _anular(r)  # quedó vacía
    if out:
        db().flush()
    return out


def avisar_personal(user, r):
    """Aviso al chofer y a los auxiliares de la ruta: fecha, unidad, hora de salida y clientes (lo ven en «Mi ruta»)."""
    ids = [i for i in ([r.driver.user_id] if r.driver is not None and r.driver.user_id else []) + list(r.auxiliares or []) if i]
    if not ids:
        return
    clientes = [st.order.customer.nombre for st in sorted(r.stops, key=lambda x: x.orden or 0) if st.order and st.order.customer]
    clientes += [x.get("descripcion", "") for x in (r.carga_libre or [])]
    alerts.emit("RUTA_ASIGNADA_PERSONAL", f"Tiene ruta el {r.fecha:%d/%m/%Y}: #{r.id}"
                + (f" · {r.vehicle.placa}" if r.vehicle else "") + (f" · sale {r.hora_salida_prog}" if r.hora_salida_prog else ""),
                "Clientes: " + "; ".join(c for c in clientes if c)[:900] + ". Véala en «Mi ruta».", "Route", r.id,
                extra_users=ids, dedup_key=f"RUTA_PERSONAL:{r.id}", creado_por=user)


# ------------------------------------------------------------------ V136: la programación subida, para verla o descargarla
_EXT_IMAGEN = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def guardar_programacion(user, upload_dir, archivo, nombre, fecha, rutas):
    """Conserva el archivo aplicado (Excel, CSV o imagen) con su fecha y lo registra (auditoría PROGRAMACION_SUBIDA)
    para que lo vean Logística y quien ve la programación."""
    ext = os.path.splitext(archivo)[1].lower()
    final = f"prog_dist_{fecha:%Y%m%d}_{os.urandom(4).hex()}{ext}"
    origen = os.path.join(upload_dir, archivo)
    if not os.path.exists(origen):
        return None
    os.replace(origen, os.path.join(upload_dir, final))
    audit(user, "PROGRAMACION_SUBIDA", "Programacion", fecha.isoformat(),
          {"archivo": final, "nombre": (nombre or "")[:120], "rutas": list(rutas)[:200]})
    return final


def _fila_prog(a):
    from ..models import User
    d = a.detalle or {}
    u = db().get(User, a.user_id) if a.user_id else None
    try:
        f = date.fromisoformat(a.entidad_id)
    except ValueError:
        f = None
    arch = d.get("archivo") or ""
    return {"id": a.id, "fecha": f, "archivo": arch, "nombre": d.get("nombre") or arch, "rutas": d.get("rutas") or [],
            "usuario": u.nombre if u else "", "ts": a.ts, "imagen": arch.lower().endswith(_EXT_IMAGEN)}


def programaciones_subidas(fecha):
    """Las programaciones aplicadas para esa fecha (la última primero)."""
    from ..models import AuditLog
    q = select(AuditLog).where(AuditLog.accion == "PROGRAMACION_SUBIDA", AuditLog.entidad_id == fecha.isoformat()) \
        .order_by(AuditLog.id.desc())
    return [_fila_prog(a) for a in db().execute(q).scalars()]


def programacion_subida(aid):
    from ..models import AuditLog
    a = db().get(AuditLog, int(aid))
    return _fila_prog(a) if a is not None and a.accion == "PROGRAMACION_SUBIDA" else None


def leer_para_ver(path, max_filas=300):
    """Las hojas del Excel (o el CSV) como tablas de texto, para verlas en pantalla tal como se subieron."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        import csv
        with open(path, "rb") as f:
            texto = f.read().decode("utf-8-sig", errors="replace")
        filas = [r for r in csv.reader(io.StringIO(texto))][:max_filas]
        return [{"hoja": "CSV", "filas": [[x for x in r] for r in filas if any(str(x).strip() for x in r)]}]
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    out = []
    for ws in wb.worksheets:
        filas = []
        for r in _con_combinadas(ws, max_row=max_filas):
            vals = [(_txt(v) if not isinstance(v, (date, datetime)) else v.strftime("%d/%m/%Y")) for v in r]
            if any(vals):
                filas.append(vals)
        if filas:
            ancho = max(len(r) for r in filas)
            # sin las columnas totalmente vacías
            usadas = [j for j in range(ancho) if any(j < len(r) and r[j] for r in filas)]
            out.append({"hoja": ws.title, "filas": [[(r[j] if j < len(r) else "") for j in usadas] for r in filas]})
    wb.close()
    return out
