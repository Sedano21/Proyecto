"""Carga de catálogos (desde app/catalogs.py) y de datos FICTICIOS de demostración."""
import os
import tempfile
from datetime import datetime, date, timedelta

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from . import catalogs as C
from .db import db
from .models import (AlertType, Customer, Driver, GGAlertPreference, ImportPhaseTemplate, LeadTime, Param, Permission,
                     Product, ProductionLine, Role, RolePermission, User, Vehicle, Warehouse)

DEMO_PASSWORD = "Demo2026!"

DEMO_USERS = [
    # username, nombre, rol. Una cuenta por persona según los organigramas, con el nombre del puesto (sin nombres reales).
    ("gerente.general", "Gerencia General", "GERENCIA_GENERAL"),
    ("gerente.adjunto", "Gerente General Adjunto", "GERENTE_GENERAL_ADJUNTO"),
    ("sistemas", "Administrador de Sistemas", "SISTEMAS"),
    ("gerente.comercial", "Gerente Comercial", "GERENTE_COMERCIAL"),
    ("jefe.ventas", "Jefe Comercial", "JEFE_VENTAS"),
    ("coord.ventas", "Coordinador de Ventas", "COORD_VENTAS"),
    ("asist.ventas", "Asistente de Ventas", "ASIST_VENTAS"),
    ("vendedor1", "Ejecutivo Comercial 1", "EJECUTIVO_VENTAS"),
    ("vendedor2", "Ejecutivo Comercial 2", "EJECUTIVO_VENTAS"),
    # Logística (organigrama del 23-oct-2026)
    ("jefe.logistica", "Jefe de Logística", "JEFE_LOGISTICA"),
    ("coord.logistica", "Coordinador de Logística", "COORD_LOGISTICA"),
    ("coord.almacen", "Supervisor de Almacén 1560", "COORD_ALMACEN"),
    ("coord.almacen.mp", "Supervisor de Almacén 1524", "COORD_ALMACEN_MP"),
    ("superv.almacen", "Supervisión de Almacén (por almacén) 1560", "SUPERV_ALMACEN"),
    ("lider.almacen", "Líder Operativo 1560", "LIDER_ALMACEN"),
    ("asist.almacen", "Asistente de Almacén 1560", "ASIST_ALMACEN"),
    ("aux.almacen", "Auxiliar de Almacén 1", "AUX_ALMACEN"),
    ("aux.almacen2", "Auxiliar de Almacén 2", "AUX_ALMACEN"),
    ("aux.almacen3", "Auxiliar de Almacén 3", "AUX_ALMACEN"),
    ("aux.almacen4", "Auxiliar de Almacén 4", "AUX_ALMACEN"),
    ("montacarguista", "Montacarguista 1", "MONTACARGUISTA"),
    ("lider.almacen2", "Líder Operativo 1560 turno tarde", "LIDER_ALMACEN"),
    ("montacarguista2", "Montacarguista 2 turno tarde", "MONTACARGUISTA"),
    ("superv.almacen.mp", "Supervisión de Almacén (por almacén) 1524 / Externos", "SUPERV_ALMACEN"),
    ("aux.almacen.mp", "Auxiliar de Almacén 1524", "AUX_ALMACEN"),
    ("montacarguista.mp", "Montacarguista 1524", "MONTACARGUISTA"),
    ("coord.distribucion", "Coordinador de Distribución", "COORD_DISTRIBUCION"),
    ("asist.distribucion", "Asistente de Distribución", "ASIST_DISTRIBUCION"),
    ("conductor1", "Chofer 1", "CONDUCTOR"),
    ("conductor2", "Chofer 2", "CONDUCTOR"),
    ("conductor3", "Chofer 3", "CONDUCTOR"),
    ("conductor4", "Chofer 4", "CONDUCTOR"),
    ("conductor5", "Chofer 5", "CONDUCTOR"),
    ("aux.despacho", "Auxiliar de Despacho 1", "AUX_DESPACHO"),
    ("aux.despacho2", "Auxiliar de Despacho 2", "AUX_DESPACHO"),
    ("aux.despacho3", "Auxiliar de Despacho 3", "AUX_DESPACHO"),
    ("aux.despacho4", "Auxiliar de Despacho 4", "AUX_DESPACHO"),
    ("aux.despacho5", "Auxiliar de Despacho 5", "AUX_DESPACHO"),
    ("jefe.produccion", "Jefe de Producción", "JEFE_PRODUCCION"),
    ("asist.produccion", "Asistente de Producción 1", "ASIST_PRODUCCION"),
    ("asist.produccion2", "Asistente de Producción 2", "ASIST_PRODUCCION"),
    ("asist.selmanual", "Encargada de Selección Manual", "ASIST_PROD_SEL_MANUAL"),  # V241
    ("jefe.calidad", "Jefe de Calidad", "JEFE_CALIDAD"),
    ("superv.calidad", "Supervisor de Calidad", "SUPERV_CALIDAD"),
    ("asist.calidad", "Asistente de Calidad", "ASIST_CALIDAD"),
    ("compras", "Coordinador de Compras", "COMPRAS"),
    ("importaciones", "Importaciones", "IMPORTACIONES"),
    ("seguridad", "Seguridad", "SEGURIDAD"),
    ("facturacion", "Facturación", "FACTURACION"),
    ("coord.finanzas", "Coordinación de Finanzas", "COORD_FINANZAS"),
    ("jefe.finanzas", "Jefe de Administración y Finanzas", "JEFE_ADMIN_FINANZAS"),
    ("jefe.operaciones", "Jefatura de Operaciones", "JEFE_OPERACIONES"),
] + list(getattr(C, "DEMO_USERS_V22", [])) + list(getattr(C, "DEMO_USERS_V24", [])) + list(getattr(C, "DEMO_USERS_V27", []))


