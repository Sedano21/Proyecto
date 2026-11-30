"""V86 (30-nov-2026): diccionario de códigos por cliente (maestro de SKUs).

Revision ID: 0069
Revises: 0068
Create Date: 2026-11-30 22:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0069'
down_revision = '0068'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'client_sku_codes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('ruc', sa.String(15), nullable=False),
        sa.Column('cliente', sa.String(200), nullable=False, server_default=''),
        sa.Column('product_code', sa.String(30), nullable=False),
        sa.Column('descripcion_sap', sa.String(200), nullable=False, server_default=''),
        sa.Column('codigo_cliente', sa.String(60), nullable=False, server_default=''),
        sa.Column('descripcion_oc', sa.String(250), nullable=False, server_default=''),
        sa.Column('afectacion', sa.String(12), nullable=False, server_default=''),
        sa.Column('ultimo_precio', sa.Float(), nullable=True),
        sa.Column('ultima_compra', sa.Date(), nullable=True),
        sa.Column('estado', sa.String(20), nullable=False, server_default='PENDIENTE'),
        sa.Column('notas', sa.String(250), nullable=False, server_default=''),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_client_sku_codes_ruc', 'client_sku_codes', ['ruc'])
    op.create_index('ix_client_sku_codes_product_code', 'client_sku_codes', ['product_code'])
    op.create_index('ix_client_sku_codes_codigo_cliente', 'client_sku_codes', ['codigo_cliente'])


def downgrade():
    op.drop_index('ix_client_sku_codes_codigo_cliente', 'client_sku_codes')
    op.drop_index('ix_client_sku_codes_product_code', 'client_sku_codes')
    op.drop_index('ix_client_sku_codes_ruc', 'client_sku_codes')
    op.drop_table('client_sku_codes')
