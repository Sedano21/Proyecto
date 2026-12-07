"""V140: canales comerciales a cargo de cada usuario (los asigna el Jefe Comercial).

Columna nueva con valor vacío: no cambia ni borra datos existentes.

Revision ID: 0084
Revises: 0083
Create Date: 2026-12-07 09:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0084'
down_revision = '0083'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users') as b:
        b.add_column(sa.Column('canales', sa.JSON(), nullable=False, server_default='[]'))


def downgrade():
    with op.batch_alter_table('users') as b:
        b.drop_column('canales')