def seed_catalogs():
    s = db()
    if s.execute(select(Role)).first():
        return False
    for code, nombre, area, fuente, obs in C.ROLES:
        s.add(Role(code=code, nombre=nombre, area=area, fuente=fuente, observacion=obs))
    for code, nombre, modulo, tipo in C.PERMISSIONS:
        s.add(Permission(code=code, nombre=nombre, modulo=modulo, tipo=tipo))
    s.flush()
    for role, perms in C.ROLE_PERMISSIONS.items():
        seen = {}
        for perm, origen, fuente in perms:
            # DEFINIDO prevalece sobre PROPUESTO si el permiso aparece dos veces
            if perm in seen and seen[perm][0] == "DEFINIDO":
                continue
            seen[perm] = (origen, fuente)
        for perm, (origen, fuente) in seen.items():
            s.add(RolePermission(role_code=role, perm_code=perm, origen=origen, fuente=fuente))
    for code, nombre, area, grupo, prio, roles, origen, fuente, cond, correo in C.ALERT_TYPES:
        s.add(AlertType(code=code, nombre=nombre, area=area, grupo=grupo, prioridad=prio, roles=roles,
                        origen_destinatarios=origen, fuente=fuente, condicion=cond, enviar_correo=correo,
                        naturaleza="INFORMATIVA" if code in C.ALERT_INFORMATIVAS else "TAREA"))
    for key, valor, tipo, grupo, desc, estado, fuente in C.PARAMS:
        s.add(Param(key=key, valor={"v": valor}, tipo=tipo, grupo=grupo, descripcion=desc, estado=estado, fuente=fuente))
    for code, nombre, uso, prio, res, fuente, obs in C.WAREHOUSES:
        s.add(Warehouse(code=code, nombre=nombre, uso=uso, prioridad=prio, reservable=res, fuente=fuente, observacion=obs))
    for cat, dmin, dmax, md, mh, desc in C.LEAD_TIMES:
        s.add(LeadTime(categoria=cat, dias_min=dmin, dias_max=dmax, mes_desde=md, mes_hasta=mh, descripcion=desc,
                       fuente="Informe Funcional §7"))
    cap = {g["lineas"][0]: g["kg_dia"] for g in next(v for k, v, *_ in C.PARAMS if k == "capacidad_lineas")
           if len(g["lineas"]) == 1}  # las líneas de un grupo compartido usan la capacidad del grupo
    for i, (code, nombre, fuente) in enumerate(C.PRODUCTION_LINES):
        tipo, tipos = C.LINEAS_TIPOS.get(code, ("", []))
        s.add(ProductionLine(code=code, nombre=nombre, fuente=fuente, capacidad_kg_dia=cap.get(code), tipo=tipo,
                             tipos_producto=list(tipos), orden=i + 1))
    for orden, nombre, dias, rec, rol in C.DEMO_IMPORT_PHASES:
        s.add(ImportPhaseTemplate(orden=orden, nombre=nombre, dias_desde_inicio=dias, recordatorio_dias=rec,
                                  responsable_rol=rol, estado_def="DEMO"))
    s.flush()
    _sync_zones()
    s.flush()
    _jefe_operaciones_todo()  # V190
    return True



