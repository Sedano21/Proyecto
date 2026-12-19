"""Personal de Producción y asistencia (ronda 23-oct-2026): el Jefe de Producción y el asistente que lo tenga en su alcance
registran asistencia, falta, vacaciones, descanso médico o tardanza (la marcación de entrada y salida está en otro sistema)."""
from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Attendance, Worker
from .core import BusinessError, audit, has_perm, param, user_scope


# V166: la Jefatura de Operaciones ve todo y registra el personal de cualquiera de estas áreas (elige el área)
AREAS_OPERACION = ("Producción", "Almacén", "Distribución", "Logística")
_AREA_ELEGIDA = __import__("contextvars").ContextVar("area_asistencia", default=None)


def registra_todas(user):
    return has_perm(user, "asistencia.registrar_todas")


def elegir_area(user, area):
    """V166: el área en la que registra quien tiene autoridad sobre todas (vale para esta operación)."""
    _AREA_ELEGIDA.set(area if registra_todas(user) and area in AREAS_OPERACION else None)
    return area_of(user)


def area_of(user):
    """Área cuyo personal ve y registra el usuario: Producción, o la propia (p. ej. el Jefe de Logística, sección 5)."""
    if registra_todas(user):
        return _AREA_ELEGIDA.get() or AREAS_OPERACION[0]
    if has_perm(user, "produccion.asistencia"):
        return "Producción"
    if has_perm(user, "personal.comercial") and not has_perm(user, "asistencia.area"):
        return "Comercial"  # V24: Jefatura Comercial registra a sus vendedores con su canal
    from .alerts import user_area
    return user_area(user) if has_perm(user, "asistencia.area") else None


def visible_areas(user):
    """V17: áreas cuyo personal ve el usuario. None = todas (Jefatura de Operaciones y Gerencias, permiso
    «asistencia.todas»). Almacén y Logística ven solo su propio personal, no el de Producción
    (parámetro «asistencia_areas_por_rol»; por defecto, el área del perfil)."""
    if has_perm(user, "asistencia.todas"):
        return None
    from .alerts import user_area
    out = set()
    if has_perm(user, "produccion.asistencia") and user_area(user) in ("Producción", ""):
        out.add("Producción")
    if has_perm(user, "asistencia.area") or has_perm(user, "asistencia.ver_area"):
        out |= set((param("asistencia_areas_por_rol", {}) or {}).get(user.role_code) or [user_area(user)])
    if has_perm(user, "personal.comercial"):
        out.add("Comercial")
    return out


def alta_config(area):
    """V24: qué se pide al registrar a un colaborador de esa área (parámetro «alta_personal_por_area»)."""
    cfg = (param("alta_personal_por_area", {}) or {}).get(area or "") or {}
    return {"campos": list(cfg.get("campos") or []), "puestos": list(cfg.get("puestos") or [])}


# V76: filas de resumen de las hojas de asistencia que no son personas (se cargaron como colaboradores)
NO_COLABORADORES = {"DM", "D.M.", "DESCANSO MEDICO", "DESCANSO MÉDICO", "VACACIONES", "ASISTENCIA", "ASISTENCIAS", "TOTAL",
                    "TOTALES", "SUBTOTAL", "TARDANZA", "TARDANZAS", "FALTA", "FALTAS", "FALTA JUSTIFICADA",
                    "FALTA INJUSTIFICADA", "LICENCIA", "PERMISO", "PERMISOS", "SUSPENSION", "SUSPENSIÓN", "RESUMEN",
                    "CESADO", "CESADOS", "N°", "NRO", "ITEM"}


def es_colaborador(nombre):
    """Un nombre de persona: con letras y que no sea una fila de resumen (DM, VACACIONES, TOTAL…)."""
    n = " ".join(str(nombre or "").strip().upper().split())
    return bool(n) and any(c.isalpha() for c in n) and n not in NO_COLABORADORES


