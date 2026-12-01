"""V99: clientes cancelados de una ruta (con motivo), para que el chofer y Distribución los vean.

Revision ID: 0077
Revises: 0076
Create Date: 2026-12-01 23:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0077'
down_revision = '0076'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('routes') as b:
        b.add_column(sa.Column('cancelados', sa.JSON(), nullable=False, server_default='[]'))


def downgrade():
    with op.batch_alter_table('routes') as b:
        b.drop_column('cancelados')