def _apply_param_changes():
    """Aplica una sola vez los cambios de valor decididos por el usuario (C.PARAMS_CAMBIO) si el parámetro conserva el
    valor anterior (si alguien ya lo configuró distinto, se respeta). Queda en la auditoría."""
    from .models import AuditLog
    s = db()
    n = 0
    for key, anterior, nuevo, fuente in getattr(C, "PARAMS_CAMBIO", []):
        marca = f"{key}:{fuente}"[:60]  # audit_log.entidad_id es VARCHAR(60)
        if s.execute(select(AuditLog).where(AuditLog.accion == "PARAMETRO_CAMBIO_CATALOGO",
                                            AuditLog.entidad_id == marca)).first():
            continue
        p = s.get(Param, key)
        aplicado = p is not None and (p.valor or {}).get("v") == anterior
        if aplicado:
            p.valor = {"v": nuevo}
            n += 1
        s.add(AuditLog(user_id=None, accion="PARAMETRO_CAMBIO_CATALOGO", entidad="Param", entidad_id=marca,
                       detalle={"anterior": anterior, "nuevo": nuevo, "aplicado": aplicado, "fuente": fuente}))
    # V45: agregar elementos a un parámetro de tipo lista una sola vez, conservando lo que ya tenga configurado
    for key, agregar, fuente in getattr(C, "PARAMS_AGREGAR", []):
        marca = f"+{key}:{fuente}"[:60]
        if s.execute(select(AuditLog).where(AuditLog.accion == "PARAMETRO_CAMBIO_CATALOGO",
                                            AuditLog.entidad_id == marca)).first():
            continue
        p = s.get(Param, key)
        if isinstance(agregar, dict):  # V76: diccionarios: solo las claves que faltan (no pisa lo configurado)
            actual = dict((p.valor or {}).get("v") or {}) if p is not None else {}
            nuevos = {k: v for k, v in agregar.items() if k not in actual}
            if p is not None and nuevos:
                p.valor = {"v": dict(actual, **nuevos)}
                n += 1
            s.add(AuditLog(user_id=None, accion="PARAMETRO_CAMBIO_CATALOGO", entidad="Param", entidad_id=marca,
                           detalle={"agregado": nuevos, "fuente": fuente}))
            continue
        actual = list((p.valor or {}).get("v") or []) if p is not None else []
        nuevos = [x for x in agregar if x not in actual]
        if p is not None and nuevos and isinstance((p.valor or {}).get("v", []), list):
            p.valor = {"v": actual + nuevos}
            n += 1
        s.add(AuditLog(user_id=None, accion="PARAMETRO_CAMBIO_CATALOGO", entidad="Param", entidad_id=marca,
                       detalle={"anterior": actual, "agregado": nuevos, "fuente": fuente}))
    # V132: parámetros propuestos que el usuario confirmó: pasan a DEFINIDO una sola vez (el valor no se toca)
    for key, fuente in getattr(C, "PARAMS_DEFINIDOS", []):
        marca = f"={key}:{fuente}"[:60]
        if s.execute(select(AuditLog).where(AuditLog.accion == "PARAMETRO_CAMBIO_CATALOGO",
                                            AuditLog.entidad_id == marca)).first():
            continue
        p = s.get(Param, key)
        antes = p.estado if p is not None else None
        if p is not None and p.estado != "DEFINIDO":
            p.estado = "DEFINIDO"
            n += 1
        s.add(AuditLog(user_id=None, accion="PARAMETRO_CAMBIO_CATALOGO", entidad="Param", entidad_id=marca,
                       detalle={"estado_anterior": antes, "estado": "DEFINIDO", "fuente": fuente}))
    return n


