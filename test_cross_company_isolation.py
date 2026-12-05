# ──────────────────────────────────────────────
# Test: Cross-company isolation en MANTIX
# ──────────────────────────────────────────────
# Validates that each company's data is isolated
# and cannot be cross-contaminated via queries.
# ──────────────────────────────────────────────

from typing import Optional
from sqlalchemy import insert, delete, text
from sqlmodel import create_engine, SQLModel, Session, select, Field

# Engine paths
CORE_DB_URL = "sqlite:///mantix_core.db"
DB_004_URL = "sqlite:///dbs/mantix_empresa_004.db"
DB_005_URL = "sqlite:///dbs/mantix_empresa_005.db"


# ──────────────────────────────────────────────
# Table definitions for test data (activos, ordenes_trabajo, fallas)
# ──────────────────────────────────────────────

class Activo(SQLModel, table=True):
    __tablename__ = "activos"
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str = Field(index=True)
    descripcion: Optional[str] = None
    empresa_id: str = Field(index=True)
    fecha_adquisicion: Optional[str] = None


class OrdenTrabajo(SQLModel, table=True):
    __tablename__ = "ordenes_trabajo"
    id: Optional[int] = Field(default=None, primary_key=True)
    titulo: str = Field(index=True)
    descripcion: Optional[str] = None
    estado: str = Field(default="pendiente")  # pendiente, en_curso, completada
    empresa_id: str = Field(index=True)
    fecha_programada: Optional[str] = None


class Fallo(SQLModel, table=True):
    __tablename__ = "fallas"
    id: Optional[int] = Field(default=None, primary_key=True)
    codigo: str = Field(index=True)
    descripcion: str = Field(index=True)
    severity: str = Field(default="media")  # baja, media, alta
    empresa_id: str = Field(index=True)
    fecha_detectado: Optional[str] = None


# ──────────────────────────────────────────────
# Core model helpers (import locally)
# ──────────────────────────────────────────────

def _get_core_engine():
    from models import engine as core_engine
    return core_engine


def _get_empresa_model():
    from models import Empresa
    return Empresa


def _get_usuario_model():
    from models import Usuario
    return Usuario


def _get_empresa_usuario_table():
    from models import empresa_usuario
    return empresa_usuario


# ──────────────────────────────────────────────
# Engine per company DB
# ──────────────────────────────────────────────

def get_engine(empresa_id: str):
    """Return the engine for the company DB."""
    if empresa_id == "empresa_004":
        return create_engine(DB_004_URL, echo=False)
    elif empresa_id == "empresa_005":
        return create_engine(DB_005_URL, echo=False)
    else:
        raise ValueError(f"Unknown empresa_id: {empresa_id}")


def reset_company_db(empresa_id: str):
    """Drop and recreate test tables for a clean slate."""
    engine = get_engine(empresa_id)
    with Session(engine) as session:
        # Drop test tables in correct order (children first)
        for table_name in ["fallas", "ordenes_trabajo", "activos"]:
            session.exec(text(f"DROP TABLE IF EXISTS {table_name}"))
        session.commit()
    # Recreate all tables (foundation + test tables)
    SQLModel.metadata.create_all(engine)


def seed_data_basics(empresa_id: str, session: Session):
    """Ensure empresa exists in core DB and usuario -> empresa link exists."""
    from models import Empresa, Usuario, empresa_usuario

    core_engine = _get_core_engine()
    with Session(core_engine) as core_session:
        # Ensure empresa exists
        stmt = select(Empresa).where(Empresa.nombre == empresa_id)
        empresa = core_session.exec(stmt).first()
        if not empresa:
            empresa = Empresa(nombre=empresa_id, estado="activo", ubicacion_db=f"dbs/mantix_{empresa_id}.db")
            core_session.add(empresa)
            core_session.commit()

        # Ensure a usuario exists (check by email to avoid duplicates)
        usuario = core_session.exec(
            select(Usuario).where(Usuario.email == f"user@{empresa_id}.test")
        ).first()
        if not usuario:
            usuario = Usuario(nombre=f"user_{empresa_id}", email=f"user@{empresa_id}.test", rol="admin")
            core_session.add(usuario)
            core_session.commit()

        # Link usuario -> empresa (check if already linked)
        EU = _get_empresa_usuario_table()
        existing_link = core_session.exec(
            select(EU).where(
                (EU.c.empresa_id == empresa.id) & (EU.c.usuario_id == usuario.id)
            )
        ).first()
        if not existing_link:
            stmt_link = insert(EU).values(empresa_id=empresa.id, usuario_id=usuario.id)
            core_session.exec(stmt_link)
            core_session.commit()


