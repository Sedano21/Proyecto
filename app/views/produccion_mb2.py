"""Pantallas de Producción de la ronda del 23-oct-2026: parte en línea (iniciar, pausar, reanudar, finalizar), bloqueo de
Calidad, tablero OEE, Control de producción (formato de Producción), asistencia, productividad, receta y configuración.
Comparten el blueprint de Producción."""
import json
from datetime import date, timedelta

from flask import abort, current_app, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import BOMLine, ProductGTIN, ProductionReport, Worker
from ..services import attendance as asvc
from ..services import parte as ptsvc
from ..services import production as psvc
from ..services.core import BusinessError, coerce_param, param, set_param
from .common import act, f_date, f_float, perm_required
from .produccion import bp


def _err(msg):
    raise BusinessError(msg)


@bp.route("/parte/nuevo", methods=["POST"])
@perm_required("produccion.liquidar")
def part_new():
    """Formato único del parte: «Registrar» lo inicia ahora; «Programar» lo deja para la fecha y horario indicados."""
    f = request.form.to_dict()
    combinada = f.get("linea") == ptsvc.LINEA_COMBINADA  # V113: «RAUMAK 1 y 2»: un parte por línea
    if combinada and f.get("modo_combinada") == "UNO":  # V277: o un solo parte para las dos máquinas
        f = ptsvc.datos_parte_unico(f)
        combinada = False
    if f.get("accion") == "programar":
        if combinada:
            def _prog():
                d1 = {k: v for k, v in f.items() if not k.endswith("_r2")}
                d2 = dict(d1, **{k[:-3]: v for k, v in f.items() if k.endswith("_r2") and v not in (None, "")})
                return ptsvc.program(g.user, dict(d1, linea="R1")), ptsvc.program(g.user, dict(d2, linea="R2"))
            return act(_prog, "Partes programados: RAUMAK 1 y RAUMAK 2 (uno por línea).", url_for("prod.reports") + "#programados")
        return act(lambda: ptsvc.program(g.user, f), "Parte programado.", url_for("prod.reports") + "#programados")
    f["fecha"] = f_date("fecha") or date.today()
    pid = f.get("parte_id")
    r = db().get(ProductionReport, int(pid)) if pid else None
    if r is None and f["fecha"] != date.today():
        return act(lambda: _err("«Registrar» inicia el parte hoy; para otra fecha use «Programar»."),
                   "", url_for("prod.reports"))
    if combinada and r is None:
        return act(lambda: ptsvc.start_combinada(g.user, f),
                   lambda x: f"Partes iniciados: RAUMAK 1 (#{x[0].id}) y RAUMAK 2 (#{x[1].id}); cada uno se registra por separado.",
                   url_for("prod.reports"))
    return act(lambda: ptsvc.start(g.user, f, r), lambda x: "Parte iniciado." + (f" Lote para SAP: {x.lote_pt}. {getattr(x, 'lote_pt_nota', '')}" if getattr(x, "lote_pt", "") else ""), url_for("prod.reports"),
               redirect_fn=lambda x: url_for("prod.part_detail", pid=x.id))


@bp.route("/api/producto")
@perm_required("produccion.ver")
def product_api():
    """Datos del producto para validar en pantalla (presentación, tipo, GTIN)."""
    from flask import jsonify
    return jsonify(ptsvc.product_info(request.args.get("code", "")) or {})


@bp.route("/monitoreo")
@perm_required("produccion.partes_ver")
def monitor():
    """Monitoreo en tiempo real: partes en curso y del día con rendimiento y desmedro (se actualiza cada minuto)."""
    from ..services import plan_semanal
    items = ptsvc.monitor(g.user)
    hoy = date.today()  # V98: la programación del Excel del día de hoy; al día siguiente toma la del nuevo día
    plan_hoy = plan_semanal.monitor_dia(g.user, items, hoy)
    en_plan = {r.id for gr in plan_hoy for f in gr["filas"] for r in f["partes"]}
    # V100: las tarjetas son lo programado hoy; los partes que no están en la programación van aparte
    from ..services import monitor_pestanas as mp  # V256: las pestañas del Excel de Control de Producción
    from .common import f_date
    pest = mp.tabla(g.user, request.args.get("pestana") or "general", f_date("desde"), f_date("hasta"))
    return render_template("prod_monitor.html", items=[(r, l) for r, l in items if r.id not in en_plan], hoy=hoy,
                           plan_hoy=plan_hoy, pest=pest)