def sync_catalogs():
    """Agrega a una base existente los roles, permisos, asignaciones, tipos de alerta y parámetros nuevos del catálogo,
    sin modificar lo que ya fue configurado (no destructivo). Devuelve cuántos registros agregó."""
    s = db()
    n = 0
    for code, nombre, area, fuente, obs in C.ROLES:
        if s.get(Role, code) is None:
            s.add(Role(code=code, nombre=nombre, area=area, fuente=fuente, observacion=obs))
            n += 1
    for code, nombre, modulo, tipo in C.PERMISSIONS:
        if s.get(Permission, code) is None:
            s.add(Permission(code=code, nombre=nombre, modulo=modulo, tipo=tipo))
            n += 1
    s.flush()
    existentes = {(rp.role_code, rp.perm_code) for rp in s.execute(select(RolePermission)).scalars()}
    for role, perms in C.ROLE_PERMISSIONS.items():
        for perm, origen, fuente in perms:
            if (role, perm) not in existentes:
                s.add(RolePermission(role_code=role, perm_code=perm, origen=origen, fuente=fuente))
                existentes.add((role, perm))
                n += 1
    for code, nombre, area, grupo, prio, roles, origen, fuente, cond, correo in C.ALERT_TYPES:
        if s.get(AlertType, code) is None:
            s.add(AlertType(code=code, nombre=nombre, area=area, grupo=grupo, prioridad=prio, roles=roles,
                            origen_destinatarios=origen, fuente=fuente, condicion=cond, enviar_correo=correo,
                            naturaleza="INFORMATIVA" if code in C.ALERT_INFORMATIVAS else "TAREA"))
            n += 1
    for key, valor, tipo, grupo, desc, estado, fuente in C.PARAMS:
        if s.get(Param, key) is None:
            s.add(Param(key=key, valor={"v": valor}, tipo=tipo, grupo=grupo, descripcion=desc, estado=estado, fuente=fuente))
            n += 1
    s.flush()
    n += _sync_zones()
    n += _retire_permissions()
    n += _apply_param_changes()
    n += _apply_alert_role_changes()
    n += _rename_roles()
    n += _rename_demo_users()
    n += _merge_roles()
    from .services.liberar_lotes_sap import aplicar_una_vez  # V158: una sola vez, autorizado por el usuario
    n += aplicar_una_vez()
    from .services.picking import desasignar_automaticas_una_vez  # V189: una sola vez, pedido por el usuario
    n += desasignar_automaticas_una_vez()
    n += _jefe_operaciones_todo()
    return n


def _jefe_operaciones_todo():
    """V190: la Jefatura de Operaciones «ejecuta todo de todos los perfiles de distribución, almacén, logística y
    producción»: recibe los permisos que tienen esos perfiles en la base (los del catálogo y los dados en Configuración).
    Se repite en cada actualización y solo agrega lo que falta (no quita nada)."""
    from .models import AuditLog
    s = db()
    jop = C.JOP_TODO_ROLE
    if s.get(Role, jop) is None:
        return 0
    roles = [r.code for r in s.execute(select(Role).where(Role.area.in_(C.JOP_TODO_AREAS))).scalars() if r.code != jop]
    ya = {rp.perm_code for rp in s.execute(select(RolePermission).where(RolePermission.role_code == jop)).scalars()}
    nuevos = []
    for rp in s.execute(select(RolePermission).where(RolePermission.role_code.in_(roles))).scalars():
        if rp.perm_code not in ya:
            ya.add(rp.perm_code)
            nuevos.append(rp.perm_code)
            s.add(RolePermission(role_code=jop, perm_code=rp.perm_code, origen="DEFINIDO", fuente=C.JOP_TODO_FUENTE))
    if nuevos:
        s.add(AuditLog(user_id=None, accion="PERMISOS_JEFE_OPERACIONES", entidad="RolePermission", entidad_id=jop,
                       detalle={"agregados": sorted(nuevos), "de_roles": roles}))
        s.flush()
    return len(nuevos)


