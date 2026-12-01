"""Arma la guía (HTML) desde menus.json, meta.json, las capturas de img2/ y contenido.py."""
import html
import json
import os
import re
import sys

D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
import contenido as C  # noqa: E402

menus = json.load(open(os.path.join(D, "menus.json")))
meta = json.load(open(os.path.join(D, "meta.json")))
IMG = os.path.join(D, "img2")
e = lambda s: html.escape(str(s or ""), quote=True)  # noqa: E731


def slug(h):
    s = re.sub(r"[^a-z0-9]+", "_", h.lstrip("/"), flags=re.I).rstrip("_")
    return s or "inicio"


def frase(t, n=260):
    t = " ".join(str(t or "").split())
    if len(t) <= n:
        return t
    corte = t[:n].rsplit(". ", 1)[0]
    return (corte if len(corte) > 80 else t[:n].rsplit(" ", 1)[0]) + ("." if not corte.endswith(".") else "")


ROL_NOMBRE = {r["u"]: r["n"] for r in C.ROLES}
ROL_NOMBRE[C.MONITOR["u"]] = "Jefatura de Operaciones"
for u, v in menus.items():
    ROL_NOMBRE.setdefault(u, v.get("rol") or u)
USADOS = [r["u"] for r in C.ROLES] + [C.MONITOR["u"]]

# pantallas: id -> datos; quién la usa
PANT, GRUPO_DE, USAN = {}, {}, {}
for u in USADOS:
    for g in menus[u]["menu"]:
        for lbl, h in g["items"]:
            if h == "/":
                continue
            i = slug(h)
            USAN.setdefault(i, [])
            if u not in USAN[i]:
                USAN[i].append(u)
            GRUPO_DE.setdefault(i, g["g"])
            PANT.setdefault(i, {"lbl": lbl})
for i in ("det_picking_tarea", "det_parte_en_proceso", "det_parte_liquidado", "det_certificado"):
    PANT[i] = {"lbl": C.TITULO[i]}
    GRUPO_DE[i] = {"det_picking_tarea": "Almacén", "det_certificado": "Calidad"}.get(i, "Producción")
    USAN[i] = {"det_picking_tarea": ["aux.almacen", "lider.almacen", "asist.almacen"],
               "det_parte_en_proceso": ["asist.produccion2", "jefe.produccion"],
               "det_parte_liquidado": ["jefe.produccion", "asist.produccion2"],
               "det_certificado": ["jefe.calidad", "superv.calidad"]}[i]
for i, p in PANT.items():
    m = meta.get(i, {})
    p["t"] = C.TITULO.get(i) or (m.get("t") if m.get("t") and "Error" not in m.get("t", "") else p["lbl"])
    p["t"] = re.sub(r"\s+Registro del sistema.*$", "", p["t"])
    p["d"] = C.DESC.get(i) or frase(m.get("intro")) or p["lbl"]
    p["r"] = C.REVISAR.get(i, "")
    p["img"] = f"img/{i}.jpg" if os.path.exists(os.path.join(IMG, f"{i}.jpg")) else ""

AREA_DE_GRUPO = {"Almacén": "alm", "Producción": "pro", "Calidad": "cal"}
ORDEN_GRUPOS = ["Panel", "Almacén", "Producción", "Calidad", "Comercial", "Abastecimiento", "Distribución", "Planta",
                "Mantenimiento", "Marcha blanca", "Flota", "Finanzas", "Administración"]


def fig(i, grande=False, extra=""):
    p = PANT.get(i)
    if not p or not p["img"]:
        return ""
    rev = f'<p class="rev"><b>Qué revisar:</b> {e(p["r"])}</p>' if p["r"] else ""
    return (f'<figure class="cap{" big" if grande else ""}"><a href="#p-{e(i)}" class="shot" aria-label="Ver {e(p["t"])} en el catálogo">'
            f'<img src="{p["img"]}" alt="Pantalla {e(p["t"])}" loading="lazy" width="1366" height="860"></a>'
            f'<figcaption><b>{e(p["t"])}</b> {e(p["d"])}{rev}{extra}</figcaption></figure>')


