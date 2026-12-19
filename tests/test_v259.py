"""V259 (19-dic-2026): gráficos de asistencia por área, evolución por colaborador y sugerencias de eficiencia
(especialización por producto en selección manual). Datos ficticios."""
from datetime import date, timedelta

from app.models import Attendance, Worker
from app.services import asistencia_analisis as aa
from app.services import sel_manual as sm

from .test_v64 import _cliente


def _datos(s, U):
    hoy = date.today()
    ws = [Worker(nombre=n, area="Producción", linea="SELECCIÓN MANUAL") for n in
          ("SELECTORA UNO DEMO", "SELECTORA DOS DEMO", "SELECTORA TRES DEMO")]
    s.add_all(ws)
    s.flush()
    for i in range(6):
        f = hoy - timedelta(days=i)
        s.add(Attendance(worker_id=ws[0].id, fecha=f, estado="ASISTENCIA"))
        s.add(Attendance(worker_id=ws[1].id, fecha=f, estado="TARDANZA" if i < 4 else "ASISTENCIA"))
        s.add(Attendance(worker_id=ws[2].id, fecha=f, estado="FALTA" if i < 2 else "ASISTENCIA"))
    s.commit()
    for i in range(2):
        sm.guardar(U("asist.selmanual"), {"fecha": hoy - timedelta(days=i), "turno": "TURNO 1", "producto": "MP-901",
                                          "calidad": "SUPERIOR", "peso_saco": 50, "estado": "PENDIENTE"},
                   [{"nombre": "SELECTORA UNO DEMO", "inicio": "07:00", "fin": "15:00", "sacos": 8},
                    {"nombre": "SELECTORA DOS DEMO", "inicio": "07:00", "fin": "15:00", "sacos": 4}])
    s.commit()
    return ws


def test_analisis_y_sugerencias(s, U):
    _datos(s, U)
    d = aa.analisis(U("jefe.produccion"), "Producción", date.today() - timedelta(days=5), date.today())
    dia = dict(d["diario"])
    assert dia["ASISTENCIA"] == 1 and dia["TARDANZA"] == 1 and dia["FALTA"] == 1
    assert len(d["serie"]) == 6 and d["serie"][-1]["pct"] == round(200 / 3, 1)
    p2 = next(p for p in d["personas"] if p["w"].nombre == "SELECTORA DOS DEMO")
    assert p2["conteo"]["TARDANZA"] == 4
    txt = " ".join(x["texto"] for x in d["sugerencias"])
    assert "SELECTORA DOS DEMO llegó tarde 4 veces" in txt and "SELECTORA TRES DEMO faltó 2 días" in txt
    esp = [x for x in d["sugerencias"] if x["tipo"] == "Especialización"]
    assert esp and esp[0]["texto"].startswith("SELECTORA UNO DEMO rinde 50.0 kg/h") and "que esa persona lo haga" in esp[0]["texto"]


def test_pantalla(app, s, U):
    _datos(s, U)
    for u in ("jefe.produccion", "asist.produccion"):
        html = _cliente(app, u).get("/produccion/asistencia/analisis").get_data(as_text=True)
        assert "Control diario" in html and "% de asistencia por día" in html and "Especialización" in html, u
