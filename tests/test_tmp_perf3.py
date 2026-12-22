import collections, re, traceback
from sqlalchemy import event, select


def test_perf(app, s, U, new_order, cust):
    from tests.test_web import login
    from app.models import Alert, AlertType, StockLot, SalesOrder
    o = new_order([("PT-905", 5), ("PT-901", 2)], dias=1)
    lot = s.query(StockLot).first()
    tipos = list(s.execute(select(AlertType)).scalars())
    from app.models import Route, Transfer, RepackRequest, PickingTask, MoveRequest, PurchaseRequest, Liquidation, ProductionRequest
    ents = [("SalesOrder", o.id), ("StockLot", lot.id)]
    for M in (Route, Transfer, RepackRequest, PickingTask, MoveRequest, PurchaseRequest, Liquidation, ProductionRequest):
        x = s.query(M).first()
        if x is not None:
            ents.append((M.__name__, x.id))
    print("entidades", ents)
    for t in tipos:
        for ent, eid in ents:
            s.add(Alert(type_code=t.code, titulo=t.nombre, mensaje="x", prioridad="MEDIA", area=t.area, entidad=ent,
                        entidad_id=str(eid) if eid else None, roles=list(t.roles or []) + ["SISTEMAS", "COORD_DISTRIBUCION", "LIDER_ALMACEN"], estado="PENDIENTE"))
    s.commit()
    print("alertas", len(tipos) * 3)
    for un in ("coord.distribucion", "lider.almacen", "superv.almacen.mp", "aux.almacen.mp", "montacarguista.mp", "jefe.operaciones", "coord.almacen", "jefe.produccion"):
        c = app.test_client(); login(c, un)
        cnt = collections.Counter(); donde = {}
        def f(conn, cur, st, params, ctx, many):
            m = re.search(r"FROM\s+\"?(\w+)", st)
            k = m.group(1) if m else st[:30]
            cnt[k] += 1
            if k in ("stock_lots", "repack_requests") and cnt[k] < 3:
                fr = [x for x in traceback.extract_stack() if "/app/" in x.filename]
                donde.setdefault(k, []).append(" <- ".join(f"{x.filename.split('/app/')[-1]}:{x.lineno}" for x in fr[-7:]))
        event.listen(s.get_bind(), "before_cursor_execute", f)
        c.get("/alertas/estado.json")
        event.remove(s.get_bind(), "before_cursor_execute", f)
        print(un, sum(cnt.values()), cnt.most_common(6))
        for k, v in donde.items(): print("  ", k, v[0])