def funciones(u):
    out = []
    for g in sorted(menus[u]["menu"], key=lambda g: ORDEN_GRUPOS.index(g["g"]) if g["g"] in ORDEN_GRUPOS else 99):
        chips = "".join(f'<a class="chip" href="#p-{e(slug(h))}">{e(l)}</a>' for l, h in g["items"] if h != "/")
        if chips:
            out.append(f'<div class="fgrp"><span class="fg">{e(g["g"])}</span><div class="chips">{chips}</div></div>')
    n = sum(1 for g in menus[u]["menu"] for _l, h in g["items"] if h != "/")
    return f'<details class="todas"><summary>Todas sus funciones en el menú ({n})</summary>{"".join(out)}</details>'


def rol_card(r, area):
    u = r["u"]
    ini = f"inicio__{u.replace('.', '_')}"
    inicio = (f'<figure class="cap"><img src="img/{ini}.jpg" alt="Inicio de {e(r["n"])}" loading="lazy" width="1366" height="860">'
              f'<figcaption><b>Su inicio</b> {e(C.DESC["inicio"])}</figcaption></figure>') if os.path.exists(os.path.join(IMG, ini + ".jpg")) else ""
    lis = lambda xs: "".join(f"<li>{e(x)}</li>" for x in xs)  # noqa: E731
    no = f'<p class="no"><b>No hace:</b> {e(r["no"])}</p>' if r.get("no") and r["no"] != "—" else ""
    return (f'<article class="rol" id="r-{e(u.replace(".", "-"))}"><header><h3>{e(r["n"])}</h3>'
            f'<span class="user">usuario de prueba <code>{e(u)}</code></span></header>'
            f'<p class="que">{e(r["que"])}</p>'
            f'<div class="cols"><div><h4>Cada día</h4><ol>{lis(r["dia"])}</ol></div>'
            f'<div class="mon"><h4>Qué revisa quien monitorea</h4><ul>{lis(r["revisar"])}</ul>{no}</div></div>'
            f'<div class="caps">{inicio}{"".join(fig(i) for i in r["pant"])}</div>{funciones(u)}</article>')


# ---------------------------------------------------------------- línea de tiempo del día
POS = {"07:00": 0, "07:15": 2, "07:30": 5, "07:45": 7, "08:00": 9, "12:00": 45, "Al terminar": 80, "Al recibir PT": 84,
       "17:30": 95, "18:00": 100}
LANES = [("alm", "Almacén"), ("pro", "Producción"), ("cal", "Calidad"), ("mon", "Monitoreo")]
COL = {"alm": "#b97a16", "pro": "#00843a", "cal": "#b3262e", "mon": "#24323d"}


def timeline():
    filas = []
    for k, nombre in LANES:
        ev = [x for x in C.RITMO if x[1] == k]
        marcas = []
        apilar = {}
        for hora, _a, quien, que, _ev in ev:
            if hora == "Todo el día":
                marcas.append(f'<div class="span" style="left:9%;right:6%;--c:{COL[k]};--f:{len(marcas)}" title="{e(que)}"><span>{e(quien)} · todo el día</span></div>')
                continue
            x = POS.get(hora, 50)
            lado = "r" if x > 60 else "l"
            fila = len([m for m in marcas if 'class="ev' in m])
            marcas.append(f'<div class="ev {lado}" style="left:{x}%;--c:{COL[k]};--f:{fila}" title="{e(que)}">'
                          f'<i></i><span><b>{e(hora)}</b> {e(quien)}</span></div>')
        n_ev = len([x for x in ev if x[0] != "Todo el día"]) + (1 if any(x[0] == "Todo el día" for x in ev) else 0)
        filas.append(f'<div class="lane" style="--c:{COL[k]};--n:{n_ev}"><div class="ln">{e(nombre)}</div><div class="track">{"".join(marcas)}</div></div>')
    horas = "".join(f'<span style="left:{p}%">{h}</span>' for h, p in (("07:00", 0), ("09:00", 18), ("12:00", 45), ("15:00", 72), ("18:00", 100)))
    return f'<div class="tl" aria-label="Ritmo del día"><div class="lanes">{"".join(filas)}</div><div class="hours">{horas}</div></div>'


