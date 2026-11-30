"""V86: solicitudes de traslado de SAP (abiertas y cerradas con su guía).

Revision ID: 0072
Revises: 0071
Create Date: 2026-12-01 00:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0072'
down_revision = '0071'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'sap_transfer_requests',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('docentry', sa.Integer(), nullable=False),
        sa.Column('docnum', sa.String(20), nullable=False, server_default=''),
        sa.Column('fecha', sa.Date(), nullable=True),
        sa.Column('origen', sa.String(20), nullable=False, server_default=''),
        sa.Column('destino', sa.String(20), nullable=False, server_default=''),
        sa.Column('tipo', sa.String(12), nullable=False, server_default='INTERNO'),
        sa.Column('estado', sa.String(10), nullable=False, server_default='ABIERTA'),
        sa.Column('socio', sa.String(200), nullable=False, server_default=''),
        sa.Column('comentarios', sa.Text(), nullable=False, server_default=''),
        sa.Column('lineas', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('transferencias', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('atencion', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('leida_ts', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_sap_transfer_requests_docentry', 'sap_transfer_requests', ['docentry'], unique=True)
    op.create_index('ix_sap_transfer_requests_fecha', 'sap_transfer_requests', ['fecha'])


def downgrade():
    op.drop_index('ix_sap_transfer_requests_fecha', 'sap_transfer_requests')
    op.drop_index('ix_sap_transfer_requests_docentry', 'sap_transfer_requests')
    op.drop_table('sap_transfer_requests')