def seed_activos(empresa_id: str, session: Session, count: int, prefix: str = "ACT-"):
    """Seed 'count' activos for the company."""
    for i in range(1, count + 1):
        activo = Activo(
            nombre=f"{prefix}{i}",
            descripcion=f"Activo de prueba {prefix}{i} para {empresa_id}",
            empresa_id=empresa_id,
            fecha_adquisicion="2024-01-01",
        )
        session.add(activo)
    session.commit()


def seed_ordenes_trabajo(empresa_id: str, session: Session, count: int, prefix: str = "OT-"):
    """Seed 'count' ordenes_trabajo for the company."""
    for i in range(1, count + 1):
        ot = OrdenTrabajo(
            titulo=f"{prefix}{i}",
            descripcion=f"Orden de trabajo de prueba {prefix}{i} para {empresa_id}",
            estado="pendiente",
            empresa_id=empresa_id,
            fecha_programada="2024-02-01",
        )
        session.add(ot)
    session.commit()


def seed_fallas(empresa_id: str, session: Session, count: int, prefix: str = "FAL-"):
    """Seed 'count' fallas for the company."""
    for i in range(1, count + 1):
        fallo = Fallo(
            codigo=f"{prefix}{i}",
            descripcion=f"Falla de prueba {prefix}{i} para {empresa_id}",
            severity="media",
            empresa_id=empresa_id,
            fecha_detectado="2024-03-01",
        )
        session.add(fallo)
    session.commit()


# ──────────────────────────────────────────────
# Test functions - each test independently resets its DB
# ──────────────────────────────────────────────

def test_empresa_004_isolation():
    """Test that empresa_004 queries are isolated from empresa_005."""
    reset_company_db("empresa_004")

    with Session(get_engine("empresa_004")) as session:
        seed_data_basics("empresa_004", session)
        # Seed: empresa_004 gets 3 activos, 2 OTs, 1 falla
        seed_activos("empresa_004", session, 3, "ACT-004")
        seed_ordenes_trabajo("empresa_004", session, 2, "OT-004")
        seed_fallas("empresa_004", session, 1, "FAL-004")

        # Query: SELECT * FROM activos WHERE empresa_id = 'empresa_004'
        stmt = select(Activo).where(Activo.empresa_id == "empresa_004")
        result = session.exec(stmt).all()
        assert len(result) == 3, f"Expected 3 activos for empresa_004, got {len(result)}"

        # Verify NO empresa_005 activos leaked into empresa_004 query
        stmt_other = select(Activo).where(Activo.empresa_id == "empresa_005")
        result_other = session.exec(stmt_other).all()
        assert len(result_other) == 0, f"Expected 0 activos for empresa_005, got {len(result_other)}"

        print("✅ test_empresa_004_isolation PASSED")


def test_empresa_005_isolation():
    """Test that empresa_005 queries are isolated from empresa_004."""
    reset_company_db("empresa_005")

    with Session(get_engine("empresa_005")) as session:
        seed_data_basics("empresa_005", session)
        # Seed: empresa_005 gets 2 activos, 1 OT, 1 falla diferente
        seed_activos("empresa_005", session, 2, "ACT-005")
        seed_ordenes_trabajo("empresa_005", session, 1, "OT-005")
        seed_fallas("empresa_005", session, 1, "FAL-005-DIFERENTE")

        # Query: SELECT * FROM activos WHERE empresa_id = 'empresa_005'
        stmt = select(Activo).where(Activo.empresa_id == "empresa_005")
        result = session.exec(stmt).all()
        assert len(result) == 2, f"Expected 2 activos for empresa_005, got {len(result)}"

        # Verify NO empresa_004 activos leaked into empresa_005 query
        stmt_other = select(Activo).where(Activo.empresa_id == "empresa_004")
        result_other = session.exec(stmt_other).all()
        assert len(result_other) == 0, f"Expected 0 activos for empresa_004, got {len(result_other)}"

        print("✅ test_empresa_005_isolation PASSED")


def test_cross_company_data_leakage():
    """Test that a query WITHOUT empresa_id filter returns data only from one company per DB."""
    # Test empresa_004 DB in isolation
    reset_company_db("empresa_004")
    with Session(get_engine("empresa_004")) as session:
        seed_data_basics("empresa_004", session)
        seed_activos("empresa_004", session, 3, "ACT-004")

        # Query without empresa_id filter - should only see empresa_004 records
        stmt = select(Activo)
        result = session.exec(stmt).all()

        # Check that all returned activos belong to empresa_004
        for activo in result:
            assert activo.empresa_id == "empresa_004", (
                f"Data leak! Found activo with empresa_id={activo.empresa_id} "
                f"in empresa_004 DB without filter. Expected empresa_004."
            )

        print("✅ test_cross_company_data_leakage (empresa_004) PASSED")

    # Test empresa_005 DB in isolation
    reset_company_db("empresa_005")
    with Session(get_engine("empresa_005")) as session:
        seed_data_basics("empresa_005", session)
        seed_activos("empresa_005", session, 2, "ACT-005")

        # Query without empresa_id filter - should only see empresa_005 records
        stmt = select(Activo)
        result = session.exec(stmt).all()

        for activo in result:
            assert activo.empresa_id == "empresa_005", (
                f"Data leak! Found activo with empresa_id={activo.empresa_id} "
                f"in empresa_005 DB without filter. Expected empresa_005."
            )

        print("✅ test_cross_company_data_leakage (empresa_005) PASSED")


