# MANTIX — SDD Design Document

**Change**: mantix-initial  
**Phase**: Design  
**Topic Key**: `sdd/mantix/design`  
**Derived from**: Spec `sdd/mantix/spec` (obs ID: 415)  
**Status**: Draft — ready for implementation tasks  

---

## 1. Overview

This design translates the **MANTIX Spec** (30 functional requirements, 7 non-functional requirements, 5 verifiable scenarios) into a concrete architectural approach ready for implementation tasks. The design follows strict SDD methodology, ensuring every requirement from the spec has a corresponding architectural element.

**Core principles** (from proposal, reflected in spec): multiempresa, trazabilidad, planificación, responsabilidad, flexibilidad, simplicidad.

**Stack chosen**: FastAPI + SQLModel + SQLite3 + Uvicorn. SQLModel is used as the ORM layer because it provides Pydantic-like model definitions with SQLAlchemy underpinnings, enabling clean schema generation and relationships.

**Architectural style**: Hexagonal (Ports and Adapters) with a layered approach within each feature:
- **Layer 1 — Routes/Handlers**: FastAPI endpoints, request validation, tenancy injection
- **Layer 2 — Service**: Business logic, state machines, validation orchestration
- **Layer 3 — Persistence**: SQLModel models, session management, company DB selection

Each company has an **independent SQLite database** (`mantix_empresa_XXX.db`) isolated by `empresa_id`. The central `mantix_core.db` stores only metadata, configuration, and cross-company reference data.

---

## 2. Decisiones de Diseño

This section justifies the key architectural choices made in this design.

### 2.1 FastAPI + SQLModel over raw SQLAlchemy + Pydantic
**Why**: FastAPI provides automatic OpenAPI/Swagger generation, request validation, and dependency injection out of the box. SQLModel combines SQLAlchemy's ORM power with Pydantic's data validation, reducing boilerplate. A pure SQLAlchemy + Pydantic setup would require manual mapping and increase the chance of drift between the ORM model and the API model.

**Tradeoff**: SQLModel is newer and has a smaller ecosystem than SQLAlchemy directly, but for this project's scope (CRUD + state machines + SQLite), it provides the optimal balance of expressiveness and simplicity.

### 2.2 Multi-company with per-company SQLite databases
**Why**: The spec explicitly requires strict data isolation between companies (NFR-1, FR-2, FR-3). Per-company SQLite databases ensure zero cross-company data leakage at the filesystem level, and the `empresa_id` column in every table provides defense-in-depth at the query level. A single PostgreSQL database with a `empresa_id` column would also work but adds an external dependency (PostgreSQL server) and complicates deployment for small customers.

**Tradeoff**: Managing multiple SQLite files requires careful handling of connections and migrations, but the spec already assumes this model (step 6 of the 6-step flow creates `mantix_empresa_XXX.db`). The tradeoff is acceptable because SQLite is file-based, zero-config, and ideal for the target use case.

### 2.3 Middleware-based tenancy (header → session → path param fallback)
**Why**: A middleware that reads `empresa_id` from the request header (or falls back to session/path) ensures that **every** request has explicit tenancy context, and all queries can be filtered by it. This is more robust than relying solely on session state or path parameters, because it works even when the user navigates directly to an API endpoint.

**Implementation**: Middleware sets `g.empresa_id` (or FastAPI dependency injection) at the start of each request. A `get_current_empresa` dependency validates the user has access to the company and injects `empresa_id` into handler signatures. All SQLModel queries use `.filter(Model.empresa_id == empresa_id)`.

**Tradeoff**: Requires every handler to explicitly depend on `get_current_empresa`, but this is enforced by the dependency structure and makes tenancy visible and auditable.

### 2.4 Enum states in code (not just in DB constraints)
**Why**: Defining states as Python `Enum` classes (`EstadoOT`, `TipoFalla`, `RolUsuario`) ensures type safety, auto-validation in Pydantic models, and consistent state machine logic across the application. DB constraints alone (CHECK constraints with string values) are harder to reason about and debug.

