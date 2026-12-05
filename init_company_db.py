#!/usr/bin/env python3
"""
Script de inicialización de tablas por empresa nueva.

Usage:
    python init_company_db.py empresa_004

Steps:
  1. Verifica que la empresa existe en mantix_core.db (tabla empresas)
  2. Verifica que el archivo SQLite mantix_empresa_004.db NO existe (evita sobrescribir)
  3. Crea el directorio /home/aborella/mantix/dbs/ si no existe
  4. Crea mantix_empresa_004.db con las 7 tablas foundation vía SQLModel create_all()
  5. Actualiza la tabla empresas en mantix_core.db:
       - ubicacion_db = ./dbs/mantix_empresa_004.db
       - estado = 'activo'
"""

import sys
import os
import shutil
from pathlib import Path

from sqlmodel import create_engine, SQLModel, Session, select

from models import BaseModel, Empresa, Usuario, empresa_usuario


# Rutas fijas
CORE_DB_PATH = Path("mantix_core.db")
NEW_DB_DIR = Path("dbs")
CORE_DB_URL = f"sqlite:///{CORE_DB_PATH.resolve()}"


def get_core_engine():
    """Motor de la base de datos central."""
    return create_engine(CORE_DB_URL)


def get_new_db_path(empresa_id: str) -> Path:
    """Ruta del nuevo archivo SQLite por empresa."""
    return NEW_DB_DIR / f"mantix_{empresa_id}.db"


def company_exists_in_core(empresa_id: str, engine) -> bool:
    """Verifica que la empresa exista en mantix_core.db."""
    with Session(engine) as session:
        stmt = select(Empresa).where(Empresa.nombre == empresa_id)
        result = session.exec(stmt)
        return result.first() is not None


def company_already_has_db(empresa_id: str, new_db_path: Path) -> bool:
    """Verifica que el archivo nuevo NO exista ya."""
    return new_db_path.exists()


def create_new_company_db(empresa_id: str, new_db_path: Path, core_engine) -> None:
    """Crea la nueva base de datos empresa con las 7 tablas foundation."""
    # URL para la nueva base: sqlite:///dbs/mantix_empresa_004.db
    new_db_url = f"sqlite:///{new_db_path.resolve()}"
    new_engine = create_engine(new_db_url, echo=False)

    # Crear todas las tablas foundation (mismo esquema que mantix_core.db)
    SQLModel.metadata.create_all(new_engine)

    print(f"✅ Base de datos creada: {new_db_path}")


def update_company_in_core(empresa_id: str, new_db_path: Path, core_engine) -> None:
    """Actualiza la tabla empresas en mantix_core.db."""
    with Session(core_engine) as session:
        stmt = select(Empresa).where(Empresa.nombre == empresa_id)
        empresa = session.exec(stmt).first()

        if empresa is None:
            # Esto no debería suceder si el check previo passed, pero por seguridad
            raise ValueError(f"Empresa {empresa_id} no encontrada en core DB")

        # Actualizar campos
        empresa.ubicacion_db = str(new_db_path)
        empresa.estado = "activo"

        session.add(empresa)
        session.commit()
        session.refresh(empresa)

        print(f"✅ Empresa '{empresa_id}' actualizada en core DB:")
        print(f"   - ubicacion_db: {empresa.ubicacion_db}")
        print(f"   - estado: {empresa.estado}")


def main() -> None:
    if len(sys.argv) < 2:
        print("Uso: python init_company_db.py <empresa_id> (ej: empresa_004)")
        sys.exit(1)

    empresa_id = sys.argv[1].strip()
    if not empresa_id:
        print("Error: el identificador de empresa está vacío")
        sys.exit(1)

    # 1. Motor core
    core_engine = get_core_engine()

    # Verificar que la empresa existe en mantix_core.db
    if not company_exists_in_core(empresa_id, core_engine):
        print(f"❌ Error: La empresa '{empresa_id}' no existe en mantix_core.db")
        sys.exit(1)

    # 2. Verificar que el archivo nuevo NO existe ya
    new_db_path = get_new_db_path(empresa_id)
    if company_already_has_db(empresa_id, new_db_path):
        print(f"❌ Error: El archivo {new_db_path} ya existe. No se sobreescribe bases existentes.")
        sys.exit(1)

    # 3. Crear directorio dbs/ si no existe
    NEW_DB_DIR.mkdir(parents=True, exist_ok=True)
    print(f"📁 Directorio asegurado: {NEW_DB_DIR}")

    try:
        # 4. Crear nueva base de datos empresa con create_all()
        create_new_company_db(empresa_id, new_db_path, core_engine)

        # 5. Actualizar tabla empresas en core
        update_company_in_core(empresa_id, new_db_path, core_engine)

        print("\n🎉 ¡Script completado exitosamente!")
        print(f"   - Nueva BD: {new_db_path}")
        print(f"   - Empresa {empresa_id} ahora está activa en mantix_core.db")

    except Exception as e:
        # Si falla la creación de tablas, borrar el archivo parcialmente creado y reportar error
        print(f"\n❌ Error durante la creación de tablas: {e}")
        if new_db_path.exists():
            print(f"🧹 Limpiando archivo parcialmente creado: {new_db_path}")
            new_db_path.unlink()
        sys.exit(1)


if __name__ == "__main__":
    main()