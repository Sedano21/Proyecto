"""V132 (05-dic-2026): el usuario confirma los umbrales del semáforo por vencimiento (30 y 90 días): el parámetro pasa a
DEFINIDO una sola vez al desplegar (sin tocar su valor) y queda en la auditoría. Solo datos ficticios."""


def test_umbrales_de_vencimiento_definidos(app, s):
    from app.models import AuditLog, Param
    from app.seed import sync_catalogs
    p = s.get(Param, "semaforo_venc_dias")
    p.estado, p.valor = "PROPUESTO", {"v": [30, 90]}  # como quedó en producción con V130
    s.commit()
    sync_catalogs()
    s.commit()
    p = s.get(Param, "semaforo_venc_dias")
    assert p.estado == "DEFINIDO" and p.valor["v"] == [30, 90]
    assert s.query(AuditLog).filter(AuditLog.entidad_id.like("=semaforo_venc_dias:%")).count() == 1
    p.estado = "PROPUESTO"  # si alguien lo vuelve a cambiar, no se pisa de nuevo
    s.commit()
    sync_catalogs()
    s.commit()
    assert s.get(Param, "semaforo_venc_dias").estado == "PROPUESTO"
