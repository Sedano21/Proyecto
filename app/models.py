"""Modelo de datos del Módulo de Operaciones.

Cada tabla indica en su docstring la sección del Informe Funcional (IF) o el
formato operativo que la origina. Ver docs/MODELO_DATOS.md.
"""
from datetime import datetime, date

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now():
    return datetime.now().replace(microsecond=0)


# ---------------------------------------------------------------------------
# Seguridad, roles, auditoría, configuración (IF §15, §16, §19)
# ---------------------------------------------------------------------------
class Role(Base):
    """Rol/perfil (IF §15)."""
    __tablename__ = "roles"
    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    area: Mapped[str] = mapped_column(String(40))
    fuente: Mapped[str] = mapped_column(Text, default="")
    observacion: Mapped[str] = mapped_column(Text, default="")


class Permission(Base):
    """Permiso atómico; tipo = consulta/edicion/aprobacion/administracion (IF §19)."""
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200))
    modulo: Mapped[str] = mapped_column(String(40))
    tipo: Mapped[str] = mapped_column(String(20))


class RolePermission(Base):
    """Matriz rol-permiso. origen: DEFINIDO (regla expresa) o PROPUESTO (derivado del alcance por área, requiere validación)."""
    __tablename__ = "role_permissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    perm_code: Mapped[str] = mapped_column(ForeignKey("permissions.code"))
    origen: Mapped[str] = mapped_column(String(12), default="PROPUESTO")
    fuente: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("role_code", "perm_code"),)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), default="")
    role_code: Mapped[str] = mapped_column(ForeignKey("roles.code"))
    password_hash: Mapped[str] = mapped_column(String(255))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    debe_cambiar_clave: Mapped[bool] = mapped_column(Boolean, default=False)
    # almacén donde trabaja el personal operativo (auxiliares, líderes, montacarguistas) para programar el picking
    almacen: Mapped[str] = mapped_column(String(20), default="")
    # marcha blanca (22-oct-2026): aviso de datos personales aceptado {version, ts, ip}, vigencia de la contraseña y
    # bloqueo por intentos fallidos
    aviso_aceptado: Mapped[dict] = mapped_column(JSON, default=dict)
    clave_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # V64 (marcha blanca comercial, 20-nov-2026): nombres de vendedor de SAP cuyas OV también ve y gestiona este usuario
    # (p. ej. una ejecutiva cuyas OV salen en SAP a nombre de otro vendedor)
    vendedores_sap: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # V140: canales comerciales a cargo del usuario (ejecutivo, coordinador o jefe comercial); los asigna el Jefe Comercial
    canales: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    role = relationship("Role")


