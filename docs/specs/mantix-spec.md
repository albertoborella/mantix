# MANTIX — SDD Specifications

**Change**: mantix-initial  
**Phase**: Spec  
**Topic Key**: `sdd/mantix/spec`  
**Derived from**: Proposal `sdd/mantix/proposal` (obs ID: 414)  
**Status**: Draft — under review  

---

## 1. Overview

MANTIX is a multi-company maintenance management system that transitions companies from corrective/Excel-based maintenance to **planned preventive maintenance**. Each company has an **independent SQLite database** isolated by `empresa_id`. The system follows strict SDD methodology with a documented cycle: `proposal → spec → design → tasks → apply → verify → archive`.

**Core principles** (from proposal): multiempresa, trazabilidad, planificación, responsabilidad, flexibilidad, simplicidad.

**Stack**: FastAPI, SQLModel, SQLite3, HTML + Jinja2 + Bootstrap, Uvicorn.

**6 key user questions** the system must answer:
1. ¿Qué equipos tiene la empresa?
2. ¿Cuál es el estado de mantenimiento?
3. ¿Cuáles son las tareas pendientes?
4. ¿Quién es el responsable?
5. ¿Qué activos están atrasados?
6. ¿Qué fallas/costo/equipos problemáticos existen?

---

## 2. Functional Requirements

Requirements are labeled with RFC 2119 strengths:
- **MUST** / **SHALL** — Absolute obligation (must always be satisfied)
- **SHOULD** — Recommended, but可选 under technical constraints

### 2.1. Empresas (Companies)

| # | Requisito | Fortaleza | Escenario verificable |
|---|-----------|-----------|-----------------------|
| FR-1 | El sistema debe permitir crear una nueva empresa con nombre, estado y ubicación de la base de datos SQLite. | SHALL | Given a valid company form, when the user submits, then the company is created and a new `mantix_empresa_XXX.db` SQLite file is generated in the configured data directory. |
| FR-2 | Cada empresa debe tener su propia base SQLite aislada. | MUST | Given N companies, when querying any table in company A's DB, then only company A's data appears; no cross-company data leakage. |
| FR-3 | El usuario debe poder listar todas las empresas del sistema. | SHOULD | When the user accesses the /empresas endpoint, then a list of all empresa names and IDs is displayed. |
| FR-4 | Cada empresa debe tener un campo `ubicación_db` que apunte a su archivo SQLite independiente. | MUST | Given a company record, when reading its `ubicación_db`, then the path points to the correct `mantix_empresa_XXX.db` file. |
| FR-5 | El sistema debe prevenir la creación de empresa con base incompleta. | MUST | If the SQLite base creation fails, the company record must not be enabled/activated and an error must be shown to the user. |

### 2.2. Usuarios (Users)

| # | Requisito | Fortaleza | Escenario verificable |
|---|-----------|-----------|-----------------------|
| FR-6 | El sistema debe permitir crear usuarios con nombre, email, rol y asociación a one o más empresas. | SHALL | Given valid user data with at least one empresa_associada, when the user is created, then the record stores the relationships correctly. |
| FR-7 | Cada usuario debe poder verse asociado a múltiples empresas. | SHOULD | When viewing a user's detail, then all associated empresa names are listed. |
| FR-8 | El sistema debe filtrar recursos (activos, órdenes) por usuario y suas empresas asociadas. | MUST | When user U queries assets, only assets from empresas associated with U are returned. |
| FR-9 | Los roles disponibles deben ser: admin, técnico, operador. | MUST | Given a new user, when assigning a role, then only admin/tecnico/operador are accepted. |

### 2.3. Activos (Assets)