def limpiar_no_colaboradores(user=None):
    """Desactiva los «colaboradores» que en realidad son filas de resumen. Devuelve cuántos se desactivaron."""
    n = 0
    for w in db().execute(select(Worker).where(Worker.activo.is_(True))).scalars():
        if not es_colaborador(w.nombre):
            w.activo = False
            n += 1
            audit(user, "COLABORADOR_NO_PERSONA", "Worker", w.id, {"nombre": w.nombre})
    return n


def sincronizar_usuarios(user=None):
    """V78: los usuarios activos de los perfiles de «asistencia_roles_por_area» (p. ej. técnicos de mantenimiento y personal
    de limpieza) figuran como colaboradores de su área, ligados a su usuario, para que su jefatura registre su asistencia.
    - Si ya hay un colaborador ligado a ese usuario, no se duplica (solo se reactiva si estaba de baja por esta regla).
    - Si hay un colaborador del área con el mismo nombre y sin usuario, se le liga (no se crea otro).
    - Si el usuario se desactiva, su colaborador del área deja de figurar.
    Devuelve cuántos colaboradores se crearon o cambiaron."""
    from ..models import User
    cfg = param("asistencia_roles_por_area", {}) or {}
    if not isinstance(cfg, dict):
        return 0
    area_de_rol = {r: area for area, roles in cfg.items() for r in (roles or [])}
    if not area_de_rol:
        return 0
    usuarios = db().execute(select(User).where(User.role_code.in_(list(area_de_rol)))).scalars().all()
    if not usuarios:
        return 0
    todos = db().execute(select(Worker)).scalars().all()
    por_usuario = {w.user_id: w for w in todos if w.user_id}
    n = 0
    for u in usuarios:
        area = area_de_rol[u.role_code]
        w = por_usuario.get(u.id)
        nombre = " ".join((u.nombre or u.username or "").split()).upper()[:160]
        if not u.activo:
            if w is not None and w.activo and w.area == area:
                w.activo = False
                n += 1
                audit(user, "COLABORADOR_USUARIO_INACTIVO", "Worker", w.id, {"usuario": u.username, "area": area})
            continue
        if not es_colaborador(nombre):
            continue
        if w is None:
            w = next((x for x in todos if not x.user_id and (x.area or "Producción") == area
                      and " ".join((x.nombre or "").split()).upper() == nombre), None)
            puesto = u.role.nombre if u.role is not None else u.role_code
            if w is None:
                w = Worker(nombre=nombre, area=area, puesto=puesto[:60], sublinea=puesto[:40], activo=True)
                db().add(w)
                todos.append(w)
            elif not w.puesto:
                w.puesto, w.sublinea = puesto[:60], (w.sublinea or puesto)[:40]
            w.user_id = u.id
            por_usuario[u.id] = w
            db().flush()
            n += 1
            audit(user, "COLABORADOR_DESDE_USUARIO", "Worker", w.id, {"usuario": u.username, "area": area})
        elif w.activo and w.area == area:
            # el nombre y el rol se mantienen como están en el usuario (si se corrigen en Usuarios, se ven aquí)
            puesto = (u.role.nombre if u.role is not None else u.role_code)[:60]
            if (w.nombre, w.puesto) != (nombre, puesto):
                antes = {"nombre": w.nombre, "puesto": w.puesto}
                w.nombre, w.puesto = nombre, puesto
                n += 1
                audit(user, "COLABORADOR_DESDE_USUARIO", "Worker", w.id, {"usuario": u.username, "antes": antes})
        elif not w.activo and w.area == area:
            # solo se reactiva si la baja la hizo esta misma regla (usuario desactivado y luego reactivado)
            from ..models import AuditLog
            baja = db().execute(select(AuditLog).where(
                AuditLog.entidad == "Worker", AuditLog.entidad_id == str(w.id),
                AuditLog.accion.in_(("COLABORADOR_USUARIO_INACTIVO", "COLABORADOR_USUARIO_ACTIVO", "COLABORADOR_GUARDADO",
                                     "PERSONAL_MANT"))).order_by(AuditLog.id.desc())).scalars().first()
            if baja is not None and baja.accion == "COLABORADOR_USUARIO_INACTIVO":
                w.activo = True
                n += 1
                audit(user, "COLABORADOR_USUARIO_ACTIVO", "Worker", w.id, {"usuario": u.username, "area": area})
    return n


