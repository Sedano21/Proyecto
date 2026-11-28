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
import unicodedata
from collections import OrderedDict
from datetime import date, datetime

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
    "aux1": ("AUXILIAR 1", "AUXILIAR", "AUXILIARES", "AYUDANTE"),
    "aux2": ("AUXILIAR 2", "AYUDANTE 2"),
    "hora": ("HORA SALIDA", "HORA DE SALIDA", "SALIDA"),
    "zona": ("ZONA",),
    "transporte": ("TRANSPORTE", "TIPO TRANSPORTE"),
    "costo": ("COSTO TERCERO S/", "COSTO TERCERO", "COSTO"),
    "proveedor": ("PROVEEDOR TERCERO", "PROVEEDOR", "TRANSPORTISTA"),
}


def _n(v):
    t = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode()
    return " ".join(t.strip().upper().split())


def _placa(v):
    return _n(v).replace("-", "").replace(" ", "")


def puede(user):
    return has_perm(user, "distribucion.programar")


# ------------------------------------------------------------------ catálogos para la plantilla y la lectura
def _vehiculos():
    return list(db().execute(select(Vehicle).order_by(Vehicle.placa)).scalars())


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


def ov_por_programar(fecha):
    """OV abiertas con entrega hasta la fecha que aún no están en una ruta activa, o solo en una propuesta del sistema
    (que el Excel puede tomar). Se programan aunque el picking no haya
    terminado: el coordinador suele programar un día antes)."""
    from .distribution import orders_in_active_route, priority_key
    from .rutas_manual import automatic_proposal
    usados = orders_in_active_route()
    out = [o for o in db().execute(select(SalesOrder).where(SalesOrder.estado.in_(ESTADOS_PROGRAMABLES))).scalars()
           if (o.id not in usados or automatic_proposal(o) is not None) and o.modalidad_entrega != "RECOJO"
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
            wb = load_workbook(path, data_only=True, read_only=True)
        except Exception:  # noqa: BLE001 - archivo dañado o de otro tipo
            raise BusinessError("No se pudo leer el archivo: use la plantilla en Excel (.xlsx) o CSV.") from None
        ws = wb["Programacion"] if "Programacion" in wb.sheetnames else wb.worksheets[0]
        filas = [list(r) for r in ws.iter_rows(values_only=True)]
    # la cabecera puede no estar en la primera fila (títulos arriba): se busca en las primeras 10
    cab_i, idx = None, {}
    for i, r in enumerate(filas[:10]):
        cab = [_n(h) for h in r]
        m = {}
        for clave, nombres in _ALIAS.items():
            for nom in nombres:
                if _n(nom) in cab:
                    m[clave] = cab.index(_n(nom))
                    break
        if "placa" in m and ("ov" in m or "traslado" in m):
            cab_i, idx = i, m
            break
    if cab_i is None:
        raise BusinessError("No se encontraron las columnas «OV» y «Placa». Use la plantilla del módulo.")
    out = []
    for n, r in enumerate(filas[cab_i + 1:], start=cab_i + 2):
        d = {k: (r[i] if i < len(r) else None) for k, i in idx.items()}
        if not _txt(d.get("ov")) and not _txt(d.get("traslado")):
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
    for r in filas:
        try:
            fecha = _fecha(r.get("fecha"), fecha_defecto)
            placa = _placa(r.get("placa"))
            clave = (fecha, _n(_txt(r.get("ruta"))) or f"PLACA {placa}" if placa or _txt(r.get("ruta")) else None)
            if clave[1] is None:
                raise BusinessError("indique la ruta o la placa")
            g = grupos.setdefault(clave, {"fecha": fecha, "ruta": _txt(r.get("ruta")) or placa, "filas": [], "ov": [],
                                          "traslados": [], "orden": [], "placa": "", "chofer": "", "aux": [], "hora": "",
                                          "zona": "", "transporte": "", "costo": "", "proveedor": "", "errores": []})
            g["filas"].append(r["fila"])
            for k, campo in (("placa", "placa"), ("chofer", "chofer"), ("hora", "hora"), ("zona", "zona"),
                             ("transporte", "transporte"), ("costo", "costo"), ("proveedor", "proveedor")):
                v = _txt(r.get(campo))
                if not v:
                    continue
                if g[k] and _n(g[k]) != _n(v) and (k != "placa" or _placa(g[k]) != _placa(v)):
                    raise BusinessError(f"la ruta «{g['ruta']}» tiene dos valores de {k}: «{g[k]}» y «{v}»")
                g[k] = v
            for k in ("aux1", "aux2"):
                for nom in [x.strip() for x in _txt(r.get(k)).replace(";", ",").replace("/", ",").split(",") if x.strip()]:
                    if _n(nom) not in [_n(a) for a in g["aux"]]:
                        g["aux"].append(nom)
            ovn = _txt(r.get("ov"))
            if ovn:
                o = db().execute(select(SalesOrder).where(SalesOrder.numero == ovn)).scalars().first()
                if o is None:
                    raise BusinessError(f"la OV {ovn} no existe")
                if o.id in vistos_ov:
                    raise BusinessError(f"la OV {ovn} está dos veces (también en la fila {vistos_ov[o.id]})")
                vistos_ov[o.id] = r["fila"]
                try:
                    orden = float(_txt(r.get("orden")) or 0)
                except ValueError:
                    orden = 0
                g["ov"].append((orden or 999, len(g["ov"]), o))
            trn = _txt(r.get("traslado")).lstrip("#")
            if trn:
                t = db().get(Transfer, int(trn)) if trn.isdigit() else None
                if t is None:
                    raise BusinessError(f"el traslado {trn} no existe")
                g["traslados"].append(t)
        except BusinessError as e:
            errores.append({"fila": r["fila"], "texto": str(e)})
    # validaciones entre rutas (cada ruta se revisa sola, así que se cruzan aquí)
    usados_v, usados_d = {}, {}
    for g in grupos.values():
        try:
            g["vehicle"] = veh.get(_placa(g["placa"])) if g["placa"] else None
            if g["placa"] and g["vehicle"] is None:
                raise BusinessError(f"la placa {g['placa']} no está en Flota: regístrela primero")
            g["driver"] = _buscar(g["chofer"], cho, ("nombre", "documento", "licencia")) if g["chofer"] else None
            g["aux_ids"] = [_buscar(a, aux, ("nombre", "username")).id for a in g["aux"]]
            if g["vehicle"] is not None:
                k = (g["fecha"], g["vehicle"].id)
                if k in usados_v:
                    raise BusinessError(f"la placa {g['vehicle'].placa} está en dos rutas del archivo ({usados_v[k]} y {g['ruta']})")
                usados_v[k] = g["ruta"]
            if g["driver"] is not None:
                k = (g["fecha"], g["driver"].id)
                if k in usados_d:
                    raise BusinessError(f"{g['driver'].nombre} está en dos rutas del archivo ({usados_d[k]} y {g['ruta']})")
                usados_d[k] = g["ruta"]
        except BusinessError as e:
            g["errores"].append(str(e))
    return grupos, errores


def _datos(g):
    tipo = _n(g["transporte"]) or "CHOFER"
    tipo = "TERCERO" if tipo.startswith("TERC") or tipo.startswith("EXTER") else "CHOFER"
    return {"vehicle_id": g["vehicle"].id if g.get("vehicle") else "", "driver_id": g["driver"].id if g.get("driver") else "",
            "tipo_transportista": tipo, "costo_tercero": g["costo"], "proveedor_tercero": g["proveedor"],
            "hora_salida": g["hora"], "zona": g["zona"]}


def procesar(user, path, fecha_defecto=None, aplicar=False, nombre_archivo=""):
    """Revisa (aplicar=False: no guarda nada) o crea las rutas del archivo. Devuelve el resumen por ruta y por fila."""
    if not puede(user):
        raise BusinessError("La programación de rutas la sube Distribución.")
    from .rutas_manual import create_manual
    grupos, errores = _agrupar(leer(path), fecha_defecto)
    rutas, creadas = [], []
    for g in grupos.values():
        res = {"ruta": g["ruta"], "fecha": g["fecha"], "filas": g["filas"], "placa": g["vehicle"].placa if g.get("vehicle") else g["placa"],
               "chofer": g["driver"].nombre if g.get("driver") else g["chofer"], "auxiliares": g["aux"],
               "ov": [o.numero for _, _, o in sorted(g["ov"], key=lambda x: (x[0], x[1]))],
               "traslados": [t.id for t in g["traslados"]], "hora": g["hora"], "errores": list(g["errores"]), "id": None,
               "peso": 0.0, "avisos": []}
        if not res["errores"]:
            sp = db().begin_nested()
            try:
                ords = [o.id for _, _, o in sorted(g["ov"], key=lambda x: (x[0], x[1]))]
                r = create_manual(user, g["fecha"], _datos(g), ords, [t.id for t in g["traslados"]], g["aux_ids"])
                res["peso"] = round(r.peso_total or 0, 1)
                res["avisos"] = list(r.advertencias or [])
                if r.vehicle and r.vehicle.capacidad_kg and (r.peso_total or 0) > r.vehicle.capacidad_kg + 1e-9:
                    res["avisos"].append(f"Sobrecarga: {r.peso_total:,.0f} kg en {r.vehicle.placa} ({r.vehicle.capacidad_kg:,.0f} kg).")
                if aplicar:
                    r.advertencias = list(r.advertencias or []) + [f"Programada desde el Excel {nombre_archivo or ''}".strip()]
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
        audit(user, "RUTAS_EXCEL", "Route", nombre_archivo or "excel",
              {"rutas": [r.id for r in creadas], "errores": errores[:50]})
    return {"rutas": rutas, "errores": errores, "creadas": [r.id for r in creadas],
            "ok": sum(1 for x in rutas if not x["errores"]), "con_error": sum(1 for x in rutas if x["errores"])}