def _sync_zones():
    """V22: zonas de la planta indicadas por la empresa (mantenimiento, limpieza y fumigación), si faltan."""
    from .models import SanitationZone
    s = db()
    n = 0
    existentes = {z.nombre for z in s.execute(select(SanitationZone)).scalars()}
    for nombre, grupo, area in getattr(C, "ZONAS_PLANTA", []):
        if nombre not in existentes:
            s.add(SanitationZone(nombre=nombre, grupo=grupo, area=area,
                                 tipo_zona=getattr(C, "TIPO_ZONA_INICIAL", {}).get(nombre, "PLANTA")))
            n += 1
    return n


def _apply_alert_role_changes():
    """Cambios de destinatarios de alertas decididos por el usuario (una sola vez; queda en la auditoría)."""
    from .models import AuditLog
    s = db()
    n = 0
    for code, quitar, agregar in getattr(C, "ALERTAS_ROLES_CAMBIO", []):
        clave = f"{code}:-{','.join(quitar)}:+{','.join(agregar)}"[:60]
        if s.execute(select(AuditLog).where(AuditLog.accion == "ALERTA_ROLES_CATALOGO", AuditLog.entidad_id == clave)).first():
            continue
        agregar = [C.ROLES_FUSIONADOS.get(r, r) for r in agregar]
        t = s.get(AlertType, code)
        if t is not None:
            roles = [r for r in (t.roles or []) if r not in quitar] + [r for r in agregar if r not in (t.roles or [])]
            if roles != list(t.roles or []):
                t.roles = roles
                n += 1
        s.add(AuditLog(user_id=None, accion="ALERTA_ROLES_CATALOGO", entidad="AlertType", entidad_id=clave,
                       detalle={"quitar": quitar, "agregar": agregar}))
    s.flush()
    return n


def _rename_roles():
    """Nomenclatura de puestos decidida por el usuario (p. ej. «Supervisor de 1524 y 1560»)."""
    s = db()
    n = 0
    for code, nombre in getattr(C, "ROLES_RENOMBRE", {}).items():
        r = s.get(Role, code)
        if r is not None and r.nombre != nombre:
            r.nombre = nombre
            n += 1
    for u in s.execute(select(User).where(User.username == "coord.almacen")).scalars():
        if u.nombre in ("Coordinador de Almacenes", "Coordinación de Almacén 1560 (demo)"):
            u.nombre = "Supervisor de 1524 y 1560"
            n += 1
    for username, (anterior, nuevo) in getattr(C, "DEMO_RENOMBRE", {}).items():
        for u in s.execute(select(User).where(User.username == username, User.nombre == anterior)).scalars():
            u.nombre = nuevo
            n += 1
    return n