class AuditLog(Base):
    """Trazabilidad de cambios, aprobaciones, cargas, etc. (IF §2, §19)."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    accion: Mapped[str] = mapped_column(String(80))
    entidad: Mapped[str] = mapped_column(String(60))
    entidad_id: Mapped[str] = mapped_column(String(60), default="")
    detalle: Mapped[dict] = mapped_column(JSON, default=dict)
    user = relationship("User")


class Param(Base):
    """Parámetro configurable (IF §16). estado: DEFINIDO / PROPUESTO / PENDIENTE / DEMO."""
    __tablename__ = "params"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    valor: Mapped[dict] = mapped_column(JSON)  # {"v": valor}
    tipo: Mapped[str] = mapped_column(String(20))  # int, float, bool, str, list, dict
    grupo: Mapped[str] = mapped_column(String(40))
    descripcion: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(12))
    fuente: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)


class ParamHistory(Base):
    """Versiones de configuración (IF §19 'Guardar versiones de listas y configuraciones')."""
    __tablename__ = "param_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    valor: Mapped[dict] = mapped_column(JSON)
    estado: Mapped[str] = mapped_column(String(12))
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


# ---------------------------------------------------------------------------
# Catálogos
# ---------------------------------------------------------------------------
class Warehouse(Base):
    """Almacén (IF §6.2). uso: PT / MP_INSUMOS / ALTERNATIVO / OTRO."""
    __tablename__ = "warehouses"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)  # código SAP (ALM-001, EXT-001...)
    nombre: Mapped[str] = mapped_column(String(80))  # nombre operativo (1560, 767...)
    uso: Mapped[str] = mapped_column(String(20), default="OTRO")
    prioridad: Mapped[int] = mapped_column(Integer, default=99)
    reservable: Mapped[bool] = mapped_column(Boolean, default=False)
    # ronda 23-oct-2026: solo los almacenes habilitados en Configuración se cargan desde SAP y se usan en el módulo
    habilitado: Mapped[bool] = mapped_column(Boolean, default=True)
    fuente: Mapped[str] = mapped_column(Text, default="")
    observacion: Mapped[str] = mapped_column(Text, default="")


class Product(Base):
    """Artículo (formato TABLA_DATA de 'PCP 2026 - J.xlsm' y columnas de OVS/BOM)."""
    __tablename__ = "products"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)
    descripcion: Mapped[str] = mapped_column(String(200))
    um: Mapped[str] = mapped_column(String(20), default="UNIDAD")  # UNIDAD / KILOGRAMO
    peso_kg: Mapped[float | None] = mapped_column(Float, nullable=True)  # PPB: peso por unidad
    # unidades por caja o bulto: el picking registra los bultos para el seguimiento del stock y los certificados
    unidades_por_bulto: Mapped[float | None] = mapped_column(Float, nullable=True)
    tipo: Mapped[str] = mapped_column(String(10), default="")  # PT, MP, GR, EN, SU, ...
    foto: Mapped[str] = mapped_column(String(250), default="")  # foto del catálogo (ronda 23-oct-2026)
    # V7: destacado del catálogo: MES (producto del mes) o TEMPORADA, con nota y vigencia
    destacado: Mapped[str] = mapped_column(String(12), default="", server_default="")
    destacado_nota: Mapped[str] = mapped_column(String(200), default="", server_default="")
    destacado_hasta: Mapped[date | None] = mapped_column(Date, nullable=True)
    calidad: Mapped[str] = mapped_column(String(30), default="")  # SUPERIOR / EXTRA
    maquina: Mapped[str] = mapped_column(String(30), default="")  # MAQ (E2000, T1000...)
    marca: Mapped[str] = mapped_column(String(60), default="")
    familia: Mapped[str] = mapped_column(String(60), default="")
    subfamilia: Mapped[str] = mapped_column(String(60), default="")
    producto_base: Mapped[str] = mapped_column(String(120), default="")  # p.ej. ARVEJA VERDE PARTIDA
    presentacion: Mapped[str] = mapped_column(String(40), default="")
    categoria_reposicion: Mapped[str] = mapped_column(String(60), default="")  # vincula plazos de compra
    grupo_humedad: Mapped[str] = mapped_column(String(60), default="")  # PCC1
    stock_minimo: Mapped[float | None] = mapped_column(Float, nullable=True)
    periodo_analisis_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    margen_seguridad_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    proveedor_habitual: Mapped[str] = mapped_column(String(160), default="")  # para el margen por proveedor
    merma_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    tiempo_max_almacen_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    costo_max_compra: Mapped[float | None] = mapped_column(Float, nullable=True)  # S/ por UM: tope para no comprar a pérdida
    origen: Mapped[str] = mapped_column(String(40), default="")


class LeadTime(Base):
    """Plazos de reposición comunicados por Compras (IF §7) – días naturales."""
    __tablename__ = "lead_times"
    id: Mapped[int] = mapped_column(primary_key=True)
    categoria: Mapped[str] = mapped_column(String(60))
    dias_min: Mapped[int] = mapped_column(Integer)
    dias_max: Mapped[int] = mapped_column(Integer)
    mes_desde: Mapped[int | None] = mapped_column(Integer, nullable=True)  # excepción estacional
    mes_hasta: Mapped[int | None] = mapped_column(Integer, nullable=True)
    descripcion: Mapped[str] = mapped_column(String(200), default="")
    fuente: Mapped[str] = mapped_column(Text, default="")


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    ruc: Mapped[str] = mapped_column(String(20), unique=True)  # RUC, DNI o identificación fiscal del extranjero
    nombre: Mapped[str] = mapped_column(String(200))
    # V16: clientes del extranjero (RUC / DNI / EXTRANJERO) y su país
    tipo_documento: Mapped[str] = mapped_column(String(12), default="RUC", server_default="RUC")
    pais: Mapped[str] = mapped_column(String(60), default="PERÚ", server_default="PERÚ")
    grupo: Mapped[str] = mapped_column(String(60), default="")
    direccion: Mapped[str] = mapped_column(String(250), default="")
    distrito: Mapped[str] = mapped_column(String(80), default="")
    provincia: Mapped[str] = mapped_column(String(80), default="")
    horario_recepcion: Mapped[str] = mapped_column(String(60), default="")  # p.ej. 08:00-12:00
    requiere_cita: Mapped[bool] = mapped_column(Boolean, default=False)
    vida_util_min_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)  # condición del cliente
    canal_precio: Mapped[str] = mapped_column(String(60), default="")  # canal de la lista de precios (lo asigna el Jefe Comercial)
    # V148: canales comerciales del cliente (puede tener varios); los asignan el Jefe o el Coordinador Comercial. El
    # canal de precios (o el de su grupo de SAP) también cuenta como canal del cliente.
    canales: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # Ficha de cliente (observaciones al demo v0.5, 13-oct)
    contacto: Mapped[str] = mapped_column(String(120), default="")
    telefono: Mapped[str] = mapped_column(String(60), default="")
    correo: Mapped[str] = mapped_column(String(160), default="")
    codigo_sap: Mapped[str] = mapped_column(String(30), default="")
    observaciones: Mapped[str] = mapped_column(Text, default="")
    # Observaciones al demo v0.6: hasta 3 celulares y 3 correos, contrato, certificaciones, penalidades, vendedor
    celulares: Mapped[list] = mapped_column(JSON, default=list)
    correos: Mapped[list] = mapped_column(JSON, default=list)
    tiene_contrato: Mapped[bool] = mapped_column(Boolean, default=False)
    contrato_archivo: Mapped[str] = mapped_column(String(200), default="")
    certificaciones: Mapped[str] = mapped_column(Text, default="")  # certificaciones que pide el cliente
    penalidades: Mapped[str] = mapped_column(Text, default="")  # penalidades establecidas con el cliente
    requiere_auxiliar: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # V8 (D01)
    vendedor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # vendedor responsable
    # Ronda 23-oct-2026: ubigeo (guía), condición de pago aprobada por Finanzas y prospecto (módulo de oportunidades)
    ubigeo: Mapped[str] = mapped_column(String(10), default="")
    condicion_pago: Mapped[str] = mapped_column(String(10), default="")  # CONTADO / CREDITO
    credito_monto: Mapped[float | None] = mapped_column(Float, nullable=True)  # línea de crédito solicitada (S/)
    credito_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # SIN_SOLICITAR / PENDIENTE / APROBADA / OBSERVADA / RECHAZADA. Los clientes existentes y los cargados desde SAP ya
    # tienen su condición en SAP (APROBADA); los creados en el módulo empiezan SIN_SOLICITAR.
    condicion_estado: Mapped[str] = mapped_column(String(15), default="APROBADA")
    condicion_docs: Mapped[dict] = mapped_column(JSON, default=dict)  # {documento: archivo}
    condicion_historial: Mapped[list] = mapped_column(JSON, default=list)
    es_prospecto: Mapped[bool] = mapped_column(Boolean, default=False)
    convertido: Mapped[dict] = mapped_column(JSON, default=dict)  # paso de prospecto a cliente (OC, usuario, fecha)
    # V30: revisión de clientes sin movimiento (18 meses): EXCLUIDO / INCLUIDO, con motivo, usuario y fecha
    inactividad: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    excluido: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # V64: correos por uso (envío de guía y factura, facturación, logística), estiba y notas de deuda del ejecutivo
    correo_envio: Mapped[str] = mapped_column(String(250), default="", server_default="")
    correo_facturacion: Mapped[str] = mapped_column(String(250), default="", server_default="")
    correo_logistica: Mapped[str] = mapped_column(String(250), default="", server_default="")
    requiere_estiba: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    notas_deuda: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    vendedor = relationship("User", foreign_keys=[vendedor_id])
    sites = relationship("CustomerSite", back_populates="customer", order_by="CustomerSite.id")


class CustomerSite(Base):
    """Lugar de entrega del cliente (almacén, tienda, sede). La OV elige uno o registra 'otro' con su dirección."""
    __tablename__ = "customer_sites"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    nombre: Mapped[str] = mapped_column(String(120))
    direccion: Mapped[str] = mapped_column(String(250), default="")
    distrito: Mapped[str] = mapped_column(String(80), default="")
    provincia: Mapped[str] = mapped_column(String(80), default="")
    referencia: Mapped[str] = mapped_column(String(250), default="")
    ubigeo: Mapped[str] = mapped_column(String(10), default="")
    horario_recepcion: Mapped[str] = mapped_column(String(60), default="")
    contacto: Mapped[str] = mapped_column(String(120), default="")
    telefono: Mapped[str] = mapped_column(String(60), default="")
    # V14: uno o varios contactos por lugar de entrega, cada uno con teléfono y correo: [{nombre, telefono, correo}]
    contactos: Mapped[list] = mapped_column(JSON, default=list)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    customer = relationship("Customer", back_populates="sites")


# ---------------------------------------------------------------------------
# Stock, cargas y conteos (IF §6)
# ---------------------------------------------------------------------------
STOCK_ESTADOS = ["DISPONIBLE", "RESERVADO", "NO_UTILIZABLE", "DANADO", "EN_FUMIGACION", "PENDIENTE_REVISION"]


class StockLot(Base):
    """Existencia por artículo/lote/almacén (formato STOCK_LOTE de SAP)."""
    __tablename__ = "stock_lots"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"))
    warehouse_code: Mapped[str] = mapped_column(ForeignKey("warehouses.code"))
    lote: Mapped[str] = mapped_column(String(60))
    cantidad: Mapped[float] = mapped_column(Float, default=0)
    fecha_venc: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_fab: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_admision: Mapped[date | None] = mapped_column(Date, nullable=True)
    # V240: SAP trae el mismo lote con otras FP y FV (mala práctica, pero ocurre): la cantidad se suma en este lote y
    # aquí quedan sus fechas [{fp, fv, cantidad}] (vacío si el lote tiene una sola FP/FV)
    variantes: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # Estado de uso (IF §6.1). RESERVADO se deriva de reservas activas; el estado físico se guarda aquí.
    estado: Mapped[str] = mapped_column(String(24), default="DISPONIBLE")
    estado_anterior: Mapped[str] = mapped_column(String(24), default="")
    motivo_estado: Mapped[str] = mapped_column(Text, default="")
    verificado: Mapped[bool] = mapped_column(Boolean, default=False)
    cantidad_verificada: Mapped[float | None] = mapped_column(Float, nullable=True)
    fecha_verificacion: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    origen: Mapped[str] = mapped_column(String(60), default="")
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("upload_batches.id"), nullable=True)
    fumigacion_programada: Mapped[date | None] = mapped_column(Date, nullable=True)  # planeamiento de fumigación
    # V13 (30-oct-2026): categoría de la observación de Calidad, fechas de producción del lote (varias, cada una con su
    # estado), fumigación con inicio y liberación prevista y solicitud de liberación de Almacén
    observacion: Mapped[dict] = mapped_column(JSON, default=dict)  # {categoria, detalle, user, ts}
    fechas_produccion: Mapped[list] = mapped_column(JSON, default=list)  # [{fecha, cantidad, estado, nota, user, ts}]
    fumigacion: Mapped[dict] = mapped_column(JSON, default=dict)  # {inicio, liberacion, zona, user, ts}
    # V30: ubicación física del lote en el almacén (la editan Supervisor de Almacén, Líder Operativo y Logística)
    ubicacion: Mapped[str] = mapped_column(String(80), default="", server_default="")
    ubicacion_hist: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{de, a, user, ts}]
    # V67: un mismo lote puede estar repartido en varios lugares [{ubicacion, cantidad}]
    ubicaciones: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    liberacion_solicitada: Mapped[dict] = mapped_column(JSON, default=dict)  # {user, ts, motivo}
    # V70: regla de Calidad por cliente {modo: SOLO (solo a estos clientes) / EXCEPTO (a todos menos estos),
    # clientes: [{id, nombre}], motivo, user, ts}
    restriccion_clientes: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    product = relationship("Product")
    warehouse = relationship("Warehouse")
    reservations = relationship("Reservation", back_populates="lot")
    # Un mismo lote SAP puede tener segmentos en distintos estados (p.ej. parte devuelta pendiente de revisión).
    __table_args__ = (UniqueConstraint("product_code", "warehouse_code", "lote", "estado", name="uq_lote_estado"),)


class Reservation(Base):
    __tablename__ = "reservations"
    id: Mapped[int] = mapped_column(primary_key=True)
    ov_line_id: Mapped[int] = mapped_column(ForeignKey("sales_order_lines.id"))
    lot_id: Mapped[int] = mapped_column(ForeignKey("stock_lots.id"))
    cantidad: Mapped[float] = mapped_column(Float)
    estado: Mapped[str] = mapped_column(String(12), default="ACTIVA")  # ACTIVA / LIBERADA / CONSUMIDA
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    motivo_liberacion: Mapped[str] = mapped_column(String(200), default="")
    lot = relationship("StockLot", back_populates="reservations")
    line = relationship("SalesOrderLine", back_populates="reservations")


class UploadBatch(Base):
    """Carga de archivo con validación previa (IF §6.4, §8.1, §19).
    tipo: STOCK, BOM, OV, LIQUIDACION, PRODUCTOS, SALIDAS.
    estado: VALIDADO_CON_ERRORES / LISTO / CONFIRMADO / DESCARTADO."""
    __tablename__ = "upload_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20))
    archivo: Mapped[str] = mapped_column(String(250))
    hoja: Mapped[str] = mapped_column(String(80), default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    estado: Mapped[str] = mapped_column(String(30), default="LISTO")
    resumen: Mapped[dict] = mapped_column(JSON, default=dict)
    errores_generales: Mapped[list] = mapped_column(JSON, default=list)
    opciones: Mapped[dict] = mapped_column(JSON, default=dict)
    confirmado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    confirmado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    rows = relationship("UploadRow", back_populates="batch", order_by="UploadRow.fila",
                        cascade="all, delete-orphan")
    user = relationship("User", foreign_keys=[user_id])


class UploadRow(Base):
    __tablename__ = "upload_rows"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("upload_batches.id"))
    fila: Mapped[int] = mapped_column(Integer)
    datos: Mapped[dict] = mapped_column(JSON)
    errores: Mapped[list] = mapped_column(JSON, default=list)
    advertencias: Mapped[list] = mapped_column(JSON, default=list)
    excluida: Mapped[bool] = mapped_column(Boolean, default=False)
    motivo_exclusion: Mapped[str] = mapped_column(String(250), default="")
    # V30: fila incluida tal como viene (sin editarla) a pesar de sus observaciones: {motivo, user, ts}
    inclusion: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    editada: Mapped[bool] = mapped_column(Boolean, default=False)
    batch = relationship("UploadBatch", back_populates="rows")


class PhysicalCount(Base):
    """Conteo físico periódico (IF §6.3/§6.4; formato 'Inven. bobinas 1524.xlsx')."""
    __tablename__ = "physical_counts"
    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_code: Mapped[str] = mapped_column(ForeignKey("warehouses.code"))
    fecha: Mapped[date] = mapped_column(Date, default=date.today)
    estado: Mapped[str] = mapped_column(String(20), default="ABIERTO")  # ABIERTO / POR_VALIDAR / CERRADO
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    observacion: Mapped[str] = mapped_column(Text, default="")
    # V17: el conteo no actualiza el sistema ni SAP hasta que lo valida el Jefe de Logística {user, ts, comentario, ...}
    validacion: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V81: CONTEO (lista de productos) o AJUSTE (corrección puntual de un lote con su motivo; la valida igual el Jefe de
    # Logística, así la trazabilidad es la misma)
    tipo: Mapped[str] = mapped_column(String(10), default="CONTEO", server_default="CONTEO")
    motivo: Mapped[str] = mapped_column(Text, default="", server_default="")
    lines = relationship("PhysicalCountLine", back_populates="count", cascade="all, delete-orphan")
    warehouse = relationship("Warehouse")


class PhysicalCountLine(Base):
    __tablename__ = "physical_count_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    count_id: Mapped[int] = mapped_column(ForeignKey("physical_counts.id"))
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("stock_lots.id"), nullable=True)
    product_code: Mapped[str] = mapped_column(String(30))
    lote: Mapped[str] = mapped_column(String(60), default="")
    sap: Mapped[float] = mapped_column(Float, default=0)
    peso_unitario: Mapped[float | None] = mapped_column(Float, nullable=True)
    conteo: Mapped[float | None] = mapped_column(Float, nullable=True)
    fisico: Mapped[float | None] = mapped_column(Float, nullable=True)
    faltante: Mapped[float] = mapped_column(Float, default=0)
    sobrante: Mapped[float] = mapped_column(Float, default=0)
    comentario: Mapped[str] = mapped_column(String(250), default="")
    recuento: Mapped[float | None] = mapped_column(Float, nullable=True)  # V8 (A06): segundo conteo si supera la tolerancia
    count = relationship("PhysicalCount", back_populates="lines")


class SalesHistory(Base):
    """Historial de salidas/ventas para análisis de reposición (formato hoja 'Qy' de Rotación de inventario)."""
    __tablename__ = "sales_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_code: Mapped[str] = mapped_column(String(30), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    cantidad: Mapped[float] = mapped_column(Float)
    documento: Mapped[str] = mapped_column(String(40), default="")
    origen: Mapped[str] = mapped_column(String(30), default="CARGA")  # CARGA / DESPACHO / CONSUMO_PRODUCCION
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("upload_batches.id"), nullable=True)


# ---------------------------------------------------------------------------
# Órdenes de venta (IF §5, §6.3)
# ---------------------------------------------------------------------------
class SalesOrder(Base):
    __tablename__ = "sales_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(30), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    vendedor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    vendedor_nombre: Mapped[str] = mapped_column(String(120), default="")
    fecha_emision: Mapped[date] = mapped_column(Date, default=date.today)
    fecha_compromiso: Mapped[date] = mapped_column(Date)  # fecha comprometida de despacho
    # ronda UX 24-oct-2026: aviso de Logística de que la OV no llegará a tiempo {motivo, user, ts, nueva_fecha}
    aviso_atraso: Mapped[dict] = mapped_column(JSON, default=dict)
    # ronda 26-oct-2026: OV BLOQUEADA (no compromete stock) cuando ninguna opción cumple la fecha o se emitió con menos
    # de un día de anticipación. {tipo, estado, lineas, solicitud, decision, historial}
    bloqueo_ov: Mapped[dict] = mapped_column(JSON, default=dict)
    # V70: OV ingresada fuera del horario (después del corte): la aprueba el Jefe de Operaciones; si la desestima,
    # Comercial puede elevarla a Gerencia General {estado, motivo, historial: [{accion, user, ts, comentario}]}
    fuera_horario: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    urgente: Mapped[bool] = mapped_column(Boolean, default=False)
    direccion: Mapped[str] = mapped_column(String(250), default="")
    distrito: Mapped[str] = mapped_column(String(80), default="")
    provincia: Mapped[str] = mapped_column(String(80), default="")
    lugar_entrega: Mapped[str] = mapped_column(String(120), default="")  # almacén/punto de entrega del cliente
    # V17: ENTREGA (en la dirección que indique el cliente) o RECOJO (el cliente recoge en el almacén de la empresa)
    modalidad_entrega: Mapped[str] = mapped_column(String(10), default="ENTREGA", server_default="ENTREGA")
    site_id: Mapped[int | None] = mapped_column(ForeignKey("customer_sites.id"), nullable=True)
    hora_cita: Mapped[str] = mapped_column(String(20), default="")
    cita_confirmada: Mapped[bool] = mapped_column(Boolean, default=False)
    comentarios: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(24), default="REGISTRADA")
    estado_stock: Mapped[str] = mapped_column(String(20), default="SIN_EVALUAR")  # COMPLETA / INCOMPLETA / SIN_STOCK
    cobertura_unidades: Mapped[float] = mapped_column(Float, default=0)
    cobertura_lineas: Mapped[float] = mapped_column(Float, default=0)
    decision_parcial: Mapped[str] = mapped_column(String(20), default="")  # "" / PENDIENTE / APROBADA / RECHAZADA
    motivo_detencion: Mapped[str] = mapped_column(String(250), default="")
    origen: Mapped[str] = mapped_column(String(20), default="MODULO")  # MODULO / CARGA_SAP
    tipo_venta: Mapped[str] = mapped_column(String(40), default="")  # Orden de venta / Muestra comercial / PAE (SAP)
    forma_pago: Mapped[str] = mapped_column(String(60), default="")  # p.ej. "Crédito 30 días" (formato de OV)
    moneda: Mapped[str] = mapped_column(String(10), default="SOLES")
    retenida_precio: Mapped[bool] = mapped_column(Boolean, default=False)  # detenida por precio bajo el mínimo
    precio_observado: Mapped[list] = mapped_column(JSON, default=list)  # líneas observadas en la última validación
    aprobacion_precio: Mapped[dict] = mapped_column(JSON, default=dict)  # confirmación del Coord./Jefe Comercial
    version: Mapped[int] = mapped_column(Integer, default=1)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    creado_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    # V243: fecha y hora en que Comercial creó la OV en SAP (DocDate + DocTime); vacío si no se pudo leer
    sap_creado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    evaluado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    prep_inicio: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    prep_fin: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    salida_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    entrega_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    corte: Mapped[str] = mapped_column(String(20), default="")
    alerta80_emitida: Mapped[bool] = mapped_column(Boolean, default=False)
    # Despacho parcial (decisión Q3, 11-oct-2026): aprobación de Gerencia de Operaciones y Jefatura de Logística;
    # el saldo no despachado se reprograma en una OV de saldo.
    parcial_aprobaciones: Mapped[dict] = mapped_column(JSON, default=dict)
    fecha_saldo: Mapped[date | None] = mapped_column(Date, nullable=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    completa_notificada: Mapped[bool] = mapped_column(Boolean, default=False)
    plan_picking_validado: Mapped[bool] = mapped_column(Boolean, default=False)
    # obs. demo v0.7: OV registrada con fecha pasada u hora transcurrida (no reserva stock) {motivo, user, ts, ...}
    regularizacion: Mapped[dict] = mapped_column(JSON, default=dict)
    # V10 (28-oct-2026): la OV registrada en el módulo se crea en SAP (Orders). sap_envio: {estado, hash, error, ts,
    # intentos, cancelada}; sap_docnum es el número que SAP le asigna (las cargas de SAP la reconocen por él).
    sap_docnum: Mapped[str] = mapped_column(String(20), default="", server_default="", index=True)
    sap_docentry: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sap_envio: Mapped[dict] = mapped_column(JSON, default=dict)
    # V12: pre-guía generada al terminar el picking; la valida Distribución y se registra como guía en SAP
    preguia: Mapped[dict] = mapped_column(JSON, default=dict)
    # V29: clase del documento de SAP: VENTA (orden de venta) o SERVICIO (orden de servicio), según la serie
    clase: Mapped[str] = mapped_column(String(10), default="VENTA", server_default="VENTA", index=True)
    customer = relationship("Customer")
    # canal / grupo de precios elegido al registrar (el mínimo varía por canal; observaciones al demo v0.6)
    canal_precio: Mapped[str] = mapped_column(String(60), default="")
    # Ronda 23-oct-2026: orden de compra del cliente (obligatoria en las OV del módulo; sin ella queda en BORRADOR) y
    # compromiso de Operaciones (CUMPLE / NO_CUMPLE) dentro del plazo configurado
    oc_archivo: Mapped[str] = mapped_column(String(250), default="")
    oc_numero: Mapped[str] = mapped_column(String(60), default="")
    compromiso: Mapped[dict] = mapped_column(JSON, default=dict)
    cancelacion_motivo: Mapped[str] = mapped_column(Text, default="")
    # V64: total de la orden de compra del cliente (para contrastar con el total de la OV), cierre o cancelación con
    # causal {tipo CERRADA/CANCELADA, causal, comentario, user, ts, venta_perdida} y apoyo en la entrega
    oc_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    cierre: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    requiere_auxiliar: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    requiere_estiba: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # V66: pedido grande que entra a última hora: Almacén lo valida antes de prepararlo {estado, motivo, user, ts, ...}
    validacion_almacen: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    lines = relationship("SalesOrderLine", back_populates="order", cascade="all, delete-orphan",
                         order_by="SalesOrderLine.id")
    parent = relationship("SalesOrder", remote_side="SalesOrder.id")
    # V20: ejecutivo comercial de la OV (varias pantallas usaban o.vendedor y fallaban con error 500)
    vendedor = relationship("User", foreign_keys=[vendedor_id], viewonly=True)


class SalesOrderLine(Base):
    __tablename__ = "sales_order_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"))
    cantidad: Mapped[float] = mapped_column(Float)
    precio_unitario: Mapped[float] = mapped_column(Float, default=0)
    precio_minimo: Mapped[float | None] = mapped_column(Float, nullable=True)  # precio mínimo de lista del canal (Q11)
    precio_origen: Mapped[str] = mapped_column(String(160), default="")  # resultado de la validación contra la lista
    descuento: Mapped[float] = mapped_column(Float, default=0)  # descuento de la línea (S/), formato de OV
    tax_code: Mapped[str] = mapped_column(String(10), default="")  # código de impuesto SAP (EXO / IGV)
    um_venta: Mapped[str] = mapped_column(String(10), default="")  # unidad de venta: UND / KG / SACO (granel)
    cantidad_venta: Mapped[float | None] = mapped_column(Float, nullable=True)  # cantidad en la unidad de venta (sacos)
    preparado: Mapped[float] = mapped_column(Float, default=0)
    despachado: Mapped[float] = mapped_column(Float, default=0)
    entregado: Mapped[float] = mapped_column(Float, default=0)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    order = relationship("SalesOrder", back_populates="lines")
    product = relationship("Product")
    reservations = relationship("Reservation", back_populates="line")


class PickingTask(Base):
    """Programación del picking de una OV en un almacén (observaciones al demo v0.6): el sistema la preprograma, el
    Líder Operativo o el Coordinador la asigna a una persona o grupo y la modifica; el auxiliar la ejecuta con fotos."""
    __tablename__ = "picking_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    warehouse_code: Mapped[str] = mapped_column(String(20))
    fecha: Mapped[date] = mapped_column(Date)
    asignados: Mapped[list] = mapped_column(JSON, default=list)  # ids de usuario (persona o grupo)
    # V17: del grupo, quién(es) reporta(n) en el sistema (vacío = cualquiera del grupo); lo elige el líder o el supervisor
    reportantes: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    asignado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    estado: Mapped[str] = mapped_column(String(15), default="PROGRAMADO")  # PROGRAMADO / EN_PROCESO / LISTO
    inicio_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fin_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    foto_inicio: Mapped[str] = mapped_column(String(200), default="")
    foto_listo: Mapped[str] = mapped_column(String(200), default="")
    observacion: Mapped[str] = mapped_column(Text, default="")
    verificador: Mapped[str] = mapped_column(String(120), default="")  # verificador del pedido (formato)
    # obs. demo v0.7: cambios de lote durante el picking [{ts, user, lote_anterior, lote_nuevo, cantidad, motivo, ...}]
    cambios_lote: Mapped[list] = mapped_column(JSON, default=list)
    # V157: validación final del picking {estado: COINCIDE|POR_VALIDAR|OBSERVADO|VALIDADO|REPROGRAMADO, diferencias, ...}
    validacion_final: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V195: correcciones de lo ya picado que pide el auxiliar [{id, record_id, lote, cantidad, fp, fv, motivo, estado,
    # user, ts, resuelto_por, resuelto_ts, comentario}]
    solicitudes: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    order = relationship("SalesOrder")


class PickingRecord(Base):
    """Lo que llena a mano el auxiliar en el formato 'Seguimiento de control de despacho de producto terminado':
    cantidad despachada, lote, fecha de producción y fecha de vencimiento (por línea y lote)."""
    __tablename__ = "picking_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    line_id: Mapped[int] = mapped_column(ForeignKey("sales_order_lines.id"))
    task_id: Mapped[int | None] = mapped_column(ForeignKey("picking_tasks.id"), nullable=True)
    lote: Mapped[str] = mapped_column(String(60))
    cantidad: Mapped[float] = mapped_column(Float)
    bultos: Mapped[float | None] = mapped_column(Float, nullable=True)  # cajas / bultos (dato escrito a mano en el formato)
    fecha_produccion: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_venc: Mapped[date | None] = mapped_column(Date, nullable=True)
    comentario: Mapped[str] = mapped_column(String(250), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    line = relationship("SalesOrderLine")
    user = relationship("User")


class OVChangeRequest(Base):
    """Modificación de OV por Asistente de Ventas que requiere autorización (IF §5)."""
    __tablename__ = "ov_change_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    solicitado_por: Mapped[int] = mapped_column(ForeignKey("users.id"))
    payload: Mapped[dict] = mapped_column(JSON)
    motivo: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")
    resuelto_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resuelto_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    order = relationship("SalesOrder")


class OVDecision(Base):
    """Decisiones humanas ante faltantes (IF §4.5, §5, §6.3): despacho parcial, renegociación de fecha,
    cambio de producto, uso de almacén alternativo."""
    __tablename__ = "ov_decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    tipo: Mapped[str] = mapped_column(String(30))
    estado: Mapped[str] = mapped_column(String(30), default="REGISTRADA")
    detalle: Mapped[dict] = mapped_column(JSON, default=dict)
    comentario: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


# ---------------------------------------------------------------------------
# Traslados (IF §6.2, §13)
# ---------------------------------------------------------------------------
class Transfer(Base):
    __tablename__ = "transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    origen_lot_id: Mapped[int] = mapped_column(ForeignKey("stock_lots.id"))
    destino_code: Mapped[str] = mapped_column(ForeignKey("warehouses.code"))
    cantidad: Mapped[float] = mapped_column(Float)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    estado: Mapped[str] = mapped_column(String(30), default="SOLICITADO")
    # SOLICITADO / AUTORIZADO / RECHAZADO / EN_TRANSITO / RECIBIDO / RECIBIDO_CON_DIFERENCIA
    solicitado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    autorizado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    autorizado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    salida_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    salida_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    recibido_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    recibido_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cantidad_recibida: Mapped[float | None] = mapped_column(Float, nullable=True)
    diferencia: Mapped[float] = mapped_column(Float, default=0)
    observacion: Mapped[str] = mapped_column(Text, default="")
    llegada_estimada: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # alerta a Calidad y Almacén
    # V66: el traslado recibido se registra en SAP (StockTransfers) {estado, docentry, docnum, error, ts}
    sap: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    lot = relationship("StockLot")
    order = relationship("SalesOrder")


# ---------------------------------------------------------------------------
# Producción, BOM, liquidación (IF §8)
# ---------------------------------------------------------------------------
class BOMVersion(Base):
    __tablename__ = "bom_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    archivo: Mapped[str] = mapped_column(String(250))
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("upload_batches.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    # ¿El Excel ya incorpora pérdidas? SI / NO / NO_VERIFICADO (IF §8.1, §20)
    incluye_merma: Mapped[str] = mapped_column(String(15), default="NO_VERIFICADO")
    cambios: Mapped[dict] = mapped_column(JSON, default=dict)
    lines = relationship("BOMLine", back_populates="version_obj", cascade="all, delete-orphan")


class BOMLine(Base):
    """Fila del Excel 'LISTA DE MATERIALES 2026.xlsx' (Hoja1)."""
    __tablename__ = "bom_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("bom_versions.id"))
    padre: Mapped[str] = mapped_column(String(30), index=True)
    padre_desc: Mapped[str] = mapped_column(String(200))
    tipo_bom: Mapped[str] = mapped_column(String(5), default="P")
    cantidad_bom: Mapped[float] = mapped_column(Float, default=1)
    almacen_pt: Mapped[str] = mapped_column(String(20), default="")
    orden: Mapped[int | None] = mapped_column(Integer, nullable=True)
    componente: Mapped[str] = mapped_column(String(30))
    componente_desc: Mapped[str] = mapped_column(String(200))
    cantidad: Mapped[float] = mapped_column(Float)
    almacen_comp: Mapped[str] = mapped_column(String(20), default="")
    um: Mapped[str] = mapped_column(String(20), default="")
    metodo_emision: Mapped[str] = mapped_column(String(5), default="")
    version_obj = relationship("BOMVersion", back_populates="lines")


class ProductionLine(Base):
    """Líneas de producción (formatos PDF: Envasado R1-R2-R3, Truer, Cimbria, Selección manual)."""
    __tablename__ = "production_lines"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    capacidad_kg_dia: Mapped[float | None] = mapped_column(Float, nullable=True)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    fuente: Mapped[str] = mapped_column(Text, default="")
    # V88: tipo de proceso (ENVASADO / SELECCION) y tipos de producto que la línea puede generar ([] = cualquiera);
    # R1, R2, R3 y envasado manual solo generan PT y MQ (indicación de Producción del 01-dic-2026)
    tipo: Mapped[str] = mapped_column(String(15), default="", server_default="")
    tipos_producto: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    nombres_excel: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # cómo se escribe en el Excel
    orden: Mapped[int] = mapped_column(Integer, default=50, server_default="50")


class ProductionRequest(Base):
    """Solicitud preliminar de producción (IF §8.2)."""
    __tablename__ = "production_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)  # V17: cliente relacionado
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"))
    cantidad: Mapped[float] = mapped_column(Float)
    fecha_requerida: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), default="BORRADOR")
    # BORRADOR / ENVIADA / VALIDADA / RECHAZADA / PROGRAMADA / EN_PROCESO / FINALIZADA / LIQUIDADA
    origen: Mapped[str] = mapped_column(String(20), default="OV")  # OV / REEMPAQUE / MANUAL
    repack_id: Mapped[int | None] = mapped_column(ForeignKey("repack_requests.id"), nullable=True)
    analisis: Mapped[dict] = mapped_column(JSON, default=dict)
    bom_version_id: Mapped[int | None] = mapped_column(ForeignKey("bom_versions.id"), nullable=True)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    enviado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    validado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    validacion: Mapped[dict] = mapped_column(JSON, default=dict)  # lista, disponibilidad real, capacidad, plazo
    line_code: Mapped[str | None] = mapped_column(ForeignKey("production_lines.code"), nullable=True)
    fecha_programada: Mapped[date | None] = mapped_column(Date, nullable=True)
    inicio_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fin_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    observacion: Mapped[str] = mapped_column(Text, default="")
    bom_revision: Mapped[dict] = mapped_column(JSON, default=dict)  # Producción confirma u observa la lista de materiales
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    product = relationship("Product")
    customer = relationship("Customer")
    order = relationship("SalesOrder")
    line = relationship("ProductionLine")


class Liquidation(Base):
    """Liquidación de producción (IF §8.3). Formato SAP: hoja 'Dat.Prod' de 'Recep. pt.xlsx'."""
    __tablename__ = "liquidations"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero_documento: Mapped[str] = mapped_column(String(30), index=True)
    request_id: Mapped[int | None] = mapped_column(ForeignKey("production_requests.id"), nullable=True)
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"))
    almacen: Mapped[str] = mapped_column(String(60), default="")
    warehouse_code: Mapped[str | None] = mapped_column(ForeignKey("warehouses.code"), nullable=True)
    fecha: Mapped[date] = mapped_column(Date, default=date.today)
    cantidad_planificada: Mapped[float] = mapped_column(Float, default=0)
    cantidad_completada: Mapped[float] = mapped_column(Float, default=0)
    lote: Mapped[str] = mapped_column(String(60))
    fecha_fab: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_venc: Mapped[date | None] = mapped_column(Date, nullable=True)
    valorizado: Mapped[float | None] = mapped_column(Float, nullable=True)
    realizado_por: Mapped[str] = mapped_column(String(120), default="")
    origen: Mapped[str] = mapped_column(String(10), default="MANUAL")  # MANUAL / EXCEL / SAP
    merma_mp_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    merma_insumos: Mapped[dict] = mapped_column(JSON, default=dict)  # {codigo: cantidad}
    merma_granel_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Ronda 23-oct-2026: horas y operarios (SAP los exige), kg de MP para el balance de masa y bloqueo
    horas: Mapped[float | None] = mapped_column(Float, nullable=True)
    operarios: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mp_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    bloqueo: Mapped[dict] = mapped_column(JSON, default=dict)  # {motivos: [...], ts, resuelto_ts}
    estado: Mapped[str] = mapped_column(String(25), default="REGISTRADA")
    # REGISTRADA / RECIBIDA_COMPLETA / RECIBIDA_FALTANTE / RECIBIDA_SOBRANTE
    cantidad_recibida: Mapped[float | None] = mapped_column(Float, nullable=True)
    diferencia: Mapped[float | None] = mapped_column(Float, nullable=True)
    presentacion_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    recibido_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    recibido_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    observacion: Mapped[str] = mapped_column(Text, default="")
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("stock_lots.id"), nullable=True)
    sap: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # V76: {docnum, docentry, ts, user} o {error}
    parcial: Mapped[bool] = mapped_column(Boolean, default=False)  # liquidación parcial de la solicitud (ronda UX)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    product = relationship("Product")
    request = relationship("ProductionRequest")
    # Clave documento+lote: los archivos reales traen documentos con más de un lote (pendiente de validar con SAP)
    __table_args__ = (UniqueConstraint("numero_documento", "lote", name="uq_liq_doc_lote"),)


# ---------------------------------------------------------------------------
# Reempaque (IF §9)
# ---------------------------------------------------------------------------
class RepackRequest(Base):
    __tablename__ = "repack_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30))  # ACTUALIZACION_FECHA / CAMBIO_PRESENTACION / CONVERSION_CALIDAD
    lot_id: Mapped[int] = mapped_column(ForeignKey("stock_lots.id"))
    cantidad: Mapped[float] = mapped_column(Float)
    producto_destino: Mapped[str | None] = mapped_column(ForeignKey("products.code"), nullable=True)
    cantidad_destino: Mapped[float | None] = mapped_column(Float, nullable=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    motivo: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(20), default="SOLICITADA")
    # PRE_SOLICITUD / DESESTIMADA / SOLICITADA / APROBADA / DESAPROBADA / EN_EJECUCION / EJECUTADA
    solicitado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    evaluado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    evaluado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resultado_calidad: Mapped[str] = mapped_column(Text, default="")
    ejecutado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ejecucion_inicio: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ejecucion_fin: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lote_resultante: Mapped[str] = mapped_column(String(60), default="")
    nueva_fecha_fab: Mapped[date | None] = mapped_column(Date, nullable=True)
    nueva_fecha_venc: Mapped[date | None] = mapped_column(Date, nullable=True)
    lot_resultante_id: Mapped[int | None] = mapped_column(ForeignKey("stock_lots.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    lot = relationship("StockLot", foreign_keys=[lot_id])
    order = relationship("SalesOrder")


# ---------------------------------------------------------------------------
# Calidad (IF §9.3, §9.4 y formatos REG-*)
# ---------------------------------------------------------------------------
class QualityRecord(Base):
    """Registro de Calidad genérico por formato:
    MUESTREO (REG-CAL-002 / CP-FOR-CAL-10), RECEPCION_MP (REG-HACCP-CAL-002), FUMIGACION (REG-BPM-CAL-005),
    NO_CONFORME (REG-BPM-CAL-013), QUEJA (REG-HACCP-CAL-003), NC_ACCION (REG-HACCP-CAL-006),
    CONTROL_PESOS (REG-CAL-003), CONTROL_GRANOS (REG-CAL-014), RECEPCION_IMPORTADO (REG-CAL-005),
    VEHICULO (REG-BPM-CAL-011), DISENO_BOBINA, PROCESO."""
    __tablename__ = "quality_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    formato: Mapped[str] = mapped_column(String(30), index=True)
    codigo_formato: Mapped[str] = mapped_column(String(80), default="")
    fecha: Mapped[date] = mapped_column(Date, default=date.today)
    product_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    lote: Mapped[str] = mapped_column(String(60), default="")
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("stock_lots.id"), nullable=True)
    referencia_tipo: Mapped[str] = mapped_column(String(30), default="")  # COMPRA / IMPORTACION / REEMPAQUE / OV / RUTA
    referencia_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    datos: Mapped[dict] = mapped_column(JSON, default=dict)
    resultado: Mapped[str] = mapped_column(String(20), default="")  # CONFORME / NO_CONFORME / APROBADO / DESAPROBADO
    observaciones: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(20), default="REGISTRADO")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    adjuntos: Mapped[list] = mapped_column(JSON, default=list)  # V13: fotos y archivos (uno o varios, opcional)
    user = relationship("User")


class Certificate(Base):
    """Certificado de calidad autogenerado (IF §9.4; modelos N°CP2026-PT3756 / MP276 / CA0764)."""
    __tablename__ = "certificates"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(40), unique=True)
    serie: Mapped[str] = mapped_column(String(10))
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("stock_lots.id"), nullable=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    product_code: Mapped[str] = mapped_column(String(30))
    datos: Mapped[dict] = mapped_column(JSON, default=dict)
    estado: Mapped[str] = mapped_column(String(20), default="BORRADOR")  # BORRADOR / APROBADO / ANULADO
    generado_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    revisado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cambios: Mapped[list] = mapped_column(JSON, default=list)


# ---------------------------------------------------------------------------
# Compras e importaciones (IF §7, §10, §11)
# ---------------------------------------------------------------------------
class PurchaseRequest(Base):
    __tablename__ = "purchase_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"))
    cantidad: Mapped[float] = mapped_column(Float)
    fecha_necesidad: Mapped[date | None] = mapped_column(Date, nullable=True)
    origen: Mapped[str] = mapped_column(String(20), default="ALMACEN")  # ALMACEN / REPOSICION / OV
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    analisis: Mapped[dict] = mapped_column(JSON, default=dict)
    estado: Mapped[str] = mapped_column(String(30), default="BORRADOR")
    # BORRADOR / PENDIENTE_LOGISTICA / SOLICITADA / EN_COTIZACION / MUESTRA_EN_CALIDAD / MUESTRA_RECHAZADA / PENDIENTE_APROBACION /
    # ORDEN_GENERADA / RECIBIDA / RECIBIDA_CON_DIFERENCIAS / RECIBIDA_BAJO_OBSERVACION / CERRADA / ANULADA
    requiere_muestra: Mapped[bool] = mapped_column(Boolean, default=False)
    resultado_muestra: Mapped[str] = mapped_column(String(20), default="")
    mayor_volumen: Mapped[bool] = mapped_column(Boolean, default=False)
    aprobado_gerencia_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    aprobado_logistica_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # Q14
    proveedor: Mapped[str] = mapped_column(String(160), default="")
    cotizacion: Mapped[str] = mapped_column(Text, default="")
    precio: Mapped[float | None] = mapped_column(Float, nullable=True)
    numero_oc: Mapped[str] = mapped_column(String(40), default="")
    fecha_prevista: Mapped[date | None] = mapped_column(Date, nullable=True)
    warehouse_code: Mapped[str | None] = mapped_column(ForeignKey("warehouses.code"), nullable=True)
    cantidad_recibida: Mapped[float | None] = mapped_column(Float, nullable=True)
    diferencias: Mapped[str] = mapped_column(Text, default="")
    autorizacion_observacion_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    observaciones_recepcion: Mapped[str] = mapped_column(Text, default="")
    lote_recibido: Mapped[str] = mapped_column(String(60), default="")
    # obs. demo v0.7: presolicitud agrupada (mismo producto y fecha) con sus OV de origen [{order_id, numero, cantidad}],
    # motivo detallado (quiebre de stock, pedidos similares) y cotizaciones [{proveedor, precio, plazo, archivo, ...}]
    ordenes: Mapped[list] = mapped_column(JSON, default=list)
    motivo: Mapped[str] = mapped_column(Text, default="")
    cotizaciones: Mapped[list] = mapped_column(JSON, default=list)
    # V24: compras nacionales: para una OV, un cliente o sin ninguno (stock de seguridad, reposición u otro motivo)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    motivo_tipo: Mapped[str] = mapped_column(String(20), default="", server_default="")  # STOCK_SEGURIDAD / REPOSICION / OTRO
    centro_costo: Mapped[str] = mapped_column(String(20), default="", server_default="")  # V24: opcional
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    product = relationship("Product")
    order = relationship("SalesOrder")


class DateChange(Base):
    """Historial de cambios de fecha prevista (compras nacionales e importaciones)."""
    __tablename__ = "date_changes"
    id: Mapped[int] = mapped_column(primary_key=True)
    entidad: Mapped[str] = mapped_column(String(20))  # COMPRA / IMPORTACION / FASE
    entidad_id: Mapped[int] = mapped_column(Integer)
    anterior: Mapped[date | None] = mapped_column(Date, nullable=True)
    nueva: Mapped[date | None] = mapped_column(Date, nullable=True)
    motivo: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ImportPhaseTemplate(Base):
    """Fases configurables de importación (IF §11, §16). Las fases concretas están pendientes de definición."""
    __tablename__ = "import_phase_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    orden: Mapped[int] = mapped_column(Integer)
    nombre: Mapped[str] = mapped_column(String(80))
    dias_desde_inicio: Mapped[int] = mapped_column(Integer, default=0)
    recordatorio_dias: Mapped[int] = mapped_column(Integer, default=0)
    responsable_rol: Mapped[str] = mapped_column(String(40), default="IMPORTACIONES")
    estado_def: Mapped[str] = mapped_column(String(12), default="DEMO")


class ImportShipment(Base):
    __tablename__ = "import_shipments"
    id: Mapped[int] = mapped_column(primary_key=True)
    referencia: Mapped[str] = mapped_column(String(60), unique=True)
    proveedor: Mapped[str] = mapped_column(String(160))
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"))
    cantidad: Mapped[float] = mapped_column(Float)
    fecha_llegada_estimada: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado: Mapped[str] = mapped_column(String(30), default="EN_CURSO")  # EN_CURSO / RECIBIDA / RECIBIDA_CON_DIFERENCIAS / CERRADA
    warehouse_code: Mapped[str | None] = mapped_column(ForeignKey("warehouses.code"), nullable=True)
    cantidad_recibida: Mapped[float | None] = mapped_column(Float, nullable=True)
    lote_recibido: Mapped[str] = mapped_column(String(60), default="")
    diferencias: Mapped[str] = mapped_column(Text, default="")
    # cotización / valor de la mercadería (para el costo puesto en almacén y el análisis de impacto en precios)
    valor_mercaderia: Mapped[float | None] = mapped_column(Float, nullable=True)
    moneda_mercaderia: Mapped[str] = mapped_column(String(5), default="USD")
    tipo_cambio_mercaderia: Mapped[float | None] = mapped_column(Float, nullable=True)
    contenedor: Mapped[str] = mapped_column(String(40), default="")  # número de contenedor
    tipo_contenedor: Mapped[str] = mapped_column(String(20), default="")  # 20' / 40' / 40' HC / carga suelta
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    product = relationship("Product")
    costs = relationship("ImportCost", order_by="ImportCost.id", cascade="all, delete-orphan")
    phases = relationship("ImportPhase", back_populates="shipment", order_by="ImportPhase.orden",
                          cascade="all, delete-orphan")


class ImportCost(Base):
    """Costos asociados a la importación (flete, seguro, aduana, almacenaje, transporte local, otros)."""
    __tablename__ = "import_costs"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("import_shipments.id"))
    concepto: Mapped[str] = mapped_column(String(60))
    monto: Mapped[float] = mapped_column(Float)
    moneda: Mapped[str] = mapped_column(String(5), default="USD")
    tipo_cambio: Mapped[float | None] = mapped_column(Float, nullable=True)
    documento: Mapped[str] = mapped_column(String(80), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ImportPhase(Base):
    __tablename__ = "import_phases"
    id: Mapped[int] = mapped_column(primary_key=True)
    shipment_id: Mapped[int] = mapped_column(ForeignKey("import_shipments.id"))
    orden: Mapped[int] = mapped_column(Integer)
    nombre: Mapped[str] = mapped_column(String(80))
    fecha_prevista: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_real: Mapped[date | None] = mapped_column(Date, nullable=True)
    recordatorio_dias: Mapped[int] = mapped_column(Integer, default=0)
    responsable_rol: Mapped[str] = mapped_column(String(40), default="IMPORTACIONES")
    shipment = relationship("ImportShipment", back_populates="phases")


# ---------------------------------------------------------------------------
# Distribución y despacho (IF §12)
# ---------------------------------------------------------------------------
class Vehicle(Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = mapped_column(primary_key=True)
    placa: Mapped[str] = mapped_column(String(20), unique=True)
    descripcion: Mapped[str] = mapped_column(String(80), default="")
    propio: Mapped[bool] = mapped_column(Boolean, default=True)
    capacidad_kg: Mapped[float] = mapped_column(Float)
    volumen_m3: Mapped[float | None] = mapped_column(Float, nullable=True)
    disponible: Mapped[bool] = mapped_column(Boolean, default=True)
    baja: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # V94: eliminado (con historial)
    conductor_habitual_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    observacion: Mapped[str] = mapped_column(String(250), default="")
    km_actual: Mapped[float | None] = mapped_column(Float, nullable=True)  # último kilometraje registrado
    # V7: enlace de seguimiento compartido por GEOSATELITAL para esta unidad (sin API: se muestra embebido o en ventana)
    geosat_link: Mapped[str] = mapped_column(String(500), default="", server_default="")
    geosat_link_vence: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # V8: el enlace dura 15 min a 24 h
    # V8: datos de la unidad como figuran en GEOSATELITAL (Nombre, Flota, Marca, Modelo, Año, Tipo, Odómetro)
    nombre_geosat: Mapped[str] = mapped_column(String(60), default="", server_default="")
    flota: Mapped[str] = mapped_column(String(60), default="", server_default="")
    marca: Mapped[str] = mapped_column(String(60), default="", server_default="")
    modelo: Mapped[str] = mapped_column(String(60), default="", server_default="")
    anio: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tipo_unidad: Mapped[str] = mapped_column(String(30), default="", server_default="")
    # V22: capacidad_kg = peso permitido (tarjeta); capacidad_real_kg = lo que físicamente puede cargar;
    # carga_habitual_kg = lo que suele cargar (referencia para el análisis de sobrecarga)
    capacidad_real_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    carga_habitual_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    imagen_checklist: Mapped[str] = mapped_column(String(20), default="", server_default="")


class Driver(Base):
    __tablename__ = "drivers"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    licencia: Mapped[str] = mapped_column(String(30), default="")
    externo: Mapped[bool] = mapped_column(Boolean, default=False)
    disponible: Mapped[bool] = mapped_column(Boolean, default=True)
    baja: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")  # V94: eliminado (con historial)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    documento: Mapped[str] = mapped_column(String(20), default="", server_default="")
    telefono: Mapped[str] = mapped_column(String(30), default="", server_default="")
    foto_dni: Mapped[str] = mapped_column(String(250), default="", server_default="")  # V86: chofer externo (tercero)
    empresa: Mapped[str] = mapped_column(String(160), default="", server_default="")  # V86: transportista del externo


class Route(Base):
    __tablename__ = "routes"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    # V111: n.° de viaje de la unidad en el día (1er, 2do…): cada viaje es una ruta propia, con su carga y su salida.
    # Vacío = 1er viaje
    viaje: Mapped[int | None] = mapped_column(Integer, nullable=True)

    @property
    def texto_viaje(self):
        """V111: «2do viaje» si la ruta es uno de los viajes de la unidad ese día; vacío si es su única salida."""
        if not self.viaje:
            return ""
        return {1: "1er", 2: "2do", 3: "3er", 4: "4to", 5: "5to"}.get(self.viaje, f"{self.viaje}°") + " viaje"
    requiere_externo: Mapped[bool] = mapped_column(Boolean, default=False)
    zona: Mapped[str] = mapped_column(String(120), default="")
    estado: Mapped[str] = mapped_column(String(20), default="PROPUESTA")
    # PROPUESTA / CONFIRMADA / EN_RUTA / CERRADA / ANULADA
    peso_total: Mapped[float] = mapped_column(Float, default=0)
    advertencias: Mapped[list] = mapped_column(JSON, default=list)
    checklist: Mapped[dict] = mapped_column(JSON, default=dict)  # verificación de salida
    # Etapa de carga (TO-BE): fotos, validación del auxiliar, autorización de Seguridad, retorno
    fotos: Mapped[dict] = mapped_column(JSON, default=dict)  # {etapa: [{archivo, user, ts, nota}]}
    carga: Mapped[dict] = mapped_column(JSON, default=dict)  # validación de productos vs pre-guía
    carga_validada: Mapped[bool] = mapped_column(Boolean, default=False)
    # V7: el chofer valida primero la carga (cantidad, lote, presentación, producto); luego el auxiliar acompañante
    carga_chofer: Mapped[dict] = mapped_column(JSON, default=dict)
    auxiliar_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    autorizacion_seguridad: Mapped[dict] = mapped_column(JSON, default=dict)  # revisión de documentos por Seguridad
    aprobacion_discrepancia: Mapped[dict] = mapped_column(JSON, default=dict)  # Q8: salida aprobada por Logística
    vistos_buenos: Mapped[dict] = mapped_column(JSON, default=dict)  # Q16: {rol: {user, ts}} Seguridad, Auxiliar, Líder
    retorno_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Transporte externo asignado por el sistema: lo valida el Coordinador de Distribución (13-oct)
    externo_validacion: Mapped[dict] = mapped_column(JSON, default=dict)
    distancia_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    tiempo_estimado_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    trafico: Mapped[dict] = mapped_column(JSON, default=dict)  # última consulta de tráfico (si hay servicio configurado)
    guia_numero: Mapped[str] = mapped_column(String(40), default="")
    seguridad: Mapped[dict] = mapped_column(JSON, default=dict)  # validación carga vs guía
    salida_confirmada_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    salida_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cierre_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    # Observaciones al demo v0.6: salida programada, kilometraje y costos de transporte externo y estiba
    hora_salida_prog: Mapped[str] = mapped_column(String(5), default="")
    km_salida: Mapped[float | None] = mapped_column(Float, nullable=True)
    km_retorno: Mapped[float | None] = mapped_column(Float, nullable=True)
    costo_transporte: Mapped[float | None] = mapped_column(Float, nullable=True)  # S/ transporte externo
    costo_estiba: Mapped[float | None] = mapped_column(Float, nullable=True)  # S/ estiba
    # obs. demo v0.7: horas que registra Seguridad {inicio_despacho|partida|retorno: {hora, user, ts}}
    horas_seguridad: Mapped[dict] = mapped_column(JSON, default=dict)
    # V22: ruta registrada a mano, varios auxiliares, transporte por otro trabajador, peso real y pernocte
    manual: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    auxiliares: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [user_id]
    transportista: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # {tipo, nombre, area, placa, vehiculo, motivo, user_id}
    peso_real_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    pernocte: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{fotos, nota, user, ts}]
    cambios: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{campo, de, a, motivo, user, ts}]
    # V25: carga sin OV escrita a mano (p. ej. traslado no registrado, materiales) [{descripcion, destino, peso_kg}]
    carga_libre: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # V99: clientes cancelados de la ruta [{tipo: OV/LIBRE, cliente, ov, destino, kg, orden, motivo, user, ts}]
    cancelados: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # V70: aviso del chofer (unidad lista para cargar) y respuesta de Almacén {lista: {...}, respuesta: {...}}
    aviso_carga: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V73: gastos y avisos del trayecto (parqueo sin comprobante, peaje, combustible) [{tipo, monto, lugar, ...}]
    gastos: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    vehicle = relationship("Vehicle")
    driver = relationship("Driver")
    stops = relationship("RouteStop", back_populates="route", order_by="RouteStop.orden",
                         cascade="all, delete-orphan")
    auxiliar = relationship("User", foreign_keys=[auxiliar_id])

class RouteStop(Base):
    __tablename__ = "route_stops"
    id: Mapped[int] = mapped_column(primary_key=True)
    route_id: Mapped[int] = mapped_column(ForeignKey("routes.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"))
    orden: Mapped[int] = mapped_column(Integer, default=1)
    # V109: número de viaje de la unidad (1er, 2do, 3er…; entre viajes vuelve a la base). Vacío = 1er viaje
    viaje: Mapped[int | None] = mapped_column(Integer, nullable=True)
    peso_kg: Mapped[float] = mapped_column(Float, default=0)
    estado: Mapped[str] = mapped_column(String(20), default="PENDIENTE")
    # PENDIENTE / EN_CAMINO / LLEGADA / ENTREGADO / ENTREGA_PARCIAL / RECHAZADO / DEVUELTO / NO_ENTREGADO
    llegada_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    entrega_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    foto_path: Mapped[str] = mapped_column(String(250), default="")
    guia_firmada_path: Mapped[str] = mapped_column(String(250), default="")
    # Documentos del pedido (TO-BE: guía en SAP o en el sistema, factura, certificados)
    guia_numero: Mapped[str] = mapped_column(String(40), default="")
    guia_origen: Mapped[str] = mapped_column(String(10), default="")  # SAP / SISTEMA
    guia_path: Mapped[str] = mapped_column(String(250), default="")
    factura_numero: Mapped[str] = mapped_column(String(40), default="")
    factura_path: Mapped[str] = mapped_column(String(250), default="")
    factura_con_modificaciones: Mapped[bool] = mapped_column(Boolean, default=False)
    factura_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # obs. demo v0.7: la guía la aprueba el Coordinador o el Asistente de Distribución {user, rol, ts, comentario}
    guia_aprobada: Mapped[dict] = mapped_column(JSON, default=dict)
    observacion: Mapped[str] = mapped_column(Text, default="")
    # ronda UX 24-oct-2026: conformidad digital registrada por el chofer
    guia_estado: Mapped[str] = mapped_column(String(20), default="")  # estado reportado de la guía de remisión
    guia_estado_hist: Mapped[list] = mapped_column(JSON, default=list)  # [{estado, nota, user, ts}]
    receptor_nombre: Mapped[str] = mapped_column(String(120), default="")
    receptor_dni: Mapped[str] = mapped_column(String(15), default="")
    # V8 (D05): tipo de documento de quien recibe (DNI / CE / PASAPORTE / SIN_DOCUMENTO); sin documento: foto y motivo
    receptor_tipo_doc: Mapped[str] = mapped_column(String(12), default="DNI", server_default="DNI")
    # V70: cómo recibió el cliente {resultado: CONFORME / INCONFORME, novedades: [{tipo, producto, despachado, recibido,
    # observado, motivo}]}
    recepcion: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V73: hitos en el cliente {atencion: {ts, user}, salida: {ts, user}, impedimentos: [...], correos_cita: [...]}
    hitos: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    receptor_foto: Mapped[str] = mapped_column(String(250), default="", server_default="")
    receptor_motivo: Mapped[str] = mapped_column(String(250), default="", server_default="")
    # V12: pre-guía validada por Distribución → guía en SAP (entrega) y expediente del cliente
    fecha_guia: Mapped[date | None] = mapped_column(Date, nullable=True)
    guia_sap_docentry: Mapped[int | None] = mapped_column(Integer, nullable=True)
    guia_cambios: Mapped[list] = mapped_column(JSON, default=list)  # [{campo, de, a, motivo, user, ts, origen}]
    firma_path: Mapped[str] = mapped_column(String(250), default="")
    route = relationship("Route", back_populates="stops")
    order = relationship("SalesOrder")


class ArrivalCheck(Base):
    """Validación de Seguridad de lo que ingresa por compras nacionales o importaciones (obs. demo v0.7)."""
    __tablename__ = "arrival_checks"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(12))  # COMPRA / IMPORTACION
    entidad_id: Mapped[int] = mapped_column(Integer)
    product_code: Mapped[str] = mapped_column(String(40), default="")
    cantidad_esperada: Mapped[float | None] = mapped_column(Float, nullable=True)
    cantidad_ingresa: Mapped[float | None] = mapped_column(Float, nullable=True)
    placa: Mapped[str] = mapped_column(String(20), default="")
    chofer: Mapped[str] = mapped_column(String(120), default="")
    conforme: Mapped[bool] = mapped_column(Boolean, default=True)
    motivo: Mapped[str] = mapped_column(Text, default="")
    foto: Mapped[str] = mapped_column(String(250), default="")
    hora: Mapped[str] = mapped_column(String(5), default="")
    # V79: también unidades programadas (RUTA) y traslados (TRASLADO); estado de la mercadería y del vehículo,
    # y el detalle {lineas, estado_obs, vehiculo_obs, fotos, incidente}
    estado_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    vehiculo_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    detalle: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class VehicleDocument(Base):
    """Seguimiento de documentos y obligaciones del vehículo: SOAT, revisión técnica, impuesto vehicular, multas, etc."""
    __tablename__ = "vehicle_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    tipo: Mapped[str] = mapped_column(String(30))  # SOAT / REVISION_TECNICA / IMPUESTO_VEHICULAR / MULTA / OTRO
    numero: Mapped[str] = mapped_column(String(60), default="")
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)  # emisión o fecha del evento (multa)
    hora: Mapped[str] = mapped_column(String(5), default="")
    vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    monto: Mapped[float | None] = mapped_column(Float, nullable=True)
    estado: Mapped[str] = mapped_column(String(15), default="VIGENTE")  # VIGENTE / PENDIENTE / PAGADO / VENCIDO
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)  # quién lo tenía (multa)
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"), nullable=True)
    archivo: Mapped[str] = mapped_column(String(200), default="")
    observacion: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    vehicle = relationship("Vehicle")
    driver = relationship("Driver")


class FuelLog(Base):
    """Consumo de combustible por vehículo."""
    __tablename__ = "fuel_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    fecha: Mapped[date] = mapped_column(Date)
    km: Mapped[float] = mapped_column(Float)
    galones: Mapped[float] = mapped_column(Float)
    monto: Mapped[float | None] = mapped_column(Float, nullable=True)
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"), nullable=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    vehicle = relationship("Vehicle")


class VehicleMaintenance(Base):
    """Mantenimientos del vehículo y el próximo por kilometraje o fecha."""
    __tablename__ = "vehicle_maintenances"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"))
    fecha: Mapped[date] = mapped_column(Date)
    tipo: Mapped[str] = mapped_column(String(15), default="PREVENTIVO")  # PREVENTIVO / CORRECTIVO
    km: Mapped[float | None] = mapped_column(Float, nullable=True)
    descripcion: Mapped[str] = mapped_column(Text, default="")
    costo: Mapped[float | None] = mapped_column(Float, nullable=True)
    proximo_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    proxima_fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    taller: Mapped[str] = mapped_column(String(120), default="", server_default="")
    documentos: Mapped[list] = mapped_column(JSON, default=list)  # V12: informe y factura (Compras también la registra)
    incidencias_taller: Mapped[list] = mapped_column(JSON, default=list)  # V12: motivo, tiempo fuera de servicio…
    vehicle = relationship("Vehicle")


class Incident(Base):
    """Incidencias de distribución (IF §12.3), clasificadas por tipo y subtipo (observaciones al demo v0.5)."""
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30))  # subtipo (código detallado, p. ej. INFESTACION_INTERNA)
    grupo: Mapped[str] = mapped_column(String(20), default="")  # tipo: CALIDAD / LOGISTICA / CLIENTE
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"), nullable=True)
    stop_id: Mapped[int | None] = mapped_column(ForeignKey("route_stops.id"), nullable=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    descripcion: Mapped[str] = mapped_column(Text, default="")
    cantidad_afectada: Mapped[float | None] = mapped_column(Float, nullable=True)
    estado: Mapped[str] = mapped_column(String(15), default="ABIERTA")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id"), nullable=True)
    # Observaciones al demo v0.6: entrega total o parcial y, si es parcial, qué productos se devolvieron y por qué
    entrega: Mapped[str] = mapped_column(String(10), default="")  # TOTAL / PARCIAL / NINGUNA
    lineas: Mapped[list] = mapped_column(JSON, default=list)  # [{line_id, producto, recibido, devuelto, motivo}]
    # V12: parte 2 (al retorno: lo que realmente vuelve), flujo almacén → finanzas / devolución y cambios con motivo
    parte2: Mapped[dict] = mapped_column(JSON, default=dict)
    flujo: Mapped[dict] = mapped_column(JSON, default=dict)
    historial: Mapped[list] = mapped_column(JSON, default=list)
    order = relationship("SalesOrder")


# ---------------------------------------------------------------------------
# Alertas (IF §14)
# ---------------------------------------------------------------------------
class AlertType(Base):
    __tablename__ = "alert_types"
    code: Mapped[str] = mapped_column(String(50), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(160))
    area: Mapped[str] = mapped_column(String(40))
    grupo: Mapped[str] = mapped_column(String(60))  # agrupación para Gerencia General
    prioridad: Mapped[str] = mapped_column(String(10), default="MEDIA")  # ALTA / MEDIA / BAJA
    roles: Mapped[list] = mapped_column(JSON, default=list)
    usuarios: Mapped[list] = mapped_column(JSON, default=list)  # ids de usuario adicionales autorizados
    enviar_correo: Mapped[bool] = mapped_column(Boolean, default=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    origen_destinatarios: Mapped[str] = mapped_column(String(12), default="PROPUESTO")
    fuente: Mapped[str] = mapped_column(Text, default="")
    condicion: Mapped[str] = mapped_column(Text, default="")
    # TAREA (requiere aprobación/atención) o INFORMATIVA (solo se reconoce) – observaciones al demo v0.6
    naturaleza: Mapped[str] = mapped_column(String(12), default="TAREA")


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(primary_key=True)
    type_code: Mapped[str] = mapped_column(ForeignKey("alert_types.code"))
    titulo: Mapped[str] = mapped_column(String(250))
    mensaje: Mapped[str] = mapped_column(Text, default="")
    prioridad: Mapped[str] = mapped_column(String(10))
    area: Mapped[str] = mapped_column(String(40))
    entidad: Mapped[str] = mapped_column(String(40), default="")
    entidad_id: Mapped[str] = mapped_column(String(40), default="")
    # PENDIENTE / EN_EJECUCION / INCIDENCIA / COMPLETADA / DESAPROBADA (tareas) · PENDIENTE / RECONOCIDA (informativas)
    estado: Mapped[str] = mapped_column(String(15), default="PENDIENTE")
    roles: Mapped[list] = mapped_column(JSON, default=list)
    usuarios: Mapped[list] = mapped_column(JSON, default=list)
    asignado_a: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    asignado_rol: Mapped[str] = mapped_column(String(40), default="")  # designación a un cargo de la misma área
    asignado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resultado: Mapped[str] = mapped_column(String(20), default="")  # APROBADA / DESAPROBADA / ATENDIDA / SISTEMA
    evidencia: Mapped[str] = mapped_column(String(200), default="")
    foto_inicio: Mapped[str] = mapped_column(String(200), default="")  # foto al iniciar la tarea (montacarguista)
    proceso_pendiente: Mapped[str] = mapped_column(Text, default="")  # p. ej. recepción o contabilización pendiente
    creado_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    cerrado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cerrado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    motivo_cierre: Mapped[str] = mapped_column(Text, default="")
    accion_tomada: Mapped[str] = mapped_column(Text, default="")
    dedup_key: Mapped[str] = mapped_column(String(160), default="", index=True)
    # tareas que el sistema derivó a otra área al aprobar o completar esta (obs. demo v0.7: «pendiente Calidad»)
    derivadas: Mapped[list] = mapped_column(JSON, default=list)
    type = relationship("AlertType")
    asignado = relationship("User", foreign_keys=[asignado_a])
    creador = relationship("User", foreign_keys="Alert.creado_por")  # V76: quién solicitó la tarea o generó la alerta
    events = relationship("AlertEvent", back_populates="alert", order_by="AlertEvent.ts",
                          cascade="all, delete-orphan")
    incidents = relationship("AlertIncident", back_populates="alert", order_by="AlertIncident.id",
                             cascade="all, delete-orphan")


class AlertIncident(Base):
    """Incidencia de una tarea: situación, acciones, responsable y resolución; no cierra la tarea original."""
    __tablename__ = "alert_incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"))
    situacion: Mapped[str] = mapped_column(Text)
    acciones: Mapped[str] = mapped_column(Text, default="")
    responsable_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resolucion: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(10), default="ABIERTA")  # ABIERTA / RESUELTA
    estado_previo: Mapped[str] = mapped_column(String(15), default="PENDIENTE")
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    resuelto_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resuelto_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    alert = relationship("Alert", back_populates="incidents")
    responsable = relationship("User", foreign_keys=[responsable_id])


class AlertEvent(Base):
    __tablename__ = "alert_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"))
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    accion: Mapped[str] = mapped_column(String(30))
    comentario: Mapped[str] = mapped_column(Text, default="")
    alert = relationship("Alert", back_populates="events")
    user = relationship("User")


class PushSubscription(Base):
    """V20: dispositivo (celular o computadora) donde el usuario activó las notificaciones. Las alertas le llegan como
    notificación del sistema aunque la pantalla esté apagada o el navegador cerrado (Web Push con claves VAPID)."""
    __tablename__ = "push_subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    dispositivo: Mapped[str] = mapped_column(String(200), default="", server_default="")
    creado_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    ultimo_envio_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fallos: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    user = relationship("User")


class GGAlertPreference(Base):
    """Gerencia General configura qué alertas recibe directamente por correo (IF §14)."""
    __tablename__ = "gg_alert_prefs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type_code: Mapped[str] = mapped_column(ForeignKey("alert_types.code"))
    recibir_directo: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("user_id", "type_code"),)


class EmailOutbox(Base):
    """Bandeja de salida de correo. Si no hay SMTP configurado, queda en estado SIN_SMTP (no se simula el envío)."""
    __tablename__ = "email_outbox"
    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[int | None] = mapped_column(ForeignKey("alerts.id"), nullable=True)
    destinatario: Mapped[str] = mapped_column(String(160))
    asunto: Mapped[str] = mapped_column(String(250))
    cuerpo: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE / ENVIADO / ERROR / SIN_SMTP
    error: Mapped[str] = mapped_column(Text, default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    enviado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PriceItem(Base):
    """Lista de precios (decisión Q11, 13-oct-2026). Cada cambio crea una versión nueva; la anterior queda con 'hasta'.
    lista GENERAL: precio por canal (columnas de PRICE_LIST); lista GRANEL: precio por kg y por saco (mayorista granel).
    El costo de la empresa se guarda aparte (ProductCost, visibilidad restringida; respuestas del 13-oct)."""
    __tablename__ = "price_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    lista: Mapped[str] = mapped_column(String(10))  # GENERAL / GRANEL
    product_code: Mapped[str] = mapped_column(String(40), index=True)  # puede no estar aún en el catálogo
    descripcion: Mapped[str] = mapped_column(String(250), default="")
    canal: Mapped[str] = mapped_column(String(60), default="")  # GENERAL: canal; GRANEL: vacío
    precio: Mapped[float | None] = mapped_column(Float, nullable=True)  # GENERAL
    precio_kg: Mapped[float | None] = mapped_column(Float, nullable=True)  # GRANEL
    precio_saco: Mapped[float | None] = mapped_column(Float, nullable=True)
    kg_saco: Mapped[float | None] = mapped_column(Float, nullable=True)
    # V64: precio mínimo por tramo de cantidad (desde esta cantidad en la unidad del artículo; vacío = cualquier cantidad)
    cantidad_desde: Mapped[float | None] = mapped_column(Float, nullable=True)
    vigente: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    desde: Mapped[datetime] = mapped_column(DateTime, default=now)
    hasta: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    origen: Mapped[str] = mapped_column(String(160), default="")  # archivo o 'edición manual'
    motivo: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class ProductCost(Base):
    """Costo de la empresa por artículo (R4 y observaciones del 13-oct): sirve para (1) impedir ventas por debajo del
    costo y (2) compararlo automáticamente con precios de mercado y su tendencia. Versionado como los precios."""
    __tablename__ = "product_costs"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_code: Mapped[str] = mapped_column(String(40), index=True)
    descripcion: Mapped[str] = mapped_column(String(250), default="")
    costo: Mapped[float] = mapped_column(Float)
    unidad: Mapped[str] = mapped_column(String(10), default="UND")  # UND (presentación) / KG (granel)
    vigente: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    desde: Mapped[datetime] = mapped_column(DateTime, default=now)
    hasta: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    origen: Mapped[str] = mapped_column(String(160), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class MarketPrice(Base):
    """Precio de mercado de referencia (R5, 13-oct): mayorista / minorista / importación, con fuente y fecha del dato."""
    __tablename__ = "market_prices"
    id: Mapped[int] = mapped_column(primary_key=True)
    producto: Mapped[str] = mapped_column(String(120), index=True)  # producto base normalizado (p. ej. LENTEJA)
    variedad: Mapped[str] = mapped_column(String(120), default="")
    precio_kg: Mapped[float] = mapped_column(Float)  # S/ por kg
    tipo_precio: Mapped[str] = mapped_column(String(20), default="MAYORISTA")  # MAYORISTA / MINORISTA / IMPORTACION
    mercado: Mapped[str] = mapped_column(String(160), default="")
    fecha: Mapped[date] = mapped_column(Date)
    fuente: Mapped[str] = mapped_column(String(250), default="")
    url: Mapped[str] = mapped_column(Text, default="")
    origen: Mapped[str] = mapped_column(String(160), default="")  # archivo cargado o 'alta manual'
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    # Observaciones al demo v0.6: quién registra y qué representa el precio (compra nacional, importación, competencia
    # directa, sustituto o referencia de mercado), con la marca/empresa y el producto nuestro compatible.
    categoria: Mapped[str] = mapped_column(String(20), default="MERCADO")
    competidor: Mapped[str] = mapped_column(String(160), default="")
    # ronda 23-oct-2026: lo registra cada vendedor y lo aprueba el Jefe Comercial (APROBADO / PENDIENTE / RECHAZADO)
    estado: Mapped[str] = mapped_column(String(12), default="APROBADO")
    aprobado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    aprobado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    presentacion: Mapped[str] = mapped_column(String(60), default="")
    product_code: Mapped[str] = mapped_column(String(40), default="")


class ProductSubstitute(Base):
    """Producto sustituto de un producto base que ofrecemos (lo registra Comercial, uno a uno o por Excel)."""
    __tablename__ = "product_substitutes"
    id: Mapped[int] = mapped_column(primary_key=True)
    producto_base: Mapped[str] = mapped_column(String(120), index=True)  # p. ej. LENTEJA
    sustituto: Mapped[str] = mapped_column(String(120))  # texto con el que aparece en los informes
    observacion: Mapped[str] = mapped_column(String(250), default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    origen: Mapped[str] = mapped_column(String(160), default="")  # alta manual o archivo
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class PurchaseVariationRule(Base):
    """Alerta de variación de compra configurada por canal o por cliente (panel de configuración, 15-oct-2026).
    Precedencia: cliente > canal > parámetros generales. Un valor vacío hereda el del nivel siguiente."""
    __tablename__ = "purchase_variation_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    alcance: Mapped[str] = mapped_column(String(10))  # CANAL | CLIENTE
    canal: Mapped[str] = mapped_column(String(60), default="")
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    umbral_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    alerta: Mapped[bool] = mapped_column(Boolean, default=True)  # False: no genera alerta para este canal o cliente
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer: Mapped["Customer | None"] = relationship()


class PriceListMeta(Base):
    """Vigencia de cada lista de precios (se avisa al vencer; no se bloquea)."""
    __tablename__ = "price_lists"
    lista: Mapped[str] = mapped_column(String(10), primary_key=True)  # GENERAL / GRANEL
    archivo: Mapped[str] = mapped_column(String(200), default="")
    vigencia_desde: Mapped[date | None] = mapped_column(Date, nullable=True)
    vigencia_hasta: Mapped[date | None] = mapped_column(Date, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ProductionReport(Base):
    """Parte de producción por línea (formatos LINEA TRUER, LINEA CIMBRIA, ENVASADOS R1 R2 Y R3, SEL-MANUAL). El
    'desmedro' de estos formatos es la merma (decisión del 13-oct-2026); se liga a la liquidación por el número de OF."""
    __tablename__ = "production_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    linea: Mapped[str] = mapped_column(String(20))
    tipo: Mapped[str] = mapped_column(String(12))  # SELECCION / ENVASADO
    fecha: Mapped[date] = mapped_column(Date)
    op: Mapped[str] = mapped_column(String(20), default="")  # número de operación del formato
    of: Mapped[str] = mapped_column(String(30), default="", index=True)  # orden de fabricación = documento de liquidación
    turno: Mapped[str] = mapped_column(String(20), default="")
    hora_inicio: Mapped[str] = mapped_column(String(8), default="")
    hora_fin: Mapped[str] = mapped_column(String(8), default="")
    horas: Mapped[float | None] = mapped_column(Float, nullable=True)
    operarios: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cliente: Mapped[str] = mapped_column(String(120), default="")
    product_code: Mapped[str] = mapped_column(String(40))
    mp_codigo: Mapped[str] = mapped_column(String(40), default="")
    lote: Mapped[str] = mapped_column(String(60), default="")
    peso_entrada_kg: Mapped[float] = mapped_column(Float)
    granel_kg: Mapped[float] = mapped_column(Float, default=0)  # salida buena (selección) / kg envasados
    mp_kg: Mapped[float] = mapped_column(Float, default=0)
    cal3_kg: Mapped[float] = mapped_column(Float, default=0)
    desmedro_kg: Mapped[float] = mapped_column(Float, default=0)
    # V113: velocidad real de la máquina que registra Producción al iniciar el parte (und/min en envasado, kg/h en
    # selección); varía, así que el OEE usa esta y no la nominal configurada
    velocidad_maquina: Mapped[float | None] = mapped_column(Float, nullable=True)
    presentacion_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    unidades: Mapped[float | None] = mapped_column(Float, nullable=True)
    sobrante_kg: Mapped[float] = mapped_column(Float, default=0)
    rendimiento_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    desmedro_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    diferencia_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    ratio_kg_hora: Mapped[float | None] = mapped_column(Float, nullable=True)
    parada_min: Mapped[int | None] = mapped_column(Integer, nullable=True)  # paradas de línea (obs. demo v0.6)
    motivo_parada: Mapped[str] = mapped_column(String(160), default="")
    estado: Mapped[str] = mapped_column(String(20), default="EN PROCESO")  # lista cerrada: production.ESTADOS_PARTE
    observacion: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    # Ronda 23-oct-2026: parte en línea como el control de producción (pallets, MP, colaboradores, pausas, defectos, OEE)
    maquina: Mapped[str] = mapped_column(String(30), default="")  # máquina para la velocidad nominal (R1, ENFARDADO_500…)
    maquinista: Mapped[str] = mapped_column(String(120), default="")
    ean: Mapped[str] = mapped_column(String(20), default="")
    ean_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    lote_pt: Mapped[str] = mapped_column(String(60), default="")
    fv_pt: Mapped[date | None] = mapped_column(Date, nullable=True)
    fv_mp: Mapped[date | None] = mapped_column(Date, nullable=True)
    und_paquete: Mapped[float | None] = mapped_column(Float, nullable=True)
    sacos: Mapped[float | None] = mapped_column(Float, nullable=True)
    peso_saco_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    saldo_mp_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    refrigerio_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pallets: Mapped[list] = mapped_column(JSON, default=list)  # [{destino, cantidad}]
    colaboradores: Mapped[list] = mapped_column(JSON, default=list)  # [{nombre, inicio, fin, refrigerio_min, kg}]
    pausas: Mapped[list] = mapped_column(JSON, default=list)  # [{inicio, fin, causa, foto, user}]
    defectos: Mapped[dict] = mapped_column(JSON, default=dict)  # {causa: unidades}
    indicadores: Mapped[dict] = mapped_column(JSON, default=dict)  # OEE, peso promedio, desviación, horas efectivas…
    # V74: controles de Calidad durante el proceso [{n, parametro, valor, conforme, observacion, user, ts}]
    controles_calidad: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # V76: correcciones del parte [{n, user, ts, motivo, cambios: {campo: [antes, después]}}]
    correcciones: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    inicio_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fin_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    bloqueo: Mapped[dict] = mapped_column(JSON, default=dict)  # BLOQUEADO por Calidad: {motivo, user, ts}
    # ronda UX 24-oct-2026: «Pendiente de: motivo» y horario previsto del parte programado
    motivo_estado: Mapped[str] = mapped_column(String(200), default="")
    programa: Mapped[dict] = mapped_column(JSON, default=dict)  # {fecha, kg, hora_inicio, hora_fin}
    product = relationship("Product", primaryjoin="foreign(ProductionReport.product_code) == Product.code", viewonly=True)


class ProductionPlan(Base):
    """Planeamiento de producción ingresado por Producción (día, semana o mes) para contrastarlo con la liquidación."""
    __tablename__ = "production_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    periodo: Mapped[str] = mapped_column(String(10), default="DIA")  # DIA / SEMANA / MES
    fecha: Mapped[date] = mapped_column(Date, index=True)  # día, lunes de la semana o primer día del mes
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"))
    cantidad: Mapped[float] = mapped_column(Float)
    line_code: Mapped[str | None] = mapped_column(ForeignKey("production_lines.code"), nullable=True)
    comentario: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    # obs. demo v0.7: MANUAL (lo registra Producción) o SISTEMA (preprogramado con los requerimientos; lo edita el Jefe)
    origen: Mapped[str] = mapped_column(String(10), default="MANUAL")
    # ronda 23-oct-2026: el cambio que propone un asistente queda pendiente hasta que lo valida el Jefe de Producción
    insumo: Mapped[str] = mapped_column(String(60), default="", server_default="")  # V76: granel o MP a utilizar
    cambio_pendiente: Mapped[dict] = mapped_column(JSON, default=dict)
    product = relationship("Product")


class CustomerCondition(Base):
    """Condiciones comerciales del cliente (LISTA DE CLIENTES - CON PENALIDADES Y LOTES): ejecutivo, canal, tipo de
    solicitud, lotes por SKU, vida útil y penalidades. Se vincula por RUC si la fila lo trae; si no, por nombre normalizado."""
    __tablename__ = "customer_conditions"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(250))
    nombre_norm: Mapped[str] = mapped_column(String(250), unique=True, index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    ruc: Mapped[str] = mapped_column(String(20), default="", index=True)  # opcional (se agregará a la lista, R2 13-oct)
    ejecutivo: Mapped[str] = mapped_column(String(120), default="")
    canal_comercial: Mapped[str] = mapped_column(String(80), default="")
    solicitud: Mapped[str] = mapped_column(String(60), default="")  # PRODUCTO TERMINADO / MATERIA PRIMA
    lotes_texto: Mapped[str] = mapped_column(String(60), default="")
    max_lotes_por_sku: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vida_util_texto: Mapped[str] = mapped_column(String(120), default="")
    vida_util_meses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    penalidades: Mapped[str] = mapped_column(Text, default="")
    penalidad_tipos: Mapped[list] = mapped_column(JSON, default=list)
    # monto por tipo de penalidad cuando la lista no lo trae: {"VENTANA_HORARIA": {"modo": "FIJO"|"PCT_OV", "valor": n}}
    penalidad_montos: Mapped[dict] = mapped_column(JSON, default=dict)
    fill_rate_min_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    origen: Mapped[str] = mapped_column(String(200), default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")


# ------------------------------ marcha blanca (22-oct-2026) ------------------------------
class Observation(Base):
    """Observación reportada por un usuario desde cualquier pantalla (botón «Reportar observación»)."""
    __tablename__ = "observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    url: Mapped[str] = mapped_column(String(400), default="")
    pantalla: Mapped[str] = mapped_column(String(200), default="")
    tipo: Mapped[str] = mapped_column(String(20), default="ERROR")  # ERROR / MEJORA / DUDA
    comentario: Mapped[str] = mapped_column(Text, default="")
    captura: Mapped[str] = mapped_column(String(250), default="")
    # SIN_CLASIFICAR / BLOQUEANTE / MAYOR / MENOR / MEJORA
    clasificacion: Mapped[str] = mapped_column(String(20), default="SIN_CLASIFICAR")
    estado: Mapped[str] = mapped_column(String(20), default="ABIERTA")  # ABIERTA / EN_CURSO / CORREGIDA / DESCARTADA
    respuesta: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[str] = mapped_column(String(40), default="")
    atendido_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    atendido_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user = relationship("User", foreign_keys=[user_id])
    atendido = relationship("User", foreign_keys=[atendido_por])


class Shift(Base):
    """Turno de trabajo: días de la semana (0 = lunes), hora de inicio y fin (si fin < inicio, termina al día siguiente)
    y minutos de refrigerio que se descuentan."""
    __tablename__ = "shifts"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    dias: Mapped[list] = mapped_column(JSON, default=list)
    inicio: Mapped[str] = mapped_column(String(5))
    fin: Mapped[str] = mapped_column(String(5))
    refrigerio_min: Mapped[int] = mapped_column(Integer, default=0)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class UserShift(Base):
    """Turno asignado a una persona en un rango de fechas. Rotación semanal: aplica a las semanas en que
    (n.° de semana ISO) mod ciclo == semana. Una persona puede tener varios turnos. REFUERZO: personal agregado para
    atender una emergencia (también cuenta como «en turno»)."""
    __tablename__ = "user_shifts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # vacío: refuerzo de un tercero
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("shifts.id"), nullable=True)
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date | None] = mapped_column(Date, nullable=True)
    ciclo: Mapped[int] = mapped_column(Integer, default=1)
    semana: Mapped[int] = mapped_column(Integer, default=0)
    tipo: Mapped[str] = mapped_column(String(10), default="REGULAR")  # REGULAR / REFUERZO
    inicio: Mapped[str] = mapped_column(String(5), default="")  # refuerzo sin turno: horario propio
    fin: Mapped[str] = mapped_column(String(5), default="")
    motivo: Mapped[str] = mapped_column(Text, default="")
    # V7: refuerzo de emergencia con personal de la empresa o de un tercero (costo por hora → costo de horas extra)
    area: Mapped[str] = mapped_column(String(40), default="", server_default="")
    tercero_nombre: Mapped[str] = mapped_column(String(120), default="", server_default="")
    tercero_empresa: Mapped[str] = mapped_column(String(120), default="", server_default="")
    tercero_doc: Mapped[str] = mapped_column(String(20), default="", server_default="")
    costo_hora: Mapped[float | None] = mapped_column(Float, nullable=True)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User", foreign_keys=[user_id])
    shift = relationship("Shift")

    @property
    def persona(self):
        return self.user.nombre if self.user else f"{self.tercero_nombre} ({self.tercero_empresa or 'tercero'})"


class SapDiscrepancy(Base):
    """Diferencia entre lo cargado desde SAP y lo registrado en el módulo (marcha blanca en paralelo). Se regulariza
    o se levanta la observación con motivo."""
    __tablename__ = "sap_discrepancies"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    origen: Mapped[str] = mapped_column(String(20))  # STOCK / OV / LIQUIDACION / DESPACHO / FACTURA
    area: Mapped[str] = mapped_column(String(40))
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("upload_batches.id"), nullable=True)
    referencia: Mapped[str] = mapped_column(String(80), default="")  # OV, OF, guía, factura
    product_code: Mapped[str] = mapped_column(String(40), default="")
    lote: Mapped[str] = mapped_column(String(60), default="")
    almacen: Mapped[str] = mapped_column(String(20), default="")
    campo: Mapped[str] = mapped_column(String(60), default="")
    valor_sap: Mapped[str] = mapped_column(String(200), default="")
    valor_modulo: Mapped[str] = mapped_column(String(200), default="")
    detalle: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(15), default="PENDIENTE")  # PENDIENTE / REGULARIZADA / LEVANTADA
    motivo: Mapped[str] = mapped_column(Text, default="")
    resuelto_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resuelto_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resuelto = relationship("User", foreign_keys=[resuelto_por])


# ---------------------------------------------------------------------------
# Ronda 23-oct-2026: Finanzas, expediente, margen, objetivos, incentivos, oportunidades, GS1, personal y asistencia
# ---------------------------------------------------------------------------
class CustomerInvoice(Base):
    """Factura o nota de crédito del cliente (carga SAP en Excel, PDF o registro de Finanzas). El saldo se actualiza con
    los pagos confirmados por Finanzas."""
    __tablename__ = "customer_invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    tipo: Mapped[str] = mapped_column(String(15), default="FACTURA")  # FACTURA / NOTA_CREDITO
    numero: Mapped[str] = mapped_column(String(40), index=True)
    referencia: Mapped[str] = mapped_column(String(40), default="")  # factura que afecta la nota de crédito
    fecha: Mapped[date] = mapped_column(Date)
    vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    moneda: Mapped[str] = mapped_column(String(10), default="SOLES")
    monto: Mapped[float] = mapped_column(Float, default=0)
    saldo: Mapped[float] = mapped_column(Float, default=0)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE / PARCIAL / PAGADA / ANULADA
    archivo: Mapped[str] = mapped_column(String(250), default="")
    origen: Mapped[str] = mapped_column(String(20), default="MANUAL")  # MANUAL / EXCEL / PDF / SAP
    observacion: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")
    order = relationship("SalesOrder")
    __table_args__ = (UniqueConstraint("tipo", "numero", name="uq_invoice_tipo_numero"),)


class CustomerPayment(Base):
    """Comprobante de pago subido por Comercial o Finanzas; Finanzas lo confirma y se aplica al saldo de la factura."""
    __tablename__ = "customer_payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("customer_invoices.id"), nullable=True)
    fecha: Mapped[date] = mapped_column(Date)
    monto: Mapped[float] = mapped_column(Float)
    medio: Mapped[str] = mapped_column(String(40), default="")
    operacion: Mapped[str] = mapped_column(String(60), default="")
    archivo: Mapped[str] = mapped_column(String(250), default="")
    estado: Mapped[str] = mapped_column(String(12), default="REPORTADO")  # REPORTADO / CONFIRMADO / OBSERVADO
    observacion: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    confirmado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    confirmado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    customer = relationship("Customer")
    invoice = relationship("CustomerInvoice")
    user = relationship("User", foreign_keys=[user_id])


class OrderAttachment(Base):
    """Documentos del expediente de la OV: orden de compra, constancia de devolución, nota de crédito, otros."""
    __tablename__ = "order_attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # OC / DEVOLUCION / NOTA_CREDITO / OTRO
    nombre: Mapped[str] = mapped_column(String(200), default="")
    archivo: Mapped[str] = mapped_column(String(250))
    observacion: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class MarginInvestment(Base):
    """Inversión adicional (mercaderismo u otra) por cliente y mes, para el margen de contribución variable."""
    __tablename__ = "margin_investments"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    mes: Mapped[str] = mapped_column(String(7), index=True)  # AAAA-MM
    concepto: Mapped[str] = mapped_column(String(60), default="MERCADERISMO")
    monto: Mapped[float] = mapped_column(Float, default=0)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")


class SalesTarget(Base):
    """Objetivo de ventas mensual: GENERAL, por CANAL o por VENDEDOR (soles y, opcionalmente, kg)."""
    __tablename__ = "sales_targets"
    id: Mapped[int] = mapped_column(primary_key=True)
    mes: Mapped[str] = mapped_column(String(7), index=True)
    alcance: Mapped[str] = mapped_column(String(10))  # GENERAL / CANAL / VENDEDOR
    clave: Mapped[str] = mapped_column(String(120), default="")  # canal o id del vendedor
    soles: Mapped[float] = mapped_column(Float, default=0)
    kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    nuevos_clientes: Mapped[int | None] = mapped_column(Integer, nullable=True)  # V7
    nuevos_sku: Mapped[int | None] = mapped_column(Integer, nullable=True)  # V7: SKU nuevos en clientes existentes
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    __table_args__ = (UniqueConstraint("mes", "alcance", "clave", name="uq_target"),)


class IncentiveRule(Base):
    """Regla de incentivo de vendedores (varía por canal y vendedor). Precedencia: vendedor+canal > vendedor > canal >
    general."""
    __tablename__ = "incentive_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    canal: Mapped[str] = mapped_column(String(60), default="")  # vacío = todos
    vendedor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)  # vacío = todos
    base: Mapped[str] = mapped_column(String(15), default="VENTA")  # VENTA / MARGEN_BRUTO / MARGEN_CONTRIB
    pct: Mapped[float] = mapped_column(Float, default=0)
    cumplimiento_min_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # vs objetivo del vendedor
    tope: Mapped[float | None] = mapped_column(Float, nullable=True)
    desde: Mapped[date | None] = mapped_column(Date, nullable=True)
    hasta: Mapped[date | None] = mapped_column(Date, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    observacion: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    vendedor = relationship("User", foreign_keys=[vendedor_id])


class Opportunity(Base):
    """Oportunidad comercial (reemplaza el módulo de oportunidades de SAP)."""
    __tablename__ = "opportunities"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    vendedor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    titulo: Mapped[str] = mapped_column(String(200))
    productos: Mapped[str] = mapped_column(Text, default="")  # productos de interés
    proyeccion_mensual: Mapped[float | None] = mapped_column(Float, nullable=True)  # S/ por mes
    proyeccion_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    detalle_productos: Mapped[list] = mapped_column(JSON, default=list)  # V13: [{product_code, kg_mes, soles_mes}]
    estado: Mapped[str] = mapped_column(String(15), default="ABIERTA")  # ABIERTA / COTIZADA / NEGOCIACION / GANADA / PERDIDA
    tipo: Mapped[str] = mapped_column(String(15), default="NUEVO")  # NUEVO (cliente nuevo) / ADICIONAL (venta adicional)
    motivo_cierre: Mapped[str] = mapped_column(Text, default="")
    creado_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    cerrado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    customer = relationship("Customer")
    vendedor = relationship("User")
    actions = relationship("CustomerAction", back_populates="opportunity", order_by="CustomerAction.fecha.desc()")


class CustomerAction(Base):
    """Acción con el cliente: visita, llamada, reunión virtual, mensajería, carta u oficio, etc."""
    __tablename__ = "customer_actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"), nullable=True)
    tipo: Mapped[str] = mapped_column(String(30))
    fecha: Mapped[date] = mapped_column(Date)
    gasto: Mapped[float | None] = mapped_column(Float, nullable=True)
    resultado: Mapped[str] = mapped_column(Text, default="")
    proxima_accion: Mapped[date | None] = mapped_column(Date, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")
    opportunity = relationship("Opportunity", back_populates="actions")
    user = relationship("User")


class Quote(Base):
    """Cotización (oferta de venta) a un cliente o prospecto."""
    __tablename__ = "quotes"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(30), unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"), nullable=True)
    fecha: Mapped[date] = mapped_column(Date)
    vigencia: Mapped[date | None] = mapped_column(Date, nullable=True)
    lineas: Mapped[list] = mapped_column(JSON, default=list)  # [{product_code, descripcion, cantidad, precio}]
    total: Mapped[float] = mapped_column(Float, default=0)
    estado: Mapped[str] = mapped_column(String(12), default="EMITIDA")  # EMITIDA / ACEPTADA / RECHAZADA / VENCIDA
    observacion: Mapped[str] = mapped_column(Text, default="")
    origen: Mapped[str] = mapped_column(String(10), default="MODULO", server_default="MODULO")  # MODULO / SAP (V7)
    sap_docnum: Mapped[str] = mapped_column(String(20), default="", server_default="")  # N° de la oferta en SAP
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")
    opportunity = relationship("Opportunity")
    user = relationship("User")


class ProductGTIN(Base):
    """Relación GS1 (EAN13 / EAN14) ↔ código SAP; se carga en Configuración."""
    __tablename__ = "product_gtins"
    gtin: Mapped[str] = mapped_column(String(20), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10), default="")  # EAN13 / EAN14
    product_code: Mapped[str] = mapped_column(String(40), index=True)
    marca: Mapped[str] = mapped_column(String(80), default="")
    descripcion: Mapped[str] = mapped_column(String(250), default="")
    envase: Mapped[str] = mapped_column(String(60), default="")
    contenido: Mapped[str] = mapped_column(String(30), default="")
    unidad: Mapped[str] = mapped_column(String(20), default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class Worker(Base):
    """Personal operativo de Producción (no son usuarios del sistema): asistencia y productividad."""
    __tablename__ = "workers"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(160))
    documento: Mapped[str] = mapped_column(String(20), default="")
    area: Mapped[str] = mapped_column(String(40), default="Producción")  # área a la que pertenece (asistencia por área)
    linea: Mapped[str] = mapped_column(String(60), default="")  # V255: 20 → 60 (nombres largos de línea)
    sublinea: Mapped[str] = mapped_column(String(40), default="")
    externo: Mapped[bool] = mapped_column(Boolean, default=False)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    # V22: cuenta del sistema (personal de limpieza o técnico que ve sus tareas) y datos de contacto
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    puesto: Mapped[str] = mapped_column(String(60), default="", server_default="")
    telefono: Mapped[str] = mapped_column(String(30), default="", server_default="")
    canal: Mapped[str] = mapped_column(String(60), default="", server_default="")  # V24: canal del vendedor (Comercial)


class Attendance(Base):
    __tablename__ = "attendance"
    id: Mapped[int] = mapped_column(primary_key=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("workers.id"), index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    estado: Mapped[str] = mapped_column(String(20))  # lista configurable: asistencia_estados
    observacion: Mapped[str] = mapped_column(String(250), default="")
    # V18: línea en la que trabajó ese día (se reorganiza el equipo por faltas o prioridades); vacío = la habitual
    linea: Mapped[str] = mapped_column(String(60), default="", server_default="")  # V255: 20 → 60
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    worker = relationship("Worker")
    __table_args__ = (UniqueConstraint("worker_id", "fecha", name="uq_attendance"),)


# ---------------------------------------------------------------------------
# Mantenimiento integral (ronda UX 24-oct-2026)
# ---------------------------------------------------------------------------
class MaintenancePlan(Base):
    """Plan de mantenimiento preventivo de una unidad: tarea con frecuencia por kilometraje y/o por días."""
    __tablename__ = "maintenance_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    tarea: Mapped[str] = mapped_column(String(120))
    cada_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    cada_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ultimo_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    ultima_fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    vehicle = relationship("Vehicle")


class Breakdown(Base):
    """Mantenimiento correctivo: avería reportada, programada, en reparación y cerrada."""
    __tablename__ = "breakdowns"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    descripcion: Mapped[str] = mapped_column(Text)
    severidad: Mapped[str] = mapped_column(String(10), default="MEDIA")  # ALTA / MEDIA / BAJA
    estado: Mapped[str] = mapped_column(String(15), default="REPORTADA")  # REPORTADA / PROGRAMADA / EN_REPARACION / CERRADA
    km: Mapped[float | None] = mapped_column(Float, nullable=True)
    fecha_programada: Mapped[date | None] = mapped_column(Date, nullable=True)
    taller: Mapped[str] = mapped_column(String(120), default="")
    costo: Mapped[float | None] = mapped_column(Float, nullable=True)
    solucion: Mapped[str] = mapped_column(Text, default="")
    historial: Mapped[list] = mapped_column(JSON, default=list)  # [{estado, user, ts, nota}]
    foto: Mapped[str] = mapped_column(String(250), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    cierre_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    documentos: Mapped[list] = mapped_column(JSON, default=list)  # V12: [{tipo INFORME/FACTURA, numero, archivo, user, ts}]
    incidencias_taller: Mapped[list] = mapped_column(JSON, default=list)  # V12: [{motivo, dias_fuera, detalle, user, ts}]
    vehicle = relationship("Vehicle")


class SanitationZone(Base):
    """Zona física para limpieza, desinfección y fumigación periódicas."""
    __tablename__ = "sanitation_zones"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    area: Mapped[str] = mapped_column(String(40), default="")  # Almacén, Producción, Oficinas…
    almacen: Mapped[str] = mapped_column(String(20), default="")
    frecuencia_limpieza_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frecuencia_fumigacion_dias: Mapped[int | None] = mapped_column(Integer, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    grupo: Mapped[str] = mapped_column(String(60), default="", server_default="")  # V22: p. ej. Almacén PT, Selección
    # V86: AREA_COMUN (oficinas, SS. HH.: la limpia el personal de limpieza) / PLANTA / RACK (zonas A y B del almacén PT)
    tipo_zona: Mapped[str] = mapped_column(String(12), default="PLANTA", server_default="PLANTA")


class SanitationLog(Base):
    """Bitácora de saneamiento: limpieza, desinfección, fumigación o mantenimiento de una zona, o fumigación de una
    unidad vehicular (control fitosanitario de plagas, p. ej. gorgojo)."""
    __tablename__ = "sanitation_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("sanitation_zones.id"), nullable=True, index=True)
    vehicle_id: Mapped[int | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True, index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # LIMPIEZA / DESINFECCION / FUMIGACION / MANTENIMIENTO
    fecha: Mapped[date] = mapped_column(Date)
    responsable: Mapped[str] = mapped_column(String(120), default="")  # persona o empresa que lo realizó
    producto: Mapped[str] = mapped_column(String(120), default="")
    certificado: Mapped[str] = mapped_column(String(60), default="")
    vence: Mapped[date | None] = mapped_column(Date, nullable=True)  # próxima fecha / vigencia
    observacion: Mapped[str] = mapped_column(Text, default="")
    evidencia: Mapped[str] = mapped_column(String(250), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    validacion: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # V74: {resultado, user, ts, nota}
    zone = relationship("SanitationZone")
    vehicle = relationship("Vehicle")


# ---------------------------------------------------------------------------
# Cadena de suministro (ronda UX 24-oct-2026)
# ---------------------------------------------------------------------------
class DemandForecast(Base):
    """Proyección de demanda cargada por Comercial (por producto y mes; opcionalmente por canal o cliente)."""
    __tablename__ = "demand_forecasts"
    id: Mapped[int] = mapped_column(primary_key=True)
    mes: Mapped[str] = mapped_column(String(7), index=True)  # AAAA-MM
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"), index=True)
    cantidad: Mapped[float] = mapped_column(Float)
    canal: Mapped[str] = mapped_column(String(60), default="")
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    observacion: Mapped[str] = mapped_column(String(250), default="")
    # V69: ejecutivo comercial al que corresponde la proyección (si no se indica, el ejecutivo del cliente)
    ejecutivo_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # V7: cambio solicitado sobre una proyección ya registrada; lo autoriza Gerencia General
    cambio: Mapped[dict] = mapped_column(JSON, default=dict)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    product = relationship("Product")
    customer = relationship("Customer")
    ejecutivo = relationship("User", foreign_keys=[ejecutivo_id])


class MoveRequest(Base):
    """Solicitud de movimiento punto a punto para el montacarguista (de cualquier área), con foto de validación."""
    __tablename__ = "move_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    area: Mapped[str] = mapped_column(String(40), default="")  # área que solicita
    almacen: Mapped[str] = mapped_column(String(20), default="")
    origen: Mapped[str] = mapped_column(String(120))
    destino: Mapped[str] = mapped_column(String(120))
    detalle: Mapped[str] = mapped_column(String(250), default="")  # producto / lote / pallets
    cantidad: Mapped[str] = mapped_column(String(40), default="")
    prioridad: Mapped[str] = mapped_column(String(10), default="MEDIA")
    # V7: inmediato o programado para una fecha y hora
    tipo: Mapped[str] = mapped_column(String(10), default="INMEDIATO", server_default="INMEDIATO")
    programado_para: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    aviso_min: Mapped[int | None] = mapped_column(Integer, nullable=True)  # V8 (A04): aviso antes de la hora programada
    avisado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    historial: Mapped[list] = mapped_column(JSON, default=list)  # V8 (A05): reasignaciones con rastro
    # V66 (marcha blanca almacén): varias personas asignadas a la vez (p. ej. dos montacarguistas)
    equipo: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # V67: fotos adicionales del movimiento (p. ej. contenedor vacío, firma) además de la de inicio y la de fin
    fotos: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # V12: qué se mueve: {tipo: PALLET_PT/MERMA/REMANENTE/MUESTRA/PALLET, cantidad, producto, kg, mp, customer_id}
    carga: Mapped[dict] = mapped_column(JSON, default=dict)
    estado: Mapped[str] = mapped_column(String(15), default="SOLICITADA")  # SOLICITADA / EN_CURSO / COMPLETADA / ANULADA
    solicitado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    asignado_a: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    foto_inicio: Mapped[str] = mapped_column(String(250), default="")
    foto_fin: Mapped[str] = mapped_column(String(250), default="")
    observacion: Mapped[str] = mapped_column(Text, default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    inicio_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fin_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    solicitante = relationship("User", foreign_keys=[solicitado_por])
    operador = relationship("User", foreign_keys=[asignado_a])


# ---------------------------------------------------------------------------
# Observaciones del módulo V7 (26-oct-2026)
# ---------------------------------------------------------------------------
class CustomerPenalty(Base):
    """Penalidad de un cliente: la detecta el sistema al registrar la entrega (fecha, entrega parcial, fill rate) o la
    registra Comercial. Se resuelve como PAGADA (con el monto pagado) o DESESTIMADA (con el motivo)."""
    __tablename__ = "customer_penalties"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True, index=True)
    tipo: Mapped[str] = mapped_column(String(60))
    descripcion: Mapped[str] = mapped_column(Text, default="")
    origen: Mapped[str] = mapped_column(String(10), default="SISTEMA")  # SISTEMA / MANUAL
    fecha: Mapped[date] = mapped_column(Date, default=date.today)
    monto_calculado: Mapped[float] = mapped_column(Float, default=0)
    base_calculo: Mapped[str] = mapped_column(String(250), default="")
    monto_pagado: Mapped[float | None] = mapped_column(Float, nullable=True)
    estado: Mapped[str] = mapped_column(String(15), default="PENDIENTE")  # PENDIENTE / PAGADA / DESESTIMADA
    comentario: Mapped[str] = mapped_column(Text, default="")
    vendedor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resuelto_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resuelto_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")
    order = relationship("SalesOrder")
    vendedor = relationship("User", foreign_keys=[vendedor_id])


class ProductDocument(Base):
    """Carpeta del producto (V7): ficha técnica, fotos, certificados, recetas y estrategias comerciales."""
    __tablename__ = "product_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_code: Mapped[str] = mapped_column(ForeignKey("products.code"), index=True)
    carpeta: Mapped[str] = mapped_column(String(20))  # FICHA_TECNICA / FOTOS / CERTIFICADOS / RECETAS / ESTRATEGIAS
    nombre: Mapped[str] = mapped_column(String(200), default="")
    archivo: Mapped[str] = mapped_column(String(250))
    vigente: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class SapOrderHeader(Base):
    """V8: cabecera de una OV tal como la exporta SAP (lista de pedidos). Las OV abiertas esperan aquí su detalle
    (exportación de líneas de cada OV); al llegar, se crea la OV del módulo. Se identifica por el número de SAP."""
    __tablename__ = "sap_order_headers"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_venc: Mapped[date | None] = mapped_column(Date, nullable=True)
    cliente: Mapped[str] = mapped_column(String(200), default="")
    card_code: Mapped[str] = mapped_column(String(30), default="")
    ruc: Mapped[str] = mapped_column(String(20), default="")
    vendedor: Mapped[str] = mapped_column(String(120), default="")
    comentario: Mapped[str] = mapped_column(Text, default="")
    destino: Mapped[str] = mapped_column(String(250), default="")
    peso_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    estado_sap: Mapped[str] = mapped_column(String(20), default="")  # Abiertos / Cerrado
    cancelado: Mapped[bool] = mapped_column(Boolean, default=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    actualizado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    order = relationship("SalesOrder")


class ReportTemplate(Base):
    """V11 (28-oct-2026): configuración guardada de un informe personalizado. PERSONAL (solo su dueño) o COMPARTIDA
    (la publica una jefatura para su área). Al usarla se vuelven a aplicar las reglas de visibilidad del perfil que la
    abre: una plantilla nunca muestra indicadores o columnas que ese perfil no puede ver."""
    __tablename__ = "report_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    alcance: Mapped[str] = mapped_column(String(12), default="PERSONAL")  # PERSONAL / COMPARTIDA
    area: Mapped[str] = mapped_column(String(40), default="")  # área a la que se comparte
    config: Mapped[dict] = mapped_column(JSON, default=dict)  # {fuente, col, desde_dias, q, agrupar, elem, ind, ...}
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    creado_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    actualizado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user = relationship("User")


# ---------------------------------------------------------------------------
# V12 (29-oct-2026): Distribución
# ---------------------------------------------------------------------------
class VehicleChecklist(Base):
    """Checklist de inspección vehicular CP-OPE-004 a la salida y al retorno: el chofer lo registra (B/M/NA por ítem,
    kilometraje y observaciones de choques o raspaduras) y Seguridad lo valida. Un punto NN (no negociable) en «M»
    impide la salida hasta corregirlo."""
    __tablename__ = "vehicle_checklists"
    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"), nullable=True, index=True)
    momento: Mapped[str] = mapped_column(String(10))  # SALIDA / RETORNO
    fecha: Mapped[date] = mapped_column(Date)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    items: Mapped[dict] = mapped_column(JSON, default=dict)  # {código: B / M / NA}
    observaciones: Mapped[str] = mapped_column(Text, default="")
    km: Mapped[float | None] = mapped_column(Float, nullable=True)  # declarado por el chofer
    nn_fallidos: Mapped[list] = mapped_column(JSON, default=list)
    # V18: puntos marcados por el chofer sobre la imagen del vehículo [{x, y, nota}] (coordenadas del dibujo)
    marcas: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    estado: Mapped[str] = mapped_column(String(15), default="REGISTRADO")  # REGISTRADO / VALIDADO / OBSERVADO
    registrado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    registrado_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    validado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    validado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    km_seguridad: Mapped[float | None] = mapped_column(Float, nullable=True)  # kilometraje que registra Seguridad
    nota_seguridad: Mapped[str] = mapped_column(Text, default="")
    # V27: checklist diario (inicio y fin del día) con fotos de adelante y de atrás {adelante, atras}
    fotos: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V79: contraste de Seguridad {items: {código: B/M/NA}, diferencias: [código]} (segunda mirada sobre lo del chofer)
    items_seguridad: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    vehicle = relationship("Vehicle")
    driver = relationship("Driver")
    route = relationship("Route")


class TransportRate(Base):
    """Tarifario de transporte tercero (lo mantiene el Coordinador de Distribución; cada cambio alerta a Gerencia de
    Operaciones y a Administración y Finanzas)."""
    __tablename__ = "transport_rates"
    id: Mapped[int] = mapped_column(primary_key=True)
    proveedor: Mapped[str] = mapped_column(String(160), default="")  # vacío = cualquier proveedor
    tipo_vehiculo: Mapped[str] = mapped_column(String(60), default="")
    origen: Mapped[str] = mapped_column(String(120), default="")
    destino: Mapped[str] = mapped_column(String(120))
    precio: Mapped[float] = mapped_column(Float)  # S/ con IGV por servicio
    vigente: Mapped[bool] = mapped_column(Boolean, default=True)
    historial: Mapped[list] = mapped_column(JSON, default=list)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ThirdPartyTransport(Base):
    """Servicio de transporte tercero: aprobación previa de Gerencia de Operaciones, registro y comparación con el
    tarifario, factura del proveedor (centro de costo y tipo de servicio de SAP), guía remitente, OC de Compras,
    validación y programación de pagos de Administración y Finanzas, con su expediente."""
    __tablename__ = "third_party_transports"
    id: Mapped[int] = mapped_column(primary_key=True)
    estado: Mapped[str] = mapped_column(String(20), default="POR_APROBAR")
    # POR_APROBAR / RECHAZADO / APROBADO / FACTURADO / OC_GENERADA / VALIDADO / PAGO_PARCIAL / PAGADO
    proveedor: Mapped[str] = mapped_column(String(160))
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    motivo: Mapped[str] = mapped_column(String(40), default="DESPACHO VENTA")  # despacho venta / recojo compras / traslado…
    tipo_vehiculo: Mapped[str] = mapped_column(String(60), default="")
    origen: Mapped[str] = mapped_column(String(120), default="")
    destino: Mapped[str] = mapped_column(String(120), default="")
    fecha_servicio: Mapped[date | None] = mapped_column(Date, nullable=True)  # la fecha de la guía
    toneladas: Mapped[float | None] = mapped_column(Float, nullable=True)
    monto: Mapped[float | None] = mapped_column(Float, nullable=True)  # S/ incluido IGV
    tarifa: Mapped[float | None] = mapped_column(Float, nullable=True)
    motivo_sobre_tarifa: Mapped[str] = mapped_column(Text, default="")
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"), nullable=True)
    aprobacion: Mapped[dict] = mapped_column(JSON, default=dict)  # Gerencia de Operaciones antes de contratar
    factura_numero: Mapped[str] = mapped_column(String(40), default="")
    factura_archivo: Mapped[str] = mapped_column(String(250), default="")
    centro_costo: Mapped[str] = mapped_column(String(60), default="")
    tipo_servicio: Mapped[str] = mapped_column(String(60), default="")  # Fletes / Estibas (SAP)
    subtipo_servicio: Mapped[str] = mapped_column(String(80), default="")
    guia_numero: Mapped[str] = mapped_column(String(40), default="")
    guia: Mapped[dict] = mapped_column(JSON, default=dict)  # traída de SAP y validada por Distribución
    oc_numero: Mapped[str] = mapped_column(String(40), default="")
    oc_archivo: Mapped[str] = mapped_column(String(250), default="")
    finanzas: Mapped[dict] = mapped_column(JSON, default=dict)  # {validado_por, ts, observaciones}
    pagos: Mapped[list] = mapped_column(JSON, default=list)  # [{fecha_programada, monto, estado, comprobante, ...}]
    documentos: Mapped[list] = mapped_column(JSON, default=list)
    historial: Mapped[list] = mapped_column(JSON, default=list)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")


class ProviderIncident(Base):
    """Incidencia con un proveedor de transporte tercero (para sus indicadores)."""
    __tablename__ = "provider_incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    proveedor: Mapped[str] = mapped_column(String(160), index=True)
    servicio_id: Mapped[int | None] = mapped_column(ForeignKey("third_party_transports.id"), nullable=True)
    tipo: Mapped[str] = mapped_column(String(40))
    descripcion: Mapped[str] = mapped_column(Text, default="")
    fecha: Mapped[date] = mapped_column(Date)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class AreaBudget(Base):
    """Presupuesto anual del área (modelo «Presupuesto proyectado – Logística»): lo registra el Coordinador de
    Distribución y lo aprueba Administración y Finanzas."""
    __tablename__ = "area_budgets"
    id: Mapped[int] = mapped_column(primary_key=True)
    area: Mapped[str] = mapped_column(String(40))
    anio: Mapped[int] = mapped_column(Integer)
    estado: Mapped[str] = mapped_column(String(15), default="BORRADOR")  # BORRADOR / ENVIADO / APROBADO / OBSERVADO
    aprobacion: Mapped[dict] = mapped_column(JSON, default=dict)
    historial: Mapped[list] = mapped_column(JSON, default=list)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    lines = relationship("BudgetLine", back_populates="budget", cascade="all, delete-orphan", order_by="BudgetLine.id")
    __table_args__ = (UniqueConstraint("area", "anio", name="uq_area_budget"),)


class BudgetLine(Base):
    __tablename__ = "budget_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    budget_id: Mapped[int] = mapped_column(ForeignKey("area_budgets.id"), index=True)
    categoria: Mapped[str] = mapped_column(String(80))
    concepto: Mapped[str] = mapped_column(String(160))
    glosa: Mapped[str] = mapped_column(String(80), default="")  # p. ej. tipo de vehículo
    placa: Mapped[str] = mapped_column(String(20), default="")
    fuente_real: Mapped[str] = mapped_column(String(30), default="MANUAL")  # MANUAL / TERCEROS / MANT_PREVENTIVO / …
    presupuesto: Mapped[dict] = mapped_column(JSON, default=dict)  # {"1": S/, …, "12": S/}
    real: Mapped[dict] = mapped_column(JSON, default=dict)  # real registrado a mano por mes
    budget = relationship("AreaBudget", back_populates="lines")


# ---------------------------------------------------------------------------
# V13 (30-oct-2026): Calidad
# ---------------------------------------------------------------------------
class ReviewRequest(Base):
    """Solicitud de revisión de un lote a Calidad: si está apto para proceso o si va a fumigación (o liberación de un
    lote bloqueado pedida por Almacén). Solo Calidad resuelve."""
    __tablename__ = "review_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    lot_id: Mapped[int] = mapped_column(ForeignKey("stock_lots.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # APTO_PROCESO / FUMIGACION / LIBERACION
    motivo: Mapped[str] = mapped_column(Text, default="")
    estado: Mapped[str] = mapped_column(String(15), default="PENDIENTE")  # PENDIENTE / RESUELTA
    resultado: Mapped[str] = mapped_column(String(20), default="")  # APTO / NO_APTO / A_FUMIGACION / LIBERADO / RECHAZADO
    comentario: Mapped[str] = mapped_column(Text, default="")
    solicitado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    resuelto_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    resuelto_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lot = relationship("StockLot")
    solicitante = relationship("User", foreign_keys=[solicitado_por])


class LineObservation(Base):
    """Observación de Calidad en la línea de proceso: notificación → atención → fin (con motivo); por pallet."""
    __tablename__ = "line_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("production_reports.id"), nullable=True, index=True)
    linea: Mapped[str] = mapped_column(String(20))
    pallets: Mapped[list] = mapped_column(JSON, default=list)  # [{pallet, detalle}]
    descripcion: Mapped[str] = mapped_column(Text)
    fase: Mapped[str] = mapped_column(String(15), default="NOTIFICADA")  # NOTIFICADA / EN_ATENCION / CERRADA
    motivo_cierre: Mapped[str] = mapped_column(Text, default="")
    fotos: Mapped[list] = mapped_column(JSON, default=list)
    historial: Mapped[list] = mapped_column(JSON, default=list)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    report = relationship("ProductionReport")


class MermaValidation(Base):
    """Validación de la merma por Calidad al terminar el proceso: grano bueno y dañado, fotos, conformidad o reproceso."""
    __tablename__ = "merma_validations"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(ForeignKey("production_reports.id"), index=True)
    estado: Mapped[str] = mapped_column(String(20), default="PENDIENTE")  # PENDIENTE / CONFORME / REPROCESO / REPROCESADO
    merma_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    limite_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    grano_bueno_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    grano_danado_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    fotos: Mapped[list] = mapped_column(JSON, default=list)
    observacion: Mapped[str] = mapped_column(Text, default="")
    validado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    validado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reproceso: Mapped[dict] = mapped_column(JSON, default=dict)  # {solicitado_ts, atendido_ts, user, nota}
    # V152: merma fuera de rango: acción correctiva o motivo que registra Producción {texto, user, user_id, ts}
    accion_produccion: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    report = relationship("ProductionReport")


class Inspection(Base):
    """Inspecciones externas (de clientes o certificadoras) e internas: programación → ejecución → resultado, con
    hallazgos que se asignan como tareas a las áreas."""
    __tablename__ = "inspections"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10))  # EXTERNA / INTERNA
    cliente: Mapped[str] = mapped_column(String(160), default="")  # quien la solicitó
    empresa: Mapped[str] = mapped_column(String(160), default="")  # quien la ejecuta
    alcance: Mapped[str] = mapped_column(Text, default="")
    fecha: Mapped[date] = mapped_column(Date)
    hora_inicio: Mapped[str] = mapped_column(String(5), default="")
    fase: Mapped[str] = mapped_column(String(15), default="PROGRAMADA")  # PROGRAMADA / EN_PROCESO / CERRADA
    n_hallazgos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    puntaje: Mapped[float | None] = mapped_column(Float, nullable=True)
    resultado: Mapped[str] = mapped_column(String(15), default="")  # DESAPROBADO / REGULAR / BUENO / MUY_BUENO (o APROBADO sin puntaje)
    fotos_resultado: Mapped[list] = mapped_column(JSON, default=list)
    fotos_hallazgos: Mapped[list] = mapped_column(JSON, default=list)
    hallazgos: Mapped[list] = mapped_column(JSON, default=list)  # [{n, descripcion, area, alert_id, estado}]
    historial: Mapped[list] = mapped_column(JSON, default=list)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ExternalVisit(Base):
    """Visita (o fumigación) de Calidad a un almacén externo: Calidad propone fecha y hora, Almacén confirma o
    reprograma; se suben los hallazgos y se les da seguimiento con tareas a las áreas."""
    __tablename__ = "external_visits"
    id: Mapped[int] = mapped_column(primary_key=True)
    warehouse_code: Mapped[str] = mapped_column(ForeignKey("warehouses.code"))
    tipo: Mapped[str] = mapped_column(String(12), default="VISITA")  # VISITA / FUMIGACION
    propuesta: Mapped[datetime] = mapped_column(DateTime)
    estado: Mapped[str] = mapped_column(String(15), default="PROPUESTA")  # PROPUESTA / CONFIRMADA / REALIZADA / CERRADA
    confirmacion: Mapped[dict] = mapped_column(JSON, default=dict)
    hallazgos: Mapped[list] = mapped_column(JSON, default=list)  # [{n, descripcion, area, alert_id, estado, foto}]
    observacion: Mapped[str] = mapped_column(Text, default="")
    historial: Mapped[list] = mapped_column(JSON, default=list)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    warehouse = relationship("Warehouse")


class ProcessLiquidation(Base):
    """Liquidación de proceso CP-OPE-004 (formato «LIQUIDACIONES 2026», 30-oct-2026), solo Producción. Se prellena con
    los partes que registran los asistentes de producción y se ve por línea, SKU o lote. variante: PR (uno o varios
    procesos: graneal a MP, MP-T S, MP-T L…) o PF (un proceso con costo MO + CIF y costo del desmedro).
    servicio / producto: [{etiqueta, valor}] (campos que se agregan o quitan); procesos: [{titulo, filas: [{proceso,
    calidad, sacos, peso_saco, saldo}], horas, operarios, report_id}]; costos (PF): {mo_seleccion, mo_reproceso,
    costo_hora, cif_reproceso, costo_unidad, costo_kg_desmedro}."""
    __tablename__ = "process_liquidations"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[int] = mapped_column(Integer, unique=True)
    variante: Mapped[str] = mapped_column(String(4), default="PR")
    product_code: Mapped[str] = mapped_column(String(40), index=True)
    lote: Mapped[str] = mapped_column(String(60), default="", index=True)
    linea: Mapped[str] = mapped_column(String(80), default="", index=True)
    fecha: Mapped[date] = mapped_column(Date, default=date.today)
    servicio: Mapped[list] = mapped_column(JSON, default=list)
    producto: Mapped[list] = mapped_column(JSON, default=list)
    procesos: Mapped[list] = mapped_column(JSON, default=list)
    costos: Mapped[dict] = mapped_column(JSON, default=dict)
    fotos: Mapped[list] = mapped_column(JSON, default=list)
    observaciones: Mapped[str] = mapped_column(Text, default="")
    report_ids: Mapped[list] = mapped_column(JSON, default=list)
    estado: Mapped[str] = mapped_column(String(15), default="BORRADOR")  # BORRADOR / CERRADA
    historial: Mapped[list] = mapped_column(JSON, default=list)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")
    product = relationship("Product", primaryjoin="foreign(ProcessLiquidation.product_code) == Product.code", viewonly=True)


# ---------------------------------------------------------------------------
# V22 (06-nov-2026): distribución manual, ausencias, devoluciones, mantenimiento, limpieza y tickets
# ---------------------------------------------------------------------------
class RouteTransfer(Base):
    """Traslado entre almacenes (externos) asignado a una ruta programada: viaja en el mismo vehículo."""
    __tablename__ = "route_transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    route_id: Mapped[int] = mapped_column(ForeignKey("routes.id"), index=True)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("transfers.id"), index=True)
    orden: Mapped[int] = mapped_column(Integer, default=99)
    peso_kg: Mapped[float] = mapped_column(Float, default=0)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    route = relationship("Route")
    transfer = relationship("Transfer")


class Absence(Base):
    """Disponibilidad del personal: vacaciones, descanso médico (rango de fechas), falta justificada (con motivo) o
    injustificada. persona_tipo: DRIVER (chofer), USER (cuenta del sistema) o WORKER (personal sin cuenta)."""
    __tablename__ = "absences"
    id: Mapped[int] = mapped_column(primary_key=True)
    persona_tipo: Mapped[str] = mapped_column(String(10))
    persona_id: Mapped[int] = mapped_column(Integer, index=True)
    nombre: Mapped[str] = mapped_column(String(160), default="")
    area: Mapped[str] = mapped_column(String(40), default="")
    tipo: Mapped[str] = mapped_column(String(25))  # VACACIONES / DESCANSO_MEDICO / FALTA_JUSTIFICADA / FALTA_INJUSTIFICADA / LICENCIA
    desde: Mapped[date] = mapped_column(Date, index=True)
    hasta: Mapped[date] = mapped_column(Date, index=True)
    motivo: Mapped[str] = mapped_column(String(250), default="")
    archivo: Mapped[str] = mapped_column(String(250), default="")
    anulada: Mapped[bool] = mapped_column(Boolean, default=False)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ReturnReceipt(Base):
    """Recepción en almacén de una devolución total o parcial: se contrasta con la guía (cantidad, presentación, daño)
    cuando llega (V23: sin hora de corte); si no hay personal para recibir, queda EN_VEHICULO; con observaciones se sube
    foto o video."""
    __tablename__ = "return_receipts"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("sales_orders.id"), index=True)
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True)
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"), nullable=True)
    tipo: Mapped[str] = mapped_column(String(10), default="TOTAL")  # TOTAL / PARCIAL
    guia_numero: Mapped[str] = mapped_column(String(40), default="")
    esperado: Mapped[list] = mapped_column(JSON, default=list)  # [{line_id, producto, descripcion, presentacion, cantidad}]
    recibido: Mapped[list] = mapped_column(JSON, default=list)  # [{line_id, cantidad, presentacion_ok, danado, detalle}]
    plazo: Mapped[date] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE / CONFORME / OBSERVADA
    observacion: Mapped[str] = mapped_column(Text, default="")
    evidencias: Mapped[list] = mapped_column(JSON, default=list)  # [archivo] fotos o videos
    recibido_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    recibido_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    # V23: sin hora de corte; si no hay personal para recibir, se reporta y la mercadería queda en el vehículo
    # {motivo, user, user_id, ts, vehiculo, evidencias}
    en_vehiculo: Mapped[dict] = mapped_column(JSON, default=dict)
    # V86: el chofer valida lo que devuelve antes de que Almacén reciba {user, ts, lineas: {line_id: cantidad}, observacion}
    chofer: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V86: ingreso registrado en SAP (devolución sobre la OV) {numero, user, ts, observacion}
    sap_ingreso: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    order = relationship("SalesOrder")


class Ticket(Base):
    """Reporte de avería o solicitud desde cualquier perfil: infraestructura (luz, gasfitería, equipos de planta) para
    Mantenimiento, o tintas, laptops, celulares, impresoras y red para Sistemas."""
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    destino: Mapped[str] = mapped_column(String(15))  # MANTENIMIENTO / SISTEMAS
    categoria: Mapped[str] = mapped_column(String(40))
    descripcion: Mapped[str] = mapped_column(Text)
    lugar: Mapped[str] = mapped_column(String(160), default="")
    urgente: Mapped[bool] = mapped_column(Boolean, default=False)
    evidencias: Mapped[list] = mapped_column(JSON, default=list)
    area_origen: Mapped[str] = mapped_column(String(40), default="")
    estado: Mapped[str] = mapped_column(String(15), default="ABIERTO")  # ABIERTO / ASIGNADO / EN_PROCESO / RESUELTO / RECHAZADO
    asignado_worker_id: Mapped[int | None] = mapped_column(ForeignKey("workers.id"), nullable=True)
    asignado_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    work_order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    solucion: Mapped[str] = mapped_column(Text, default="")
    historial: Mapped[list] = mapped_column(JSON, default=list)
    creado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    atendido_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resuelto_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    autor = relationship("User", foreign_keys=[creado_por])
    asignado_worker = relationship("Worker")


class WorkOrder(Base):
    """Trabajo de mantenimiento preventivo o correctivo de una zona o máquina, asignado a un técnico con anticipación
    o el mismo día; fotos antes y después, tiempos y repuestos."""
    __tablename__ = "work_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(12))  # PREVENTIVO / CORRECTIVO
    titulo: Mapped[str] = mapped_column(String(160))
    descripcion: Mapped[str] = mapped_column(Text, default="")
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("sanitation_zones.id"), nullable=True, index=True)
    maquina: Mapped[str] = mapped_column(String(60), default="")  # línea o máquina de producción
    fecha_programada: Mapped[date] = mapped_column(Date, index=True)
    asignado_worker_id: Mapped[int | None] = mapped_column(ForeignKey("workers.id"), nullable=True)
    asignacion: Mapped[str] = mapped_column(String(12), default="EL_DIA")  # ANTICIPADA / EL_DIA
    estado: Mapped[str] = mapped_column(String(12), default="PROGRAMADA")  # PROGRAMADA / ASIGNADA / EN_PROCESO / TERMINADA / CANCELADA
    origen: Mapped[str] = mapped_column(String(12), default="MANUAL")  # CRONOGRAMA / TICKET / MANUAL
    ticket_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fotos_antes: Mapped[list] = mapped_column(JSON, default=list)
    fotos_despues: Mapped[list] = mapped_column(JSON, default=list)
    repuestos: Mapped[list] = mapped_column(JSON, default=list)  # [{pieza, cantidad, costo}]
    costo: Mapped[float | None] = mapped_column(Float, nullable=True)
    observacion: Mapped[str] = mapped_column(Text, default="")
    con_calidad: Mapped[bool] = mapped_column(Boolean, default=False)  # fumigación coordinada con Calidad
    avisos: Mapped[list] = mapped_column(JSON, default=list)  # días de aviso ya enviados
    inicio_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fin_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    zone = relationship("SanitationZone")
    asignado = relationship("Worker")


class MachineLog(Base):
    """Bitácora de máquinas de producción: configuración, calibración, cambio de piezas y ajustes (Mantenimiento)."""
    __tablename__ = "machine_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    maquina: Mapped[str] = mapped_column(String(60), index=True)
    tipo: Mapped[str] = mapped_column(String(15))  # CONFIGURACION / CALIBRACION / CAMBIO_PIEZA / AJUSTE
    detalle: Mapped[str] = mapped_column(Text, default="")
    parametros: Mapped[dict] = mapped_column(JSON, default=dict)
    pieza: Mapped[str] = mapped_column(String(120), default="")
    costo: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidencias: Mapped[list] = mapped_column(JSON, default=list)
    proxima: Mapped[date | None] = mapped_column(Date, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class CleaningAssignment(Base):
    """Limpieza programada: qué zonas limpia cada persona en su jornada y cuántas veces; cada limpieza se marca."""
    __tablename__ = "cleaning_assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("workers.id"), index=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("sanitation_zones.id"), index=True)
    veces: Mapped[int] = mapped_column(Integer, default=1)
    turno: Mapped[str] = mapped_column(String(20), default="")
    checks: Mapped[list] = mapped_column(JSON, default=list)  # [{ts, user, foto}]
    nota: Mapped[str] = mapped_column(String(250), default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    worker = relationship("Worker")
    zone = relationship("SanitationZone")



# ---------------------------------------------------------------------------------------------------------------- V24
class SupplierQuote(Base):
    """V24: cotización de proveedor para compras nacionales (manual o con archivo). Se guardan todas: es el histórico de
    precios por producto que sirve para alertar si una compra está por encima o por debajo de periodos anteriores."""
    __tablename__ = "supplier_quotes"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_code: Mapped[str] = mapped_column(String(40), index=True)
    request_ids: Mapped[list] = mapped_column(JSON, default=list)  # solicitudes a las que responde
    origen: Mapped[str] = mapped_column(String(80), default="")  # mercado / zona de origen
    proveedor: Mapped[str] = mapped_column(String(160))
    fecha_entrega: Mapped[date | None] = mapped_column(Date, nullable=True)
    calidad: Mapped[str] = mapped_column(String(160), default="")
    precio: Mapped[float] = mapped_column(Float)
    moneda: Mapped[str] = mapped_column(String(5), default="PEN")
    um: Mapped[str] = mapped_column(String(20), default="KG")
    cantidad: Mapped[float | None] = mapped_column(Float, nullable=True)
    archivo: Mapped[str] = mapped_column(String(250), default="")
    observacion: Mapped[str] = mapped_column(Text, default="")
    elegida: Mapped[bool] = mapped_column(Boolean, default=False)
    tipo_cambio: Mapped[float | None] = mapped_column(Float, nullable=True)  # TC del día (si es en USD)
    fecha: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class ImportFollowup(Base):
    """V24: seguimiento de importaciones como el cuadro de Importaciones (código SAP, contrato, proveedor, ítem, país,
    contenedores, llegada, días libres, retiro, SENASA, BL, almacén), con gastos extra, contrato e incidencias."""
    __tablename__ = "import_followups"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_sap: Mapped[str] = mapped_column(String(40), default="")  # puede ser «POR CONFIRMAR»
    contrato: Mapped[str] = mapped_column(String(60), index=True)
    proveedor: Mapped[str] = mapped_column(String(160))
    item: Mapped[str] = mapped_column(String(160))
    pais_origen: Mapped[str] = mapped_column(String(60), default="")
    contenedores: Mapped[int] = mapped_column(Integer, default=1)
    kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    fecha_llegada: Mapped[date | None] = mapped_column(Date, nullable=True)
    dias_libres: Mapped[int] = mapped_column(Integer, default=0)
    status_senasa: Mapped[str] = mapped_column(String(60), default="PENDIENTE")
    status_bl: Mapped[str] = mapped_column(String(80), default="PENDIENTE DE LIBERACIÓN DE BL")
    retiro_fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    retiro_real: Mapped[bool] = mapped_column(Boolean, default=False)  # False = fecha tentativa
    almacen_info: Mapped[str] = mapped_column(String(160), default="PENDIENTE")
    precio: Mapped[float | None] = mapped_column(Float, nullable=True)  # precio de compra por UM
    moneda: Mapped[str] = mapped_column(String(5), default="USD")
    um: Mapped[str] = mapped_column(String(20), default="TM")
    fecha_entrega_contrato: Mapped[date | None] = mapped_column(Date, nullable=True)  # embarque/llegada pactada
    penalidad_dia: Mapped[float | None] = mapped_column(Float, nullable=True)  # penalidad pactada por día de atraso
    sobreestadia_dia: Mapped[float | None] = mapped_column(Float, nullable=True)  # costo por contenedor y día
    contrato_archivo: Mapped[str] = mapped_column(String(250), default="")
    gastos: Mapped[list] = mapped_column(JSON, default=list)  # [{tipo, monto, moneda, fecha, detalle, archivo, user}]
    incidencias: Mapped[list] = mapped_column(JSON, default=list)  # [{tipo, detalle, fecha, user}]
    # V25: documentos de la importación [{tipo, archivo, nombre, nota, fecha, user}] e informe de recepción de Calidad
    documentos: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    informe_calidad: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # {modo PDF/GENERADO, archivo, record_id, user, ts}
    # V28: cuándo cambió cada status (SENASA, BL, llegada, retiro) y los retrasos que registra Importaciones
    historial_status: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{campo, de, a, ts, user}]
    retrasos: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{campo, motivo, fecha_antes, fecha_nueva, ts, user}]
    estado: Mapped[str] = mapped_column(String(15), default="EN_TRANSITO")  # EN_TRANSITO / EN_PUERTO / RETIRADO / CERRADO
    # V221: rastreo de la naviera (MSC, HLAG, ONE, ZIM, EGLV, CMA) por número de BL; rastreo = {eta, eta_original, nave,
    # ultima_consulta, fuente, error, eventos: [...], historial: [{ts, eta_antes, eta, nave_antes, nave, fuente}]}
    naviera: Mapped[str] = mapped_column(String(20), default="", server_default="")
    bl_numero: Mapped[str] = mapped_column(String(60), default="", server_default="")
    nave: Mapped[str] = mapped_column(String(120), default="", server_default="")
    rastreo: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V87: todas las columnas del reporte RE001 «BD-IMPO» (agentes, aduana, PFI, embarque, nave, BL, costos y pagos)
    bd: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    clave_bd: Mapped[str] = mapped_column(String(250), default="", server_default="", index=True)  # contrato|ítem|BL
    shipment_id: Mapped[int | None] = mapped_column(ForeignKey("import_shipments.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ExchangeRate(Base):
    """V24: tipo de cambio SUNAT del día (se actualiza solo; si no hay conexión se registra a mano)."""
    __tablename__ = "exchange_rates"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date, unique=True, index=True)
    compra: Mapped[float] = mapped_column(Float)
    venta: Mapped[float] = mapped_column(Float)
    fuente: Mapped[str] = mapped_column(String(40), default="SUNAT")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class CostCenter(Base):
    """V24 (07-nov): centro de costos de la empresa (grupo → área → centro → subcentro). Se carga desde el Excel de
    centros de costo; se usa (opcional) en las OC de compras nacionales, rendiciones de facturas y planillas de movilidad."""
    __tablename__ = "cost_centers"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True, index=True)  # subcentro (o centro si no tiene)
    descripcion: Mapped[str] = mapped_column(String(160))
    grupo: Mapped[str] = mapped_column(String(80), default="")
    area_codigo: Mapped[str] = mapped_column(String(20), default="")
    area: Mapped[str] = mapped_column(String(120), default="")
    centro_codigo: Mapped[str] = mapped_column(String(20), default="")
    centro: Mapped[str] = mapped_column(String(120), default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ExpenseReport(Base):
    """V24 (07-nov): rendición de facturas o planilla de movilidad registrada por Compras nacionales."""
    __tablename__ = "expense_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(15))  # RENDICION / MOVILIDAD
    fecha: Mapped[date] = mapped_column(Date, index=True)
    responsable: Mapped[str] = mapped_column(String(160))
    concepto: Mapped[str] = mapped_column(String(250))
    comprobante: Mapped[str] = mapped_column(String(60), default="")  # factura / boleta / sin comprobante
    proveedor: Mapped[str] = mapped_column(String(160), default="")
    monto: Mapped[float] = mapped_column(Float)
    moneda: Mapped[str] = mapped_column(String(5), default="PEN")
    centro_costo: Mapped[str] = mapped_column(String(20), default="")
    archivo: Mapped[str] = mapped_column(String(250), default="")
    estado: Mapped[str] = mapped_column(String(15), default="REGISTRADA")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------------------
# Simulación integral (ENTORNO DE PRUEBAS, 07-nov-2026)
# ---------------------------------------------------------------------------
class SimRun(Base):
    """Una corrida de la simulación de operación (solo entorno de pruebas). Todo lo que crea o modifica queda en
    SimRecord para poder limpiarlo sin tocar los registros reales."""
    __tablename__ = "sim_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    estado: Mapped[str] = mapped_column(String(15), default="GENERANDO")  # GENERANDO / GENERADA / FALLIDA / LIMPIADA
    dias: Mapped[int] = mapped_column(Integer, default=14)
    semilla: Mapped[int] = mapped_column(Integer, default=0)
    desde: Mapped[date | None] = mapped_column(Date, nullable=True)
    hasta: Mapped[date | None] = mapped_column(Date, nullable=True)
    resumen: Mapped[dict] = mapped_column(JSON, default=dict)  # conteos, pasos con error, funciones no implementadas
    validacion: Mapped[dict] = mapped_column(JSON, default=dict)  # resultado de la validación integral
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    inicio_ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    fin_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    limpiado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SimRecord(Base):
    """Fila creada (CREADO) o fila existente modificada/eliminada (MODIFICADO / ELIMINADO, con sus valores previos) por
    una corrida de la simulación."""
    __tablename__ = "sim_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("sim_runs.id"), index=True)
    tabla: Mapped[str] = mapped_column(String(60), index=True)
    clave: Mapped[str] = mapped_column(String(120))  # clave primaria en JSON
    accion: Mapped[str] = mapped_column(String(12))
    previos: Mapped[dict] = mapped_column(JSON, default=dict)


class WeeklyRevenueNeed(Base):
    """V25 (08-nov-2026): cuánto necesita ingresar la empresa cada semana (lo registra Administración y Finanzas) para que
    Comercial lo vea junto a la meta; si difiere de la meta se registra el motivo de la variación."""
    __tablename__ = "weekly_revenue_needs"
    id: Mapped[int] = mapped_column(primary_key=True)
    semana: Mapped[date] = mapped_column(Date, unique=True, index=True)  # lunes de la semana
    monto: Mapped[float] = mapped_column(Float)
    nota: Mapped[str] = mapped_column(Text, default="")
    variacion_motivo: Mapped[str] = mapped_column(Text, default="")
    historial: Mapped[list] = mapped_column(JSON, default=list)  # cambios [{monto, motivo, user, ts}]
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ChatMessage(Base):
    """V25 (08-nov-2026): chat interno uno a uno entre usuarios (p. ej. para apurar un pendiente). ref: pantalla de la que se
    escribe (enlace interno) para que quien recibe vaya directo a «eso»."""
    __tablename__ = "chat_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    de_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    para_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    texto: Mapped[str] = mapped_column(Text)
    ref_url: Mapped[str] = mapped_column(String(300), default="")
    ref_titulo: Mapped[str] = mapped_column(String(160), default="")
    archivo: Mapped[str] = mapped_column(String(250), default="", server_default="")  # V67: foto adjunta
    leido_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    de = relationship("User", foreign_keys=[de_id])
    para = relationship("User", foreign_keys=[para_id])


class AreaDayOff(Base):
    """V27 (11-nov-2026): día en que un área no labora (lo registra su jefe). Lo programado ese día se replanifica."""
    __tablename__ = "area_days_off"
    id: Mapped[int] = mapped_column(primary_key=True)
    area: Mapped[str] = mapped_column(String(40), index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    motivo: Mapped[str] = mapped_column(Text, default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    replanificado: Mapped[list] = mapped_column(JSON, default=list)  # [{tipo, id, de, a, ts, user}]
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class SunatGuide(Base):
    """V27 (11-nov-2026): guía de remisión emitida directamente en SUNAT (p. ej. cuando SAP falla) que se regulariza:
    se carga el PDF o XML, se une a su OV, el Jefe de Operaciones decide si descontar el inventario y se envía a SAP."""
    __tablename__ = "sunat_guides"
    id: Mapped[int] = mapped_column(primary_key=True)
    serie: Mapped[str] = mapped_column(String(8))
    numero: Mapped[str] = mapped_column(String(12))
    fecha_emision: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_traslado: Mapped[date | None] = mapped_column(Date, nullable=True)
    motivo: Mapped[str] = mapped_column(String(60), default="")
    destinatario_ruc: Mapped[str] = mapped_column(String(15), default="")
    destinatario: Mapped[str] = mapped_column(String(200), default="")
    llegada: Mapped[str] = mapped_column(String(250), default="")
    placa: Mapped[str] = mapped_column(String(15), default="")
    lineas: Mapped[list] = mapped_column(JSON, default=list)  # [{codigo, descripcion, lote, fp, fv, cantidad, um}]
    archivo: Mapped[str] = mapped_column(String(250), default="")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True, index=True)
    sap_ov: Mapped[str] = mapped_column(String(20), default="")  # número de la OV en SAP
    estado: Mapped[str] = mapped_column(String(20), default="REGISTRADA")  # REGISTRADA / ENVIADA_SAP / ANULADA
    inventario: Mapped[dict] = mapped_column(JSON, default=dict)  # {decision YA_DESCONTADO/DESCONTADO, detalle, user, ts}
    sap: Mapped[dict] = mapped_column(JSON, default=dict)  # {estado OK/ERROR, docentry, docnum, error, ts}
    # V35: SAP rechazó la guía por inventario negativo (ya se descontó, p. ej. por reconteo): préstamo pendiente
    # {estado PENDIENTE/INGRESADO, lineas, error, ts, ingreso_id}
    prestamo: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    # V46: observación de quien sube la guía (p. ej. «salió menos») e historial de las ediciones
    observacion: Mapped[str] = mapped_column(Text, default="", server_default="")
    ediciones: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    # V48: modalidad, transportista, conductor, licencia, peso… (panel «Guía de remisión» de la entrega en SAP)
    transporte: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    order = relationship("SalesOrder")
    user = relationship("User")


class FumigationRequest(Base):
    """V27 (11-nov-2026): solicitud de fumigación de Calidad, Producción o Almacén; Calidad aprueba, elige el lugar y la
    fecha de liberación; Almacén confirma con un checklist lo que ingresa a fumigar (lotes completos o en parte)."""
    __tablename__ = "fumigation_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    area: Mapped[str] = mapped_column(String(30))
    motivo: Mapped[str] = mapped_column(Text, default="")
    lineas: Mapped[list] = mapped_column(JSON, default=list)  # [{lot_id, lote, product_code, warehouse_code, cantidad, ingresado}]
    estado: Mapped[str] = mapped_column(String(15), default="SOLICITADA")  # SOLICITADA/APROBADA/RECHAZADA/EN_FUMIGACION
    lugar: Mapped[str] = mapped_column(String(60), default="")
    inicio: Mapped[date | None] = mapped_column(Date, nullable=True)
    liberacion: Mapped[date | None] = mapped_column(Date, nullable=True)
    aprobacion: Mapped[dict] = mapped_column(JSON, default=dict)  # {user, ts, comentario}
    ingreso: Mapped[dict] = mapped_column(JSON, default=dict)  # {user, ts, observacion}
    # V74: {decision: {fumigar, user, ts, comentario}, espacio: [{hay, lugar, user, ts, nota}]}
    flujo: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class OrderCreditNote(Base):
    """V29 (11-nov-2026): nota de crédito de SAP sobre una OV todavía por despachar (p. ej. sobre la factura de reserva o
    la factura emitida desde la OV). La cantidad de la nota se descuenta de lo que falta despachar, se liberan las
    reservas que sobran y el picking ve qué no debe despachar. Una fila por línea de la nota (no se aplica dos veces)."""
    __tablename__ = "ov_notas_credito"
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(40), unique=True)  # DocEntry de la nota : línea
    nc_numero: Mapped[str] = mapped_column(String(40), default="")
    factura: Mapped[str] = mapped_column(String(40), default="")
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    ov_numero: Mapped[str] = mapped_column(String(30), default="", index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True, index=True)
    line_id: Mapped[int | None] = mapped_column(ForeignKey("sales_order_lines.id"), nullable=True)
    product_code: Mapped[str] = mapped_column(String(30), default="")
    cantidad: Mapped[float] = mapped_column(Float, default=0)  # cantidad de la nota de crédito
    aplicada: Mapped[float] = mapped_column(Float, default=0)  # lo que se dejó de despachar en el módulo
    liberado: Mapped[float] = mapped_column(Float, default=0)  # reservas liberadas
    # APLICADA / YA_DESPACHADO (nota posterior al despacho: no cambia el picking) / SIN_OV (la OV no está en el módulo)
    estado: Mapped[str] = mapped_column(String(15), default="APLICADA")
    origen: Mapped[str] = mapped_column(String(20), default="")  # FACTURA_OV / FACTURA_RESERVA / FACTURA_GUIA
    comentario: Mapped[str] = mapped_column(Text, default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    order = relationship("SalesOrder")


class SapOrderLine(Base):
    """V29: fotografía de las órdenes de venta y de servicio de SAP del periodo (abiertas, cerradas y canceladas) para
    la ejecución y la desviación de la demanda. Se reemplaza en cada lectura del rango."""
    __tablename__ = "sap_ordenes"
    id: Mapped[int] = mapped_column(primary_key=True)
    docnum: Mapped[str] = mapped_column(String(20), index=True)
    clase: Mapped[str] = mapped_column(String(10), default="VENTA")  # VENTA / SERVICIO
    serie: Mapped[str] = mapped_column(String(40), default="")
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)  # emisión
    fecha_entrega: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)  # DocDueDate
    cliente: Mapped[str] = mapped_column(String(200), default="")
    estado: Mapped[str] = mapped_column(String(12), default="ABIERTA")  # ABIERTA / CERRADA / CANCELADA
    product_code: Mapped[str] = mapped_column(String(30), default="")
    descripcion: Mapped[str] = mapped_column(String(200), default="")
    cantidad: Mapped[float] = mapped_column(Float, default=0)
    entregado: Mapped[float] = mapped_column(Float, default=0)
    linea_cerrada: Mapped[bool] = mapped_column(Boolean, default=False)
    # V55: valor de la línea en soles (moneda local) sin IGV (LineTotal) y su IGV (TaxTotal), para la venta del mes
    total: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    igv: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class SapReserveInvoiceLine(Base):
    """V30 (12-nov-2026): facturas de reserva de SAP con mercadería aún sin entregar (una fila por línea con saldo). Se
    reemplaza en cada lectura; la aprobación de la Jefatura de Producción para preprogramar se conserva por «clave»."""
    __tablename__ = "sap_facturas_reserva"
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(40), unique=True)  # DocEntry : línea
    numero: Mapped[str] = mapped_column(String(40), default="")  # serie-correlativo
    docnum: Mapped[str] = mapped_column(String(20), default="")
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_entrega: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    cliente: Mapped[str] = mapped_column(String(200), default="")
    codigo_cliente: Mapped[str] = mapped_column(String(30), default="")
    ov_numero: Mapped[str] = mapped_column(String(30), default="", index=True)
    product_code: Mapped[str] = mapped_column(String(30), default="")
    descripcion: Mapped[str] = mapped_column(String(200), default="")
    cantidad: Mapped[float] = mapped_column(Float, default=0)
    pendiente: Mapped[float] = mapped_column(Float, default=0)  # por entregar
    vigente: Mapped[bool] = mapped_column(Boolean, default=True)  # False: ya no figura con saldo en la última lectura
    # aprobación de la Jefatura de Producción para usarla en la preprogramación: {estado APROBADA/RECHAZADA, user, ts, motivo}
    aprobacion: Mapped[dict] = mapped_column(JSON, default=dict)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class SapMovement(Base):
    """V31 (13-nov-2026): movimientos de salida leídos de SAP desde «sap_historial_desde» (julio): guías (entregas a
    clientes) y consumos de producción (emisiones a órdenes de fabricación). Sirven para la conciliación de órdenes
    abiertas y cerradas con sus guías y para la rotación (venta y producción). Una fila por línea de documento."""
    __tablename__ = "sap_movimientos"
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(50), unique=True)  # tipo:DocEntry:línea
    tipo: Mapped[str] = mapped_column(String(10), index=True)  # GUIA / CONSUMO
    docentry: Mapped[int] = mapped_column(Integer, index=True)
    documento: Mapped[str] = mapped_column(String(40), default="")  # serie-correlativo o número
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    ov_numero: Mapped[str] = mapped_column(String(30), default="", index=True)
    orden_fabricacion: Mapped[str] = mapped_column(String(30), default="")
    factura: Mapped[str] = mapped_column(String(40), default="")
    cliente: Mapped[str] = mapped_column(String(200), default="")
    product_code: Mapped[str] = mapped_column(String(30), default="", index=True)
    cantidad: Mapped[float] = mapped_column(Float, default=0)
    # V58: valor de la línea en soles sin IGV (LineTotal) y su IGV (TaxTotal), para lo entregado del mes
    total: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    igv: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class GoodsReceipt(Base):
    """V35 (14-nov-2026): ingreso de mercadería a SAP (entrada de mercancías) que registra la Jefatura de Operaciones, p.
    ej. para el préstamo de stock cuando una guía SUNAT no pasa a SAP por inventario negativo."""
    __tablename__ = "ingresos_mercaderia"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date)
    almacen: Mapped[str] = mapped_column(String(20), default="")
    motivo: Mapped[str] = mapped_column(Text, default="")
    lineas: Mapped[list] = mapped_column(JSON, default=list)  # [{codigo, descripcion, lote, cantidad, fp, fv, precio}]
    guia_id: Mapped[int | None] = mapped_column(ForeignKey("sunat_guides.id"), nullable=True)
    estado: Mapped[str] = mapped_column(String(15), default="REGISTRADO")  # REGISTRADO / EN_SAP / ERROR
    sap: Mapped[dict] = mapped_column(JSON, default=dict)  # {docentry, docnum, error, ts}
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    guia = relationship("SunatGuide")
    user = relationship("User")


class ProductionHistory(Base):
    """V51: registros históricos del Excel CONTROL DE PRODUCCION que no son partes de línea ni asistencia: control de
    merma, MP y calidad 3, desmontajes o transformaciones, requerimientos de MP, suministros y OF de SAP."""
    __tablename__ = "historico_produccion"
    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(30), index=True)
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    codigo: Mapped[str] = mapped_column(String(40), default="")
    descripcion: Mapped[str] = mapped_column(String(250), default="")
    lote: Mapped[str] = mapped_column(String(60), default="")
    linea: Mapped[str] = mapped_column(String(40), default="")
    cantidad: Mapped[float | None] = mapped_column(Float, nullable=True)
    um: Mapped[str] = mapped_column(String(20), default="")
    datos: Mapped[dict] = mapped_column(JSON, default=dict)
    hoja: Mapped[str] = mapped_column(String(60), default="")
    fila: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clave: Mapped[str] = mapped_column(String(120), unique=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class SapBilling(Base):
    """V52: facturas y notas de crédito de SAP (montos en soles, con y sin IGV) para la facturación del mes y los
    indicadores. Se guardan todas, aunque el cliente no esté en el maestro del módulo."""
    __tablename__ = "sap_facturacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(40), unique=True)  # FACTURA:DocEntry / NOTA_CREDITO:DocEntry
    tipo: Mapped[str] = mapped_column(String(15), index=True)
    numero: Mapped[str] = mapped_column(String(40), default="")
    fecha: Mapped[date] = mapped_column(Date, index=True)
    cardcode: Mapped[str] = mapped_column(String(30), default="")
    cliente: Mapped[str] = mapped_column(String(200), default="")
    moneda: Mapped[str] = mapped_column(String(10), default="")
    total: Mapped[float] = mapped_column(Float, default=0)  # DocTotal en soles (moneda local), con IGV
    igv: Mapped[float] = mapped_column(Float, default=0)  # VatSum en soles
    # V70: de qué guías (DocEntry de la entrega) y de qué OV (DocNum) sale la factura, para verla en la OV y el expediente
    origenes: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class SapPurchaseLine(Base):
    """V55: órdenes de compra de SAP (PurchaseOrders), una fila por línea: qué se compró, a quién, cuánto, cuánto se
    recibió y su valor en soles (moneda local), para el indicador de compras y su detalle."""
    __tablename__ = "sap_compras"
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(40), unique=True)  # DocEntry:LineNum
    docentry: Mapped[int] = mapped_column(Integer, index=True)
    docnum: Mapped[str] = mapped_column(String(20), default="")
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    fecha_entrega: Mapped[date | None] = mapped_column(Date, nullable=True)
    cardcode: Mapped[str] = mapped_column(String(30), default="")
    proveedor: Mapped[str] = mapped_column(String(200), default="")
    estado: Mapped[str] = mapped_column(String(12), default="ABIERTA")  # ABIERTA / CERRADA / CANCELADA
    moneda: Mapped[str] = mapped_column(String(10), default="")
    product_code: Mapped[str] = mapped_column(String(30), default="")
    descripcion: Mapped[str] = mapped_column(String(200), default="")
    cantidad: Mapped[float] = mapped_column(Float, default=0)
    recibido: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float, default=0)  # LineTotal en soles, sin IGV
    igv: Mapped[float] = mapped_column(Float, default=0)
    # V59: OC (orden de compra) o RECEPCION (entrada de mercancías de compra) y país del proveedor (nacional/importado)
    tipo: Mapped[str] = mapped_column(String(10), default="OC", server_default="OC", index=True)
    pais: Mapped[str] = mapped_column(String(3), default="", server_default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class Prefactura(Base):
    """V56: factura preparada por el sistema a partir de una guía (entrega) abierta de SAP, o leída de una factura
    emitida en SUNAT (regularización). La revisa y valida el facturador (edita cantidades y precios, quita ítems,
    agrega observación) y recién entonces se crea en SAP, basada en la entrega."""
    __tablename__ = "prefacturas"
    id: Mapped[int] = mapped_column(primary_key=True)
    origen: Mapped[str] = mapped_column(String(10), default="SAP")  # SAP (guía de SAP) / SUNAT (regularización)
    # POR_VALIDAR / OBSERVADA / VALIDADA / ENVIADA_SAP / FACTURADA_EN_SAP / DESCARTADA
    estado: Mapped[str] = mapped_column(String(20), default="POR_VALIDAR", index=True)
    entrega_docentry: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    guia: Mapped[str] = mapped_column(String(40), default="")
    ov_numero: Mapped[str] = mapped_column(String(30), default="")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True, index=True)
    cardcode: Mapped[str] = mapped_column(String(30), default="")
    cliente: Mapped[str] = mapped_column(String(200), default="")
    ruc: Mapped[str] = mapped_column(String(15), default="")
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    moneda: Mapped[str] = mapped_column(String(10), default="")
    serie: Mapped[str] = mapped_column(String(8), default="")  # factura emitida en SUNAT (regularización)
    numero: Mapped[str] = mapped_column(String(12), default="")
    # [{linea (BaseLine), codigo, descripcion, um, cantidad, maximo, precio, descuento, impuesto, almacen}]
    lineas: Mapped[list] = mapped_column(JSON, default=list)
    observacion: Mapped[str] = mapped_column(Text, default="")
    ediciones: Mapped[list] = mapped_column(JSON, default=list)
    sap: Mapped[dict] = mapped_column(JSON, default=dict)  # {estado PENDIENTE/OK/ERROR, docentry, docnum, error, ts}
    archivo: Mapped[str] = mapped_column(String(250), default="")
    total_sunat: Mapped[float | None] = mapped_column(Float, nullable=True)
    # V57: lo que ingresa el facturador (lo demás lo arrastra la guía): forma de pago (condición de pago de SAP),
    # vencimiento y número de orden de compra del cliente
    forma_pago: Mapped[str] = mapped_column(String(80), default="", server_default="")
    forma_pago_codigo: Mapped[int | None] = mapped_column(Integer, nullable=True)
    vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    oc_cliente: Mapped[str] = mapped_column(String(100), default="", server_default="")
    validado_por: Mapped[str] = mapped_column(String(120), default="")
    validado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    order = relationship("SalesOrder", foreign_keys=[order_id], viewonly=True)


class LabelSpec(Base):
    """V66: etiqueta que Calidad indica para despachar un producto (p. ej. marca de terceros): texto, cantidad por bulto y
    foto, por producto y, si aplica, por cliente. Se muestra en el picking para pegarla sin esperar a Calidad."""
    __tablename__ = "label_specs"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_code: Mapped[str] = mapped_column(String(40), index=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True, index=True)
    marca: Mapped[str] = mapped_column(String(120), default="")
    instrucciones: Mapped[str] = mapped_column(Text, default="")
    foto: Mapped[str] = mapped_column(String(250), default="")
    lote: Mapped[str] = mapped_column(String(60), default="", server_default="")  # V74: lote y vencimiento digitados
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    customer = relationship("Customer")


class ReplenishmentAnalysis(Base):
    """V69 (23-nov-2026): análisis adjuntos al informe de reposición (fichas en PDF, presentaciones, Excel) para que
    Gerencia y Compras los vean junto con el informe."""
    __tablename__ = "analisis_reposicion"
    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(200))
    familia: Mapped[str] = mapped_column(String(120), default="")
    comentario: Mapped[str] = mapped_column(String(2000), default="")
    archivos: Mapped[list] = mapped_column(JSON, default=list)  # [{"archivo", "nombre"}]
    vigente: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


# ---------------------------------------------------------------------------
# V81 (29-nov-2026): costos de importación y precios de mercado de compras nacionales
# ---------------------------------------------------------------------------
class ImportCostControl(Base):
    """Control de costos de importación (formato «CONTROL DE IMPORTACIONES»): cotización → contrato cerrado → ingresado
    en SAP. Lo registran el Asistente y el Coordinador de Importaciones."""
    __tablename__ = "import_cost_controls"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha_cotizacion: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_cierre: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_sap: Mapped[date | None] = mapped_column(Date, nullable=True)
    product_code: Mapped[str] = mapped_column(String(30), index=True)
    descripcion: Mapped[str] = mapped_column(String(200), default="", server_default="")
    tipo: Mapped[str] = mapped_column(String(30), default="", server_default="")
    familia: Mapped[str] = mapped_column(String(60), default="", server_default="")
    subfamilia: Mapped[str] = mapped_column(String(60), default="", server_default="")
    proveedor: Mapped[str] = mapped_column(String(160), default="", server_default="")
    estado: Mapped[str] = mapped_column(String(20), default="COTIZACION", server_default="COTIZACION")
    cantidad: Mapped[float | None] = mapped_column(Float, nullable=True)  # en la unidad de «unidad»
    unidad: Mapped[str] = mapped_column(String(4), default="TM", server_default="TM")  # V83: TM o KG
    costo_tm: Mapped[float | None] = mapped_column(Float, nullable=True)  # US$ por TM
    tc: Mapped[float | None] = mapped_column(Float, nullable=True)
    gastos_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # % para «puesto en planta» (6 % en el formato)
    shipment_id: Mapped[int | None] = mapped_column(ForeignKey("import_shipments.id"), nullable=True)
    observacion: Mapped[str] = mapped_column(Text, default="", server_default="")
    historial: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{campo, de, a, user, ts}]
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")
    shipment = relationship("ImportShipment")


class MarketVisit(Base):
    """Visita del Coordinador de Compras nacionales a un mercado o proveedor (puede haber varias por semana)."""
    __tablename__ = "market_visits"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    lugar: Mapped[str] = mapped_column(String(160), default="", server_default="")
    observacion: Mapped[str] = mapped_column(Text, default="", server_default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")
    items = relationship("MarketVisitItem", back_populates="visit", cascade="all, delete-orphan")


class MarketVisitItem(Base):
    """Precio por kg (S/) de un artículo visto en la visita."""
    __tablename__ = "market_visit_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("market_visits.id"), index=True)
    product_code: Mapped[str] = mapped_column(String(30), index=True)
    precio: Mapped[float] = mapped_column(Float)
    proveedor: Mapped[str] = mapped_column(String(160), default="", server_default="")
    observacion: Mapped[str] = mapped_column(String(250), default="", server_default="")
    visit = relationship("MarketVisit", back_populates="items")


class Unpacking(Base):
    """V82: desembalaje de producto terminado (p. ej. un pedido rechazado) para que su contenido vuelva a proceso como
    granel o materia prima. Guarda los lotes de PT que se abren y el lote que resulta, para la trazabilidad."""
    __tablename__ = "unpackings"
    id: Mapped[int] = mapped_column(primary_key=True)
    motivo: Mapped[str] = mapped_column(String(30))
    detalle: Mapped[str] = mapped_column(Text, default="", server_default="")
    order_id: Mapped[int | None] = mapped_column(ForeignKey("sales_orders.id"), nullable=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True)
    producto_destino: Mapped[str] = mapped_column(String(30))
    warehouse_destino: Mapped[str] = mapped_column(String(20))
    estado: Mapped[str] = mapped_column(String(20), default="REGISTRADO", server_default="REGISTRADO")
    # [{lot_id, product_code, lote, warehouse_code, cantidad, kg, fecha_fab, fecha_venc}]
    lineas: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    kg_teoricos: Mapped[float] = mapped_column(Float, default=0, server_default="0")
    calidad: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # {aprobado, user, ts, comentario}
    # {user, ts, kg_recuperado, merma_kg, lote, empaque, observacion}
    ejecucion: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    lot_resultante_id: Mapped[int | None] = mapped_column(ForeignKey("stock_lots.id"), nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    order = relationship("SalesOrder")
    customer = relationship("Customer")
    user = relationship("User")
    lot_resultante = relationship("StockLot")


class PlanMaterialDelivery(Base):
    """V84: entrega de Almacén a Producción de un material que pide el plan (qué y cuándo). Guarda lo entregado, el
    lote y con qué documento quedó el traslado: un traslado del módulo o un traslado hecho en SAP (número de documento),
    y si se verificó en SAP."""
    __tablename__ = "plan_material_deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    entregar_el: Mapped[date] = mapped_column(Date, index=True)
    fecha_produccion: Mapped[date | None] = mapped_column(Date, nullable=True)
    componente: Mapped[str] = mapped_column(String(30), index=True)
    cantidad: Mapped[float] = mapped_column(Float)
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("stock_lots.id"), nullable=True)
    lote: Mapped[str] = mapped_column(String(60), default="", server_default="")
    almacen_origen: Mapped[str] = mapped_column(String(20), default="", server_default="")
    linea: Mapped[str] = mapped_column(String(30), default="", server_default="")
    recibe: Mapped[str] = mapped_column(String(120), default="", server_default="")
    transfer_id: Mapped[int | None] = mapped_column(ForeignKey("transfers.id"), nullable=True)
    sap_docnum: Mapped[str] = mapped_column(String(30), default="", server_default="")
    # verificación en SAP {estado: VERIFICADO / NO_ENCONTRADO / DIFERENCIA / ERROR, docentry, docnum, detalle, user, ts}
    sap: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    observacion: Mapped[str] = mapped_column(Text, default="", server_default="")
    anulado: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # {user, ts, motivo}
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    lot = relationship("StockLot")
    transfer = relationship("Transfer")
    user = relationship("User")


class ReportIssue(Base):
    """V85: cada informe que se abre o descarga lleva un código único (para la auditoría): quién lo generó, cuándo, qué
    informe y con qué filtros, y la huella (SHA-256) del archivo entregado para comprobar que no se alteró."""
    __tablename__ = "report_issues"
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    endpoint: Mapped[str] = mapped_column(String(80))
    titulo: Mapped[str] = mapped_column(String(160), default="", server_default="")
    url: Mapped[str] = mapped_column(String(500), default="", server_default="")
    formato: Mapped[str] = mapped_column(String(10), default="HTML", server_default="HTML")
    huella: Mapped[str] = mapped_column(String(64), default="", server_default="")
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class ClientSkuCode(Base):
    """V86: diccionario de códigos por cliente (maestro de SKUs de Comercial): qué SKU nuestro corresponde a cada
    código y descripción que usa el cliente en su OC, con su afectación y el último precio de SAP. Lo usa la IA para
    convertir la OC en el archivo de carga y el módulo para reconocer el código del cliente."""
    __tablename__ = "client_sku_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    ruc: Mapped[str] = mapped_column(String(15), index=True)
    cliente: Mapped[str] = mapped_column(String(200), default="", server_default="")
    product_code: Mapped[str] = mapped_column(String(30), index=True)
    descripcion_sap: Mapped[str] = mapped_column(String(200), default="", server_default="")
    codigo_cliente: Mapped[str] = mapped_column(String(60), default="", server_default="", index=True)
    descripcion_oc: Mapped[str] = mapped_column(String(250), default="", server_default="")
    afectacion: Mapped[str] = mapped_column(String(12), default="", server_default="")  # IGV / EXO
    ultimo_precio: Mapped[float | None] = mapped_column(Float, nullable=True)
    ultima_compra: Mapped[date | None] = mapped_column(Date, nullable=True)
    estado: Mapped[str] = mapped_column(String(20), default="PENDIENTE", server_default="PENDIENTE")
    notas: Mapped[str] = mapped_column(String(250), default="", server_default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class FumigationVisit(Base):
    """V86: planificación de una fumigación que registra Calidad (producto, unidades, planta o almacén) para que
    Seguridad sepa quién y cuándo llega, y la hora en que el equipo de fumigación ingresa y sale (la registra
    Seguridad en la garita)."""
    __tablename__ = "fumigation_visits"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    hora_prevista: Mapped[str] = mapped_column(String(5), default="", server_default="")
    tipo: Mapped[str] = mapped_column(String(20), default="PRODUCTO", server_default="PRODUCTO")  # PRODUCTO/UNIDADES/PLANTA/ALMACEN
    lugar: Mapped[str] = mapped_column(String(120), default="", server_default="")
    empresa: Mapped[str] = mapped_column(String(120), default="", server_default="")
    observacion: Mapped[str] = mapped_column(Text, default="", server_default="")
    request_id: Mapped[int | None] = mapped_column(ForeignKey("fumigation_requests.id"), nullable=True)
    estado: Mapped[str] = mapped_column(String(15), default="PROGRAMADA", server_default="PROGRAMADA")  # PROGRAMADA/EN_PLANTA/TERMINADA/ANULADA
    ingreso: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # {ts, user, personas, placa, observacion}
    salida: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # {ts, user, observacion}
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class ZoneEquipment(Base):
    """V86: lo que hay en cada zona o punto con bitácora (compresores, tablero o máquina de luz, máquinas, racks…),
    registrado por Mantenimiento para mapear la planta por zona."""
    __tablename__ = "zone_equipment"
    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("sanitation_zones.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(20), default="OTRO", server_default="OTRO")
    codigo: Mapped[str] = mapped_column(String(40), default="", server_default="")
    marca: Mapped[str] = mapped_column(String(80), default="", server_default="")
    nota: Mapped[str] = mapped_column(Text, default="", server_default="")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    zone = relationship("SanitationZone")


class MaintenanceDailyReport(Base):
    """V86: reporte diario de mantenimiento del técnico (formato «REPORTE DIARIO DE MANTENIMIENTO»): el sistema lo arma
    con los trabajos que le asignó su jefe, el técnico lo completa y valida, y queda para el Jefe de Mantenimiento."""
    __tablename__ = "maintenance_daily_reports"
    __table_args__ = (UniqueConstraint("worker_id", "fecha", name="uq_mant_reporte_dia"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    worker_id: Mapped[int] = mapped_column(ForeignKey("workers.id"), index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    # [{work_order_id, hora_inicio, hora_fin, duracion_min, linea, equipo, tipo, descripcion}]
    filas: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    detalle_general: Mapped[str] = mapped_column(Text, default="", server_default="")
    estado: Mapped[str] = mapped_column(String(12), default="BORRADOR", server_default="BORRADOR")  # BORRADOR/VALIDADO/REVISADO
    validado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revisado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revisado_por: Mapped[str] = mapped_column(String(120), default="", server_default="")
    observacion_jefe: Mapped[str] = mapped_column(Text, default="", server_default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    worker = relationship("Worker")


class SapTransferRequest(Base):
    """V86: solicitud de traslado de SAP (InventoryTransferRequests) entre almacenes, incluidos los externos. Abierta
    mientras no se copie a una transferencia de stock; al cerrarse se ve la transferencia y su guía (serie-número)."""
    __tablename__ = "sap_transfer_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    docentry: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    docnum: Mapped[str] = mapped_column(String(20), default="", server_default="")
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    origen: Mapped[str] = mapped_column(String(20), default="", server_default="")
    destino: Mapped[str] = mapped_column(String(20), default="", server_default="")
    tipo: Mapped[str] = mapped_column(String(12), default="INTERNO", server_default="INTERNO")  # RECEPCION / SALIDA / INTERNO
    estado: Mapped[str] = mapped_column(String(10), default="ABIERTA", server_default="ABIERTA")  # ABIERTA / CERRADA
    socio: Mapped[str] = mapped_column(String(200), default="", server_default="")
    comentarios: Mapped[str] = mapped_column(Text, default="", server_default="")
    lineas: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{codigo, descripcion, cantidad, origen, destino}]
    transferencias: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")  # [{docnum, fecha, guia}]
    atencion: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # {user, ts, nota}
    leida_ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ProductionPlanRow(Base):
    """V88 (01-dic-2026): fila del plan de producción tal como Producción la registra en la hoja PROGRAMACION del Excel
    CONTROL DE PRODUCCION (FECHA · SEMANA · # OP · LINEA · PROGRAMADO · EJECUTADO · CLIENTE · PLANIFICADO MP-KG ·
    PRESENTACION · U.M · CODIGO · PRODUCTO · PRESENTACION/GRANEL · CANTIDAD/SACOS · DATOS DE GRANEL · OBSERVACION).
    Se guardan todas las filas, aunque el producto no coincida con el maestro; las que coinciden se enlazan al plan."""
    __tablename__ = "production_plan_rows"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    semana: Mapped[int | None] = mapped_column(Integer, nullable=True)
    op: Mapped[str] = mapped_column(String(30), default="")
    linea: Mapped[str] = mapped_column(String(60), default="")  # como está escrita (p. ej. «R1&R2»)
    line_code: Mapped[str | None] = mapped_column(String(20), nullable=True)  # línea del sistema reconocida
    programado: Mapped[bool] = mapped_column(Boolean, default=False)
    ejecutado: Mapped[str] = mapped_column(String(30), default="")
    cliente: Mapped[str] = mapped_column(String(200), default="")
    planificado_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    presentacion: Mapped[float | None] = mapped_column(Float, nullable=True)
    um: Mapped[str] = mapped_column(String(20), default="")
    codigo: Mapped[str] = mapped_column(String(30), default="")
    producto: Mapped[str] = mapped_column(String(250), default="")
    presentacion_granel: Mapped[float | None] = mapped_column(Float, nullable=True)
    cantidad: Mapped[float | None] = mapped_column(Float, nullable=True)  # CANTIDAD / SACOS
    datos_granel: Mapped[str] = mapped_column(String(250), default="")
    observacion: Mapped[str] = mapped_column(Text, default="")
    product_code: Mapped[str] = mapped_column(String(30), default="")  # artículo reconocido ("" si no coincide)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("production_plans.id", ondelete="SET NULL"), nullable=True)
    avisos: Mapped[list] = mapped_column(JSON, default=list)  # p. ej. «la línea R3 solo genera PT y MQ»
    origen: Mapped[str] = mapped_column(String(10), default="EXCEL")  # EXCEL / MANUAL
    archivo: Mapped[str] = mapped_column(String(200), default="")
    fila: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class SapDocExtra(Base):
    """V88: datos internos de una guía (entrega) o factura de SAP que registra quien la emite: comentarios y campos de
    usuario del panel «Guía de remisión» (transportista, conductor, placa, motivo y modalidad de traslado, fechas, peso…),
    con su descripción de SAP. Se leen de SAP (solo lectura) y se muestran en la guía, la factura y la OV."""
    __tablename__ = "sap_doc_extras"
    id: Mapped[int] = mapped_column(primary_key=True)
    clave: Mapped[str] = mapped_column(String(40), unique=True)  # GUIA:DocEntry / FACTURA:DocEntry / NOTA_CREDITO:…
    tipo: Mapped[str] = mapped_column(String(15), index=True)
    docentry: Mapped[int] = mapped_column(Integer, index=True)
    comentarios: Mapped[str] = mapped_column(Text, default="")
    campos: Mapped[list] = mapped_column(JSON, default=list)  # [{campo, descripcion, valor}]
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)


class ModuleTransferRequest(Base):
    """V103: solicitud de traslado registrada en el módulo (como en SAP: socio, artículo, almacén origen y destino,
    cantidad, tipo de operación y vendedor = quien hace el movimiento) y enviada a SAP como InventoryTransferRequest."""
    __tablename__ = "solicitudes_traslado_modulo"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[date] = mapped_column(Date, default=date.today)
    cardcode: Mapped[str] = mapped_column(String(30), default="", server_default="")
    cardname: Mapped[str] = mapped_column(String(200), default="", server_default="")
    origen: Mapped[str] = mapped_column(String(20), default="", server_default="")
    destino: Mapped[str] = mapped_column(String(20), default="", server_default="")
    lineas: Mapped[list] = mapped_column(JSON, default=list)  # [{codigo, descripcion, cantidad, um, origen, destino}]
    tipo_operacion: Mapped[str] = mapped_column(String(10), default="", server_default="")
    vendedor: Mapped[str] = mapped_column(String(120), default="", server_default="")
    comentarios: Mapped[str] = mapped_column(Text, default="", server_default="")
    estado: Mapped[str] = mapped_column(String(12), default="REGISTRADA", server_default="REGISTRADA")  # REGISTRADA / EN_SAP / ERROR
    sap: Mapped[dict] = mapped_column(JSON, default=dict)  # {docentry, docnum, ts} o {error, ts}
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    user = relationship("User")


class ContainerReport(Base):
    """V133 (05-dic-2026): informe de recepción de contenedores (formato CP-LOG-001 de Logística): datos del almacén y
    del producto, control de recepción, de transporte, de la descarga y de pesos (muestras), fotos y datos adicionales.
    Lo registran Almacén (supervisores 1560 y 1524, coordinación, asistente), Logística, Operaciones y Gerencia."""
    __tablename__ = "container_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(20), default="", index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)  # fecha de recepción
    warehouse_code: Mapped[str] = mapped_column(String(20), default="")
    responsable: Mapped[str] = mapped_column(String(120), default="")
    hora_llegada: Mapped[str] = mapped_column(String(5), default="")
    hora_termino: Mapped[str] = mapped_column(String(5), default="")
    product_code: Mapped[str] = mapped_column(String(30), default="", index=True)
    descripcion: Mapped[str] = mapped_column(String(200), default="")
    proveedor: Mapped[str] = mapped_column(String(160), default="")
    # V248: cliente (de los clientes de SAP en el módulo, escrito a mano o añadido a la lista de contenedores)
    cliente: Mapped[str] = mapped_column(String(200), default="", server_default="")
    procedencia: Mapped[str] = mapped_column(String(80), default="")
    lote: Mapped[str] = mapped_column(String(60), default="")
    calidad: Mapped[str] = mapped_column(String(60), default="")
    fecha_produccion: Mapped[date | None] = mapped_column(Date, nullable=True)
    fecha_vencimiento: Mapped[date | None] = mapped_column(Date, nullable=True)
    empaque_primario: Mapped[str] = mapped_column(String(80), default="")
    empaque_secundario: Mapped[str] = mapped_column(String(80), default="")
    # {ticket_kg, bultos, peso_saco_vacio, peso_neto, bultos_nc, observacion}
    recepcion: Mapped[dict] = mapped_column(JSON, default=dict)
    # {transporte, contenedor, precinto, tamano, observacion}
    transporte: Mapped[dict] = mapped_column(JSON, default=dict)
    # {cuadrilla, tipo, costo_ton, costo_contenedor, observacion}
    descarga: Mapped[dict] = mapped_column(JSON, default=dict)
    peso_ideal: Mapped[float | None] = mapped_column(Float, nullable=True)
    muestras: Mapped[list] = mapped_column(JSON, default=list)  # pesos brutos (kg) de las muestras
    referencias: Mapped[str] = mapped_column(Text, default="")  # referencias gráficas de las observaciones
    datos_adicionales: Mapped[str] = mapped_column(Text, default="")
    fotos: Mapped[list] = mapped_column(JSON, default=list)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    actualizado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actualizado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user = relationship("User", foreign_keys=[user_id])


class EstibaReport(Base):
    """V141 (07-dic-2026): informe de trabajos de externos – estiba (formato CP-LOG-002 de Logística): servicio, cantidad
    y peso, costo por tonelada, cuadrilla, tipo de operación, motivo, almacén, cliente o proveedor, estado y documento
    (factura: neto + IGV; recibo: con o sin retención del impuesto a la renta). Lo registran todos los perfiles de
    Almacén, el Jefe de Logística, el Jefe de Operaciones y el Coordinador y el Asistente de Distribución."""
    __tablename__ = "estiba_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(String(20), default="", index=True)
    fecha: Mapped[date] = mapped_column(Date, index=True)  # fecha del servicio
    product_code: Mapped[str] = mapped_column(String(30), default="")
    descripcion: Mapped[str] = mapped_column(String(200), default="")  # producto o servicio
    cantidad: Mapped[float | None] = mapped_column(Float, nullable=True)  # sacos o paquetes
    peso_presentacion: Mapped[float | None] = mapped_column(Float, nullable=True)  # kg por saco o paquete
    # V144: varias mercaderías en un mismo servicio: [{product_code, descripcion, cantidad, peso_presentacion}]
    # (la primera también queda en product_code, descripcion, cantidad y peso_presentacion)
    lineas: Mapped[list] = mapped_column(JSON, default=list, server_default="[]")
    costo_tn: Mapped[float | None] = mapped_column(Float, nullable=True)  # S/ por tonelada
    cuadrilla: Mapped[str] = mapped_column(String(120), default="")  # cuadrilla o proveedor
    tipo_operacion: Mapped[str] = mapped_column(String(80), default="")
    motivo: Mapped[str] = mapped_column(String(80), default="")
    warehouse_code: Mapped[str] = mapped_column(String(20), default="")
    responsable: Mapped[str] = mapped_column(String(120), default="")
    cliente_proveedor: Mapped[str] = mapped_column(String(160), default="")
    estado: Mapped[str] = mapped_column(String(20), default="REGISTRADO", index=True)
    documento_numero: Mapped[str] = mapped_column(String(40), default="")  # número de guía o factura
    tipo_documento: Mapped[str] = mapped_column(String(20), default="")  # FACTURA o RECIBO
    con_retencion: Mapped[bool] = mapped_column(Boolean, default=False)  # recibo con retención del impuesto a la renta
    igv_pct: Mapped[float] = mapped_column(Float, default=18.0)  # tasa vigente al registrar
    retencion_pct: Mapped[float] = mapped_column(Float, default=8.0)  # tasa vigente al registrar
    observacion: Mapped[str] = mapped_column(Text, default="")
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=now)
    actualizado_por: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actualizado_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user = relationship("User", foreign_keys=[user_id])
