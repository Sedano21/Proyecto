"""V86: planificación de fumigaciones (Calidad) con el ingreso y la salida registrados por Seguridad.

Revision ID: 0070
Revises: 0069
Create Date: 2026-11-30 23:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0070'
down_revision = '0069'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'fumigation_visits',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('hora_prevista', sa.String(5), nullable=False, server_default=''),
        sa.Column('tipo', sa.String(20), nullable=False, server_default='PRODUCTO'),
        sa.Column('lugar', sa.String(120), nullable=False, server_default=''),
        sa.Column('empresa', sa.String(120), nullable=False, server_default=''),
        sa.Column('observacion', sa.Text(), nullable=False, server_default=''),
        sa.Column('request_id', sa.Integer(), sa.ForeignKey('fumigation_requests.id'), nullable=True),
        sa.Column('estado', sa.String(15), nullable=False, server_default='PROGRAMADA'),
        sa.Column('ingreso', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('salida', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_fumigation_visits_fecha', 'fumigation_visits', ['fecha'])


def downgrade():
    op.drop_index('ix_fumigation_visits_fecha', 'fumigation_visits')
    op.drop_table('fumigation_visits')
