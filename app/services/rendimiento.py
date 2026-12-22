"""V267 (21-dic-2026): ¿qué pantallas demoran? Registro de las páginas lentas para Sistemas.

«Debes ver por qué tanto se demoran las pantallas de carga (el gato).» El gato se ve mientras el servidor responde:
para saber qué pantalla demora y por qué, cada respuesta que pasa de «pagina_lenta_seg» (1,5 s) se anota en
instance/paginas_lentas.jsonl (compartido por todos los procesos del servidor) con: hora, pantalla, método, usuario,
segundos y cuántas consultas hizo a la base de datos (muchas consultas = hay que agruparlas). Se guardan las últimas
«pagina_lenta_max» (3000). La pantalla «Sistemas → Páginas lentas» las resume por pantalla (veces, promedio, máximo) y
muestra las últimas. No guarda datos de los formularios (solo la ruta)."""
import json
import os
import threading
from collections import defaultdict
from datetime import datetime

_LOCK = threading.Lock()


def _archivo(app):
    return os.path.join(app.instance_path, "paginas_lentas.jsonl")


_INSTALADO = {"ok": False}


def contar_consultas():
    """Cuenta las consultas a la base de datos de cada petición (en g._nq). Una sola vez por proceso."""
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    if _INSTALADO["ok"]:
        return
    _INSTALADO["ok"] = True

    import re
    patron = re.compile(r"\bFROM\s+\"?([A-Za-z_]+)", re.I)

    def _cuenta(conn, cursor, statement, *_a, **_k):
        try:
            from flask import g, has_request_context
            if has_request_context():
                g._nq = g.get("_nq", 0) + 1
                # V287: qué tabla se consulta más (para saber qué acelerar)
                m = patron.search(statement or "")
                if m:
                    t = g.get("_nq_tablas")
                    if t is None:
                        t = {}
                        g._nq_tablas = t
                    n = t.get(m.group(1), 0) + 1
                    t[m.group(1)] = n
                    # V296: desde dónde se repite (una muestra de la pila al llegar a 30 de la misma tabla), para saber
                    # qué acelerar sin adivinar
                    if n == 30:
                        import traceback
                        fr = [x for x in traceback.extract_stack(limit=40)
                              if "/app/" in x.filename and "/rendimiento.py" not in x.filename]
                        d = g.get("_nq_donde")
                        if d is None:
                            d = {}
                            g._nq_donde = d
                        d[m.group(1)] = " ← ".join(f"{x.filename.split('/app/')[-1]}:{x.lineno} {x.name}"
                                                    for x in reversed(fr[-6:]))
        except Exception:  # noqa: BLE001
            pass
    event.listen(Engine, "before_cursor_execute", _cuenta)


def anotar(app, dt, metodo, ruta, endpoint, usuario, consultas, tablas=None, donde=None):
    top = sorted((tablas or {}).items(), key=lambda x: -x[1])[:3]
    donde = {k: v for k, v in (donde or {}).items() if k in dict(top)}
    linea = json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "seg": round(dt, 2), "metodo": metodo,
                        "ruta": ruta[:300], "pantalla": endpoint or "", "usuario": usuario or "-",
                        "consultas": consultas, "tablas": ", ".join(f"{k}×{v}" for k, v in top),
                        "donde": donde}, ensure_ascii=False)
    try:
        with _LOCK:
            p = _archivo(app)
            with open(p, "a", encoding="utf-8") as f:
                f.write(linea + "\n")
            # recorte ocasional: se quedan las últimas N
            if os.path.getsize(p) > 2_000_000:
                from .core import param
                maximo = int(param("pagina_lenta_max", 3000) or 3000)
                with open(p, encoding="utf-8") as f:
                    xs = f.readlines()[-maximo:]
                with open(p, "w", encoding="utf-8") as f:
                    f.writelines(xs)
    except OSError:
        pass


def leer(app, limite=3000):
    try:
        with open(_archivo(app), encoding="utf-8") as f:
            xs = f.readlines()[-limite:]
    except OSError:
        return []
    out = []
    for x in xs:
        try:
            out.append(json.loads(x))
        except ValueError:
            continue
    return out


def resumen(app, dias=7):
    from datetime import timedelta
    desde = (datetime.now() - timedelta(days=dias)).isoformat()
    xs = [x for x in leer(app) if x.get("ts", "") >= desde]
    acc = defaultdict(lambda: {"veces": 0, "total": 0.0, "max": 0.0, "consultas": 0, "usuarios": set(), "ejemplo": "",
                               "tablas": "", "donde": {}})
    for x in xs:
        a = acc[(x.get("metodo", ""), x.get("pantalla") or x.get("ruta", ""))]
        a["veces"] += 1
        a["total"] += x.get("seg") or 0
        if (x.get("seg") or 0) >= a["max"]:
            a["max"], a["ejemplo"] = x.get("seg") or 0, x.get("ruta", "")
        if (x.get("consultas") or 0) >= a["consultas"]:
            a["consultas"], a["tablas"] = x.get("consultas") or 0, x.get("tablas") or a["tablas"]
        if x.get("donde"):  # V296: la muestra más reciente de desde dónde se repiten las consultas
            a["donde"] = x["donde"]
        a["usuarios"].add(x.get("usuario", "-"))
    filas = [{"metodo": k[0], "pantalla": k[1], "veces": v["veces"], "promedio": round(v["total"] / v["veces"], 2),
              "max": v["max"], "consultas": v["consultas"], "usuarios": len(v["usuarios"]), "ejemplo": v["ejemplo"],
              "tablas": v["tablas"], "donde": v["donde"],
              "total": round(v["total"], 1)} for k, v in acc.items()]
    filas.sort(key=lambda f: -f["total"])
    return {"filas": filas, "ultimas": list(reversed(xs[-100:])), "n": len(xs), "dias": dias}