def ritmo_tabla():
    nom = {"alm": "Almacén", "pro": "Producción", "cal": "Calidad", "mon": "Monitoreo"}
    rows = "".join(f'<tr><td class="h">{e(h)}</td><td><span class="dot" style="--c:{COL[a]}"></span>{nom[a]}</td><td><b>{e(q)}</b><br>{e(w)}</td>'
                   f'<td>{e(ev)}</td></tr>' for h, a, q, w, ev in C.RITMO)
    return (f'<div class="scroll"><table class="ritmo stack"><thead><tr><th>Cuándo</th><th>Área</th><th>Quién y qué hace</th>'
            f'<th>Dónde se comprueba en el sistema</th></tr></thead><tbody>{rows}</tbody></table></div>')


def indicadores():
    cols = []
    for k in ("alm", "pro", "cal"):
        li = "".join(f'<li><span>{e(t)}</span><a href="#p-{e(i)}">{e(p)}</a></li>' for t, p, i in C.INDICADORES[k])
        cols.append(f'<div class="ind" style="--c:{COL[k]}"><h3>{e(C.AREAS[k]["t"])}</h3><ul>{li}</ul></div>')
    return f'<div class="inds">{"".join(cols)}</div>'


def catalogo():
    grupos = {}
    for i, p in PANT.items():
        grupos.setdefault(GRUPO_DE.get(i, "Otros"), []).append(i)
    out = []
    for g in sorted(grupos, key=lambda g: ORDEN_GRUPOS.index(g) if g in ORDEN_GRUPOS else 99):
        cards = []
        for i in sorted(grupos[g], key=lambda i: (not i.startswith("det_"), PANT[i]["t"])):
            p = PANT[i]
            usan = ", ".join(ROL_NOMBRE.get(u, u) for u in USAN.get(i, []))
            rev = f'<p class="rev"><b>Qué revisar:</b> {e(p["r"])}</p>' if p["r"] else ""
            img = (f'<img src="{p["img"]}" alt="Pantalla {e(p["t"])}" loading="lazy" width="1366" height="860">' if p["img"] else "")
            cards.append(f'<figure class="pc" id="p-{e(i)}">{img}<figcaption><b>{e(p["t"])}</b><p>{e(p["d"])}</p>{rev}'
                         f'<p class="usan"><b>La usan:</b> {e(usan)}</p></figcaption></figure>')
        out.append(f'<h3 class="cg">{e(g)} <small>{len(cards)} pantallas</small></h3><div class="pcs">{"".join(cards)}</div>')
    return "".join(out)


