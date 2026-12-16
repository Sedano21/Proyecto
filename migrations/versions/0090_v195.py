"""V195: solicitudes de corrección de lo ya picado (las pide el auxiliar y las autoriza el líder u otro responsable).

Columna nueva con lista vacía: no cambia ni borra datos existentes.

Revision ID: 0090
Revises: 0089
Create Date: 2026-12-16 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0090'
down_revision = '0089'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('picking_tasks') as b:
        b.add_column(sa.Column('solicitudes', sa.JSON(), nullable=False, server_default='[]'))


def downgrade():
    with op.batch_alter_table('picking_tasks') as b:
        b.drop_column('solicitudes')
