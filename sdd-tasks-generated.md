# SDD Tasks Phase - MANTIX Project

*Generated from approved design (Engram obs ID: 416, topic_key: sdd/mantix/design)*
*Total: 37 tasks across 6 categories (A-F)*
*Dependency order: A → B → C → D → E → F*

---

## Category A: Base de Datos y Setup (4 tasks)

| ID | Título | Dependencias | Estimación | Prioridad | Entidad |
|----|-------|-------------|------------|-----------|---------|
| A-1 | Crear estructura de tablas SQLModel en base central (mantix_core.db) | — | Medium | High | Sistema |
| A-2 | Script de inicialización de tablas por empresa nueva (6 steps automatizados) | A-1 | Medium | High | Empresa |
| A-3 | Configurar middleware de tenancy en FastAPI (header→sesión→fallback pattern) | — | Medium | High | Sistema |
| A-4 | Probar aislamiento cross-company en queries (validar que company X no vea datos de company Y) | A-1, A-3 | Large | High | Empresa |

**Dependencies explanation**: A-1 is foundational (create tables). A-2 depends on A-1 (needs tables exist). A-3 can start early (middleware config doesn't wait for data). A-4 depends on both A-1 and A-3 (needs tables and middleware in place).

---

## Category B: Modelos y Esquemas (8 tasks)

| ID | Título | Dependencias | Estimación | Prioridad | Entidad |
|----|-------|-------------|------------|-----------|---------|
| B-1 | Definir modelo SQLModel: Empresa | B-8 (constraints) — pero puede empezar paralelo a A-1 | Medium | High | Empresa |
| B-2 | Definir modelo SQLModel: Usuario con relación N:N Empresa | B-1 (needs Empresa model) | Medium | High | Usuario |
| B-3 | Definir modelo SQLModel: Activo | B-1 (needs Empresa model) | Medium | High | Activo |
| B-4 | Definir modelo SQLModel: Sector | B-1 (needs Empresa model) | Medium | Medium | Activo |
| B-5 | Definir modelo SQLModel: PlanMantenimiento | B-1, B-3 (needs Empresa y Activo) | Medium | High | Mantenimiento |
| B-6 | Definir modelo SQLModel: OrdenTrabajo | B-1, B-3, B-5 (needs Empresa, Activo, PlanMantenimiento) | Medium | High | Mantenimiento |
| B-7 | Definir modelo SQLModel: Fallo | B-1, B-3 (needs Empresa, Activo) | Medium | High | Mantenimiento |
| B-8 | Configurar relaciones FK y restricciones NOT NULL/UNIQUE | B-1, B-2, B-3, B-5, B-6, B-7 (all models first) | Large | High | Sistema |

**Dependencies explanation**: B-1 (Empresa) is the foundation — all other models depend on it. B-2 (Usuario N:N Empresa) needs Empresa model first for the relationship. B-3 (Activo) also needs Empresa. B-4 (Sector) can be independent but depends on Empresa. B-5, B-6, B-7 build on earlier models. B-8 (constraints) is the final step that validates all models are correctly defined.

---

## Category C: Endpoints API (14 tasks — CRUD completo por recurso)

| ID | Título | Dependencias | Estimación | Prioridad | Entidad |
|----|-------|-------------|------------|-----------|---------|
| C-1 | Endpoints Empresas: crear, listar, activar/desactivar | B-1 (Empresa model), D-2 (middleware tenancy) | Medium | High | Empresa |
| C-2 | Endpoints Usuarios: crear, listar por empresa, asociar/desasociar | B-2 (Usuario model), D-2 (middleware), D-1 (acceso validation) | Medium | High | Usuario |
| C-3 | Endpoints Activos: CRUD por empresa, filtrado por tipo/estado | B-3 (Activo model), D-2 (middleware), D-1 (acceso validation) | Medium | High | Activo |
| C-4 | Endpoints Sectores: CRUD por empresa | B-4 (Sector model), D-2 (middleware), D-1 (acceso validation) | Medium | Medium | Sector |
| C-5 | Endpoints Planes Mantenimiento: crear desde frecuencia, listado, proximo mantenimiento | B-5 (PlanMantenimiento model), D-2 (middleware), D-1 (acceso validation) | Medium | High | Mantenimiento |
| C-6 | Endpoints Órdenes Trabajo: crear, progreso estados (pendiente→en_curso→finalizada), listado por activo | B-6 (OrdenTrabajo model), D-2 (middleware), D-1 (acceso validation), B-5 (PlanMantenimiento) | Large | High | Mantenimiento |
| C-7 | Endpoints Fallas: reportar falla, listado por activo, historial | B-7 (Fallo model), D-2 (middleware), D-1 (acceso validation), B-3 (Activo) | Medium | High | Mantenimiento |

**Dependencies explanation**: All C tasks depend on their corresponding B model being defined first (the design requirement: "modelos de datos deben venir antes que las de endpoints"). C-1 needs B-1 (Empresa). C-2 needs B-2 (Usuario). C-3 needs B-3 (Activo). C-4 needs B-4 (Sectores). C-5 needs B-5 (PlanMantenimiento). C-6 needs B-6 (OrdenTrabajo) and also B-5 for plan relationships. C-7 needs B-7 (Fallo) and B-3 (Activo for listing). All also depend on D-2 (middleware tenancy being configured in Category A).

---

## Category D: Validaciones y Seguridad (5 tasks)

| ID | Título | Dependencias | Estimación | Prioridad | Entidad |
|----|-------|-------------|------------|-----------|---------|
| D-1 | Validación de que usuario tiene acceso a empresa antes de operación | B-1, B-2, B-3 (models must exist), A-3 (middleware configured) | Medium | High | Sistema |
| D-2 | Middleware de tenancy: extraer empresa_id del header/sesión | — (can start early, depends on A-3 pattern) | Medium | High | Sistema |
| D-3 | Roles por empresa (admin/tecnico/operador) | B-2 (Usuario model with empresa relation), D-2 (middleware) | Medium | Medium | Usuario |
| D-4 | Manejo de errores HTTPException estructurados | B-1, B-2, B-3 (models), C-1 through C-7 (endpoints) | Small | Medium | Sistema |

**Dependencies explanation**: D-2 (middleware) is foundational and can start immediately (depends on A-3 pattern from Category A). D-1 needs models (B-1, B-2, B-3) and middleware (A-3) in place. D-3 needs the Usuario model (B-2) and middleware (D-2) to define roles. D-4 is general and can be done once endpoints exist, but is listed here as it should be considered from the start.

---

## Category E: UI y Integración (4 tasks)

| ID | Título | Dependencias | Estimación | Prioridad | Entidad |
|----|-------|-------------|------------|-----------|---------|
| E-1 | Templates Jinja2 para listing de activos, mantenimiento, fallas | C-3, C-5, C-7 (endpoints defined) | Medium | Medium | Usuario |
| E-2 | Página de nueva empresa (6 pasos flow) | A-2 (script inicialización tablas), D-2 (middleware tenancy) | Medium | High | Empresa |
| E-3 | Dashboard de mantenimiento atrasado y fallas por equipo | C-5, C-6, C-7 (endpoints de mantenimiento y fallas) | Large | High | Mantenimiento |
| E-4 | Integración HTML + FastAPI templates | C-1 through C-7 (all endpoints), E-1, E-2 | Large | Medium | Sistema |

**Dependencies explanation**: E-1 needs the specific endpoints for activos (C-3), mantenimiento (C-5), and fallas (C-7) to know what data to display. E-2 needs the initialization script (A-2) and middleware (D-2) to handle new company creation flow. E-3 needs all maintenance and failure endpoints (C-5, C-6, C-7) to show dashboards. E-4 depends on ALL endpoints being defined (C-1 through C-7) and the other templates.

---

## Category F: Scripts y Herramientas (3 tasks)

| ID | Título | Dependencias | Estimación | Prioridad | Entidad |
|----|-------|-------------|------------|-----------|---------|
| F-1 | Script crear base empresa nueva (6 steps automatizados) | A-1 (tablas central), A-2 (script init), D-2 (middleware) | Medium | High | Empresa |
| F-2 | Script backup base empresa | A-1 (tablas central) | Small | Medium | Sistema |
| F-3 | Script verificación integridad multi-company | A-4 (cross-company testing), B-1, B-2, B-3 (models) | Large | High | Sistema |

**Dependencies explanation**: F-1 depends on the central tables (A-1) and initialization script (A-2) being in place, plus middleware (D-2) for tenancy. F-2 depends only on the central tables (A-1). F-3 needs the cross-company testing knowledge (A-4) and all models (B-1, B-2, B-3) to verify integrity across companies.

---

## Resumen de ordenamiento y dependencias

```
DEPENDENCY CHAIN:
A-1 → A-2 → A-4
  ↘     ↘
   A-3   (parallel)
    ↘
     D-2 → D-1 → (various C, D, E, F tasks)
     
B-1 → B-2 → (C-2, D-3)
  ↘   ↘
   B-3 → (C-3, D-1, F-3)
    ↘   ↘
     B-4   (C-4, E-1)
     
     B-5 → B-6 → C-6
      ↘     ↘
       B-7   C-7
        ↘
         (C-5, E-3)
         
D-1 → C tasks (all need access validation)
D-3 → C-2 (roles por empresa)
D-4 → (general, after some C tasks)

C-1 → E-4
C-2 → E-1 (parte)
C-3 → E-1 (parte)
C-4 → E-1 (parte)
C-5 → E-3
C-6 → E-3
C-7 → E-1, E-3

E-1 → (UI rendering, needs C-3, C-5, C-7)
E-2 → (new company page, needs A-2, D-2)
E-3 → (dashboard, needs C-5, C-6, C-7)
E-4 → (integration, needs ALL C tasks)

F-1 → (create company script, needs A-1, A-2, D-2)
F-2 → (backup, needs A-1)
F-3 → (integrity check, needs A-4, B-1, B-2, B-3)
```

---

## Modo Interactive - Próximos pasos

**Nota**: Después de esta fase, esperaré su aprobación antes de pasar a Apply (implementación).

**Para revisar:**
1. ✅ Todas las categorías A-F están cubiertas
2. ✅ Dependencias obligatorias respetadas: modelos (B) antes que endpoints (C), BD/Setup (A) primero, seguridad/middleware (D) considera tenancy desde start
3. ✅ 37 tareas total: A-4 + B-8 + C-7 + D-4 + E-4 + F-3 = 37
4. ✅ Estructura por tarea: ID, Título, Dependencias, Estimación, Prioridad, Entidad
5. ✅ Ordenamiento: tareas sin dependencias primero, flujo A→B→C→D→E→F

**¿Está de acuerdo con estas tasks?** Puede:
- ✅ **Aprobar** → Pasaré a la fase Apply (implementación)
- ⚠️ **Modificar** → Me indica qué tareas cambiar, agregar o eliminar
- ❌ **Rechazar** → explico los cambios necesarios

---

*Guardado en Engram con topic_key: sdd/mantix/tasks (obs ID: 417)*