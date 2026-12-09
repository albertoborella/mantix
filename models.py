from datetime import datetime, date, timezone
from typing import List, Optional
from sqlmodel import SQLModel, Field, Relationship, create_engine
from sqlalchemy import Table, Column, ForeignKey, CheckConstraint
from sqlalchemy.orm import validates
from passlib.context import CryptContext

# Password hashing
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


class Empresa(SQLModel, table=True):
    __tablename__ = "empresas"

    empresa_id: int = Field(default=None, primary_key=True)
    nombre: str = Field(index=True, unique=True)
    estado: str = Field(default="activo", nullable=False)
    ubicacion_db: str = Field(default="dbs/mantix_empresa_.db", nullable=False)
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relación uno-a-muchos con Usuario (una empresa tiene muchos usuarios)
    usuarios: List["Usuario"] = Relationship(back_populates="empresa")
    # Relación uno-a-muchos con Activo
    activos: List["Activo"] = Relationship(back_populates="empresa")
    # Relación uno-a-muchos con Sector
    sectores: List["Sector"] = Relationship(back_populates="empresa")
    # Relación uno-a-muchos con Tipo
    tipos: List["Tipo"] = Relationship(back_populates="empresa")


class Usuario(SQLModel, table=True):
    __tablename__ = "usuarios"

    usuario_id: int = Field(default=None, primary_key=True)
    nombre: str = Field(nullable=False)
    email: str = Field(nullable=False, unique=True)
    password_hash: str = Field(nullable=False)
    rol: str = Field(default="operador", nullable=False)  # 'admin' | 'operador'
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    empresa_id: Optional[int] = Field(default=None, foreign_key="empresas.empresa_id")  # NULL = admin (accede a todas)

    # Relación many-to-one con Empresa (un usuario = una empresa; admin = NULL)
    empresa: Optional["Empresa"] = Relationship(back_populates="usuarios")

    # Relación one-to-many con OrdenTrabajo (un usuario tiene muchas OTs asignadas)
    ordenes_trabajo_asignadas: List["OrdenTrabajo"] = Relationship(back_populates="responsable")


# Tabla de asociación N:N: empresa_usuario
empresa_usuario = Table(
    "empresa_usuario",
    SQLModel.metadata,
    Column("empresa_id", ForeignKey("empresas.empresa_id"), primary_key=True),
    Column("usuario_id", ForeignKey("usuarios.usuario_id"), primary_key=True),
)


class Activo(SQLModel, table=True):
    __tablename__ = "activos"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('operativo', 'mantenimiento', 'dado_de_baja', 'reserva')",
            name="check_estado_valor",
        ),
    )

    activo_id: int = Field(default=None, primary_key=True)
    nombre: str = Field(nullable=False)
    tipo_id: Optional[int] = Field(
        default=None, foreign_key="tipos.tipo_id", nullable=True
    )
    empresa_id: int = Field(
        default=None, foreign_key="empresas.empresa_id", nullable=False
    )
    sector_id: int = Field(default=None, foreign_key="sectores.sector_id", nullable=True)
    fecha_adquisicion: date = Field(default_factory=lambda: datetime.now().date())
    estado: str = Field(default="operativo", nullable=False)
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relación con Empresa
    empresa: "Empresa" = Relationship(back_populates="activos")

    # Relación con Tipo (opcional)
    tipo: "Tipo" = Relationship(back_populates="activos")

    # Relaciones con OrdenTrabajo (uno-a-muchos: un activo tiene muchas ordenes de trabajo)
    ordenes_trabajo: List["OrdenTrabajo"] = Relationship(back_populates="activo")

    # Relación con PlanMantenimiento (uno-a-muchos: un activo tiene muchos planes)
    planes_mantenimiento: list["PlanMantenimiento"] = Relationship(back_populates="activo")

    # Relación con Sector (opcional)
    sector: "Sector" = Relationship(back_populates="activos")


class Sector(SQLModel, table=True):
    sector_id: int = Field(default=None, primary_key=True)
    nombre: str = Field(nullable=False)
    descripcion: Optional[str] = Field(default=None, nullable=True)
    empresa_id: int = Field(default=None, foreign_key="empresas.empresa_id", nullable=False)
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relación con Empresa
    empresa: "Empresa" = Relationship(back_populates="sectores")

    # Relación opcional con Activo (un sector tiene muchos activos)
    activos: list["Activo"] = Relationship(back_populates="sector")

    # Configuración de tabla
    __tablename__ = "sectores"


class Tipo(SQLModel, table=True):
    tipo_id: int = Field(default=None, primary_key=True)
    nombre: str = Field(nullable=False)
    descripcion: Optional[str] = Field(default=None, nullable=True)
    empresa_id: int = Field(default=None, foreign_key="empresas.empresa_id", nullable=False)
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relación con Empresa
    empresa: "Empresa" = Relationship(back_populates="tipos")

    # Relación opcional con Activo (un tipo puede tener muchos activos)
    activos: list["Activo"] = Relationship(back_populates="tipo")

    # Configuración de tabla
    __tablename__ = "tipos"