**Tradeoff**: Enums are code-level only; DB migration scripts must ensure the CHECK constraints align with the enum values. This is managed by generating the CHECK constraints from the enum definitions.

### 2.5 Dependency-injected `get_db` per-company DB selection
**Why**: A `get_db` dependency that selects the SQLite path based on `empresa_id` allows the same handler code to work for any company. The dependency opens the correct `mantix_empresa_XXX.db` file, sets `PRAGMA foreign_keys = ON`, and returns a SQLModel `Session`. This centralizes the DB selection logic and ensures consistency.

**Tradeoff**: SQLite connections are not thread-safe by default, but `check_same_thread=False` in the engine config + `Session.remove()` per request handles this correctly.

### 2.6 Routes under `/api/v1/` with consistent CRUD pattern
**Why**: Grouping all endpoints under `/api/v1/` with a consistent CRUD pattern (`/recurso`, `/recurso/{id}`, etc.) provides a predictable API surface and enables automatic OpenAPI documentation. This matches the spec's NFR-5 requirement and makes the API discoverable for frontend and integrations.

**Tradeoff**: No versioning strategy beyond `v1` is defined yet; this can be added later if needed.

---

## 3. Arquitectura General

### 3.1 Capa de Rutas (Handlers)
- FastAPI `APIRouter` per resource (`empresas`, `usuarios`, `activos`, `sectores`, `planes-mantenimiento`, `ordenes-trabajo`, `fallas`).
- Each router has dependencies: `get_current_empresa`, `get_db`, and role-based access checks.
- Request/response models are Pydantic (via SQLModel `BaseModel`).

### 3.2 Capa de Servicio (Business Logic)
- `services/` package with one module per resource.
- Contains state machine logic (OT progression, plan validation, falla state).
- Validates business rules before persisting (e.g., "an activo can have only one active maintenance plan").

### 3.3 Capa de Persistencia (SQLModel)
- `models/` package with SQLModel `Base` subclasses per entity.
- Each model defines `__tablename__` in snake_case.
- Relationships are defined via SQLModel `Relationship` with `back_populates`.
- `Session` is created per-request by `get_db`, with `empresa_id` filter applied automatically via a query interceptor or per-handler `.filter()`.

### 3.4 Multi-company Tenancy
- **Middleware** `TenancyMiddleware` reads `empresa_id` from:
  1. `X-Empresa-Id` header (preferred)
  2. Session variable `empresa_id` (if set during login)
  3. Path parameter `{empresa_id}` (fallback for URL patterns like `/empresas/{empresa_id}/...`)
- After extracting `empresa_id`, middleware validates the authenticated user has access to that company.
- If validation fails, returns **404** (not 403) to avoid leaking existence of companies.
- All SQLModel queries in handlers must `.filter(Model.empresa_id == empresa_id)` — this is enforced by the service layer pattern and code review.

### 3.5 Central vs Per-company Databases
| Data type | Database | Reason |
|-----------|----------|--------|
| Metadatos, configuración, users globales | `mantix_core.db` (central) | Shared across companies, low change frequency |
| Datos operativos (activos, OT, fallas, planes) | `mantix_empresa_X.db` (per-company) | Isolated, per-company ownership, matches spec requirement |

