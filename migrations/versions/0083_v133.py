"""V133: informe de recepción de contenedores (formato CP-LOG-001).

Tabla nueva: no cambia ni borra datos existentes.

Revision ID: 0083
Revises: 0082
Create Date: 2026-12-05 09:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0083'
down_revision = '0082'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'container_reports',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('numero', sa.String(20), nullable=False, server_default=''),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('warehouse_code', sa.String(20), nullable=False, server_default=''),
        sa.Column('responsable', sa.String(120), nullable=False, server_default=''),
        sa.Column('hora_llegada', sa.String(5), nullable=False, server_default=''),
        sa.Column('hora_termino', sa.String(5), nullable=False, server_default=''),
        sa.Column('product_code', sa.String(30), nullable=False, server_default=''),
        sa.Column('descripcion', sa.String(200), nullable=False, server_default=''),
        sa.Column('proveedor', sa.String(160), nullable=False, server_default=''),
        sa.Column('procedencia', sa.String(80), nullable=False, server_default=''),
        sa.Column('lote', sa.String(60), nullable=False, server_default=''),
        sa.Column('calidad', sa.String(60), nullable=False, server_default=''),
        sa.Column('fecha_produccion', sa.Date(), nullable=True),
        sa.Column('fecha_vencimiento', sa.Date(), nullable=True),
        sa.Column('empaque_primario', sa.String(80), nullable=False, server_default=''),
        sa.Column('empaque_secundario', sa.String(80), nullable=False, server_default=''),
        sa.Column('recepcion', sa.JSON(), nullable=False),
        sa.Column('transporte', sa.JSON(), nullable=False),
        sa.Column('descarga', sa.JSON(), nullable=False),
        sa.Column('peso_ideal', sa.Float(), nullable=True),
        sa.Column('muestras', sa.JSON(), nullable=False),
        sa.Column('referencias', sa.Text(), nullable=False, server_default=''),
        sa.Column('datos_adicionales', sa.Text(), nullable=False, server_default=''),
        sa.Column('fotos', sa.JSON(), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
        sa.Column('actualizado_por', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('actualizado_ts', sa.DateTime(), nullable=True),
    )
    op.create_index('ix_container_reports_numero', 'container_reports', ['numero'])
    op.create_index('ix_container_reports_fecha', 'container_reports', ['fecha'])
    op.create_index('ix_container_reports_product_code', 'container_reports', ['product_code'])


def downgrade():
    op.drop_index('ix_container_reports_product_code', 'container_reports')
    op.drop_index('ix_container_reports_fecha', 'container_reports')
    op.drop_index('ix_container_reports_numero', 'container_reports')
    op.drop_table('container_reports')
