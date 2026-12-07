"""V148: canales comerciales del cliente (puede tener varios).

Columna nueva con lista vacía: no cambia ni borra datos existentes.

Revision ID: 0087
Revises: 0086
Create Date: 2026-12-07 20:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0087'
down_revision = '0086'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('customers') as b:
        b.add_column(sa.Column('canales', sa.JSON(), nullable=False, server_default='[]'))


def downgrade():
    with op.batch_alter_table('customers') as b:
        b.drop_column('canales')