def usuarios_de(workers):
    """V78: usuario del sistema ligado a cada colaborador ({id del colaborador: User}), para mostrar su usuario y rol."""
    from ..models import User
    ids = {w.user_id for w in workers if w.user_id}
    if not ids:
        return {}
    users = {u.id: u for u in db().execute(select(User).where(User.id.in_(ids))).scalars()}
    return {w.id: users[w.user_id] for w in workers if w.user_id in users}


def sin_roles(workers, roles):
    """V78: quita a los colaboradores ligados a un usuario de esos perfiles (p. ej. en Trabajos de mantenimiento no se
    ofrece al personal de limpieza). Los registrados a mano, sin usuario, se mantienen como antes."""
    roles = set(roles or ())
    usuarios = usuarios_de(workers)
    return [w for w in workers if not (w.id in usuarios and usuarios[w.id].role_code in roles)]


def workers_of(user, activos=False, ver=False):
    """Personal que el usuario registra (ver=False: su área) o que puede ver (ver=True: visible_areas)."""
    q = select(Worker).order_by(Worker.area, Worker.linea, Worker.nombre)
    if activos:
        q = q.where(Worker.activo.is_(True))
    filas = [w for w in db().execute(q).scalars() if es_colaborador(w.nombre)]  # V76: sin filas de resumen
    if ver:
        areas = visible_areas(user)
        return [w for w in filas if areas is None or (w.area or "Producción") in areas]
    area = area_of(user)
    return [w for w in filas if (w.area or "Producción") == area] if area else []


def can_register(user):
    if registra_todas(user):
        return True
    if has_perm(user, "personal.comercial") and not has_perm(user, "produccion.asistencia"):
        return True
    if has_perm(user, "asistencia.area") and not has_perm(user, "produccion.asistencia"):
        return True
    if not has_perm(user, "produccion.asistencia"):
        return False
    # V103: el Jefe y el Asistente de Producción registran la asistencia y el personal (se apoyan entre ellos)
    return True


def _require(user):
    if not can_register(user):
        raise BusinessError("Registra la asistencia el Jefe de Producción o el asistente designado.")


def states():
    return param("asistencia_estados", []) or []


def save_worker(user, datos, w=None):
    _require(user)
    nombre = (datos.get("nombre") or "").strip().upper()
    if not nombre:
        raise BusinessError("Indique el nombre del colaborador.")
    if not es_colaborador(nombre):
        raise BusinessError(f"«{nombre}» no es un colaborador (es una fila de resumen de la hoja de asistencia).")
    doc = (datos.get("documento") or "").strip()
    if doc and (not doc.isalnum() or len(doc) > 15):
        raise BusinessError("Documento inválido.")
    puesto = (datos.get("puesto") or "").strip()  # V18: puesto de la lista o «Otro» escrito
    if puesto == "__OTRO__":
        puesto = (datos.get("puesto_otro") or "").strip()
        if not puesto:
            raise BusinessError("Escriba el puesto («Otro»).")
    area = area_of(user) or "Producción"
    cfg = alta_config(area)
    # V24: cada área pide lo suyo: Producción línea y puesto (p. ej. maquinista); Comercial el canal; Limpieza y
    # Mantenimiento solo el colaborador; Logística el puesto (auxiliar de almacén o de despacho)
    linea = (datos.get("linea") or "").strip() if "linea" in cfg["campos"] or area == "Producción" else ""
    canal = (datos.get("canal") or "").strip() if "canal" in cfg["campos"] else ""
    if "canal" in cfg["campos"] and not canal:
        raise BusinessError("Indique el canal del vendedor.")
    if canal:
        from .prices import canales
        if canal not in canales():
            raise BusinessError(f"Canal no válido: {canal}.")
    if w is None:
        w = Worker(nombre=nombre)
        db().add(w)
    w.nombre, w.documento = nombre, doc
    w.area = area
    w.linea = linea[:60]  # V255
    w.canal = canal
    sub = (datos.get("sublinea") or "").strip() if "sublinea" in cfg["campos"] else ""
    w.puesto = puesto[:60]
    w.sublinea = (sub or puesto or "").strip()[:40]
    w.externo = str(datos.get("externo", "")) in ("1", "on", "true")
    w.activo = str(datos.get("activo", "1")) in ("1", "on", "true")
    db().flush()
    audit(user, "COLABORADOR_GUARDADO", "Worker", w.id, {"nombre": nombre, "area": area, "linea": w.linea,
                                                           "puesto": w.puesto, "canal": w.canal})
    return w


