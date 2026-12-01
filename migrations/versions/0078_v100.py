"""V100: presentación (peso por unidad) de los artículos según su dato maestro (el nombre del artículo en SAP, p. ej.
«QUINUA * 400 G» → 0.4 kg), para que la validación del parte no observe una presentación correcta.

Revision ID: 0078
Revises: 0077
Create Date: 2026-12-01 23:30:00
"""
import re

from alembic import op
import sqlalchemy as sa


revision = '0078'
down_revision = '0077'
branch_labels = None
depends_on = None

_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(KG|K|G|GR|GRS)\b", re.I)


def upgrade():
    con = op.get_bind()
    for code, desc, peso in con.execute(sa.text("SELECT code, descripcion, peso_kg FROM products")).fetchall():
        m = None
        for m in _RE.finditer(desc or ""):
            pass
        if not m:
            continue
        q = float(m.group(1).replace(",", "."))
        kg = round(q if m.group(2).upper() in ("KG", "K") else q / 1000.0, 6)
        if kg and (peso is None or abs(float(peso) - kg) > 1e-6):
            con.execute(sa.text("UPDATE products SET peso_kg = :kg WHERE code = :c"), {"kg": kg, "c": code})


def downgrade():
    pass  # corrección de datos: no se revierte
