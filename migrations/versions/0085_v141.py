"""V141: informe de trabajos de externos – estiba (formato CP-LOG-002).

Tabla nueva: no cambia ni borra datos existentes.

Revision ID: 0085
Revises: 0084
Create Date: 2026-12-07 12:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0085'
down_revision = '0084'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'estiba_reports',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('numero', sa.String(20), nullable=False, server_default=''),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('product_code', sa.String(30), nullable=False, server_default=''),
        sa.Column('descripcion', sa.String(200), nullable=False, server_default=''),
        sa.Column('cantidad', sa.Float(), nullable=True),
        sa.Column('peso_presentacion', sa.Float(), nullable=True),
        sa.Column('costo_tn', sa.Float(), nullable=True),
        sa.Column('cuadrilla', sa.String(120), nullable=False, server_default=''),
        sa.Column('tipo_operacion', sa.String(80), nullable=False, server_default=''),
        sa.Column('motivo', sa.String(80), nullable=False, server_default=''),
        sa.Column('warehouse_code', sa.String(20), nullable=False, server_default=''),
        sa.Column('responsable', sa.String(120), nullable=False, server_default=''),
        sa.Column('cliente_proveedor', sa.String(160), nullable=False, server_default=''),
        sa.Column('estado', sa.String(20), nullable=False, server_default='REGISTRADO'),
        sa.Column('documento_numero', sa.String(40), nullable=False, server_default=''),
        sa.Column('tipo_documento', sa.String(20), nullable=False, server_default=''),
        sa.Column('con_retencion', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('igv_pct', sa.Float(), nullable=False, server_default='18'),
        sa.Column('retencion_pct', sa.Float(), nullable=False, server_default='8'),
        sa.Column('observacion', sa.Text(), nullable=False, server_default=''),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
        sa.Column('actualizado_por', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('actualizado_ts', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_estiba_reports_numero', 'estiba_reports', ['numero'])
    op.create_index('ix_estiba_reports_fecha', 'estiba_reports', ['fecha'])
    op.create_index('ix_estiba_reports_estado', 'estiba_reports', ['estado'])


def downgrade():
    op.drop_index('ix_estiba_reports_estado', 'estiba_reports')
    op.drop_index('ix_estiba_reports_fecha', 'estiba_reports')
    op.drop_index('ix_estiba_reports_numero', 'estiba_reports')
    op.drop_table('estiba_reports')