| # | Requisito | Fortaleza | Escenario verificable |
|---|-----------|-----------|-----------------------|
| FR-10 | El sistema debe permitir crear activos con nombre, tipo, empresa_id y fecha_adquisición. | SHALL | Given valid asset data with all required fields, when the asset is created, then it is stored in the company's SQLite DB with correct empresa_id foreign key. |
| FR-11 | Cada activo debe pertenecer obligatoriamente a una empresa. | MUST | Given an asset without empresa_id, when creating, then the system rejects the record and shows validation error. |
| FR-12 | El sistema debe permitir listar activos filtrados por empresa y por tipo. | SHOULD | When the user filters assets by empresa_id or tipo, only matching records are returned. |
| FR-13 | La fecha_adquisición no puede ser futura. | MUST | Given an asset with future fecha_adquisición, when creating, then the system rejects the record. |

### 2.4. Sectores (Sectors)

| # | Requisito | Fortaleza | Escenario verificable |
|---|-----------|-----------|-----------------------|
| FR-14 | El sistema debe permitir crear sectores con nombre y descripción, asociados a una empresa. | SHALL | Given valid sector data with empresa_id, when created, then the sector is stored in the company's DB. |
| FR-15 | Cada sector debe pertenecer a exactamente una empresa. | MUST | Given a sector without empresa_id, when creating, then the system rejects the record. |
| FR-16 | El sistema debe permitir listar sectores por empresa. | SHOULD | When querying sectors with a specific empresa_id, all sectors of that company are returned. |

### 2.5. Planes Mantenimiento (Maintenance Plans)

| # | Requisito | Fortaleza | Escenario verificable |
|---|-----------|-----------|-----------------------|
| FR-17 | El sistema debe permitir crear planes de mantenimiento asociados a un activo, con frecuencia_tiempo, frecuencia_uso y proximo_mantenimiento. | SHALL | Given an activo and valid plan data, when the plan is created, then it is stored with correct frequencies and next maintenance date. |
| FR-18 | El campo `proximo_mantenimiento` debe calcularse automáticamente basado en frecuencia_tiempo o frecuencia_uso. | MUST | When a plan is created with frecuencia_tiempo, then proximo_mantenimiento = fecha_creación + frecuencia_tiempo. |
| FR-19 | El sistema debe permitir listar planes filtrados por activo y por estado. | SHOULD | When filtering plans by activo_id or estado, only matching plans are returned. |
| FR-20 | Un mismo activo no debe tener dos planes de mantenimiento activos simultáneos. | MUST | Given an activo, when creating a second active plan, then the system prevents it and shows an error. |

### 2.6. Órdenes de Trabajo (Work Orders)

| # | Requisito | Fortaleza | Escenario verificable |
|---|-----------|-----------|-----------------------|
| FR-21 | El sistema debe permitir crear órdenes de trabajo asociadas a un activo y opcionalmente a un plan_id. | SHALL | Given valid OT data with activo_id, when created, then the OT is stored with correct relationships. |
| FR-22 | Cada orden de trabajo debe tener un responsable (usuario del sistema). | MUST | Given an OT without responsable, when creating, then the system rejects the record. |
| FR-23 | El sistema debe registrar fecha_inicio y fecha_fin para cada OT. | SHALL | Given an OT, when created with fecha_inicio, then fecha_fin is initially null and set upon completion. |
| FR-24 | El estado de una OT debe progresar: pendiente → en_curso → finalizada. | MUST | Given a new OT, when transitioning states, only allowed progressions are accepted. |
| FR-25 | La descripción_tareas debe permitir texto libre formateado. | SHOULD | Given OT creation, when the user provides descripción_tareas, then the text is stored and displayed correctly. |

### 2.7. Fallas (Failures)

| # | Requisito | Fortaleza | Escenario verificable |
|---|-----------|-----------|-----------------------|
| FR-26 | El sistema debe permitir reportar fallas con descripción, fecha_reporte, responsable y tipo_falla. | SHALL | Given valid falla data, when created, then all fields are stored in the company's DB. |
| FR-27 | Cada falla debe estar asociada obligatoriamente a un activo. | MUST | Given a falla without activo_id, when creating, then the system rejects the record. |
| FR-28 | El campo `fecha_resolucion` debe ser nulo hasta que la falla sea resuelta. | MUST | Given a new falla, when reading, then fecha_resolucion is null; it is set only when the falla is marked as resolved. |
| FR-29 | El sistema debe permitir filtrar fallas por tipo_falla y por rango de fechas. | SHOULD | When filtering fallas by tipo_falla or fecha range, only matching records are returned. |
| FR-30 | El tipo_falla debe restringirse a: mecánica, eléctrica, hidráulica, software, otra. | MUST | Given an invalid tipo_falla, when creating, then the system rejects and shows allowed values. |

