"""V87: base de importaciones del reporte RE001 (BD-IMPO) en el seguimiento de importaciones.

Revision ID: 0074
Revises: 0073
Create Date: 2026-12-01 09:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0074'
down_revision = '0073'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('import_followups') as b:
        b.add_column(sa.Column('bd', sa.JSON(), nullable=False, server_default='{}'))
        b.add_column(sa.Column('clave_bd', sa.String(250), nullable=False, server_default=''))
    op.create_index('ix_import_followups_clave_bd', 'import_followups', ['clave_bd'])


def downgrade():
    op.drop_index('ix_import_followups_clave_bd', 'import_followups')
    with op.batch_alter_table('import_followups') as b:
        b.drop_column('clave_bd')
        b.drop_column('bd')