def register_day(user, fecha, marcas, observaciones=None, lineas=None):
    """marcas: {worker_id: estado}. Reemplaza el estado del día de cada colaborador. lineas (V18): {worker_id: línea}
    en la que trabajó ese día, si se reorganizó el equipo."""
    _require(user)
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)
    if fecha > date.today():
        raise BusinessError("No se registra asistencia de días futuros.")
    validos = set(states())
    n = 0
    for wid, estado in marcas.items():
        if not estado:
            continue
        if estado not in validos:
            raise BusinessError(f"Estado de asistencia no válido: {estado}.")
        w = db().get(Worker, int(wid))
        if w is None or (w.area or "Producción") != area_of(user):
            continue
        a = db().execute(select(Attendance).where(Attendance.worker_id == w.id, Attendance.fecha == fecha)).scalars().first()
        if a is None:
            a = Attendance(worker_id=w.id, fecha=fecha, estado=estado)
            db().add(a)
        a.estado = estado
        a.observacion = ((observaciones or {}).get(str(wid)) or "").strip()[:250]
        nueva = ((lineas or {}).get(str(wid)) or "").strip()[:60]
        a.linea = "" if nueva == (w.linea or "") else nueva
        a.user_id = user.id
        n += 1
    audit(user, "ASISTENCIA_REGISTRADA", "Attendance", fecha.isoformat(), {"registros": n})
    return n


def day(fecha):
    return {a.worker_id: a for a in db().execute(select(Attendance).where(Attendance.fecha == fecha)).scalars()}


def summary(desde=None, hasta=None, linea="", area="Producción", areas=False):
    """areas: conjunto de áreas (None = todas); si se omite, se usa «area»."""
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=29)
    if areas is False:
        areas = {area}
    rows = [a for a in db().execute(select(Attendance).where(Attendance.fecha >= desde, Attendance.fecha <= hasta)).scalars()
            if (areas is None or (a.worker.area or "Producción") in areas) and es_colaborador(a.worker.nombre)]
    por = defaultdict(Counter)
    for a in rows:
        if linea and a.worker.linea != linea:
            continue
        por[a.worker][a.estado] += 1
    total = Counter(a.estado for a in rows if not linea or a.worker.linea == linea)
    return {"desde": desde, "hasta": hasta, "por_persona": sorted(por.items(), key=lambda x: x[0].nombre), "total": total,
            "estados": states()}


def positions(user):
    """V18: puestos para la lista del colaborador: los perfiles de las áreas del usuario (o los configurados en
    «puestos_por_area»), más «Otro» que se escribe. V24: si el área tiene puestos en «alta_personal_por_area», solo
    esos (p. ej. Logística: auxiliar de almacén o de despacho)."""
    propios = alta_config(area_of(user)).get("puestos")
    if propios:
        return propios
    from sqlalchemy import select as _sel
    from ..models import Role
    areas = visible_areas(user)
    cfg = param("puestos_por_area", {}) or {}
    out = []
    for a in sorted(areas or cfg.keys() or []):
        out += list(cfg.get(a) or [])
    roles = db().execute(_sel(Role).order_by(Role.nombre)).scalars()
    out += [r.nombre for r in roles if areas is None or r.area in areas]
    return list(dict.fromkeys(x for x in out if x))