def pagina():
    secciones = []
    for k in ("alm", "pro", "cal"):
        a = C.AREAS[k]
        roles = [r for r in C.ROLES if r["a"] == k]
        idx = "".join(f'<a href="#r-{e(r["u"].replace(".", "-"))}">{e(r["n"])}</a>' for r in roles)
        secciones.append(f'<section class="band area" id="{k}" style="--c:{COL[k]}"><div class="in">'
                         f'<h2><span class="sq"></span>{e(a["t"])}</h2><p class="lead">{e(a["intro"])}</p>'
                         f'<nav class="ridx" aria-label="Roles de {e(a["t"])}">{idx}</nav>'
                         f'{"".join(rol_card(r, k) for r in roles)}</div></section>')
    m = C.MONITOR
    mon = (f'<article class="rol" id="r-jefe-operaciones"><header><h3>{e(m["n"])}</h3><span class="user">usuario de prueba '
           f'<code>{e(m["u"])}</code></span></header><p class="que">{e(m["que"])}</p>'
           f'<div class="caps">{"".join(fig(i) for i in m["pant"])}</div>{funciones(m["u"])}</article>')
    n_p = sum(1 for p in PANT.values() if p["img"])
    css = open(os.path.join(D, "guia.css"), encoding="utf-8").read()
    return f"""<title>Guía de marcha blanca</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600;700&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>{css}</style>
<header class="band top"><div class="in">
<div class="ttl"><p class="org">Corporación Productiva · Módulo de Operaciones</p>
<h1>Guía de monitoreo de la marcha blanca</h1>
<p class="lead">Logística y Almacén, Producción y Calidad: qué hace cada rol, cuándo lo hace y dónde se comprueba en el sistema.
La marcha blanca funciona si cada paso queda registrado el mismo día; quien monitorea revisa las evidencias de abajo.</p>
<p class="facts"><span><b>15</b> roles</span><span><b>{n_p}</b> pantallas con captura</span><span><b>24</b> controles diarios</span></p></div>
{timeline()}
</div></header>
<nav class="tabs" aria-label="Secciones"><div class="in"><a href="#monitoreo">Monitoreo diario</a><a href="#alm">Logística y Almacén</a>
<a href="#pro">Producción</a><a href="#cal">Calidad</a><a href="#pantallas">Todas las pantallas</a></div></nav>
<main>
<section class="band" id="monitoreo"><div class="in">
<h2>Monitoreo diario: qué debe estar registrado y dónde verlo</h2>
<p class="lead">Recorra esta tabla al final de cada jornada. Si un paso no aparece en el sistema, no ocurrió para la marcha blanca:
pídalo registrar el mismo día y, si el sistema no lo permitió, que se informe con «Reportar observación».</p>
{ritmo_tabla()}
<h2 class="sub">Los 24 controles de cada día, por área</h2>
{indicadores()}
<div class="rep"><h3>Cómo reportar</h3><table class="stack"><thead><tr><th>Situación</th><th>Qué usar</th><th>Quién lo recibe</th></tr></thead><tbody>
<tr><td data-l="Situación">Algo del sistema no funciona, un dato está mal o un paso no calza con la operación</td><td data-l="Qué usar"><b>Reportar observación</b> (barra superior; adjunte la pantalla)</td><td data-l="Recibe">Sistemas y el responsable del proyecto</td></tr>
<tr><td data-l="Situación">Falla una máquina, la luz, la red, una impresora o un acceso</td><td data-l="Qué usar"><b>Reportar avería</b> → Mantenimiento o Sistemas</td><td data-l="Recibe">Mantenimiento o Sistemas</td></tr>
<tr><td data-l="Situación">Aparece un cuadro rojo con un código de fallo</td><td data-l="Qué usar">Captura y <b>Reportar observación</b></td><td data-l="Recibe">Sistemas</td></tr>
<tr><td data-l="Situación">El stock, una OV o una guía no cuadra con SAP</td><td data-l="Qué usar"><b>Conciliación SAP</b>: regularizar o levantar con motivo</td><td data-l="Recibe">El área y la Jefatura de Operaciones</td></tr>
</tbody></table><p class="small">Una buena observación dice qué hacía, qué esperaba, qué pasó, el número de OV, lote o parte, y la hora.
Durante la marcha blanca SAP sigue siendo el sistema oficial: lo que el módulo debe enviar a SAP queda en cola si no hay conexión.</p></div>
{mon}
</div></section>
{"".join(secciones)}
<section class="band" id="pantallas"><div class="in">
<h2>Todas las pantallas de las tres áreas</h2>
<p class="lead">Cada pantalla que aparece en el menú de estos roles, con su captura, para qué sirve, qué revisar y quién la usa.
Las capturas son de la base de demostración: los datos son ficticios.</p>
{catalogo()}
</div></section>
</main>
<footer class="band foot"><div class="in"><p>Corporación Productiva · Módulo de Operaciones · versión V78. Capturas tomadas el 01/12/2026
con los usuarios de prueba de cada rol (datos ficticios). Lo que cada persona ve depende de sus permisos: si a alguien le falta una
opción de esta guía, revise su rol en Usuarios.</p></div></footer>"""


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "site", "index.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(pagina())
    print(out, len(PANT), "pantallas")
