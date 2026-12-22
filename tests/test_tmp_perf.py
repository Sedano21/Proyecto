import json, time
from sqlalchemy import event


def test_perf(app, s, U, new_order, cust):
    from tests.test_web import login
    from app.services import picking as pk
    for i in range(60):
        o = new_order([("PT-905", 5), ("PT-901", 2)], dias=i % 4, ruc=("20000000001", "20000000002")[i % 2])
    s.commit()
    n = [0]
    event.listen(s.get_bind(), "before_cursor_execute", lambda *a, **k: n.__setitem__(0, n[0] + 1))
    saltar = ("/logout", "/static", "/demo/", "/sistemas/respaldo", "/export", "/descargar")
    reglas = [r for r in app.url_map.iter_rules() if "GET" in r.methods and not r.arguments and not r.rule.startswith(saltar)
              and "excel" not in r.rule and "pdf" not in r.rule and "csv" not in r.rule]
    out = []
    for un in ("sistemas", "coord.distribucion", "lider.almacen", "montacarguista", "jefe.operaciones", "aux.almacen.mp", "jefe.produccion", "conductor1"):
        c = app.test_client(); login(c, un)
        for r in reglas:
            n[0] = 0; t = time.time()
            try:
                st = c.get(r.rule).status_code
            except Exception as e:
                st = repr(e)[:40]
            out.append((round(time.time() - t, 3), n[0], un, r.rule, st))
    out.sort(reverse=True)
    json.dump(out, open("/tmp/claude-0/-home-user-Proyecto/f1f661a9-de1e-5f04-a1d2-61b9eb1a461a/scratchpad/perf.json", "w"))
