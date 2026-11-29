"""V81 (29-nov-2026): ajuste de inventario como conteo; costos de importación; visitas de precios de compras nacionales.

Revision ID: 0064
Revises: 0063
Create Date: 2026-11-29 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0064'
down_revision = '0063'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('physical_counts') as b:
        b.add_column(sa.Column('tipo', sa.String(10), nullable=False, server_default='CONTEO'))
        b.add_column(sa.Column('motivo', sa.Text(), nullable=False, server_default=''))
    op.create_table(
        'import_cost_controls',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('fecha_cotizacion', sa.Date(), nullable=True),
        sa.Column('fecha_cierre', sa.Date(), nullable=True),
        sa.Column('fecha_sap', sa.Date(), nullable=True),
        sa.Column('product_code', sa.String(30), nullable=False, index=True),
        sa.Column('descripcion', sa.String(200), nullable=False, server_default=''),
        sa.Column('tipo', sa.String(30), nullable=False, server_default=''),
        sa.Column('familia', sa.String(60), nullable=False, server_default=''),
        sa.Column('subfamilia', sa.String(60), nullable=False, server_default=''),
        sa.Column('proveedor', sa.String(160), nullable=False, server_default=''),
        sa.Column('estado', sa.String(20), nullable=False, server_default='COTIZACION'),
        sa.Column('cantidad', sa.Float(), nullable=True),
        sa.Column('costo_tm', sa.Float(), nullable=True),
        sa.Column('tc', sa.Float(), nullable=True),
        sa.Column('gastos_pct', sa.Float(), nullable=True),
        sa.Column('shipment_id', sa.Integer(), sa.ForeignKey('import_shipments.id'), nullable=True),
        sa.Column('observacion', sa.Text(), nullable=False, server_default=''),
        sa.Column('historial', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'market_visits',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('fecha', sa.Date(), nullable=False, index=True),
        sa.Column('lugar', sa.String(160), nullable=False, server_default=''),
        sa.Column('observacion', sa.Text(), nullable=False, server_default=''),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'market_visit_items',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('visit_id', sa.Integer(), sa.ForeignKey('market_visits.id'), nullable=False, index=True),
        sa.Column('product_code', sa.String(30), nullable=False, index=True),
        sa.Column('precio', sa.Float(), nullable=False),
        sa.Column('proveedor', sa.String(160), nullable=False, server_default=''),
        sa.Column('observacion', sa.String(250), nullable=False, server_default=''),
    )


def downgrade():
    op.drop_table('market_visit_items')
    op.drop_table('market_visits')
    op.drop_table('import_cost_controls')
    with op.batch_alter_table('physical_counts') as b:
        b.drop_column('motivo')
        b.drop_column('tipo')
