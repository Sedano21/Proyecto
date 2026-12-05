"""V25 (08-nov-2026): chat interno uno a uno. Cada persona elige a quién escribir; puede adjuntar la pantalla de la que
escribe («sobre esto») para que quien recibe vaya directo. El destinatario ve el contador de no leídos en la barra superior
y recibe una notificación en el celular si las activó. No hay grupos. V67: se puede adjuntar una foto."""
from sqlalchemy import and_, func, or_, select

from ..db import db
from ..models import ChatMessage, User, now
from .core import BusinessError, has_perm

MAX = 2000


def _req(user):
    if not has_perm(user, "chat.usar"):
        raise BusinessError("Su perfil no usa el chat.")


def _roles_con_chat():
    from ..models import RolePermission
    return {r for r, in db().execute(select(RolePermission.role_code).where(RolePermission.perm_code == "chat.usar"))}


def contactos(user):
    """V85: el chat es operativo; solo aparecen quienes lo usan (lo administrativo se comunica por Teams)."""
    roles = _roles_con_chat()
    return [u for u in db().execute(select(User).where(User.activo.is_(True), User.id != user.id).order_by(User.nombre)).scalars()
            if not u.username.startswith("sim.") and u.role_code in roles]


def enviar(user, para_id, texto, ref_url="", ref_titulo="", archivo=""):
    _req(user)
    texto = (texto or "").strip()
    if not texto and archivo:
        texto = "(foto)"  # V67: se puede enviar solo una foto
    if not texto:
        raise BusinessError("Escriba el mensaje.")
    if len(texto) > MAX:
        raise BusinessError(f"El mensaje es muy largo (máximo {MAX} caracteres).")
    para = db().get(User, int(para_id or 0))
    if para is None or not para.activo or para.id == user.id:
        raise BusinessError("Elija a quién escribir.")
    if para.role_code not in _roles_con_chat():
        raise BusinessError("Esa persona no usa el chat del módulo (el personal administrativo se comunica por Teams).")
    ref_url = (ref_url or "").strip()
    if ref_url and not (ref_url.startswith("/") and not ref_url.startswith("//")):
        ref_url = ""  # solo enlaces internos del sistema
    m = ChatMessage(de_id=user.id, para_id=para.id, texto=texto, ref_url=ref_url[:300], ref_titulo=(ref_titulo or "").strip()[:160],
                    archivo=archivo or "")
    db().add(m)
    db().flush()
    _notificar(m, user, para)
    return m


def _notificar(m, user, para):
    from . import push
    from .simulacion import bloqueo_externo
    if bloqueo_externo():
        return
    try:
        push.enviar_a_usuario(para, f"Mensaje de {user.nombre}"[:120], m.texto[:180], f"/chat?con={user.id}")
    except Exception:  # noqa: BLE001  (sin clave de notificaciones: el mensaje igual queda en el chat)
        pass


def conversacion(user, otro_id, marcar=True, limite=200):
    otro = db().get(User, int(otro_id))
    if otro is None:
        raise BusinessError("Contacto no encontrado.")
    q = select(ChatMessage).where(or_(and_(ChatMessage.de_id == user.id, ChatMessage.para_id == otro.id),
                                      and_(ChatMessage.de_id == otro.id, ChatMessage.para_id == user.id))
                                  ).order_by(ChatMessage.id.desc()).limit(limite)
    msgs = list(reversed(list(db().execute(q).scalars())))
    if marcar:
        t = now()
        for x in msgs:
            if x.para_id == user.id and x.leido_ts is None:
                x.leido_ts = t
    return otro, msgs


def conversaciones(user):
    """Personas con las que conversó, la más reciente primero, con el último mensaje y los no leídos."""
    s = db()
    ultimos = {}
    for x in s.execute(select(ChatMessage).where(or_(ChatMessage.de_id == user.id, ChatMessage.para_id == user.id))
                       .order_by(ChatMessage.id.desc()).limit(1000)).scalars():
        otro = x.para_id if x.de_id == user.id else x.de_id
        ultimos.setdefault(otro, x)
    no_leidos = dict(s.execute(select(ChatMessage.de_id, func.count()).where(ChatMessage.para_id == user.id,
                                                                            ChatMessage.leido_ts.is_(None))
                               .group_by(ChatMessage.de_id)).all())
    out = []
    for otro_id, x in ultimos.items():
        u = s.get(User, otro_id)
        if u is not None:
            out.append({"user": u, "ultimo": x, "no_leidos": no_leidos.get(otro_id, 0)})
    return out


def no_leidos(user):
    return db().execute(select(func.count()).select_from(ChatMessage).where(ChatMessage.para_id == user.id,
                                                                          ChatMessage.leido_ts.is_(None))).scalar() or 0


MAX_MASIVO = 300


def puede_masivo(user):
    """V138: el mensaje a varios lo envían jefes y coordinadores (p. ej. Distribución a los choferes)."""
    return has_perm(user, "chat.masivo")


def enviar_masivo(user, para_ids, texto, archivo=""):
    """V138: el mismo mensaje a varias personas; a cada una le llega en su conversación (y la notificación)."""
    if not puede_masivo(user):
        raise BusinessError("El mensaje a varios lo envían los jefes y coordinadores.")
    ids = []
    for x in para_ids or []:
        if str(x).isdigit() and int(x) != user.id and int(x) not in ids:
            ids.append(int(x))
    if not ids:
        raise BusinessError("Marque a quiénes enviar el mensaje.")
    if len(ids) > MAX_MASIVO:
        raise BusinessError(f"Máximo {MAX_MASIVO} personas por mensaje.")
    validos = {u.id for u in contactos(user)}
    enviados = [enviar(user, i, texto, archivo=archivo) for i in ids if i in validos]
    if not enviados:
        raise BusinessError("Ninguna de las personas marcadas usa el chat del módulo.")
    from .core import audit
    audit(user, "CHAT_MASIVO", "ChatMessage", enviados[0].id, {"destinatarios": len(enviados)})
    return enviados
