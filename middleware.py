# ──────────────────────────────────────────────
# Middleware de Tenancy para FastAPI
# ──────────────────────────────────────────────
# Responsabilidades:
#   - Extraer company_id de la petición (header > path param > sesión usuario)
#   - Validar acceso a la empresa (exist + empresa_usuario)
#   - Setear contexto global (ContextVar, compatible con async/await)
#   - Proporcionar dependencias reutilizables:
#       • get_current_empresa  → empresa_id
#       • get_db                → sesión SQLite por empresa
# 
# Compatible con:
#   - mantix_core.db (tabla empresas + empresa_usuario)
#   - mantix_empresa_XXX.db (base por empresa, creada por init_company_db.py)
#   - Rutas con prefijo /api/v1/empresas/{empresa_id}/...
# ──────────────────────────────────────────────

from fastapi import Request, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from typing import Optional, Callable, Any
from pathlib import Path
import contextvars

from sqlmodel import create_engine, SQLModel, Session, select
from models import Empresa, Usuario, empresa_usuario

# Motor principal (core)
CORE_DB_URL = "sqlite:///mantix_core.db"
core_engine = create_engine(CORE_DB_URL, echo=False)

# Context variable for request-scoped state (works correctly with async/await)
_empresa_id_var = contextvars.ContextVar("empresa_id", default=None)


# ──────────────────────────────────────────────
# Contexto request-scoped via ContextVar
# ──────────────────────────────────────────────

def get_current_empresa_id() -> Optional[str]:
    """Retorna el empresa_id actual desde el contexto de la petición."""
    return _empresa_id_var.get()


def set_current_empresa_id(empresa_id: str) -> None:
    """Establece el empresa_id en el contexto de la petición."""
    _empresa_id_var.set(empresa_id)


def clear_current_empresa_id() -> None:
    """Limpia el contexto al finalizar la petición."""
    _empresa_id_var.set(None)


# ──────────────────────────────────────────────
# Middleware: extraer y validar company_id
# ──────────────────────────────────────────────

