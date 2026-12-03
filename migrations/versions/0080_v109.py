"""V109: número de viaje de cada parada con OV (1er, 2do, 3er viaje de la unidad: entre viajes vuelve a la base).

Columna nueva y opcional (vacía = 1er viaje): no cambia ni borra datos existentes.

Revision ID: 0080
Revises: 0079
Create Date: 2026-12-03 03:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0080'
down_revision = '0079'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('route_stops') as b:
        b.add_column(sa.Column('viaje', sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table('route_stops') as b:
        b.drop_column('viaje')