def _merge_roles():
    """V16: perfiles retirados (C.ROLES_FUSIONADOS, p. ej. Gerencia de Operaciones → Gerente General Adjunto). Sus
    usuarios, permisos, destinatarios de alertas (también las abiertas) y parámetros pasan al perfil nuevo y el perfil
    viejo se elimina. Además agrega al «jefe_por_rol» guardado los jefes nuevos del catálogo. Queda en la auditoría."""
    from .models import Alert, AuditLog
    s = db()
    n = 0
    for viejo, nuevo in getattr(C, "ROLES_FUSIONADOS", {}).items():
        rol = s.get(Role, viejo)
        if rol is None or s.get(Role, nuevo) is None:
            continue
        usuarios = list(s.execute(select(User).where(User.role_code == viejo)).scalars())
        for u in usuarios:
            u.role_code = nuevo
        ya = {rp.perm_code for rp in s.execute(select(RolePermission).where(RolePermission.role_code == nuevo)).scalars()}
        for rp in list(s.execute(select(RolePermission).where(RolePermission.role_code == viejo)).scalars()):
            if rp.perm_code not in ya:
                s.add(RolePermission(role_code=nuevo, perm_code=rp.perm_code, origen=rp.origen,
                                     fuente=f"{C.V16}: funciones de {rol.nombre}"))
                ya.add(rp.perm_code)
            s.delete(rp)
        for t in s.execute(select(AlertType)).scalars():
            if viejo in (t.roles or []):
                t.roles = C._fusiona(list(t.roles), viejo, nuevo)
        for a in s.execute(select(Alert)).scalars():
            if viejo in (a.roles or []) or a.asignado_rol == viejo:
                a.roles = C._fusiona(list(a.roles or []), viejo, nuevo)
                a.asignado_rol = nuevo if a.asignado_rol == viejo else a.asignado_rol
        for p in s.execute(select(Param)).scalars():
            v = (p.valor or {}).get("v")
            v2 = C._fusiona(v, viejo, nuevo)
            if p.key == "jefe_por_rol" and isinstance(v2, dict):
                v2[nuevo] = [x for x in v2.get(nuevo, []) if x != nuevo] or ["GERENCIA_GENERAL"]
            if v2 != v:
                p.valor = {"v": v2}
        s.flush()
        s.delete(rol)
        s.add(AuditLog(user_id=None, accion="PERFIL_RETIRADO_CATALOGO", entidad="Role", entidad_id=viejo,
                       detalle={"pasa_a": nuevo, "usuarios": [u.username for u in usuarios], "fuente": C.V16}))
        n += 1
    p = s.get(Param, "jefe_por_rol")
    catalogo = next((v for k, v, *_ in C.PARAMS if k == "jefe_por_rol"), {})
    if p is not None and isinstance((p.valor or {}).get("v"), dict):
        v = dict(p.valor["v"])
        nuevos = {k: x for k, x in catalogo.items() if k not in v and k in ("COORD_FINANZAS",)}
        if nuevos:
            v.update(nuevos)
            p.valor = {"v": v}
            n += 1
    s.flush()
    return n


def _retire_permissions():
    """Retira una sola vez las asignaciones que el usuario decidió quitar (C.PERMISOS_RETIRADOS); queda en la auditoría."""
    from .models import AuditLog
    s = db()
    n = 0
    for code, tipo in C.PERMISOS_TIPO.items():
        p = s.get(Permission, code)
        if p is not None and p.tipo != tipo:
            p.tipo = tipo
    for role, perm, fuente in C.PERMISOS_RETIRADOS:
        clave = f"{role}:{perm}"[:60]
        if s.execute(select(AuditLog).where(AuditLog.accion == "PERMISO_RETIRADO_CATALOGO",
                                            AuditLog.entidad_id == clave)).first():
            continue
        rp = s.execute(select(RolePermission).where(RolePermission.role_code == role,
                                                    RolePermission.perm_code == perm)).scalars().first()
        if rp is not None:
            s.delete(rp)
            n += 1
        s.add(AuditLog(user_id=None, accion="PERMISO_RETIRADO_CATALOGO", entidad="RolePermission", entidad_id=clave,
                       detalle={"fuente": fuente, "existia": rp is not None}))
    s.flush()
    return n


def _rename_demo_users():
    """Quita «demo» del nombre de las cuentas de ejemplo ya creadas (usa el nombre del puesto). No toca otros usuarios."""
    s = db()
    n = 0
    nombres = {u: nm for u, nm, _ in DEMO_USERS}
    for u in s.execute(select(User).where(User.username.in_(list(nombres)))).scalars():
        if "demo" in (u.nombre or "").lower() and u.nombre != nombres[u.username]:
            u.nombre = nombres[u.username]
            n += 1
    return n


def add_missing_demo_users():
    """Solo para la base de demostración: crea las cuentas de ejemplo que falten (una por puesto del organigrama)."""
    s = db()
    from .services.core import param as _param
    existentes = set(s.execute(select(User.username)).scalars())
    nuevos = []
    for username, nombre, rol in DEMO_USERS:
        if username in existentes or s.get(Role, rol) is None:
            continue
        u = create_user(username, nombre, rol)
        u.aviso_aceptado = {"version": _param("aviso_datos_version", ""), "ts": "demo", "ip": ""}
        u.clave_ts = datetime.now()
        if rol in ("AUX_ALMACEN", "AUX_DESPACHO", "LIDER_ALMACEN", "ASIST_ALMACEN", "MONTACARGUISTA", "SUPERV_ALMACEN"):
            u.almacen = "EXT-002" if username.endswith(".mp") else "ALM-001"
        nuevos.append(username)
    return nuevos