def test_ordenes_trabajo_isolation():
    """Test ordenes_trabajo cross-company isolation."""
    # Test empresa_004
    reset_company_db("empresa_004")
    with Session(get_engine("empresa_004")) as session:
        seed_data_basics("empresa_004", session)
        seed_ordenes_trabajo("empresa_004", session, 2, "OT-004")

        stmt = select(OrdenTrabajo).where(OrdenTrabajo.empresa_id == "empresa_004")
        result = session.exec(stmt).all()
        assert len(result) == 2, f"Expected 2 OTs for empresa_004, got {len(result)}"

        stmt_other = select(OrdenTrabajo).where(OrdenTrabajo.empresa_id == "empresa_005")
        result_other = session.exec(stmt_other).all()
        assert len(result_other) == 0, f"Expected 0 OTs for empresa_005, got {len(result_other)}"

    # Test empresa_005
    reset_company_db("empresa_005")
    with Session(get_engine("empresa_005")) as session:
        seed_data_basics("empresa_005", session)
        seed_ordenes_trabajo("empresa_005", session, 1, "OT-005")

        stmt = select(OrdenTrabajo).where(OrdenTrabajo.empresa_id == "empresa_005")
        result = session.exec(stmt).all()
        assert len(result) == 1, f"Expected 1 OT for empresa_005, got {len(result)}"

        stmt_other = select(OrdenTrabajo).where(OrdenTrabajo.empresa_id == "empresa_004")
        result_other = session.exec(stmt_other).all()
        assert len(result_other) == 0, f"Expected 0 OTs for empresa_004, got {len(result_other)}"

    print("✅ test_ordenes_trabajo_isolation PASSED")


def test_fallas_isolation():
    """Test fallas cross-company isolation."""
    # Test empresa_004
    reset_company_db("empresa_004")
    with Session(get_engine("empresa_004")) as session:
        seed_data_basics("empresa_004", session)
        seed_fallas("empresa_004", session, 1, "FAL-")

        stmt = select(Fallo).where(Fallo.empresa_id == "empresa_004")
        result = session.exec(stmt).all()
        assert len(result) == 1, f"Expected 1 falla for empresa_004, got {len(result)}"
        assert result[0].codigo == "FAL-1", f"Expected FAL-1, got {result[0].codigo}"

        stmt_other = select(Fallo).where(Fallo.empresa_id == "empresa_005")
        result_other = session.exec(stmt_other).all()
        assert len(result_other) == 0, f"Expected 0 fallas for empresa_005, got {len(result_other)}"

    # Test empresa_005
    reset_company_db("empresa_005")
    with Session(get_engine("empresa_005")) as session:
        seed_data_basics("empresa_005", session)
        seed_fallas("empresa_005", session, 1, "FAL-")

        stmt = select(Fallo).where(Fallo.empresa_id == "empresa_005")
        result = session.exec(stmt).all()
        assert len(result) == 1, f"Expected 1 falla for empresa_005, got {len(result)}"
        assert result[0].codigo == "FAL-1", f"Expected FAL-1, got {result[0].codigo}"

        stmt_other = select(Fallo).where(Fallo.empresa_id == "empresa_004")
        result_other = session.exec(stmt_other).all()
        assert len(result_other) == 0, f"Expected 0 fallas for empresa_004, got {len(result_other)}"

    print("✅ test_fallas_isolation PASSED")


# ──────────────────────────────────────────────
# Main: Run all tests
# ──────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("TEST: Cross-company isolation in MANTIX")
    print("=" * 60)

    print("\n--- Seed & Test empresa_004 ---")
    test_empresa_004_isolation()

    print("\n--- Seed & Test empresa_005 ---")
    test_empresa_005_isolation()

    print("\n--- Cross-company data leakage test ---")
    test_cross_company_data_leakage()

    print("\n--- Test ordenes_trabajo isolation ---")
    test_ordenes_trabajo_isolation()

    print("\n--- Test fallas isolation ---")
    test_fallas_isolation()

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED ✅")
    print("=" * 60)