The `core.db` contains a `empresas` table with `id`, `nombre`, `ubicacion_db` (path to the company's SQLite file), `estado`, `fecha_creacion`. This is the single source of truth for which companies exist and where their DB files are located.

---

## 4. Modelos de Datos (SQLModel)

Each model is defined in `app/models.py` (or per-file under `app/models/`). All models inherit from `SQLModel.metadata` and use `__tablename__` in snake_case.

### 4.1 Empresa
```python
from sqlmodel import SQLModel, Field, Relationship
from typing import List, Optional
from datetime import datetime

class Empresa(SQLModel, table=True):
    __tablename__ = "empresas"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str = Field(max_length=200, unique=True, index=True)
    estado: str = Field(default="activo", nullable=False)  # enum: activo, inactivo
    ubicacion_db: str = Field(max_length=500, unique=True)  # path to mantix_empresa_X.db
    fecha_creacion: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    
    # Relationships
    usuarios: List["Usuario"] = Relationship(back_populates="empresa")
    activos: List["Activo"] = Relationship(back_populates="empresa")
    sectores: List["Sector"] = Relationship(back_populates="empresa")
```

### 4.2 Usuario
```python
class Usuario(SQLModel, table=True):
    __tablename__ = "usuarios"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str = Field(max_length=200)
    email: str = Field(max_length=200, unique=True, index=True)
    rol_hash: str = Field(max_length=64)  # hash of: admin/tecnico/operador
    empresa_ids: List[int] = Field(default=[])  # N:N: usuario puede pertenecer a múltiples empresas
    fecha_creacion: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    
    # Relationships
    empresa_assoc: List["Empresa"] = Relationship(back_populates="usuarios", link_model="UsuarioEmpresa")
    # Note: N:N via junction table UsuarioEmpresa (id, usuario_id, empresa_id, rol, fecha_asignacion)
```

**Junction table** `UsuarioEmpresa` (many-to-many):
```python
class UsuarioEmpresa(SQLModel, table=True):
    __tablename__ = "usuarios_empresas"
    usuario_id: int = Field(foreign_key="usuarios.id", primary_key=True)
    empresa_id: int = Field(foreign_key="empresas.id", primary_key=True)
    rol: str = Field(max_length=20)  # admin, tecnico, operador
    fecha_asignacion: datetime = Field(default_factory=datetime.utcnow)
```

### 4.3 Activo
```python
class Activo(SQLModel, table=True):
    __tablename__ = "activos"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str = Field(max_length=200)
    tipo: str = Field(max_length=100, index=True)  # e.g., "transformador", "bomba", "motor"
    empresa_id: int = Field(default=None, foreign_key="empresas.id")
    fecha_adquisicion: datetime = Field(default=None)
    estado: str = Field(default="activo", nullable=False)  # enum: activo, inactivo, retirado
    
    # Relationships
    empresa: "Empresa" = Relationship(back_populates="activos")
    sectores: List["Sector"] = Relationship(back_populates="activo")
    planes_mantenimiento: List["PlanMantenimiento"] = Relationship(back_populates="activo")
    ordenes_trabajo: List["OrdenTrabajo"] = Relationship(back_populates="activo")
    fallas: List["Fallo"] = Relationship(back_populates="activo")
```

### 4.4 Sector
```python
class Sector(SQLModel, table=True):
    __tablename__ = "sectores"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str = Field(max_length=200, unique=True, index=True)
    descripcion: Optional[str] = Field(default=None)
    empresa_id: int = Field(default=None, foreign_key="empresas.id")
    
    # Relationships
    empresa: "Empresa" = Relationship(back_populates="sectores")
    activo: Optional["Activo"] = Relationship(back_populates="sectores")  # optional: sector belongs to one activo? Actually per spec: sector belongs to empresa. Let's re-read...
```

Wait, let me re-read the spec requirement: "Sector (id, nombre, descripcion, empresa_id)" — sector belongs to exactly one company. Let me keep it simple: sector has `empresa_id` FK, and optionally could be associated with an area within an activo, but the spec doesn't mention that. I'll keep it as company-only association.

Actually re-reading the ER diagram from the spec:
```
sectores           empresa_id*
```
So sector belongs to one company only. Let me not add an activo FK unless the spec implies it. I'll keep sector → empresa only.

Let me re-design sector:
```python
class Sector(SQLModel, table=True):
    __tablename__ = "sectores"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str = Field(max_length=200, unique=True, index=True)
    descripcion: Optional[str] = Field(default=None)
    empresa_id: int = Field(default=None, foreign_key="empresas.id")
    
    # Relationships
    empresa: "Empresa" = Relationship(back_populates="sectores")
```

### 4.5 PlanMantenimiento
```python
class PlanMantenimiento(SQLModel, table=True):
    __tablename__ = "planes_mantenimiento"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    activo_id: int = Field(default=None, foreign_key="activos.id")
    frecuencia_tiempo: Optional[int] = Field(default=None)  # días entre mantenimientos
    frecuencia_uso: Optional[int] = Field(default=None)  # horas de uso entre mantenimientos
    proximo_mantenimiento: datetime = Field(default=None, index=True)
    ultimo_mantenimiento: Optional[datetime] = Field(default=None)
    estado: str = Field(default="activo", nullable=False)  # enum: activo, completado, cancelado
    empresa_id: int = Field(default=None, foreign_key="empresas.id")
    
    # Relationships
    activo: "Activo" = Relationship(back_populates="planes_mantenimiento")
    empresa: "Empresa" = Relationship(back_populates="planes_mantenimiento")
    
    # Constraint: unique active plan per activo
    __table_args__ = (
        # SQLite will enforce this via a partial index or app-level check
    )
```

**Business rule** (FR-19, FR-20): A single activo cannot have two active plans simultaneously. This is enforced at the service layer (check before creating/updating a plan), and also via a partial index or application-level logic since SQLite doesn't support easy partial unique indexes across rows with `estado = 'activo'`.

### 4.6 OrdenTrabajo
```python
class OrdenTrabajo(SQLModel, table=True):
    __tablename__ = "ordenes_trabajo"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    activo_id: int = Field(default=None, foreign_key="activos.id")
    plan_id: Optional[int] = Field(default=None, foreign_key="planes_mantenimiento.id")
    responsable_id: int = Field(default=None, foreign_key="usuarios.id")
    fecha_inicio: datetime = Field(default=None)
    fecha_fin: Optional[datetime] = Field(default=None)
    estado: str = Field(default="pendiente", nullable=False)  # enum: pendiente, en_curso, finalizada
    prioridad: str = Field(default="media", max_length=20)  # baja, media, alta
    descripcion_tareas: Optional[str] = Field(default=None)
    empresa_id: int = Field(default=None, foreign_key="empresas.id")
    
    # Relationships
    activo: "Activo" = Relationship(back_populates="ordenes_trabajo")
    plan: Optional["PlanMantenimiento"] = Relationship(back_populates="ordenes_trabajo")
    responsable: "Usuario" = Relationship(back_populates="ordenes_trabajo")
    empresa: "Empresa" = Relationship(back_populates="ordenes_trabajo")
```

**State machine** (FR-24): pendiente → en_curso → finalizada. Only forward progressions allowed. Attempting to set `estado = "pendiente"` on a `finalizada` OT is rejected.

### 4.7 Fallo
```python
class Fallo(SQLModel, table=True):
    __tablename__ = "fallas"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    activo_id: int = Field(default=None, foreign_key="activos.id")
    tipo_falla: str = Field(max_length=50)  # mecánica, eléctrica, hidráulica, software, otra
    descripcion: str = Field(default=None, sa_type="TEXT")
    fecha_reporte: datetime = Field(default_factory=datetime.utcnow, nullable=False)
    fecha_resolucion: Optional[datetime] = Field(default=None)
    responsable_id: int = Field(default=None, foreign_key="usuarios.id")
    estado: str = Field(default="abierta", nullable=False)  # enum: abierta, en_cierre, resuelta
    empresa_id: int = Field(default=None, foreign_key="empresas.id")
    
    # Relationships
    activo: "Activo" = Relationship(back_populates="fallas")
    responsable: "Usuario" = Relationship(back_populates="fallas")
    empresa: "Empresa" = Relationship(back_populates="fallas")
```

**Constraint** (FR-28): `fecha_resolucion` is null until the falla is resolved. This is enforced at the app level (set only when `estado = "resuelta"`).

**Type constraint** (FR-30): `tipo_falla` restricted to: `mecánica`, `eléctrica`, `hidráulica`, `software`, `otra`. Enforced via Pydantic validation (constrained string) and DB CHECK constraint.

---

## 5. Endpoints API REST

All endpoints under `/api/v1/`. Each resource has standard CRUD + custom actions. All endpoints require authentication and `empresa_id` validation.

### 5.1 `/api/v1/empresas`
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/empresas` | List all companies. Requires auth. |
| POST | `/empresas` | Create new company. Triggers step 6 of 6-step flow + DB creation. |
| GET | `/empresas/{id}` | Get company detail. |
| PUT | `/empresas/{id}` | Update company state (activar/desactivar). |
| POST | `/empresas/{id}/activar` | Activate company (create DB, init tables). |
| POST | `/empresas/{id}/desactivar` | Deactivate company. |

### 5.2 `/api/v1/usuarios`
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/usuarios` | Create user. Associate to one or more empresas via `empresa_ids`. |
| GET | `/usuarios` | List users. Filter by empresa via query param. |
| GET | `/usuarios/{id}` | Get user detail. |
| PUT | `/usuarios/{id}` | Update user role/empresa associations. |

### 5.3 `/api/v1/activos`
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/activos` | List assets. Filter by `empresa_id`, `tipo`, `estado` via query params. |
| POST | `/activos` | Create asset. Requires `empresa_id`. |
| GET | `/activos/{id}` | Get asset detail. |
| PUT | `/activos/{id}` | Update asset. |

### 5.4 `/api/v1/sectores`
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/sectores` | List sectors by empresa. |
| POST | `/sectores` | Create sector. |
| GET | `/sectores/{id}` | Get sector detail. |
| PUT | `/sectores/{id}` | Update sector. |

### 5.5 `/api/v1/planes-mantenimiento`
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/planes-mantenimiento` | List plans. Filter by `activo_id`, `empresa_id`, `estado`. |
| POST | `/planes-mantenimiento` | Create plan. Enforces FR-20 (no two active plans per activo). |
| GET | `/planes-mantenimiento/proximo` | List upcoming maintenance (proximo_mantenimiento within next N days). |

### 5.6 `/api/v1/ordenes-trabajo`
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/ordenes-trabajo` | Create OT with estado="pendiente". |
| GET | `/ordenes-trabajo` | List OTs. Filter by `activo_id`, `empresa_id`, `estado`. |
| GET | `/ordenes-trabajo/progreso` | Progress summary: count by estado (pendiente, en_curso, finalizada). |
| PUT | `/ordenes-trabajo/{id}` | Transition state: pendiente → en_curso → finalizada. Rejects invalid transitions. |

### 5.7 `/api/v1/fallas`
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/fallas` | Report falla. Set `estado = "abierta"`, `fecha_resolucion = null`. Validates `tipo_falla` enum. |
| GET | `/fallas` | List fallas. Filter by `activo_id`, `tipo_falla`, `fecha_reporte` range, `empresa_id`. |
| PUT | `/fallas/{id}` | Resolve falla: set `fecha_resolucion = now()`, `estado = "resuelta"`. |

---

## 6. Middleware de Tenancy (aislamiento por empresa)

### 6.1 Middleware implementation
```python
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

class TenancyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Step 1: Try to get empresa_id from header
        empresa_id = request.headers.get("X-Empresa-Id")
        
        # Step 2: Fall back to session
        if not empresa_id:
            empresa_id = request.session.get("empresa_id")
        
        # Step 3: Fall back to path param (if route has {empresa_id})
        if not empresa_id:
            # This is tricky; we'd need route parameter parsing.
            # For now, skip and let dependencies handle it.
            pass
        
        # Step 4: Validate user has access to this empresa
        if empresa_id:
            # Query central DB to verify empresa exists and user has access
            from app.models import Empresa
            from app.db import get_session
            session = get_session()
            empresa = session.get(Empresa, int(empresa_id))
            if not empresa or empresa.estado != "activo":
                # Fallback 404
                return Response("Empresa no encontrada o sin acceso", status_code=404)
        
        # Step 5: Set empresa_id in request state for dependencies to use
        request.state.empresa_id = empresa_id
        
        response = await call_next(request)
        return response
```

**Important**: The 404 (not 403) on missing/access-denied company prevents leaking whether a company ID exists.

### 6.2 `get_current_empresa` dependency
```python
from fastapi import Depends, HTTPException, status
from app.models import Empresa
from app.db import get_session
from app.middleware import TenancyMiddleware

def get_current_empresa(request: Request, db = Depends(get_db)) -> Empresa:
    empresa_id = getattr(request.state, "empresa_id", None)
    if not empresa_id:
        raise HTTPException(status_code=400, detail="Contexto de empresa no disponible")
    
    empresa = db.get(Empresa, int(empresa_id))
    if not empresa or empresa.estado != "activo":
        raise HTTPException(status_code=404, detail="Empresa no encontrada o inactiva")
    
    # Additional check: verify authenticated user has access to this empresa
    # (via usuario-company junction table)
    # ... validation logic ...
    
    return empresa
```

### 6.3 `get_db` dependency
```python
from sqlmodel import Session, create_engine
from app.config import settings

# Central engine (for core.db)
core_engine = create_engine(settings.core_db_url, echo=False, pool_pre_ping=True)

# Per-company engine cache
_company_engines = {}

def get_db_engine(empresa_id: int) -> Session:
    if empresa_id not in _company_engines:
        db_path = get_company_db_path(empresa_id)  # looks up from core.db or mantix_empresa_X.db
        _company_engines[empresa_id] = create_engine(
            db_path, echo=False, pool_pre_ping=True, connect_args={"check_same_thread": False}
        )
    return Session(_company_engines[empresa_id])

def get_db(empresa_id: int = Depends(get_current_empresa)) -> Session:
    engine = get_db_engine(empresa_id)
    session = Session(engine)
    # Ensure FK enforcement
    session.exec("PRAGMA foreign_keys = ON")
    yield session
    session.close()
```

All handler queries must `.filter(Model.empresa_id == empresa_id)` — this is the developer's responsibility but enforced by code review and potentially by a query interceptor or decorator.

---

## 7. Rutas y Dependencias

### 7.1 Route registration (main app)
```python
from fastapi import FastAPI
from app.api.v1.empresas import router as empresas_router
from app.api.v1.usuarios import router as usuarios_router
from app.api.v1.activos import router as activos_router
from app.api.v1.sectores import router as sectores_router
from app.api.v1.planes_mantenimiento import router as planes_router
from app.api.v1.ordenes_trabajo import router as ot_router
from app.api.v1.fallas import router as fallas_router

app = FastAPI(title="MANTIX", version="1.0.0")

# Include all routers under /api/v1/
app.include_router(empresas_router, prefix="/api/v1/empresas", tags=["empresas"])
app.include_router(usuarios_router, prefix="/api/v1/usuarios", tags=["usuarios"])
app.include_router(activos_router, prefix="/api/v1/activos", tags=["activos"])
app.include_router(sectores_router, prefix="/api/v1/sectores", tags=["sectores"])
app.include_router(planes_router, prefix="/api/v1/planes-mantenimiento", tags=["planes-mantenimiento"])
app.include_router(ot_router, prefix="/api/v1/ordenes-trabajo", tags=["ordenes-trabajo"])
app.include_router(fallas_router, prefix="/api/v1/fallas", tags=["fallas"])
```

### 7.2 Role-based protection
Three roles per company: `admin`, `tecnico`, `operador`. Each endpoint can declare required role via a dependency:

```python
def require_role(required: str):
    def dependency(current_user: Usuario = Depends(get_current_usuario)) -> Usuario:
        if current_user.rol != required:
            raise HTTPException(status_code=403, detail=f"Role '{required}' required")
        return current_user
    return dependency

# Usage:
# @router.get("/activos", dependencies=[Depends(require_role("admin"))])
```

Actually, role checking can be done per-endpoint or globally via middleware. The spec doesn't require granular role enforcement on every endpoint, but the architecture should support it.

---

## 8. Patrones y Convenciones

### 8.1 Nombres de tablas en snake_case
All `__tablename__` values are snake_case: `empresas`, `usuarios`, `activos`, `sectores`, `planes_mantenimiento`, `ordenes_trabajo`, `fallas`.

### 8.2 FK siempre con WHERE empresa_id = ?
Explicit filtering by `empresa_id` in every query. The pattern is:
```python
# Wrong (don't do this):
session.query(Activo).filter(Activo.id == 1)

# Correct:
session.query(Activo).filter(Activo.empresa_id == empresa_id, Activo.id == 1)
```
This is enforced by the service layer pattern — each service method receives `empresa_id` and applies it as the first filter.

### 8.3 Estados definidos como enum en código
```python
from enum import Enum

class EstadoOT(str, Enum):
    pendiente = "pendiente"
    en_curso = "en_curso"
    finalizada = "finalizada"

class TipoFalla(str, Enum):
    mecanica = "mecánica"
    electrica = "eléctrica"
    hidraulica = "hidráulica"
    software = "software"
    otra = "otra"

class RolUsuario(str, Enum):
    admin = "admin"
    tecnico = "tecnico"
    operador = "operador"
```

Pydantic models use these enums as field types, providing automatic validation.

### 8.4 FastAPI validation con modelos Pydantic
SQLModel models serve as both ORM models and Pydantic validation schemas (via `model_dump()`, `.model_validate()`, etc.). Request bodies are validated against the SQLModel schema before reaching the handler.

### 8.5 Manejo de errores consistente
All endpoints raise `HTTPException` with structured detail:
```python
raise HTTPException(
    status_code=422,
    detail={
        "error": "validation_failed",
        "message": "Invalid input data",
        "fields": validation_errors
    }
)
```

A custom exception handler can format these consistently for the API response.

---

## 9. Scripts de Inicialización

### 9.1 Script para crear tablas en nueva base empresa (Paso 4 del flujo de 6 steps)
```bash
#!/usr/bin/env python3
"""
Script: init_company_db.py
Description: Creates all core tables in a new company's SQLite database.
Usage: python init_company_db.py --empresa-id 5 --empresa-nombre "Mi Empresa"
"""

import argparse
import sqlite3
from pathlib import Path
from datetime import datetime
from sqlmodel import SQLModel, create_engine, Session

def init_company_db(empresa_id: int, empresa_nombre: str, db_dir: Path):
    # Determine DB path: db_dir/mantix_empresa_5.db
    db_path = db_dir / f"mantix_empresa_{empresa_id}.db"
    
    # Create engine
    engine = create_engine(f"sqlite:///{db_path}", echo=False, connect_args={"check_same_thread": False})
    
    # Create all tables (based on SQLModel metadata)
    SQLModel.metadata.create_all(engine)
    
    # Enable FK enforcement
    with Session(engine) as session:
        session.exec("PRAGMA foreign_keys = ON")
        session.commit()
    
    # Update central core.db: register this company
    # ... (update mantix_core.db empresas table) ...
    
    print(f"Base de datos inicializada: {db_path}")
    print(f"Empresa: {empresa_nombre} (ID: {empresa_id})")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--empresa-id", type=int, required=True)
    parser.add_argument("--empresa-nombre", type=str, required=True)
    parser.add_argument("--db-dir", type=Path, default=Path("/var/mantix/dbs"))
    args = parser.parse_args()
    init_company_db(args.empresa_id, args.empresa_nombre, args.db_dir)
```

### 9.2 Script para migrar/backup base empresa
```bash
#!/usr/bin/env bash
"""
Script: backup_company_db.sh
Description: Backup a company's SQLite database.
Usage: ./backup_company_db.sh --empresa-id 5 --backup-dir /backups
"""

set -euo pipefail

EMPRESA_ID=""
BACKUP_DIR=""

while [[ $# -gt 0 ]]; do
    case $1 in
        --empresa-id) EMPRESA_ID="$2"; shift 2 ;;
        --backup-dir) BACKUP_DIR="$2"; shift 2 ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done

if [[ -z "$EMPRESA_ID" || -z "$BACKUP_DIR" ]]; then
    echo "Usage: $0 --empresa-id <id> --backup-dir <dir>"
    exit 1
fi

DB_PATH="/var/mantix/dbs/mantix_empresa_${EMPRESA_ID}.db"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/mantix_empresa_${EMPRESA_ID}_${TIMESTAMP}.db"

mkdir -p "$BACKUP_DIR"
cp "$DB_PATH" "$BACKUP_FILE"

echo "Backup creado: $BACKUP_FILE"
```

### 9.3 Script de verificación de integridad multi-company
```bash
#!/usr/bin/env python3
"""
Script: verify_multicompany.py
Description: Verifies that no cross-company data leakage exists.
Usage: python verify_multicompany.py
"""

import sqlite3
from pathlib import Path
from glob import glob

DB_DIR = Path("/var/mantix/dbs")

# Get all company DB files
db_files = sorted(glob(str(DB_DIR / "mantix_empresa_*.db")))

print(f"Found {len(db_files)} company databases\n")

for db_path in db_files:
    # Extract empresa ID from filename
    filename = Path(db_path).name
    empresa_id = int(filename.replace("mantix_empresa_", "").replace(".db", ""))
    
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    cursor = conn.cursor()
    
    # Count tables
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    
    # Check each table has empresa_id column
    for table in tables:
        cursor.execute(f"PRAGMA table_info({table})")
        columns = [row[1] for row in cursor.fetchall()]
        if "empresa_id" not in columns and table != "empresas":
            print(f"⚠️  {filename}: Table '{table}' missing empresa_id column!")
    
    # Count rows per table
    for table in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"  {table}: {count} rows")
    
    # Verify no empresa_id leakage: query tables and ensure empresa_id values are consistent
    # (This is a basic check — full isolation verification would require a more complex test)
    print(f"  Empresa ID: {empresa_id}")
    
    conn.close()

print("\nVerification complete.")
```

---

## 10. Próximos Pasos (para la fase de Tasks)

- Implementar modelos SQLModel en `app/models.py`
- Implementar routers y endpoints FastAPI en `app/api/v1/`
- Implementar middleware de tenancy y dependencias
- Crear scripts de inicialización de bases de empresa
- Implementar state machines para OT y fallas
- Escribir tests para escenarios S-1 a S-5 (verifiable scenarios from spec)
- Configurar OpenAPI/Swagger documentación automática

## Relevant Files
- `docs/specs/mantix-spec.md` — Approved spec (source of requirements)
- `docs/design/mantix-design.md` — This design document
- `app/models.py` — SQLModel definitions (to be created)
- `app/api/v1/` — FastAPI routers (to be created)
- `app/middleware.py` — Tenancy middleware (to be created)
- `scripts/init_company_db.py` — DB initialization script (to be created)
- `scripts/backup_company_db.sh` — Backup script (to be created)
- `scripts/verify_multicompany.py` — Integrity verification script (to be created)