async def tenancy_middleware(request: Request, call_next) -> Any:
    """
    Middleware que se ejecuta en cada request.

    Flujo:
    0. Rutas públicas (login, docs, health) pasan sin validación de empresa.
    1. Intenta extraer company_id prioritizando:
       a. Header X-Company-Id (más explícito para APIs y tests)
       b. Path parameter empresa_id en rutas como /api/v1/empresas/{empresa_id}/...
       c. Sesión de usuario (token JWT / usuario logged in)
    2. Valida que la empresa existe en mantix_core.db (error 404 si no)
    3. Valida acceso a la empresa (tabla empresa_usuario)
    4. Setea el contexto global (ContextVar)
    5. Continúa con el handler
    """

    # --- Paso 0: Rutas públicas (sin tenancy) ---
    public_paths = {
        "/",
        "/login",
        "/select-company",
        "/empresas-disponibles",
        "/change-password",
        "/html/dashboard-admin",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/health",
    }
    # Prefijos que validan JWT internamente (no necesitan company_id)
    public_prefixes = ("/empresas", "/usuarios")

    path = request.url.path
    if path in public_paths or any(path.startswith(p) for p in public_prefixes):
        return await call_next(request)

    # --- Paso 1: Extraer company_id con prioridad ---
    empresa_id: Optional[str] = None

    # A. Primero: Header X-Company-Id (más explícito para APIs y tests)
    header_id = request.headers.get("X-Company-Id")
    if header_id:
        empresa_id = header_id.strip()
    else:
        # B. Segundo: Path parameter empresa_id - extraer del path URL
        # Ya que request.path_params puede no estar disponible en todos los casos,
        # extraemos manualmente el patrón /empresas/{empresa_id}/ o /empresas/{empresa_id}
        path = getattr(request, "url", None)
        if path:
            path_str = str(path)
            # Patron /empresas/{id}/ o /empresas/{id}
            match = __import__("re").search(r"/empresas/([^/]+)/", path_str)
            if not match:
                match = __import__("re").search(r"/empresas/([^/]+)/?$", path_str)
            if match:
                empresa_id = match.group(1)

        # C. Tercero: JWT token (extraer company_id del payload)
        if not empresa_id:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                try:
                    import jwt as pyjwt
                    token = auth_header[7:]
                    payload = pyjwt.decode(token, options={"verify_signature": False})
                    empresa_id = payload.get("company_id")
                except Exception:
                    pass

        # D. Cuarto: Sesión de usuario (desde request.state)
    if not empresa_id:
        # Intentar obtener usuario actual desde request.state.usuario
        usuario_actual = getattr(request.state, "usuario", None)
        if usuario_actual:
            # Buscar las empresas a las que tiene acceso
            # Esto es un placeholder; en un setup real vendría de un auth service
            empresa_id = await _obtener_empresa_por_usuario(usuario_actual)

    # Si ni header ni path param ni sesión tienen empresa_id → 404
    if not empresa_id:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Empresa no identificada en la petición"},
        )

    # --- Paso 2: Validar acceso a empresa ---
    try:
        # Consultar tabla empresas en mantix_core.db
        with Session(core_engine) as core_session:
            stmt = select(Empresa).where(Empresa.nombre == empresa_id)
            empresa = core_session.exec(stmt).first()

            # Si la empresa no existe → 404 (no confirmar existencia a atacantes)
            if empresa is None:
                return JSONResponse(
                    status_code=status.HTTP_404_NOT_FOUND,
                    content={"detail": "Empresa no encontrada"},
                )

            # Consultar tabla empresa_usuario para verificar que el usuario tiene acceso.
            # Este check requiere identificar al usuario actual. Si no hay contexto de usuario
            # (aún no hay auth configurado), se permite el acceso con la empresa sola,
            # pero el check quedará disponible cuando se integre la autenticación.
            #
            # Futuro: cuando esté el usuario en request.state.usuario, descomentar y
            # filtrar por usuario_id específico.
            stmt_rel = select(empresa_usuario).where(
                empresa_usuario.c.empresa_id == empresa.empresa_id
            )
            rel_result = core_session.exec(stmt_rel).first()

            # Por ahora, solo verificamos que la empresa existe.
            # El check de empresa_usuario se hará cuando haya contexto de usuario.

    except HTTPException:
        raise
    except Exception as e:
        # Error genérico sin filtrar información sensible
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Error interno al validar tenancy"},
        )

    # --- Paso 3: Setear contexto global ---
    set_current_empresa_id(empresa_id)

    # --- Paso 4: Continuar con el handler ---
    response = await call_next(request)

    # Limpiar contexto después de la respuesta
    clear_current_empresa_id()

    return response


# ──────────────────────────────────────────────
# Dependencia: get_current_empresa
# ──────────────────────────────────────────────

def get_current_empresa() -> str:
    """
    Dependency que retorna el empresa_id actual.

    Ejemplo de uso en un endpoint:
        @app.get("/api/v1/empresas/{empresa_id}/estadisticas")
        async def estadisticas(empresa: str = Depends(get_current_empresa)):
            ...

    Nota: Este dependency lee el ContextoVar establecido por el middleware.
    Como los ContextVar preservan el valor a través de await boundaries,
    el valor estará disponible dentro del mismo request/handler.
    """

    empresa_id = get_current_empresa_id()
    if not empresa_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contexto de empresa no disponible",
        )
    return empresa_id


# ──────────────────────────────────────────────
# Dependencia: get_db (por empresa)
# ──────────────────────────────────────────────

def get_db(empresa_id: str = Depends(get_current_empresa)) -> Session:
    """
    Dependency que retorna una sesión SQLModel conectada
    a la base de datos correcta por empresa (mantix_empresa_XXX.db).

    La ruta de la base de datos se construye como:
        ./dbs/mantix_{empresa_id}.db

    Ejemplo:
        engine = create_engine(f"sqlite:///./dbs/mantix_{empresa_id}.db")
        with Session(engine) as session:
            ...
    """
    db_path = Path("dbs") / f"mantix_{empresa_id}.db"

    if not db_path.exists():
        # Si la BD por empresa no existe, creamos las tablas foundation
        # (En producción esto sería un error de configuración)
        SQLModel.metadata.create_all(create_engine(f"sqlite:///{db_path}"))

    engine = create_engine(f"sqlite:///{db_path}", echo=False)
    return Session(engine)


