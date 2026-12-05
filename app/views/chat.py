"""V25 (08-nov-2026): chat interno uno a uno entre usuarios."""
from flask import Blueprint, g, jsonify, redirect, render_template, request, url_for

from ..db import db
from ..services import chat as svc
from .common import act, perm_required

bp = Blueprint("chat", __name__, url_prefix="/chat")


@bp.route("/", methods=["GET", "POST"])
@perm_required("chat.usar")
def home():
    con = request.values.get("con", type=int)
    if request.method == "POST" and request.form.get("accion") == "masivo":  # V138: el mismo mensaje a varios
        def _mas():
            from flask import current_app
            from ..services.distribution import save_upload
            foto = save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], "chat")
            return svc.enviar_masivo(g.user, request.form.getlist("para"), request.form.get("texto"), foto)
        return act(_mas, lambda xs: f"Mensaje enviado a {len(xs)} persona(s).", url_for("chat.home"))
    if request.method == "POST":
        def _env():
            from flask import current_app
            from ..services.distribution import save_upload
            foto = save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], "chat")
            svc.enviar(g.user, request.form.get("para_id"), request.form.get("texto"),
                       request.form.get("ref_url", ""), request.form.get("ref_titulo", ""), foto)
        return act(_env, None, url_for("chat.home", con=request.form.get("para_id", type=int)))
    otro, msgs = (None, [])
    if con:
        otro, msgs = svc.conversacion(g.user, con)
        db().commit()
    return render_template("chat.html", convs=svc.conversaciones(g.user), contactos=svc.contactos(g.user), otro=otro,
                           msgs=msgs, ref_url=request.args.get("ref_url", ""), ref_titulo=request.args.get("ref_titulo", ""),
                           masivo=svc.puede_masivo(g.user))


@bp.route("/no-leidos")
@perm_required("chat.usar")
def unread():
    return jsonify(n=svc.no_leidos(g.user))
