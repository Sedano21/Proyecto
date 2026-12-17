"""V221: rastreo de navieras en el seguimiento de importaciones (naviera, número de BL, nave y lo último del rastreo).

Columnas nuevas con valores vacíos: no cambia ni borra datos existentes.

Revision ID: 0091
Revises: 0090
Create Date: 2026-12-17 12:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0091'
down_revision = '0090'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('import_followups') as b:
        b.add_column(sa.Column('naviera', sa.String(length=20), nullable=False, server_default=''))
        b.add_column(sa.Column('bl_numero', sa.String(length=60), nullable=False, server_default=''))
        b.add_column(sa.Column('nave', sa.String(length=120), nullable=False, server_default=''))
        b.add_column(sa.Column('rastreo', sa.JSON(), nullable=False, server_default='{}'))


def downgrade():
    with op.batch_alter_table('import_followups') as b:
        b.drop_column('rastreo')
        b.drop_column('nave')
        b.drop_column('bl_numero')
        b.drop_column('naviera')
