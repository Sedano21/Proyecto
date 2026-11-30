"""V88: plan de producción con el formato de la hoja PROGRAMACION, líneas editables (tipos de producto) y datos
internos de guías y facturas de SAP.

Revision ID: 0075
Revises: 0074
Create Date: 2026-12-01 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0075'
down_revision = '0074'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('production_lines') as b:
        b.add_column(sa.Column('tipo', sa.String(15), nullable=False, server_default=''))
        b.add_column(sa.Column('tipos_producto', sa.JSON(), nullable=False, server_default='[]'))
        b.add_column(sa.Column('nombres_excel', sa.JSON(), nullable=False, server_default='[]'))
        b.add_column(sa.Column('orden', sa.Integer(), nullable=False, server_default='50'))
    lineas = sa.table('production_lines', sa.column('code', sa.String), sa.column('tipo', sa.String),
                      sa.column('tipos_producto', sa.JSON), sa.column('orden', sa.Integer))
    for i, (code, tipo, tipos) in enumerate([("R1", "ENVASADO", ["PT", "MQ"]), ("R2", "ENVASADO", ["PT", "MQ"]),
                                             ("R3", "ENVASADO", ["PT", "MQ"]), ("TRUER", "SELECCION", []),
                                             ("CIMBRIA", "SELECCION", []), ("SEL_MANUAL", "SELECCION", []),
                                             ("ENV_MANUAL", "ENVASADO", ["PT", "MQ"])]):
        op.execute(lineas.update().where(lineas.c.code == code).values(tipo=tipo, tipos_producto=tipos, orden=i + 1))
    op.create_table(
        'production_plan_rows',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('fecha', sa.Date(), nullable=True, index=True),
        sa.Column('semana', sa.Integer(), nullable=True),
        sa.Column('op', sa.String(30), nullable=False, server_default=''),
        sa.Column('linea', sa.String(60), nullable=False, server_default=''),
        sa.Column('line_code', sa.String(20), nullable=True),
        sa.Column('programado', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('ejecutado', sa.String(30), nullable=False, server_default=''),
        sa.Column('cliente', sa.String(200), nullable=False, server_default=''),
        sa.Column('planificado_kg', sa.Float(), nullable=True),
        sa.Column('presentacion', sa.Float(), nullable=True),
        sa.Column('um', sa.String(20), nullable=False, server_default=''),
        sa.Column('codigo', sa.String(30), nullable=False, server_default=''),
        sa.Column('producto', sa.String(250), nullable=False, server_default=''),
        sa.Column('presentacion_granel', sa.Float(), nullable=True),
        sa.Column('cantidad', sa.Float(), nullable=True),
        sa.Column('datos_granel', sa.String(250), nullable=False, server_default=''),
        sa.Column('observacion', sa.Text(), nullable=False, server_default=''),
        sa.Column('product_code', sa.String(30), nullable=False, server_default=''),
        sa.Column('plan_id', sa.Integer(), sa.ForeignKey('production_plans.id', ondelete='SET NULL'), nullable=True),
        sa.Column('avisos', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('origen', sa.String(10), nullable=False, server_default='EXCEL'),
        sa.Column('archivo', sa.String(200), nullable=False, server_default=''),
        sa.Column('fila', sa.Integer(), nullable=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'sap_doc_extras',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('clave', sa.String(40), nullable=False, unique=True),
        sa.Column('tipo', sa.String(15), nullable=False, index=True),
        sa.Column('docentry', sa.Integer(), nullable=False, index=True),
        sa.Column('comentarios', sa.Text(), nullable=False, server_default=''),
        sa.Column('campos', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('ts', sa.DateTime(), nullable=False),
    )


def downgrade():
    op.drop_table('sap_doc_extras')
    op.drop_table('production_plan_rows')
    with op.batch_alter_table('production_lines') as b:
        for c in ('orden', 'nombres_excel', 'tipos_producto', 'tipo'):
            b.drop_column(c)