@bp.route("/partes/revisar-sap", methods=["POST"])
@perm_required("produccion.liquidar")
def parts_check_sap():
    """V265: revisa en SAP (solo lectura) si los partes pendientes ya se liquidaron: trae la OF y la hora."""
    from sqlalchemy import select as _select
    from ..models import ProductionReport
    from ..services import parte_liq_sap as pls

    def _rev():
        from datetime import date as _d, timedelta as _td
        dias = int(__import__("app.services.core", fromlist=["x"]).param("parte_liq_sap_dias", 15) or 15)
        partes = list(db().execute(_select(ProductionReport).where(
            ProductionReport.estado.in_(("PENDIENTE", "LIQUIDADO")), ProductionReport.fin_ts.isnot(None),
            ProductionReport.fecha >= _d.today() - _td(days=dias))).scalars())
        partes = [x for x in partes if x.estado == "PENDIENTE" or not ((x.indicadores or {}).get("liq_sap") or {}).get("ts")]
        return pls.revisar(partes, user=g.user), len(partes)
    return act(_rev, lambda res: f"Revisados en SAP {res[1]} parte(s): {res[0]} ya estaban liquidados.",
               request.referrer if (request.referrer or "").startswith(request.host_url) else url_for("prod.reports"))


@bp.route("/parte/<int:pid>", methods=["GET", "POST"])
@perm_required("produccion.partes_ver", "calidad.bloquear_parte")
def part_detail(pid):
    r = db().get(ProductionReport, pid) or abort(404)
    if not ptsvc.can_see_line(g.user, r.linea) and "calidad.bloquear_parte" not in g.perms:
        abort(403)
    back = url_for("prod.part_detail", pid=pid)
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "pausar":
            def _p():
                from ..services.distribution import save_evidences
                evid = save_evidences(request.files.getlist("foto") + request.files.getlist("evidencias"),
                                      current_app.config["UPLOAD_DIR"], f"parada_{r.id}")  # V22: fotos o videos
                return ptsvc.pause(g.user, r, f.get("causa"), evidencias=evid)
            return act(_p, "Producción pausada.", back)
        if acc == "reanudar":
            return act(lambda: ptsvc.resume(g.user, r, f.get("observacion", "")), "Producción reanudada.", back)
        if acc == "finalizar":
            pallets = [{"destino": d, "cantidad": float(q)} for d, q in zip(f.getlist("pallet_destino"), f.getlist("pallet_cantidad"))
                       if (q or "").strip()]
            defectos = {c: v for c, v in zip(f.getlist("defecto_causa"), f.getlist("defecto_und")) if (v or "").strip()}
            n = len(f.getlist("col_worker"))
            mermas = (f.getlist("col_merma") + [""] * n)[:n]
            rems = (f.getlist("col_remanente") + [""] * n)[:n]
            colab = [{"worker_id": w, "inicio": i, "fin": fi, "refrigerio_min": rf, "kg": kg, "merma_kg": me, "remanente_kg": re}
                     for w, i, fi, rf, kg, me, re in zip(f.getlist("col_worker"), f.getlist("col_inicio"), f.getlist("col_fin"),
                                                          f.getlist("col_refrigerio"), f.getlist("col_kg"), mermas, rems)]
            if len([c for c in colab if c["worker_id"]]) < len(colab):
                return act(lambda: _err("Elija el colaborador de cada tarjeta."), "", back)
            datos = {k: f.get(k) for k in ("hora_inicio", "hora_fin", "fin_modo", "refrigerio_min", "operarios", "unidades", "unidades_sueltas", "granel_kg",
                                           "mp_kg", "cal3_kg", "desmedro_kg", "sobrante_kg", "observacion", "velocidad_maquina",
                                           "lote_pt", "fv_pt", "lote", "turno")}  # V361
            datos.update(pallets=pallets, defectos=defectos, colaboradores=colab)
            of_num = (f.get("of") or "").strip()  # V256: OF de SAP (si ya se liquidó)

            def _fin():
                x = ptsvc.finish(g.user, r, datos)
                if of_num:
                    from ..services import parte_of
                    parte_of.asignar(g.user, x, of_num)
                return x
            # V360: «al finalizar debe salir la liquidación con todos los campos que se enviarán a SAP para que quien
            # tiene el rol valide»: se abre la vista previa (no se envía nada hasta tocar «Crear la liquidación en SAP»)
            ir_liq = (not of_num and "produccion.liquidar" in g.perms and param("liquidacion_sap_automatica", True))
            return act(_fin,
                       lambda x: f"Parte finalizado: rendimiento {x.rendimiento_pct}%"
                       + (f", OEE {x.indicadores['oee']}% ({x.indicadores['calificacion']})" if (x.indicadores or {}).get("oee") is not None else "")
                       + "." + (" Revise la liquidación y, si está bien, envíela a SAP." if ir_liq else ""), back,
                       (lambda x: url_for("prod.part_sap_liquidation", pid=pid)) if ir_liq else None)
        if acc == "registrar_of":  # V256: OF de SAP → parte liquidado
            from ..services import parte_of

            def _msg(res):
                datos, aviso = res
                return (f"OF {datos['numero']} registrada ({datos['fuente']}): el parte queda liquidado."
                        + (f" Ojo: {'; '.join(aviso)}." if aviso else ""))
            return act(lambda: parte_of.asignar(g.user, r, f.get("of", "")), _msg, back)
        if acc == "revisar_liq_sap":  # V265: ¿ya se liquidó en SAP? (solo lectura)
            from ..services import parte_liq_sap as pls

            def _rev():
                if not __import__("app.services.core", fromlist=["x"]).has_perm(g.user, "produccion.liquidar"):
                    raise BusinessError("Lo revisa Producción (Jefe o Asistente).")
                return pls.revisar([r], user=g.user)
            return act(_rev, lambda n: "Encontrado en SAP: el parte ya está liquidado." if n else
                       "Aún no aparece liquidado en SAP.", back)
        if acc == "avance":
            return act(lambda: ptsvc.add_progress(g.user, r, f.get("destino"), f.get("cantidad")), "Avance registrado.", back)
        if acc == "editar":
            return act(lambda: ptsvc.edit_program(g.user, r, f_date("fecha"), f_float("cantidad"), f.get("motivo", ""),
                                                  f.get("hora_inicio"), f.get("hora_fin"), f.get("lote"),
                                                  f.get("lote_pt")),  # V254
                       "Parte actualizado.", back)
        if acc == "estado":
            return act(lambda: ptsvc.set_state(g.user, r, f.get("estado"), f.get("motivo", "")), "Estado actualizado.", back)
        if acc in ("parada_posterior", "ajustar_duracion", "quitar_parada"):  # V176
            from datetime import datetime as _dtm

            def _fh(k):
                v = (f.get(k) or "").strip()
                try:
                    return _dtm.fromisoformat(v) if v else None
                except ValueError:
                    raise BusinessError(f"Fecha y hora no válida: {v}") from None
            if acc == "parada_posterior":
                return act(lambda: ptsvc.agregar_parada(g.user, r, f.get("causa", ""), _fh("inicio"), _fh("fin"),
                                                        f.get("observacion", ""), f.get("motivo", "")),
                           "Parada registrada: se recalcularon el tiempo muerto y el OEE.", back)
            if acc == "quitar_parada":
                return act(lambda: ptsvc.quitar_parada(g.user, r, f.get("n"), f.get("motivo", "")), "Parada quitada.", back)
            return act(lambda: ptsvc.ajustar_duracion(g.user, r, _fh("inicio"), _fh("fin"), f.get("motivo", "")),
                       "Duración ajustada: se recalcularon las horas y el OEE.", back)
        if acc == "corregir":  # V76: correcciones con historial (personas, personas asignadas, kg, horas…)
            datos = {k: f.get(k) for k in ptsvc.CAMPOS_CORREGIBLES if k in f}
            wids = f.getlist("worker_id") if f.get("con_personas") == "1" else None
            return act(lambda: ptsvc.corregir(g.user, r, datos, f.get("motivo", ""), wids),
                       lambda x: f"Corrección registrada ({len(x['cambios'])} dato(s)).", back + "#correcciones")
        if acc in ("levantar_control", "levantar_obs", "accion_merma"):  # V152: Producción levanta lo que reportó Calidad
            from ..models import LineObservation, MermaValidation
            from ..services import produccion_obs as pobs
            from ..services import quality_v13 as _q13
            if acc == "levantar_control":
                return act(lambda: pobs.levantar_control(g.user, r, f.get("n"), f.get("accion_correctiva", "")),
                           "Observación levantada.", back + "#controles-calidad" + str(r.id))
            if acc == "levantar_obs":
                o = db().get(LineObservation, int(f.get("oid") or 0)) or abort(404)
                return act(lambda: _q13.advance_observation(g.user, o, "CERRADA", f.get("motivo", "")),
                           "Observación levantada.", back + f"#levantar{r.id}")
            mv = db().get(MermaValidation, int(f.get("mid") or 0)) or abort(404)
            return act(lambda: pobs.registrar_accion_merma(g.user, mv, f.get("texto", "")),
                       "Acción correctiva registrada.", back + f"#levantar{r.id}")
        if acc == "control_calidad":  # V74: Jefatura, Supervisión y Asistente de Calidad, en tiempo real (V102: 4 pesos)
            from ..services import calidad_v74 as c74
            return act(lambda: c74.registrar_desde_form(g.user, r, f),
                       "Control de Calidad registrado.", back + "#controles-calidad" + str(r.id))
        if acc == "ficha_granos":  # V102: ficha de control de calidad de granos dentro del proceso
            from ..services import calidad_v74 as c74
            return act(lambda: c74.registrar_ficha_granos(g.user, r, f),
                       "Fila de la ficha de control de calidad de granos guardada.", back + "#ficha-granos" + str(r.id))
        if acc == "eliminar_parte":  # V103: partes de prueba
            return act(lambda: ptsvc.eliminar(g.user, r, f.get("motivo", "")), f"Parte #{r.id} eliminado.",
                       url_for("prod.reports"))
        if acc == "eliminar_control":  # V401: Supervisión y Jefatura de Calidad eliminan con motivo
            from ..services import calidad_v74 as c74
            return act(lambda: c74.eliminar_control(g.user, r, f.get("n"), f.get("motivo", "")), "Control eliminado.",
                       back + "#controles-calidad" + str(r.id))
        if acc == "editar_control":  # V103: Jefatura y Supervisión de Calidad corrigen lo registrado
            from ..services import calidad_v74 as c74
            return act(lambda: c74.editar_control(g.user, r, f.get("n"), f), "Control corregido.",
                       back + "#controles-calidad" + str(r.id))
        if acc == "bloquear":
            return act(lambda: ptsvc.block(g.user, r, f.get("motivo", "")), "Parte bloqueado por Calidad.", back)
        if acc == "liberar":
            return act(lambda: ptsvc.release(g.user, r, f.get("motivo", ""), f.get("estado") or "REPROCESO"), "Parte liberado.", back)
        abort(400)
    ideal = ptsvc.ideal_output(r.linea, r.peso_entrada_kg, r.presentacion_kg)
    from ..services import produccion_obs as _pobs  # V152
    return render_template("part_detail.html", duracion_corta=__import__("app.services.parte", fromlist=["x"]).duracion_corta, turnos=param("turnos_produccion", []) or [], r=r, causas=ptsvc.causes(r.tipo), defectos=param("causas_defecto", []) or [],
                           pend=_pobs.pendientes_del_parte(r), puede_levantar=_pobs.puede_levantar(g.user, r),
                           estados=ptsvc.ESTADOS_PARTE, ideal=ideal,
                           destinos=["DESPACHO", "ENVASADO", "PRODUCCION", "ALMACÉN PT", "ALMACÉN MP", "SERV. EXTERNO",
                                     "OBSERVADO", "SEL. MANUAL", "CALIDAD 3", "DESMEDRO"],
                           workers=[w for w in db().execute(select(Worker).where(Worker.activo.is_(True), Worker.area == "Producción")
                                                            .order_by(Worker.nombre)).scalars() if asvc.es_colaborador(w.nombre)],
                           gtin=db().get(ProductGTIN, r.ean) if r.ean else None, live=ptsvc.live(r),
                           tol=ptsvc.tolerance_for(r.linea, r.presentacion_kg) or {}, no_editables=ptsvc.NO_EDITABLES,
                           formato_hora=(param("formato_hora", "24H") or "24H").upper(), fmt_hora=ptsvc.fmt_hora,
                           sugeridos=param("calidad_parametros_proceso", []) or [], corregibles=ptsvc.CAMPOS_CORREGIBLES,
                           c74=__import__("app.services.calidad_v74", fromlist=["x"]))