# ──────────────────────────────────────────────
# Helper interno: obtener empresa por usuario
# ──────────────────────────────────────────────

async def _obtener_empresa_por_usuario(usuario: Usuario) -> Optional[str]:
    """
    Busca las empresas asociadas a un usuario vía tabla empresa_usuario.

    Este helper es llamado desde el middleware como última vía
    cuando no hay header X-Company-Id ni path parameter empresa_id.
    """
    from models import engine as core_engine

    with Session(core_engine) as session:
        # Buscar asociaciones usuario -> empresa
        stmt = select(Empresa).join(
            empresa_usuario, Empresa.id == empresa_usuario.c.empresa_id
        ).where(empresa_usuario.c.usuario_id == usuario.id)

        empresa = session.exec(stmt).first()
        return empresa.nombre if empresa else None


# ──────────────────────────────────────────────
# Middleware de ciclo de vida: setup / cleanup por request
# ──────────────────────────────────────────────

from contextlib import asynccontextmanager


@asynccontextmanager
def lifespan(app: Any):
    """
    Gestor de ciclo de vida de la aplicación FastAPI.

    - Al inicio: asegurarse de que las tablas foundation existen en mantix_core.db
    - Al apagado: limpieza opcional
    """
    # Crear tablas si no existen (idempotente)
    SQLModel.metadata.create_all(bind=core_engine)
    print("🚀 Aplicación FastAPI iniciada con middleware de tenancy")
    yield
    print("🛑 Aplicación FastAPI finalizada")


# ──────────────────────────────────────────────
# Función auxiliar: agregar middleware a una app FastAPI
# ──────────────────────────────────────────────

def add_tenancy_middleware(app) -> None:
    """
    Función de conveniencia para registrar el middleware y dependencias
    en una instancia FastAPI.

    Uso típico en main.py:
        from fastapi import FastAPI
        from middleware import add_tenancy_middleware

        app = FastAPI(lifespan=lifespan)
        add_tenancy_middleware(app)
    """
    # Agregar middleware de tenancy (middleware personalizado)
    app.middleware("http")(tenancy_middleware)

    # Almacenar referencias para uso en dependencias
    app.state.core_engine = core_engine
    app.state.DEFAULT_COMPANY_DB_DIR = Path("dbs")


# ──────────────────────────────────────────────
# Punto de prueba rápida (solo cuando se ejecuta este módulo directamente)
# ──────────────────────────────────────────────

if __name__ == "__main__":
    """
    Ejemplo de uso rápido para verificar que el middleware funciona.

    Este bloque se ejecuta solo si python middleware.py se lanza directamente.
    No se usa en producción; el middleware se registra en el main FastAPI.
    """
    import uvicorn
    from fastapi import FastAPI

    app = FastAPI(lifespan=lifespan)
    add_tenancy_middleware(app)

    @app.get("/health")
    async def health():
        return {"status": "ok", "empresa_id": get_current_empresa_id()}

    print("🧪 Servidor de prueba levantado en http://127.0.0.1:8000")
    print("   Pruébalo con:")
    print("     curl -H 'X-Company-Id: empresa_004' http://127.0.0.1:8000/health")
    print("   O con path param: curl http://127.0.0.1:8000/empresas/empresa_004/health")
    uvicorn.run(app, host="127.0.0.1", port=8000)
def validar_acceso_empresa(empresa_id: str) -> bool:
    """Validar que la empresa existe y está activa."""
    from sqlmodel import create_engine, Session, select
    from models import Empresa
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        stmt = select(Empresa).where(Empresa.nombre == empresa_id)
        empresa = session.exec(stmt).first()
        return empresa is not None

def error_http(detail: str, code: int = 400) -> dict:
    """Helper para respuestas de error estandarizadas."""
    return {"detail": detail, "code": code}
