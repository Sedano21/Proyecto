"""V84 (30-nov-2026): entregas de Almacén a Producción según el plan, con el traslado y su verificación en SAP.

Revision ID: 0067
Revises: 0066
Create Date: 2026-11-30 16:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0067'
down_revision = '0066'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'plan_material_deliveries',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('entregar_el', sa.Date(), nullable=False),
        sa.Column('fecha_produccion', sa.Date(), nullable=True),
        sa.Column('componente', sa.String(30), nullable=False),
        sa.Column('cantidad', sa.Float(), nullable=False),
        sa.Column('lot_id', sa.Integer(), sa.ForeignKey('stock_lots.id'), nullable=True),
        sa.Column('lote', sa.String(60), nullable=False, server_default=''),
        sa.Column('almacen_origen', sa.String(20), nullable=False, server_default=''),
        sa.Column('linea', sa.String(30), nullable=False, server_default=''),
        sa.Column('recibe', sa.String(120), nullable=False, server_default=''),
        sa.Column('transfer_id', sa.Integer(), sa.ForeignKey('transfers.id'), nullable=True),
        sa.Column('sap_docnum', sa.String(30), nullable=False, server_default=''),
        sa.Column('sap', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('observacion', sa.Text(), nullable=False, server_default=''),
        sa.Column('anulado', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_plan_material_deliveries_entregar_el', 'plan_material_deliveries', ['entregar_el'])
    op.create_index('ix_plan_material_deliveries_componente', 'plan_material_deliveries', ['componente'])


def downgrade():
    op.drop_index('ix_plan_material_deliveries_componente', 'plan_material_deliveries')
    op.drop_index('ix_plan_material_deliveries_entregar_el', 'plan_material_deliveries')
    op.drop_table('plan_material_deliveries')
