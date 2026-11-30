"""V85 (30-nov-2026): código único por cada informe emitido (auditoría).

Revision ID: 0068
Revises: 0067
Create Date: 2026-11-30 20:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0068'
down_revision = '0067'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'report_issues',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('codigo', sa.String(24), nullable=False),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('endpoint', sa.String(80), nullable=False),
        sa.Column('titulo', sa.String(160), nullable=False, server_default=''),
        sa.Column('url', sa.String(500), nullable=False, server_default=''),
        sa.Column('formato', sa.String(10), nullable=False, server_default='HTML'),
        sa.Column('huella', sa.String(64), nullable=False, server_default=''),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_report_issues_codigo', 'report_issues', ['codigo'], unique=True)


def downgrade():
    op.drop_index('ix_report_issues_codigo', 'report_issues')
    op.drop_table('report_issues')