def _hash_opts():
    m = os.environ.get("PASSWORD_HASH_METHOD")  # solo para acelerar pruebas automatizadas
    return {"method": m} if m else {}


def create_user(username, nombre, role, password=DEMO_PASSWORD, email=None):
    s = db()
    u = User(username=username, nombre=nombre, role_code=role, email=email or f"{username}@demo.local",
             password_hash=generate_password_hash(password, **_hash_opts()))
    s.add(u)
    s.flush()
    if role in ("GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO"):
        for t in C.GG_DIRECT_DEFAULT:
            s.add(GGAlertPreference(user_id=u.id, type_code=t, recibir_directo=True))
    return u


def seed_demo(upload_dir=None, today=None):
    """Usuarios por rol, clientes, flota y datos de stock/BOM/salidas FICTICIOS cargados por el flujo real de cargas."""
    from .demo_data import INSUMOS, PRODUCTS, write_all
    from .services import uploads
    s = db()
    today = today or date.today()
    if s.execute(select(User)).first():
        return False
    users = {u: create_user(u, n, r) for u, n, r in DEMO_USERS}
    from .services.core import param as _param
    for _u in users.values():  # demostración: aviso de datos aceptado (los usuarios reales lo aceptan al primer ingreso)
        _u.aviso_aceptado = {"version": _param("aviso_datos_version", ""), "ts": "demo", "ip": ""}
        _u.clave_ts = datetime.now()
    for u in users.values():  # almacén del personal operativo (para programar el picking)
        if u.role_code in ("AUX_ALMACEN", "AUX_DESPACHO", "LIDER_ALMACEN", "ASIST_ALMACEN", "MONTACARGUISTA", "SUPERV_ALMACEN"):
            u.almacen = "EXT-002" if u.username.endswith(".mp") else "ALM-001"
    admin = users["sistemas"]
    # parámetros de demostración (marcados DEMO; no son valores aprobados)
    for key, val in (("cortes_preparacion", ["09:00", "13:00", "16:00"]), ("dias_vencimiento_proximo", 30)):
        p = s.get(Param, key)
        p.valor = {"v": val}
        p.estado = "DEMO"
    # clientes ficticios
    clientes = [
        ("20000000001", "CLIENTE DEMO MAYORISTA S.A.C.", "MAYORISTA", "AV. DEMO 100", "ATE", "08:00-12:00", False, None),
        ("20000000002", "CLIENTE DEMO RESTAURANTES S.A.C.", "HOTELES - RESTAURANTES", "JR. DEMO 200", "SURCO", "09:00-11:00", True, 120),
        ("20000000003", "CLIENTE DEMO AUTOSERVICIOS S.A.", "AUTOSERVICIOS", "AV. PRUEBA 300", "PUNTA HERMOSA", "07:00-10:00", True, 180),
        ("20000000004", "CLIENTE DEMO CATERING E.I.R.L.", "CATERING", "CALLE FICTICIA 400", "ATE", "10:00-16:00", False, None),
        ("20000000005", "CLIENTE DEMO INSTITUCIONAL S.A.C.", "INSTITUCIONAL", "AV. EJEMPLO 500", "CALLAO", "08:00-17:00", False, None),
    ]
    for ruc, nombre, grupo, dirc, dist, hor, cita, vida in clientes:
        s.add(Customer(ruc=ruc, nombre=nombre, grupo=grupo, direccion=dirc, distrito=dist, provincia="LIMA",
                       horario_recepcion=hor, requiere_cita=cita, vida_util_min_dias=vida))
    # flota ficticia (capacidades tomadas de la tabla de transportes; placas y nombres inventados)
    drivers = [Driver(nombre=f"Chofer {i}", licencia=f"Q0000000{i}", user_id=users[f"conductor{i}"].id) for i in (1, 2, 3)]
    drivers.append(Driver(nombre="Chofer externo", licencia="Q00000009", externo=True))
    drivers += [Driver(nombre=f"Chofer {i}", licencia=f"Q0000000{i}", user_id=users[f"conductor{i}"].id) for i in (4, 5)]
    s.add_all(drivers)
    s.flush()
    s.add_all([
        Vehicle(placa="DEM-450", descripcion="Unidad liviana (demo)", propio=True, capacidad_kg=450,
                conductor_habitual_id=drivers[3].id, observacion="Conductor externo"),
        Vehicle(placa="DEM-4T5", descripcion="Camión 4.5 TN (demo)", propio=True, capacidad_kg=4500, conductor_habitual_id=drivers[0].id),
        Vehicle(placa="DEM-10T", descripcion="Camión 10 TN (demo)", propio=True, capacidad_kg=10000, conductor_habitual_id=drivers[1].id),
        Vehicle(placa="DEM-25T", descripcion="Camión 25 TN (demo)", propio=True, capacidad_kg=25000, conductor_habitual_id=drivers[2].id),
        Vehicle(placa="TER-2T", descripcion="Transporte externo 2 TN (demo)", propio=False, capacidad_kg=2000, disponible=True),
    ])
    s.flush()
    from .models import VehicleDocument
    for i, v in enumerate(s.execute(select(Vehicle)).scalars()):  # SOAT ficticio vigente: sin él la unidad no se asigna
        s.add(VehicleDocument(vehicle_id=v.id, tipo="SOAT", numero=f"SOAT-DEMO-{i + 1:03d}", fecha=today - timedelta(days=60),
                              vencimiento=today + timedelta(days=300), estado="VIGENTE", observacion="Dato ficticio"))
    # V13: zonas de saneamiento ficticias (sin zonas la bitácora y la fumigación no tienen dónde registrar)
    from .models import SanitationZone
    for nombre, area, lim, fum in (("Almacén PT – zona A (demo)", "Almacén", 7, 30), ("Almacén MP (demo)", "Almacén", 7, 30),
                                   ("Línea de envasado (demo)", "Producción", 1, 60), ("Áreas externas (demo)", "Exteriores", 7, 90)):
        s.add(SanitationZone(nombre=nombre, area=area, frecuencia_limpieza_dias=lim, frecuencia_fumigacion_dias=fum))
    s.flush()
    # archivos ficticios procesados por el mismo flujo de validación/autorización
    folder = upload_dir or tempfile.mkdtemp(prefix="demo_")
    files = write_all(folder, today)
    # Cada carga la autoriza el rol responsable (Sistemas administra pero no aprueba, decisión Q4)
    for tipo, key, opts, quien in (("PRODUCTOS", "productos", {}, "sistemas"), ("STOCK", "stock", {}, "coord.almacen"),
                                   ("BOM", "bom", {"incluye_merma": "NO"}, "jefe.produccion"),
                                   ("SALIDAS", "salidas", {}, "coord.almacen"),
                                   ("PRECIOS", "precios", {}, "jefe.ventas"),
                                   ("PRECIOS_GRANEL", "precios_granel", {}, "jefe.ventas"),
                                   ("CLIENTES_CONDICIONES", "clientes", {}, "jefe.ventas")):
        b = uploads.create_batch(users[quien], tipo, files[key], os.path.basename(files[key]))
        uploads.confirm(b, users[quien], opts)
    # completar catálogo de insumos y parámetros por producto
    for code, desc, cat in INSUMOS:
        p = s.get(Product, code)
        if p is None:
            p = Product(code=code, descripcion=desc)
            s.add(p)
        p.tipo = "INSUMO" if not code.startswith("RE-") else ""
        p.um = "KILOGRAMO" if code.startswith("EN-") else "UNIDAD"
        p.categoria_reposicion = cat
    for code, *_rest, cat in PRODUCTS:
        p = s.get(Product, code)
        p.categoria_reposicion = cat
        if code.startswith("MP") or code.startswith("GR"):
            p.grupo_humedad = "QUINUA_CANIHUA_MOTE" if code.startswith("GR") else "OTROS"
    s.get(Product, "PT-901").producto_base = "ARVEJA VERDE PARTIDA"
    s.get(Product, "PT-902").producto_base = "ARVEJA VERDE PARTIDA"
    s.get(Product, "PT-906").producto_base = "ARVEJA VERDE PARTIDA"
    s.flush()
    return {"usuarios": len(users), "archivos": files}
