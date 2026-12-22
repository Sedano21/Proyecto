import collections, json, re, sys, traceback
from sqlalchemy import event


def test_perf(app, s, U, new_order, cust):
    from tests.test_web import login
    for i in range(60):
        new_order([("PT-905", 5), ("PT-901", 2)], dias=i % 4, ruc=("20000000001", "20000000002")[i % 2])
    s.commit()
    res = {}
    for un, url in json.loads(open("/tmp/claude-0/-home-user-Proyecto/f1f661a9-de1e-5f04-a1d2-61b9eb1a461a/scratchpad/perf_urls.json").read()):
        c = app.test_client(); login(c, un)
        cnt = collections.Counter(); donde = {}
        def f(conn, cur, st, params, ctx, many):
            k = re.sub(r"\s+", " ", st)[:160]
            cnt[k] += 1
            if k not in donde:
                fr = [x for x in traceback.extract_stack() if "/app/" in x.filename and "site-packages" not in x.filename]
                donde[k] = " <- ".join(f"{x.filename.split('/app/')[-1]}:{x.lineno}" for x in fr[-4:])
        event.listen(s.get_bind(), "before_cursor_execute", f)
        c.get(url)
        event.remove(s.get_bind(), "before_cursor_execute", f)
        res[f"{un} {url}"] = [(n, k, donde[k]) for k, n in cnt.most_common(8)]
    json.dump(res, open("/tmp/claude-0/-home-user-Proyecto/f1f661a9-de1e-5f04-a1d2-61b9eb1a461a/scratchpad/perf2.json", "w"), indent=1)