---

## 3. Non-Functional Requirements

| # | Requisito | Especificación |
|---|-----------|----------------|
| NFR-1 | **Multitenant SQLite isolation** | Cada empresa tiene su propia base de datos `mantix_empresa_XXX.db`. Todas las queries deben incluir `empresa_id` en el `WHERE` clause. No debe haber acceso cruzado entre empresas en la misma instancia del servidor. |
| NFR-2 | **Performance** | Rendimiento acceptable con hasta 120 activos por base SQLite. Time promedio de query < 100ms para operaciones CRUD simples. Indexación obligatoria en foreign key columns (`empresa_id`, `activo_id`). |
| NFR-3 | **Security** | - FastAPI con inyección de dependencias para validación de `empresa_id` en cada endpoint.<br>- Los endpoints deben verificar que el usuario autenticado tenga acceso a la empresa solicitada.<br>- No exponer rutas sin validación de tenancy. |
| NFR-4 | **UI Responsiveness** | La interfaz debe ser responsive usando Bootstrap 5. Los formularios y tablas deben adaptarse a móviles y escritorio. Modos dark/light soportados. |
| NFR-5 | **FastAPI CRUD Endpoints** | Todos los recursos (empresas, usuarios, activos, sectores, planes, OT, fallas) deben tener endpoints CRUD completos bajo `/api/v1/`. Generación automática de documentación OpenAPI/Swagger. |
| NFR-6 | **SQLite Constraints** | - Foreign key constraints activados en todas las tablas.<br>- `PRAGMA foreign_keys = ON` por conexión.<br>- NOT NULL constraints en campos obligatorios.<br>- UNIQUE constraints en email (usuarios) y nombre de empresa. |
| NFR-7 | **Data Persistence** | Datos estructurales (empresas, usuarios, configuración) en la base central. Datos operativos (activos, OT, fallas) por empresa en bases aisladas. |

---

## 4. Verifiable Scenarios (Critical Paths)

### Scenario S-1: Nueva empresa (6-step flow)
1. User completes 6-step form: equipos, mantenimiento, tareas, responsable, atrasados, fallas/costo/equipos problemáticos
2. System creates empresa record + `mantix_empresa_XXX.db` SQLite base
3. System initializes core tables in the new DB (empresa, usuarios, activos, sectores, planes, ordenes_trabajo, fallas)
4. System assigns default responsible user to the company
5. System returns success with company ID and DB path
6. User can immediately start creating assets in the new company's base

**Expected**: All 6 steps completed, SQLite base created, tables initialized, user redirected to company dashboard.

### Scenario S-2: Cross-company data isolation
1. Company A creates asset "Torre elevadora" (empresa_id=1)
2. Company B creates asset "Motor bomba" (empresa_id=2)
3. User authenticated as Company A attempts to query `/api/v1/activos`
4. Result: Only "Torre elevadora" appears, NOT "Motor bomba"

**Expected**: Strict isolation — Company A sees only its own assets.

### Scenario S-3: OT state transition
1. New OT created with estado="pendiente"
2. User transitions OT to estado="en_curso"
3. User transitions OT to estado="finalizada"
4. Attempting to transition from "finalizada" back to "en_curso" is rejected

**Expected**: State machine enforced — only forward progressions allowed.

### Scenario S-4: Failure reporting with type validation
1. User reports falla for activo "Bomba principal" with tipo_falla="eléctrica"
2. User attempts same falla with tipo_falla="invalid_type"
3. System rejects and returns allowed values: mecánica, eléctrica, hidráulica, software, otra

