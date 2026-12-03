"""V111: n.° de viaje de la ruta (cada viaje de la unidad es una ruta propia, con su revisión de carga y su salida).

Columna nueva y opcional (vacía = 1er viaje): no cambia ni borra datos existentes.

Revision ID: 0081
Revises: 0080
Create Date: 2026-12-03 06:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0081'
down_revision = '0080'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('routes') as b:
        b.add_column(sa.Column('viaje', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('routes') as b:
        b.drop_column('viaje')
