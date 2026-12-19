"""V255: la línea del colaborador (y la del día en la asistencia) acepta nombres largos (p. ej. «SELECCIÓN AUTOMATICA
TRUER»): de 20 a 60 caracteres.

Solo amplía el tamaño de dos columnas: no cambia ni borra datos.

Revision ID: 0095
Revises: 0094
Create Date: 2026-12-19 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0095'
down_revision = '0094'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('workers') as b:
        b.alter_column('linea', existing_type=sa.String(length=20), type_=sa.String(length=60),
                       existing_nullable=False)
    with op.batch_alter_table('attendance') as b:
        b.alter_column('linea', existing_type=sa.String(length=20), type_=sa.String(length=60),
                       existing_nullable=False, existing_server_default='')


def downgrade():
    pass  # no se reduce: podría cortar datos ya guardados