**Expected**: Type constraint enforced at API level and DB level.

### Scenario S-5: Performance with 120 activos
1. Company has exactly 120 activos in its SQLite DB
2. Query `SELECT * FROM activos WHERE empresa_id = ?` executed
3. Measure response time

**Expected**: Response < 100ms. If > 100ms, add index on `empresa_id` and `activo_id`.

---

## 5. Entity-Relationship Summary

```
empresas           usuarios              activos
--------           ------              -----
id*                id*                 id*
nombre*            nombre*             nombre*
email              email               tipo*
estado*            rol                 empresa_id* -> empresas.id
ubicacion_db       empresas_asociadas* -> empresas.id*   fecha_adquisición
                   password_hash       tipo_falla (no está aquí, está en fallas)

sectores           planes_mantenimiento ordenes_trabajo   fallas
--------           ------------------ -------------   -----
id*                id*                 id*             id*
nombre*            activo_id* -> activos.id  activo_id* -> activos.id*
descripcion        frecuencia_tiempo     responsable* -> usuarios.id*
empresa_id*        frecuencia_uso        fecha_inicio
                   proximo_mantenimiento   fecha_fin
                   estado                estado
                                                 descripcion_tareas
                                                 activo_id* -> activos.id
                                                 plan_id -> planes_mantenimiento.id
                                                 responsable* -> usuarios.id
                                                 fecha_reporte
                                                 responsable* -> usuarios.id
                                                 activo_id* -> activos.id
                                                 tipo_falla*
                                                 fecha_resolucion
```

* = campos obligatorios (NOT NULL)

---

## 6. API Endpoints (Base Path: `/api/v1/`)

All endpoints require authentication and `empresa_id` validation in dependency.

| Endpoint | Recurso | Método |
|----------|---------|--------|
| `/empresas` | Empresas | GET, POST |
| `/empresas/{id}` | Empresa | GET, PUT, DELETE |
| `/usuarios` | Usuarios | GET, POST |
| `/usuarios/{id}` | Usuario | GET, PUT |
| `/activos` | Activos | GET, POST |
| `/activos/{id}` | Activo | GET, PUT |
| `/sectores` | Sectores | GET, POST |
| `/sectores/{id}` | Sector | GET, PUT |
| `/planes-mantenimiento` | Planes Mantenimiento | GET, POST |
| `/planes-mantenimiento/{id}` | Plan | GET, PUT |
| `/ordenes-trabajo` | Órdenes Trabajo | GET, POST |
| `/ordenes-trabajo/{id}` | OT | GET, PUT |
| `/fallas` | Fallas | GET, POST |
| `/fallas/{id}` | Fallo | GET, PUT |

---

## 7. Open Questions / Decisions Pending

1. **Authentication method**: JWT vs sesiones de FastAPI? — Define before Design.
2. **Central DB structure**: Qué tablas van en `mantix_core.db` vs `mantix_empresa_X.db`? — Propuesta: metadatos, configuración, users en central; datos operativos por empresa.
3. **Company creation flow**: ¿La step 6 (fallas/costo/equipos problemáticos) es un formulario de solo lectura o guarda datos? — Definir en Design.
4. **Index strategy**: Nombre exacto de índices para performance con 120+ activos? — Definir en Design.
5. **Backup strategy**: Frecuencia y método de backup de bases SQLite por empresa? — Tarea futura.

---

## 8. Delta Spec Ready for Consolidation

⚠️ **This spec is ready to be merged/consolidated** into the project's main specification documentation at `docs/specs/mantix-spec.md`. After human review and acceptance, this file can be moved to the consolidated specs directory or used as the baseline for the Design phase.

**Changes since initial proposal**: Full functional requirements decomposition, RFC 2119 strengths assigned to each requirement, verifiable scenarios added, non-functional requirements formalized, entity-relationship summary included, API endpoint list structured.

---
*Generado automáticamente en la fase SDD Spec. Tópico en Engram: `sdd/mantix/spec` (obs ID: 415).*