def import_workers(user, path):
    """V18: alta de colaboradores desde Excel (Nombre, Documento, Puesto o Línea, Externo). Devuelve (nuevos, actualizados)."""
    _require(user)
    from openpyxl import load_workbook
    ws = load_workbook(path, read_only=True, data_only=True).active
    filas = list(ws.iter_rows(values_only=True))
    if not filas:
        raise BusinessError("El archivo está vacío.")
    # V227: el encabezado puede no estar en la primera fila (p. ej. una fila vacía arriba): se busca en las primeras 15
    _noms = ("nombre", "nombres", "colaborador", "apellidos y nombres", "nombres y apellidos", "trabajador", "personal")
    h = next((k for k, f in enumerate(filas[:15])
              if any(str(c or "").strip().lower() in _noms for c in f)), 0)
    cab = [str(c or "").strip().lower() for c in filas[h]]
    filas = filas[h:]

    def col(*nombres):
        return next((i for i, c in enumerate(cab) if c in nombres), None)
    i_nom, i_doc = col(*_noms), col("documento", "dni", "doc", "nro documento", "n° documento", "ce")
    i_pue, i_lin, i_ext = col("puesto", "cargo"), col("línea", "linea"), col("externo")
    if i_nom is None:
        raise BusinessError("Falta la columna «Nombre».")
    nuevos = act = 0
    for f in filas[1:]:
        nombre = str(f[i_nom] or "").strip().upper() if i_nom < len(f) else ""
        if not nombre or not es_colaborador(nombre):  # V76: DM, VACACIONES, TOTAL… no son personas
            continue
        doc = str(f[i_doc] or "").strip() if i_doc is not None and i_doc < len(f) else ""
        if doc.endswith(".0"):
            doc = doc[:-2]
        w = None
        if doc:
            w = db().execute(select(Worker).where(Worker.documento == doc)).scalars().first()
        w = w or db().execute(select(Worker).where(Worker.nombre == nombre, Worker.area == (area_of(user) or "Producción"))).scalars().first()
        datos = {"nombre": nombre, "documento": doc,
                 "puesto": str(f[i_pue] or "").strip() if i_pue is not None and i_pue < len(f) else "",
                 "linea": str(f[i_lin] or "").strip() if i_lin is not None and i_lin < len(f) else "",
                 "externo": "1" if (i_ext is not None and i_ext < len(f) and str(f[i_ext] or "").strip().lower() in ("si", "sí", "1", "x", "true")) else ""}
        if w is None:
            nuevos += 1
        else:
            act += 1
        save_worker(user, datos, w)
    return nuevos, act


def eliminar_worker(user, w, motivo=""):
    """V103: el Jefe y el Asistente de cada área quitan a un colaborador de su lista. Si tiene historial (asistencia,
    tickets, limpieza…) queda inactivo y se conserva; si no, se borra. Devuelve «eliminado» o «inactivo»."""
    from ..models import Attendance, CleaningAssignment, MaintenanceDailyReport, Ticket, WorkOrder
    _require(user)
    area = area_of(user) or "Producción"
    if (w.area or "Producción") != area and visible_areas(user) is not None:
        raise BusinessError(f"{w.nombre} es de {w.area or 'Producción'}: lo quita esa área.")
    usado = any(db().execute(select(m).where(getattr(m, c) == w.id).limit(1)).first() for m, c in (
        (Attendance, "worker_id"), (CleaningAssignment, "worker_id"), (MaintenanceDailyReport, "worker_id"),
        (Ticket, "asignado_worker_id"), (WorkOrder, "asignado_worker_id")))
    datos = {"nombre": w.nombre, "area": w.area, "motivo": (motivo or "").strip()[:200]}
    if usado:
        w.activo = False
        audit(user, "COLABORADOR_INACTIVO", "Worker", w.id, datos)
        return "inactivo"
    wid = w.id
    db().delete(w)
    db().flush()
    audit(user, "COLABORADOR_ELIMINADO", "Worker", wid, datos)
    return "eliminado"
