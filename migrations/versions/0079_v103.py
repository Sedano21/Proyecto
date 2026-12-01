"""V103: solicitudes de traslado registradas en el módulo y enviadas a SAP (InventoryTransferRequests).

Revision ID: 0079
Revises: 0078
Create Date: 2026-12-02 09:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0079'
down_revision = '0078'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'solicitudes_traslado_modulo',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('cardcode', sa.String(length=30), nullable=False, server_default=''),
        sa.Column('cardname', sa.String(length=200), nullable=False, server_default=''),
        sa.Column('origen', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('destino', sa.String(length=20), nullable=False, server_default=''),
        sa.Column('lineas', sa.JSON(), nullable=False),
        sa.Column('tipo_operacion', sa.String(length=10), nullable=False, server_default=''),
        sa.Column('vendedor', sa.String(length=120), nullable=False, server_default=''),
        sa.Column('comentarios', sa.Text(), nullable=False, server_default=''),
        sa.Column('estado', sa.String(length=12), nullable=False, server_default='REGISTRADA'),
        sa.Column('sap', sa.JSON(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table('solicitudes_traslado_modulo')