@bp.route("/tablero")
@perm_required("produccion.partes_ver")
def oee_dashboard():
    a = request.args
    d = ptsvc.dashboard(g.user, f_date("desde"), f_date("hasta"), a.get("linea", ""), a.get("turno", ""), a.get("maquina", ""))
    from ..services import charts
    graf = {"oee": charts.bars([(x["linea"], x["oee"]) for x in d["lineas"]], "%", title="OEE por línea"),
            "merma": charts.bars([(x["linea"], x["merma_pct"]) for x in d["lineas"]], "%", title="% merma por línea", color=7),
            "causas": charts.bars([(k, v) for k, v in d["causas"]], "min", title="Tiempo muerto por causa (min)", color=3),
            "defectos": charts.bars([(k, v) for k, v in d["defectos"]], "und", title="Defectos por causa", color=1),
            "serie": charts.line([("OEE %", [(f"{k:%d/%m}", v) for k, v in d["serie_oee"]])], "%", title="OEE diario")}
    return render_template("oee_dashboard.html", d=d, graf=graf, lineas=ptsvc.lines_for(g.user),
                           turnos=param("turnos_produccion", []) or [], maquinas=sorted((param("velocidad_nominal", {}) or {}).keys()),
                           f=a)


@bp.route("/control")
@perm_required("produccion.partes_ver")
def control():
    periodo = request.args.get("periodo", "DIA")
    d = ptsvc.control_report(periodo, f_date("fecha") or date.today())
    salida = request.args.get("salida", "")
    if salida in ("xlsx", "pdf"):  # V18: lo exportan los asistentes, el Jefe de Producción y la Jefatura de Operaciones
        import io
        from flask import send_file
        nombre = f"control_produccion_{d['periodo'].lower()}_{d['fecha']:%Y%m%d}"
        if salida == "xlsx":
            return send_file(io.BytesIO(ptsvc.control_excel(d)), as_attachment=True, download_name=f"{nombre}.xlsx",
                             mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        from ..services.pdfreport import html_to_pdf
        html = render_template("control_produccion_pdf.html", d=d)
        return send_file(io.BytesIO(html_to_pdf(html, f"Control de producción {d['fecha'].year}")), as_attachment=True,
                         download_name=f"{nombre}.pdf", mimetype="application/pdf")
    from ..services import charts
    verde = ["#0e7a3d", "#7ab829"]
    nombres = [f["grupo"] for f in d["filas"]]
    graf = {"plan_real": charts.columns(nombres, [("Plan (kg)", [f["plan"] or f["capacidad"] for f in d["filas"]]),
                                                  ("Real (kg)", [f["real"] for f in d["filas"]])], "kg",
                                        title="Producción por línea (kg)", colors=verde),
            "kg": charts.columns(nombres, [("kg", [f["real"] for f in d["filas"]])], "kg", width=420, height=230,
                                 title="kg por línea", colors=verde),
            "kgh": charts.columns(nombres, [("kg/h", [f["kg_h"] for f in d["filas"]])], "kg/h", width=420, height=230,
                                  title="kg/h por línea", colors=verde),
            "asis": charts.donut(d["asistencia_pct"], "Asistencia general", colors=verde)}
    return render_template("control_produccion.html", d=d, graf=graf)


@bp.route("/asistencia", methods=["GET", "POST"])
@perm_required("produccion.ver", "produccion.asistencia", "asistencia.area", "asistencia.ver_area", "asistencia.todas",
               "personal.comercial")
def attendance():
    fecha = f_date("fecha") or date.today()
    area_sel = request.values.get("area") or ""
    asvc.elegir_area(g.user, area_sel)  # V166: la Jefatura de Operaciones elige el área en la que registra
    back = url_for("prod.attendance", fecha=fecha.isoformat(), **({"area": area_sel} if area_sel else {}))
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "colaborador":
            w = db().get(Worker, int(f["id"])) if f.get("id") else None
            return act(lambda: asvc.save_worker(g.user, f, w), "Colaborador guardado.", back)
        if f.get("accion") == "eliminar_colaborador":  # V103
            w = db().get(Worker, int(f.get("id") or 0)) or abort(404)
            return act(lambda: asvc.eliminar_worker(g.user, w, f.get("motivo", "")),
                       lambda r: f"{w.nombre}: " + ("eliminado de la lista." if r == "eliminado"
                                                    else "queda inactivo (tiene historial de asistencia, que se conserva)."),
                       back)
        if f.get("accion") == "importar":  # V18: alta de colaboradores desde Excel
            from flask import current_app
            from ..services.finance import save_document
            def _imp():
                ruta = save_document(request.files.get("archivo"), current_app.config["UPLOAD_DIR"], "colaboradores")
                if not ruta:
                    raise BusinessError("Adjunte el Excel de colaboradores.")
                import os
                return asvc.import_workers(g.user, os.path.join(current_app.config["UPLOAD_DIR"], ruta))
            return act(_imp, lambda r: f"Colaboradores cargados: {r[0]} nuevos, {r[1]} actualizados.", back)
        marcas = {k[7:]: v for k, v in f.items() if k.startswith("estado_")}
        obs = {k[4:]: v for k, v in f.items() if k.startswith("obs_")}
        lineas = {k[6:]: v for k, v in f.items() if k.startswith("linea_")}
        return act(lambda: asvc.register_day(g.user, fecha, marcas, obs, lineas), lambda n: f"Asistencia registrada ({n}).", back)
    cambios = asvc.limpiar_no_colaboradores(g.user)  # V76: DM, VACACIONES, ASISTENCIA, TOTAL… no son colaboradores
    cambios += asvc.sincronizar_usuarios(g.user)  # V78: técnicos y personal de limpieza con usuario, en su área
    if cambios:
        db().commit()
    from ..services.lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    # V17: Almacén y Logística ven solo su propio personal (no el de Producción); Jefatura de Operaciones, todo
    visibles = asvc.visible_areas(g.user)
    area = asvc.area_of(g.user) or ("todas las áreas" if visibles is None else ", ".join(sorted(visibles)) or "su área")
    workers = asvc.workers_of(g.user, ver=True)
    return render_template("attendance.html", fecha=fecha, workers=workers, usuarios=asvc.usuarios_de(workers),
                           dia=asvc.day(fecha), estados=asvc.states(), puede=asvc.can_register(g.user), area=area,
                           resumen=asvc.summary(fecha - timedelta(days=29), fecha, areas=visibles), lineas=PRODUCTION_LINES,
                           puestos=asvc.positions(g.user), alta=asvc.alta_config(asvc.area_of(g.user)),
                           canales=__import__("app.services.prices", fromlist=["x"]).canales(),
                           area_reg=asvc.area_of(g.user) if asvc.can_register(g.user) else None,
                           areas_elegibles=asvc.AREAS_OPERACION if asvc.registra_todas(g.user) else None)


@bp.route("/productividad")
@perm_required("produccion.partes_ver")
def productivity():
    d = ptsvc.productivity(g.user, f_date("desde"), f_date("hasta"))
    from ..services import charts
    graf = charts.bars([(x["nombre"], x["kg_hora"]) for x in d["filas"] if x["kg_hora"]], "kg/h", title="kg por hora por colaborador")
    return render_template("productivity.html", d=d, graf=graf)


@bp.route("/bom/editar", methods=["POST"])
@perm_required("produccion.bom_aprobar")
def bom_edit():
    ln = db().get(BOMLine, int(request.form.get("line_id") or 0)) or abort(404)
    return act(lambda: psvc.edit_bom_line(g.user, ln, f_float("cantidad"), request.form.get("componente"), request.form.get("motivo", "")),
               "Receta modificada.", url_for("prod.bom", producto=request.form.get("producto", "")))


PARAMS_PRODUCCION = ["formato_hora", "oee_calificacion", "causas_parada", "causas_paro_planificado", "causas_defecto",
                     "turnos_produccion", "tope_horas_of", "dias_produccion_por_tipo",
                     "produccion_alcance_usuarios", "almacenes_produccion", "ean_validacion", "asistencia_estados",
                     "umbral_merma_pct"]


def _num(v, campo):
    v = (v or "").replace(",", ".").strip()
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        raise BusinessError(f"{campo}: «{v}» no es un número.")


def _save_speeds(user, f):
    """Velocidad nominal por máquina y, opcionalmente, por presentación (clave «MÁQUINA|kg»)."""
    out = {}
    for maq, pres, val in zip(f.getlist("maquina"), f.getlist("presentacion"), f.getlist("valor")):
        maq = (maq or "").strip().upper()
        v = _num(val, f"Velocidad de {maq or 'la fila'}")
        if not maq and v is None:
            continue
        if not maq:
            raise BusinessError("Indique la máquina o línea de cada velocidad.")
        if v is None:
            continue  # valor vacío = se retira la fila
        if v <= 0:
            raise BusinessError(f"{maq}: la velocidad debe ser mayor que cero.")
        pk = _num(pres, f"Presentación de {maq}")
        out[f"{maq}|{pk:g}" if pk else maq] = v
    return set_param("velocidad_nominal", out, user)


def _save_tolerances(user, f):
    reglas = []
    for lin, pres, mn, mx in zip(f.getlist("linea"), f.getlist("presentacion"), f.getlist("min_pct"), f.getlist("max_pct")):
        lin = (lin or "").strip().upper()
        mn, mx = _num(mn, f"Mínimo de {lin}"), _num(mx, f"Máximo de {lin}")
        if not lin:
            if mn is not None or mx is not None:
                raise BusinessError("Indique la línea de cada tolerancia («*» = todas, «R*» = R1, R2 y R3).")
            continue
        if mn is None and mx is None:
            continue
        if mn is not None and mx is not None and mn > mx:
            raise BusinessError(f"{lin}: el mínimo no puede ser mayor que el máximo.")
        reglas.append({"linea": lin, "presentacion_kg": _num(pres, f"Presentación de {lin}"), "min_pct": mn, "max_pct": mx})
    return set_param("tolerancia_rendimiento", reglas, user)


def _speed_rows():
    from .. import catalogs as C
    seleccion = {c for c, *_ in __import__('app.services.lineas_prod', fromlist=['x']).lineas() if ptsvc.tipo_linea(c) == "SELECCION"}
    rows = []
    for k, v in sorted((param("velocidad_nominal", {}) or {}).items()):
        maq, _, pres = k.partition("|")
        rows.append({"maquina": maq, "presentacion": pres, "valor": v,
                     "um": "kg/h" if maq in seleccion else "und/min"})
    return rows, sorted(seleccion)


@bp.route("/configuracion", methods=["GET", "POST"])
@perm_required("produccion.configurar")
def prod_config():
    from ..models import Param
    back = url_for("prod.prod_config")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "velocidades":
            return act(lambda: _save_speeds(g.user, f), "Velocidades nominales guardadas.", back + "#velocidad_nominal")
        if f.get("accion") == "tolerancias":
            return act(lambda: _save_tolerances(g.user, f), "Tolerancias guardadas.", back + "#tolerancia_rendimiento")
        if f.get("accion") == "gs1":  # V76: Producción carga la tabla GS1 (Excel propio o exportación de GS1 Perú)
            def _gs1():
                import os
                from flask import current_app
                arch = request.files.get("archivo")
                if not arch or not arch.filename.lower().endswith((".xlsx", ".xlsm")):
                    raise BusinessError("Suba la tabla GS1 en Excel (.xlsx).")
                up = current_app.config["UPLOAD_DIR"]
                os.makedirs(up, exist_ok=True)
                path = os.path.join(up, f"gs1_{os.urandom(4).hex()}.xlsx")
                arch.save(path)
                return ptsvc.import_gtins(g.user, path)
            return act(_gs1, lambda r: f"{r[0]} código(s) GS1 cargados." + (f" {len(r[2])} sin código SAP: asígnelos abajo." if r[2] else "")
                       + (f" Errores: {' | '.join(r[1][:5])}" if r[1] else ""), back + "#gs1")
        if f.get("accion") == "gtin_asignar":
            return act(lambda: ptsvc.asignar_gtin(g.user, f.get("gtin"), f.get("product_code")), "Código SAP asignado.", back + "#gs1")
        if f.get("accion") == "gtin_corregir":  # V161: corregir o quitar el enlace de un EAN ya asignado
            return act(lambda: ptsvc.corregir_gtin(g.user, f.get("gtin"), f.get("product_code", ""), f.get("motivo", "")),
                       "Enlace del EAN corregido.", back + "?ver=asignados#gs1-asignados")
        if f.get("accion") == "gtin_reemparejar":  # V103: cruzar de nuevo con SAP por la descripción
            return act(lambda: ptsvc.reemparejar_gtins(g.user),
                       lambda r: f"{r[0]} EAN emparejado(s) con su producto SAP; {r[1]} siguen sin código.", back + "#gs1")
        key = f.get("key")
        if key not in PARAMS_PRODUCCION:
            abort(400)
        p = db().get(Param, key) or abort(404)
        return act(lambda: set_param(key, coerce_param(p.tipo, f.get("valor", "")), g.user), "Parámetro guardado.", back + f"#{key}")
    params = [db().get(Param, k) for k in PARAMS_PRODUCCION]
    sugerir_gtin = ptsvc.sugerencias_gtin  # V103: los PT más parecidos a cada EAN sin código
    from ..services.lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    vel, seleccion = _speed_rows()
    return render_template("prod_config.html", sugerir_gtin=sugerir_gtin, historial_gtin=ptsvc.historial_gtin(), params=[p for p in params if p], json=json, velocidades=vel, seleccion=seleccion,
                           tolerancias=param("tolerancia_rendimiento", []) or [], lineas=PRODUCTION_LINES,
                           pv=db().get(Param, "velocidad_nominal"), pt=db().get(Param, "tolerancia_rendimiento"),
                           gtins=list(db().execute(select(ProductGTIN).order_by(ProductGTIN.product_code != "", ProductGTIN.product_code)
                                                   .limit(800)).scalars()),
                           pts=[p for p in ptsvc.productos_parte()[0] if (p.tipo or "").upper() in ("PT", "")])


@bp.route("/of/<numero>")
@perm_required("produccion.liquidar")
def of_lookup(numero):
    """V256: datos de la OF (de las liquidaciones traídas de SAP o de SAP, solo lectura) para verlos antes de registrar."""
    from flask import jsonify
    from ..services import parte_of
    from ..services.core import BusinessError
    try:
        d = parte_of.buscar(numero)
    except BusinessError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    if d is None:
        return jsonify({"ok": False, "error": f"La OF {numero} no está en SAP (ni en las liquidaciones traídas)."}), 404
    return jsonify({"ok": True, **d})


@bp.route("/asistencia/analisis")
@perm_required("produccion.ver", "produccion.asistencia", "asistencia.area", "asistencia.ver_area", "asistencia.todas",
               "personal.comercial")
def attendance_analysis():
    """V259: gráficos de asistencia por área, evolución por colaborador y sugerencias de eficiencia."""
    from ..services import asistencia_analisis as aa
    from .common import f_date
    d = aa.analisis(g.user, request.args.get("area"), f_date("desde"), f_date("hasta"), f_date("dia"))
    return render_template("v259_asistencia.html", d=d, ranking=aa.ranking(d["area"], d["desde"], d["hasta"]),
                           CORTO=aa.CORTO, ORDEN=aa.ORDEN)


@bp.route("/parte/<int:pid>/liquidacion-sap", methods=["GET", "POST"])
@perm_required("produccion.liquidar")
def part_sap_liquidation(pid):
    """V357: la liquidación en SAP del parte (orden de fabricación, emisión y recibo), como la hace la asistente en el
    video: primero se ve cómo quedaría (no se envía nada) y con «Crear la liquidación en SAP» se crea."""
    from ..services import liquidacion_sap as lsap
    from ..services import sap_sl
    r = db().get(ProductionReport, pid) or abort(404)
    if request.method == "POST":
        f = request.form.to_dict()
        # V426: «ya había puesto el lote PT y la fecha y le vuelve a pedir lo mismo»: si la liquidación no sale por otro
        # motivo (p. ej. falta stock de un componente), lo escrito en «Datos del parte» ya queda guardado en el parte y
        # la pantalla vuelve con lo elegido (almacenes, horas), en vez de perderlo
        from ..services.core import BusinessError as _BE
        volver = url_for("prod.part_sap_liquidation", pid=pid,
                         **{k: v for k, v in f.items() if k not in ("_csrf", "accion") and v not in (None, "")})
        # revisión: solo se guarda en un parte terminado y aún no liquidado (si no, el parte quedaría distinto de SAP)
        cerrada = bool(((r.indicadores or {}).get("liq_auto") or {}).get("cerrada"))
        if not r.fin_ts or cerrada or r.estado in ("LIQUIDADO", "ANULADO"):
            flash("Este parte no está terminado o ya se liquidó: sus datos ya no se cambian desde aquí.", "error")
            return redirect(url_for("prod.part_sap_liquidation", pid=pid))
        try:
            lsap._aplicar_cambios(g.user, r, f)
            db().commit()
        except _BE as e:
            db().rollback()
            flash(str(e), "error")
            return redirect(url_for("prod.part_sap_liquidation", pid=pid))  # no se muestra lo que no se guardó
        except Exception:  # noqa: BLE001  (error inesperado: no deja caer la pantalla)
            db().rollback()
            current_app.logger.exception("liquidación: no se pudieron guardar los datos del parte %s", pid)
            flash("No se pudieron guardar los datos del parte. Inténtelo de nuevo.", "error")
            return redirect(url_for("prod.part_sap_liquidation", pid=pid))
        if f.get("accion") == "recalcular":  # V426: «Recalcular» guarda lo escrito y vuelve a la vista previa con ello
            return redirect(volver)
        return act(lambda: lsap.crear(g.user, r, f),
                   lambda h: f"Liquidado en SAP: orden {h['orden'].get('docnum')}, emisión {h['emision'].get('docnum')}, "
                             f"recibo {h['recibo'].get('docnum')}. El parte queda LIQUIDADO.",
                   volver, lambda h: url_for("prod.part_detail", pid=pid))
    v, error_sap = None, ""
    if sap_sl.configured():
        try:
            sl = sap_sl.ServiceLayer()
            sl.login()
            try:
                v = lsap.armar(r, sl, request.args.to_dict(), g.user)
            finally:
                sl.logout()
        except Exception as e:  # noqa: BLE001  (la vista previa no debe caerse si SAP no responde)
            error_sap = str(e)[:200]
    else:
        error_sap = "La conexión con SAP no está configurada en el servidor."
    return render_template("v357_liquidacion_sap.html", r=r, v=v, error_sap=error_sap,
                           hecho=(r.indicadores or {}).get("liq_auto") or {}, escritura=sap_sl.write_enabled())
