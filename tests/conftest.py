import os
import sys
import tempfile
from datetime import date, timedelta

import pytest

os.environ.setdefault("PASSWORD_HASH_METHOD", "pbkdf2:sha256:1000")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.db import SessionLocal  # noqa: E402


@pytest.fixture()
def app():
    """Base nueva por prueba. Con TEST_DATABASE_URL (p. ej. PostgreSQL) se recrea el esquema en esa base."""
    d = tempfile.mkdtemp(prefix="opstest_")
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{d}/test.db"
    if os.environ.get("TEST_DATABASE_URL"):
        from app.db import Base, init_engine
        from app import models  # noqa: F401
        eng = init_engine(url)
        Base.metadata.drop_all(eng)
    app = create_app({"DATABASE_URL": url, "TESTING": True, "UPLOAD_DIR": d, "DEMO_MODE": True})
    with app.app_context():
        from app.seed import seed_catalogs, seed_demo
        seed_catalogs()
        seed_demo(os.path.join(d, "demo"))
        # el corte de las 12:00 para despachar mañana depende de la hora en que corren las pruebas: se desactiva aquí y
        # se prueba con hora fija en test_ronda_23oct.py
        from app.services.core import set_param
        set_param("hora_corte_ov_dia_siguiente", "")
        # V12: el checklist vehicular (salida y retorno) se prueba en test_v12.py; los flujos anteriores no lo incluyen
        set_param("exigir_checklist_vehicular", False)
        set_param("hora_corte_rutas", "")  # V12: corte de rutas de las 15:00 (se prueba con hora fija)
        # V27: los flujos anteriores usan los 3 vistos buenos de salida; los 5 (con Calidad y Auxiliar) en test_v27.py
        set_param("vistos_buenos_salida", ["SEGURIDAD", "CHOFER", "LIDER_ALMACEN"])
        # V31: los flujos anteriores compran MP en los datos de demostración y no usan stock de seguridad; las reglas
        # nuevas (no se compra PT, MQ ni MP; stock de seguridad activo) se prueban en test_v31.py
        set_param("prefijos_producidos", [])
        set_param("compras_no_comprables", [])
        set_param("usar_stock_seguridad", False)
        # V44: en producción la OV por ahora solo se bloquea por precio; los bloqueos por anticipación y por falta de
        # opción siguen probándose con sus valores anteriores (y test_v44.py prueba el valor nuevo)
        set_param("bloquear_ov_sin_opcion", True)
        # V85: la estiba (Sí/No) es obligatoria al registrar la OV; los flujos anteriores no la envían (test_v85.py)
        set_param("ov_estiba_obligatoria", False)
        # V85: créditos, OV bajo el costo y notas de crédito los aprueba la Gerencia de Administración y Finanzas; los
        # flujos anteriores las aprueba Comercial o Finanzas como antes (test_v85.py prueba lo nuevo)
        set_param("aprobacion_gerencia_finanzas", [])
        # V86: el chofer valida la devolución antes de que Almacén la reciba (test_v86.py prueba lo nuevo)
        set_param("devolucion_validacion_chofer", False)
        set_param("dias_minimos_emision_ov", 1)
        SessionLocal().commit()
        yield app
        SessionLocal.remove()
    import shutil
    shutil.rmtree(d, ignore_errors=True)  # V22: cada prueba borra su base y archivos temporales (evita llenar el disco)


@pytest.fixture()
def s(app):
    return SessionLocal()


@pytest.fixture()
def U(s):
    """Acceso a usuarios demo por nombre de usuario."""
    from app.models import User

    def get(username):
        return s.query(User).filter_by(username=username).one()
    return get


@pytest.fixture()
def cust(s):
    from app.models import Customer

    def get(ruc="20000000001"):
        return s.query(Customer).filter_by(ruc=ruc).one()
    return get


@pytest.fixture()
def today():
    return date.today()


@pytest.fixture()
def new_order(s, U, cust, today):
    from app.services.orders import create_order
    counter = {"n": 0}

    def make(lines, ruc="20000000001", dias=3, user="coord.ventas", urgente=False, vendedor="vendedor1", precio=999.0):
        """precio: precio de venta de cada línea (por defecto sobre cualquier mínimo de lista, para no detener la OV)."""
        counter["n"] += 1
        # una OV con fecha pasada ya no se registra (obs. demo v0.7): se simula el paso del tiempo sobre una OV de hoy
        o = create_order(U(user), f"T-{counter['n']:03d}", cust(ruc).id, today + timedelta(days=max(dias, 0)),
                         [{"product_code": c, "cantidad": q, "precio_unitario": precio} for c, q in lines], urgente=urgente,
                         vendedor_id=U(vendedor).id if vendedor else None, oc_archivo="oc_prueba.pdf")
        if dias < 0:
            o.fecha_compromiso = today + timedelta(days=dias)
        s.commit()
        return o
    return make


def alerts_of(s, type_code, entidad_id=None):
    from app.models import Alert
    q = s.query(Alert).filter_by(type_code=type_code)
    if entidad_id is not None:
        q = q.filter_by(entidad_id=str(entidad_id))
    return q.all()