class PlanMantenimiento(SQLModel, table=True):
    __tablename__ = "planes_mantenimiento"

    plan_mantenimiento_id: int = Field(default=None, primary_key=True)
    activo_id: int = Field(default=None, foreign_key="activos.activo_id", nullable=False)
    frecuencia_tiempo: Optional[int] = Field(default=None, nullable=True)
    frecuencia_uso: Optional[int] = Field(default=None, nullable=True)
    proximo_mantenimiento: date = Field(default=None, nullable=False)
    ultimo_mantenimiento: Optional[date] = Field(default=None, nullable=True)
    estado: str = Field(default="programado", nullable=False)
    notas: Optional[str] = Field(default=None, nullable=True)
    fecha_creacion: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relación con Activo
    activo: "Activo" = Relationship(back_populates="planes_mantenimiento")

    # Relaciones con OrdenTrabajo (uno-a-muchos: un plan de mantenimiento tiene muchas ordenes de trabajo)
    ordenes_trabajo: List["OrdenTrabajo"] = Relationship(back_populates="plan_mantenimiento")


class OrdenTrabajo(SQLModel, table=True):
    __tablename__ = "ordenes_trabajo"

    orden_trabajo_id: int = Field(default=None, primary_key=True)
    activo_id: int = Field(
        default=None, foreign_key="activos.activo_id", nullable=False
    )
    responsable_id: int = Field(
        default=None, foreign_key="usuarios.usuario_id", nullable=False
    )
    plan_mantenimiento_id: Optional[int] = Field(
        default=None,
        foreign_key="planes_mantenimiento.plan_mantenimiento_id",
        nullable=True,
    )
    fecha_inicio: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc), nullable=False
    )
    fecha_fin: Optional[datetime] = Field(default=None, nullable=True)
    estado: str = Field(
        default="pendiente",
        nullable=False,
    )
    descripcion_tareas: str = Field(nullable=False)
    priority: int = Field(default=3, ge=1, le=5)
    fecha_creacion: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    # Restricción CHECK para validar valores permitidos de estado
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'en_curso', 'finalizada')",
            name="check_orden_trabajo_estado",
        ),
        # Restricción CHECK para validar priority entre 1 y 5
        CheckConstraint("priority >= 1 AND priority <= 5", name="check_orden_trabajo_priority"),
    )

    # Relaciones
    activo: "Activo" = Relationship(back_populates="ordenes_trabajo")
    responsable: "Usuario" = Relationship(back_populates="ordenes_trabajo_asignadas")
    plan_mantenimiento: Optional["PlanMantenimiento"] = Relationship(
        back_populates="ordenes_trabajo"
    )

    @validates("estado")
    def validate_estado_transition(self, key, value: str) -> str:
        """Validar que el flujo de estado sea unidireccional: pendiente -> en_curso -> finalizada."""
        # Obtener el estado actual de la instancia si existe
        current_state = getattr(self, "estado", None)

        # Si es la primera vez que se establece el estado (valor por defecto o nuevo)
        if current_state is None:
            return value

        # Flujo unidireccional: no se permiten transiciones inversas
        if current_state == "finalizada" and value != "finalizada":
            raise ValueError(
                "No se puede cambiar el estado de 'finalizada' a otro valor"
            )
        if current_state == "en_curso" and value == "pendiente":
            raise ValueError(
                "No se puede retroceder el estado a 'pendiente'"
            )
        if current_state == "pendiente" and value == "finalizada":
            # Permitir salto directo de pendiente a finalizada en casos especiales
            # o forzar el paso por en_curso. Por defecto, permitimos.
            pass

        return value


# Motor y creación de tablas
engine = create_engine("sqlite:///mantix_core.db", echo=False)


def crear_tablas() -> None:
    """Crear todas las tablas en mantix_core.db si no existen."""
    SQLModel.metadata.create_all(engine)


if __name__ == "__main__":
    crear_tablas()
    # Verificar qué tablas se crearon
    from sqlmodel import inspect
    inspector = inspect(engine)
    tablas = inspector.get_table_names()
    print("✅ Tablas creadas en mantix_core.db:")
    for t in sorted(tablas):
        print(f"   - {t}")
# ──────────────────────────────────────────────
# Modelo: Fallo
# ──────────────────────────────────────────────
class Fallo(SQLModel, table=True):
    __tablename__ = "fallas"
    fallo_id: int = Field(default=None, primary_key=True)
    codigo: str = Field(index=True)
    descripcion: str = Field(index=True)
    severity: str = Field(default="media")  # baja, media, alta
    empresa_id: int = Field(index=True)
    activo_id: Optional[int] = None
    fecha_detectado: Optional[str] = None
    fecha_creacion: Optional[str] = None
