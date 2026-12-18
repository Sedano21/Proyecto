"""V248: cliente en el informe de recepción de contenedores.

Columna nueva vacía: no cambia ni borra datos existentes.

Revision ID: 0094
Revises: 0093
Create Date: 2026-12-18 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0094'
down_revision = '0093'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('container_reports') as b:
        b.add_column(sa.Column('cliente', sa.String(length=200), nullable=False, server_default=''))


def downgrade():
    with op.batch_alter_table('container_reports') as b:
        b.drop_column('cliente')
