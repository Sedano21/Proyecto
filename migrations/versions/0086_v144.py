"""V144: informe de estibas con varias mercaderías (cada una con su cantidad y peso).

Columna nueva con lista vacía: no cambia ni borra datos existentes.

Revision ID: 0086
Revises: 0085
Create Date: 2026-12-07 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0086'
down_revision = '0085'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('estiba_reports') as b:
        b.add_column(sa.Column('lineas', sa.JSON(), nullable=False, server_default='[]'))


def downgrade():
    with op.batch_alter_table('estiba_reports') as b:
        b.drop_column('lineas')
