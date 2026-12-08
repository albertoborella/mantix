#!/usr/bin/env python3
"""
Script para crear usuarios admin del sistema MANTIX.
Similar a `python manage.py createsuperuser` de Django.

Uso:
    python create_superuser.py
    python create_superuser.py --email admin@empresa.com --nombre "Juan Admin"
    python create_superuser.py --email a@b.com --nombre "Ana" --password secreto123
"""

import argparse
import getpass
import sys

from sqlmodel import Session, create_engine, select
from models import Usuario, hash_password


def create_superuser(email: str, nombre: str, password: str) -> None:
    engine = create_engine("sqlite:///mantix_core.db")

    with Session(engine) as session:
        # Verificar si ya existe
        existing = session.exec(
            select(Usuario).where(Usuario.email == email)
        ).first()

        if existing:
            print(f"⚠️  Ya existe un usuario con email '{email}' (rol: {existing.rol})")
            respuesta = input("¿Deseas sobrescribirlo? (s/n): ").strip().lower()
            if respuesta != "s":
                print("Cancelado.")
                sys.exit(0)
            existing.nombre = nombre
            existing.password_hash = hash_password(password)
            existing.rol = "admin"
            existing.empresa_id = None  # Admin = acceso a todas las empresas
            session.add(existing)
            session.commit()
            print(f"✅ Admin '{nombre}' (<{email}>) actualizado correctamente.")
            return

        # Crear nuevo admin
        admin = Usuario(
            nombre=nombre,
            email=email,
            password_hash=hash_password(password),
            rol="admin",
            empresa_id=None,  # Admin = acceso a todas las empresas
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)

        print(f"✅ Admin creado exitosamente:")
        print(f"   Nombre:  {admin.nombre}")
        print(f"   Email:   {admin.email}")
        print(f"   Rol:     {admin.rol}")
        print(f"   ID:      {admin.usuario_id}")
        print(f"\n   Los admins tienen acceso a TODAS las empresas.")


def main():
    parser = argparse.ArgumentParser(description="Crear usuario admin de MANTIX")
    parser.add_argument("--email", help="Email del admin")
    parser.add_argument("--nombre", help="Nombre del admin")
    parser.add_argument("--password", help="Password del admin")
    args = parser.parse_args()

    email = args.email or input("Email del admin: ").strip()
    nombre = args.nombre or input("Nombre del admin: ").strip()

    if not email or not nombre:
        print("❌ Email y nombre son obligatorios.")
        sys.exit(1)

    password = args.password
    if not password:
        password = getpass.getpass("Password: ")
        password_confirm = getpass.getpass("Confirmar password: ")
        if password != password_confirm:
            print("❌ Los passwords no coinciden.")
            sys.exit(1)

    if len(password) < 6:
        print("❌ El password debe tener al menos 6 caracteres.")
        sys.exit(1)

    create_superuser(email, nombre, password)


if __name__ == "__main__":
    main()
