"""V86: mantenimiento — tipo de zona (área común, planta, rack), equipos por zona y reporte diario del técnico.

Revision ID: 0071
Revises: 0070
Create Date: 2026-11-30 23:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0071'
down_revision = '0070'
branch_labels = None
depends_on = None

# zonas que ya existían y por su nombre o área son comunes (las limpia el personal de limpieza)
_COMUNES = ("oficina", "higi", "ss.hh", "sshh", "baño", "bano", "comedor", "vestuario", "recepción", "recepcion",
            "pasadizo", "sala de reuniones")


def upgrade():
    with op.batch_alter_table('sanitation_zones') as b:
        b.add_column(sa.Column('tipo_zona', sa.String(12), nullable=False, server_default='PLANTA'))
    con = op.get_bind()
    for zid, nombre, area, grupo in con.execute(sa.text("SELECT id, nombre, area, grupo FROM sanitation_zones")).fetchall():
        t = " ".join(x or "" for x in (nombre, area, grupo)).lower()
        tipo = None
        if nombre in ("Almacén Producto Terminado – Zona A", "Almacén Producto Terminado – Zona B"):
            tipo = "RACK"
        elif any(k in t for k in _COMUNES):
            tipo = "AREA_COMUN"
        if tipo:
            con.execute(sa.text("UPDATE sanitation_zones SET tipo_zona = :t WHERE id = :i"), {"t": tipo, "i": zid})
    op.create_table(
        'zone_equipment',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('zone_id', sa.Integer(), sa.ForeignKey('sanitation_zones.id'), nullable=False),
        sa.Column('nombre', sa.String(120), nullable=False),
        sa.Column('tipo', sa.String(20), nullable=False, server_default='OTRO'),
        sa.Column('codigo', sa.String(40), nullable=False, server_default=''),
        sa.Column('marca', sa.String(80), nullable=False, server_default=''),
        sa.Column('nota', sa.Text(), nullable=False, server_default=''),
        sa.Column('activo', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_zone_equipment_zone_id', 'zone_equipment', ['zone_id'])
    op.create_table(
        'maintenance_daily_reports',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('worker_id', sa.Integer(), sa.ForeignKey('workers.id'), nullable=False),
        sa.Column('fecha', sa.Date(), nullable=False),
        sa.Column('filas', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('detalle_general', sa.Text(), nullable=False, server_default=''),
        sa.Column('estado', sa.String(12), nullable=False, server_default='BORRADOR'),
        sa.Column('validado_ts', sa.DateTime(), nullable=True),
        sa.Column('revisado_ts', sa.DateTime(), nullable=True),
        sa.Column('revisado_por', sa.String(120), nullable=False, server_default=''),
        sa.Column('observacion_jefe', sa.Text(), nullable=False, server_default=''),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('worker_id', 'fecha', name='uq_mant_reporte_dia'),
    )
    op.create_index('ix_maintenance_daily_reports_worker_id', 'maintenance_daily_reports', ['worker_id'])
    op.create_index('ix_maintenance_daily_reports_fecha', 'maintenance_daily_reports', ['fecha'])


def downgrade():
    op.drop_index('ix_maintenance_daily_reports_fecha', 'maintenance_daily_reports')
    op.drop_index('ix_maintenance_daily_reports_worker_id', 'maintenance_daily_reports')
    op.drop_table('maintenance_daily_reports')
    op.drop_index('ix_zone_equipment_zone_id', 'zone_equipment')
    op.drop_table('zone_equipment')
    with op.batch_alter_table('sanitation_zones') as b:
        b.drop_column('tipo_zona')
