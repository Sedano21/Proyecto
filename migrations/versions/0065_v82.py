"""V82 (29-nov-2026): desembalaje de producto terminado para volver a proceso, con los lotes de origen y destino.

Revision ID: 0065
Revises: 0064
Create Date: 2026-11-29 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0065'
down_revision = '0064'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'unpackings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('motivo', sa.String(30), nullable=False),
        sa.Column('detalle', sa.Text(), nullable=False, server_default=''),
        sa.Column('order_id', sa.Integer(), sa.ForeignKey('sales_orders.id'), nullable=True),
        sa.Column('customer_id', sa.Integer(), sa.ForeignKey('customers.id'), nullable=True),
        sa.Column('producto_destino', sa.String(30), nullable=False),
        sa.Column('warehouse_destino', sa.String(20), nullable=False),
        sa.Column('estado', sa.String(20), nullable=False, server_default='REGISTRADO'),
        sa.Column('lineas', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('kg_teoricos', sa.Float(), nullable=False, server_default='0'),
        sa.Column('calidad', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('ejecucion', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('lot_resultante_id', sa.Integer(), sa.ForeignKey('stock_lots.id'), nullable=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table('unpackings')
