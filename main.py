from fastapi import FastAPI, Depends, Request, HTTPException, status
from contextlib import asynccontextmanager
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse

from middleware import add_tenancy_middleware, get_current_empresa, get_db, validar_acceso_empresa, error_http

# Configuración de Jinja2Templates
templates = Jinja2Templates(directory="templates")

# ──────────────────────────────────────────────
# Patrón de manejo de errores HTTPException
# ──────────────────────────────────────────────
# Estructura estándar en todos los endpoints:
#   raise error_http(status_code, detail="mensaje claro y accionable")
# 
# Estados HTTP comunes:
#   404 Not Found: recurso no existe
#   409 Conflict: recurso ya existe (duplicate)
#   400 Bad Request: datos de entrada inválidos
#   403 Forbidden: sin permisos (por implementar)
#
# Cada endpoint debe usar el helper error_http() en lugar de
# levantar HTTPException directamente, para mantener la
# consistencia en el formato de response body.
# ──────────────────────────────────────────────, error_http
from models import Empresa, Usuario, Activo, Sector, Tipo, PlanMantenimiento, OrdenTrabajo, Fallo, empresa_usuario
from sqlmodel import Session, select, create_engine, insert


@asynccontextmanager
async def lifespan(app):
    # Startup: nothing critical here for now
    yield

app = FastAPI(lifespan=lifespan)

# Add tenancy middleware (must be before routes)
add_tenancy_middleware(app)


@app.get("/")
async def root():
    return {"message": "MANTIX API - Mantenimiento Preventivo Multiempresa"}


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Servir página de login HTML."""
    template = templates.env.get_template("login.html")
    rendered = template.render(request=request)
    return HTMLResponse(content=rendered)


@app.get("/select-company", response_class=HTMLResponse)
async def select_company_page(request: Request):
    """Servir página de selección de empresa (para admins)."""
    template = templates.env.get_template("select_company.html")
    rendered = template.render(request=request)
    return HTMLResponse(content=rendered)


@app.get("/html/usuarios", response_class=HTMLResponse)
async def html_usuarios(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de gestión de usuarios (solo admin)."""
    template = templates.env.get_template("usuarios.html")
    rendered = template.render(empresa_id=empresa_id)
    return HTMLResponse(content=rendered)


@app.get("/html/empresas", response_class=HTMLResponse)
async def html_empresas(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de gestión de empresas (solo admin)."""
    template = templates.env.get_template("empresas.html")
    rendered = template.render(empresa_id=empresa_id)
    return HTMLResponse(content=rendered)


@app.get("/html/dashboard-admin", response_class=HTMLResponse)
async def html_dashboard_admin(request: Request):
    """Servir template HTML de dashboard administrador (sin empresa específica)."""
    template = templates.env.get_template("dashboard_admin.html")
    rendered = template.render()
    return HTMLResponse(content=rendered)


# ──────────────────────────────────────────────
# Rutas HTML - Templates Jinja2
# ──────────────────────────────────────────────
@app.get("/html/activos", response_class=HTMLResponse)
async def html_activos(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de listing de activos (carga datos via JS)."""
    template = templates.env.get_template("activos_listing.html")
    return HTMLResponse(content=template.render(empresa_id=empresa_id))


@app.get("/html/planes-mantenimiento", response_class=HTMLResponse)
async def html_planes_mantenimiento(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de listing de planes (carga datos via JS)."""
    template = templates.env.get_template("planes_mantenimiento_listing.html")
    return HTMLResponse(content=template.render(empresa_id=empresa_id))


@app.get("/html/fallas", response_class=HTMLResponse)
async def html_fallas(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de listing de fallas (carga datos via JS)."""
    template = templates.env.get_template("fallas_listing.html")
    return HTMLResponse(content=template.render(empresa_id=empresa_id))


@app.get("/html/sectores", response_class=HTMLResponse)
async def html_sectores(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de listing de sectores (carga datos via JS)."""
    template = templates.env.get_template("sector_listing.html")
    return HTMLResponse(content=template.render(empresa_id=empresa_id))


@app.get("/html/nueva-empresa", response_class=HTMLResponse)
async def html_nueva_empresa(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de flujo de 6 pasos para nueva empresa."""
    template = templates.env.get_template("nueva_empresa.html")
    rendered = template.render(
        empresa_id=empresa_id
    )
    # Insertar meta tag X-Company-Id en el head
    head_close = rendered.find('</head>')
    if head_close > 0:
        meta_tag = '<meta name="x-company-id" content="' + empresa_id + '">'
        rendered = rendered[:head_close] + meta_tag + rendered[head_close:]
    
    return HTMLResponse(content=rendered)


@app.get("/html/dashboard", response_class=HTMLResponse)
async def html_dashboard(request: Request, empresa_id: str = Depends(get_current_empresa)):
    """Servir template HTML de dashboard de mantenimiento."""
    template = templates.env.get_template("dashboard.html")
    rendered = template.render()
    # Insertar meta tag X-Company-Id en el head
    head_close = rendered.find('</head>')
    if head_close > 0:
        meta_tag = '<meta name="x-company-id" content="' + empresa_id + '">'
        rendered = rendered[:head_close] + meta_tag + rendered[head_close:]
    
    return HTMLResponse(content=rendered)



@app.post("/empresas")
async def crear_empresa(nombre: str, estado: str = "activo"):
    """Crear una nueva empresa."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        # Verificar que la empresa no existe ya
        stmt = select(Empresa).where(Empresa.nombre == nombre)
        existente = session.exec(stmt).first()
        if existente:
            raise error_http(status_code=status.HTTP_409_CONFLICT, detail="Empresa ya existe")
        empresa = Empresa(nombre=nombre, estado=estado)
        session.add(empresa)
        session.commit()
        session.refresh(empresa)
        return {"empresa_id": empresa.empresa_id, "nombre": empresa.nombre, "estado": empresa.estado}


@app.put("/empresas/{empresa_id}")
async def actualizar_empresa(empresa_id: int, request: Request):
    """Editar empresa: nombre y/o estado (solo admin)."""
    require_admin(request)
    body = await request.json()

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        empresa = session.get(Empresa, empresa_id)
        if not empresa:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")

        if "nombre" in body and body["nombre"]:
            existing = session.exec(
                select(Empresa).where(Empresa.nombre == body["nombre"], Empresa.empresa_id != empresa_id)
            ).first()
            if existing:
                raise HTTPException(status_code=409, detail="Nombre de empresa ya existe")
            empresa.nombre = body["nombre"]
        if "estado" in body and body["estado"]:
            empresa.estado = body["estado"]

        session.add(empresa)
        session.commit()
        session.refresh(empresa)
        return {"empresa_id": empresa.empresa_id, "nombre": empresa.nombre, "estado": empresa.estado}


@app.delete("/empresas/{empresa_id}")
async def eliminar_empresa(empresa_id: int, request: Request):
    """Eliminar empresa (solo admin)."""
    require_admin(request)

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        empresa = session.get(Empresa, empresa_id)
        if not empresa:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")

        # Verificar que no tenga registros asociados
        from models import Sector, Activo
        users = session.exec(select(Usuario).where(Usuario.empresa_id == empresa_id)).all()
        sectores = session.exec(select(Sector).where(Sector.empresa_id == empresa_id)).all()
        activos = session.exec(select(Activo).where(Activo.empresa_id == empresa_id)).all()

        problems = []
        if users:
            problems.append(f"{len(users)} usuario(s)")
        if sectores:
            problems.append(f"{len(sectores)} sector(es)")
        if activos:
            problems.append(f"{len(activos)} activo(s)")

        if problems:
            raise HTTPException(
                status_code=409,
                detail=f"No se puede eliminar: tiene {', '.join(problems)} asociados",
            )

        session.delete(empresa)
        session.commit()
        return {"message": f"Empresa '{empresa.nombre}' eliminada"}


@app.post("/usuarios")
async def crear_usuario(request: Request):
    """Crear un nuevo usuario (requiere token de admin)."""
    # Validar token
    import jwt as pyjwt
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token requerido")
    try:
        payload = pyjwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido")
    if payload.get("rol") != "admin":
        raise HTTPException(status_code=403, detail="Solo admins pueden crear usuarios")

    body = await request.json()
    nombre = body.get("nombre")
    email = body.get("email")
    password = body.get("password")
    rol = body.get("rol", "operador")
    empresa_nombre = body.get("empresa_nombre")  # nombre de la empresa

    if not nombre or not email or not password:
        raise HTTPException(status_code=400, detail="nombre, email y password son requeridos")

    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Password debe tener al menos 6 caracteres")

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        # Verificar que el email no exista
        stmt = select(Usuario).where(Usuario.email == email)
        existente = session.exec(stmt).first()
        if existente:
            raise HTTPException(status_code=409, detail="Usuario ya existe")

        # Resolver empresa_id si se proporciona nombre
        empresa_id = None
        if empresa_nombre:
            empresa = session.exec(
                select(Empresa).where(Empresa.nombre == empresa_nombre)
            ).first()
            if not empresa:
                raise HTTPException(status_code=404, detail=f"Empresa '{empresa_nombre}' no encontrada")
            empresa_id = empresa.empresa_id

        from models import hash_password
        usuario = Usuario(
            nombre=nombre,
            email=email,
            password_hash=hash_password(password),
            rol=rol,
            empresa_id=empresa_id,
        )
        session.add(usuario)
        session.commit()
        session.refresh(usuario)

        return {
            "usuario_id": usuario.usuario_id,
            "nombre": usuario.nombre,
            "email": usuario.email,
            "rol": usuario.rol,
            "empresa_id": usuario.empresa_id,
        }


@app.get("/usuarios")
async def listar_usuarios(request: Request):
    """Listar todos los usuarios (requiere token admin)."""
    import jwt as pyjwt
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token requerido")
    try:
        payload = pyjwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido")
    if payload.get("rol") != "admin":
        raise HTTPException(status_code=403, detail="Solo admins pueden ver usuarios")

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        stmt = select(Usuario)
        usuarios = session.exec(stmt).all()
        result = []
        for u in usuarios:
            empresa_nombre = None
            if u.empresa_id:
                emp = session.get(Empresa, u.empresa_id)
                if emp:
                    empresa_nombre = emp.nombre
            result.append({
                "usuario_id": u.usuario_id,
                "nombre": u.nombre,
                "email": u.email,
                "rol": u.rol,
                "empresa_nombre": empresa_nombre,
                "fecha_creacion": str(u.fecha_creacion) if u.fecha_creacion else None,
            })
        return result


def require_admin(request: Request) -> dict:
    """Validar que el request tiene un token JWT de admin. Retorna el payload."""
    import jwt as pyjwt
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token requerido")
    try:
        payload = pyjwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido")
    if payload.get("rol") != "admin":
        raise HTTPException(status_code=403, detail="Requiere rol admin")
    return payload


@app.put("/usuarios/{usuario_id}")
async def actualizar_usuario(usuario_id: int, request: Request):
    """Editar usuario (solo admin)."""
    require_admin(request)
    body = await request.json()

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        user = session.get(Usuario, usuario_id)
        if not user:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")

        if "nombre" in body and body["nombre"]:
            user.nombre = body["nombre"]
        if "email" in body and body["email"]:
            # Verificar email único
            existing = session.exec(
                select(Usuario).where(Usuario.email == body["email"], Usuario.usuario_id != usuario_id)
            ).first()
            if existing:
                raise HTTPException(status_code=409, detail="Email ya está en uso")
            user.email = body["email"]
        if "password" in body and body["password"]:
            if len(body["password"]) < 6:
                raise HTTPException(status_code=400, detail="Password debe tener al menos 6 caracteres")
            from models import hash_password
            user.password_hash = hash_password(body["password"])
        if "empresa_nombre" in body:
            if body["empresa_nombre"]:
                emp = session.exec(
                    select(Empresa).where(Empresa.nombre == body["empresa_nombre"])
                ).first()
                if not emp:
                    raise HTTPException(status_code=404, detail="Empresa no encontrada")
                user.empresa_id = emp.empresa_id
            else:
                user.empresa_id = None

        session.add(user)
        session.commit()
        session.refresh(user)

        empresa_nombre = None
        if user.empresa_id:
            emp = session.get(Empresa, user.empresa_id)
            if emp:
                empresa_nombre = emp.nombre

        return {
            "usuario_id": user.usuario_id,
            "nombre": user.nombre,
            "email": user.email,
            "rol": user.rol,
            "empresa_nombre": empresa_nombre,
        }


@app.delete("/usuarios/{usuario_id}")
async def eliminar_usuario(usuario_id: int, request: Request):
    """Eliminar usuario (solo admin)."""
    require_admin(request)

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        user = session.get(Usuario, usuario_id)
        if not user:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        if user.rol == "admin":
            raise HTTPException(status_code=403, detail="No se puede eliminar un admin")
        session.delete(user)
        session.commit()
        return {"message": f"Usuario '{user.nombre}' eliminado"}


@app.post("/usuarios/{usuario_id}/empresas/{empresa_id}")
async def asociar_usuario_empresa(usuario_id: int, empresa_id: str):
    """Asociar un usuario a una empresa."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        # Verificar que el usuario existe
        usuario = session.get(Usuario, usuario_id)
        if not usuario:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuario no encontrado",
            )
        # Verificar que la empresa existe
        stmt_e = select(Empresa).where(Empresa.nombre == empresa_id)
        empresa = session.exec(stmt_e).first()
        if not empresa:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Empresa no encontrada",
            )
        # Link usuario -> empresa
        from models import empresa_usuario
        stmt_link = insert(empresa_usuario).values(
            empresa_id=empresa.id, usuario_id=usuario.id
        )
        session.exec(stmt_link)
        session.commit()
        return {
            "message": "Usuario asociado a empresa exitosamente",
            "usuario_id": usuario.usuario_id,
            "empresa_id": empresa.id,
        }


@app.post("/activos")
async def crear_activo(request: Request):
    """Crear un nuevo activo."""
    body = await request.json()
    nombre = body.get("nombre")
    tipo_id = body.get("tipo_id")
    empresa_nombre = body.get("empresa_nombre")
    sector_id = body.get("sector_id")
    if not nombre:
        raise HTTPException(status_code=400, detail="nombre es requerido")

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        # Resolver empresa_id desde nombre
        empresa_id = None
        if empresa_nombre:
            emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_nombre)).first()
            if not emp:
                raise HTTPException(status_code=404, detail="Empresa no encontrada")
            empresa_id = emp.empresa_id

        existente = session.exec(
            select(Activo).where(Activo.nombre == nombre, Activo.empresa_id == empresa_id)
        ).first()
        if existente:
            raise HTTPException(status_code=409, detail="Activo ya existe en esta empresa")

        activo = Activo(nombre=nombre, tipo_id=tipo_id, empresa_id=empresa_id, sector_id=sector_id, estado="operativo")
        session.add(activo)
        session.commit()
        session.refresh(activo)
        return {"activo_id": activo.activo_id, "nombre": activo.nombre, "tipo_id": activo.tipo_id, "empresa_id": activo.empresa_id, "estado": activo.estado}


@app.get("/activos")
async def listar_activos(empresa_id: str = Depends(get_current_empresa)):
    """Listar activos con información de tipo."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        # Resolver empresa_id (nombre) → int ID
        emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_id)).first()
        if not emp:
            return []
        activos = session.exec(select(Activo).where(Activo.empresa_id == emp.empresa_id)).all()
        result = []
        for a in activos:
            tipo_nombre = None
            if a.tipo_id:
                t = session.get(Tipo, a.tipo_id)
                if t:
                    tipo_nombre = t.nombre
            sector_nombre = None
            if a.sector_id:
                sec = session.get(Sector, a.sector_id)
                if sec:
                    sector_nombre = sec.nombre
            result.append({
                "activo_id": a.activo_id,
                "nombre": a.nombre,
                "tipo_id": a.tipo_id,
                "tipo": tipo_nombre,
                "empresa_id": a.empresa_id,
                "sector_id": a.sector_id,
                "sector_nombre": sector_nombre,
                "estado": a.estado,
                "fecha_adquisicion": str(a.fecha_adquisicion) if a.fecha_adquisicion else None,
            })
        return result


@app.put("/activos/{activo_id}")
async def actualizar_activo(activo_id: int, request: Request):
    """Actualizar un activo."""
    body = await request.json()
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        activo = session.get(Activo, activo_id)
        if not activo:
            raise HTTPException(status_code=404, detail="Activo no encontrado")
        if "nombre" in body and body["nombre"]:
            activo.nombre = body["nombre"]
        if "tipo_id" in body and body["tipo_id"] is not None:
            activo.tipo_id = body["tipo_id"]
        if "estado" in body and body["estado"]:
            activo.estado = body["estado"]
        if "sector_id" in body:
            activo.sector_id = body["sector_id"]
        session.add(activo)
        session.commit()
        session.refresh(activo)
        tipo_nombre = None
        if activo.tipo_id:
            t = session.get(Tipo, activo.tipo_id)
            if t:
                tipo_nombre = t.nombre
        return {"activo_id": activo.activo_id, "nombre": activo.nombre, "tipo_id": activo.tipo_id, "tipo": tipo_nombre, "empresa_id": activo.empresa_id, "estado": activo.estado}


@app.delete("/activos/{activo_id}")
async def eliminar_activo(activo_id: int):
    """Eliminar un activo (verifica dependencias)."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        activo = session.get(Activo, activo_id)
        if not activo:
            raise HTTPException(status_code=404, detail="Activo no encontrado")
        ots = session.exec(select(OrdenTrabajo).where(OrdenTrabajo.activo_id == activo_id)).all()
        planes = session.exec(select(PlanMantenimiento).where(PlanMantenimiento.activo_id == activo_id)).all()
        problems = []
        if ots:
            problems.append(f"{len(ots)} orden(es) de trabajo")
        if planes:
            problems.append(f"{len(planes)} plan(es) de mantenimiento")
        if problems:
            raise HTTPException(status_code=409, detail=f"No se puede eliminar: tiene {', '.join(problems)} asociados")
        session.delete(activo)
        session.commit()
        return {"result": True, "activo_id": activo_id}


@app.post("/sectores")
async def crear_sector(request: Request):
    """Crear un nuevo sector."""
    body = await request.json()
    nombre = body.get("nombre")
    descripcion = body.get("descripcion")
    empresa_nombre = body.get("empresa_nombre")
    if not nombre:
        raise HTTPException(status_code=400, detail="nombre es requerido")

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        empresa_id = None
        if empresa_nombre:
            emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_nombre)).first()
            if not emp:
                raise HTTPException(status_code=404, detail="Empresa no encontrada")
            empresa_id = emp.empresa_id

        existente = session.exec(
            select(Sector).where(Sector.nombre == nombre, Sector.empresa_id == empresa_id)
        ).first()
        if existente:
            raise HTTPException(status_code=409, detail="Sector ya existe en esta empresa")

        sector = Sector(nombre=nombre, descripcion=descripcion, empresa_id=empresa_id)
        session.add(sector)
        session.commit()
        session.refresh(sector)
        return {"sector_id": sector.sector_id, "nombre": sector.nombre, "descripcion": sector.descripcion, "empresa_id": sector.empresa_id}


@app.get("/sectores")
async def listar_sectores(empresa_id: str = Depends(get_current_empresa)):
    """Listar sectores."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_id)).first()
        if not emp:
            return []
        sectores = session.exec(select(Sector).where(Sector.empresa_id == emp.empresa_id)).all()
        result = []
        for s in sectores:
            activos_count = session.exec(select(Activo).where(Activo.sector_id == s.sector_id)).all()
            result.append({
                "sector_id": s.sector_id,
                "nombre": s.nombre,
                "descripcion": s.descripcion,
                "empresa_id": s.empresa_id,
                "total_activos": len(activos_count),
            })
        return result


@app.put("/sectores/{sector_id}")
async def actualizar_sector(sector_id: int, request: Request):
    """Actualizar un sector."""
    body = await request.json()
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        sector = session.get(Sector, sector_id)
        if not sector:
            raise HTTPException(status_code=404, detail="Sector no encontrado")
        if "nombre" in body and body["nombre"]:
            sector.nombre = body["nombre"]
        if "descripcion" in body:
            sector.descripcion = body["descripcion"]
        session.add(sector)
        session.commit()
        session.refresh(sector)
        return {"sector_id": sector.sector_id, "nombre": sector.nombre, "descripcion": sector.descripcion, "empresa_id": sector.empresa_id}


@app.delete("/sectores/{sector_id}")
async def eliminar_sector(sector_id: int):
    """Eliminar un sector (verifica dependencias)."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        sector = session.get(Sector, sector_id)
        if not sector:
            raise HTTPException(status_code=404, detail="Sector no encontrado")
        activos = session.exec(select(Activo).where(Activo.sector_id == sector_id)).all()
        if activos:
            raise HTTPException(status_code=409, detail=f"No se puede eliminar: tiene {len(activos)} activo(s) asociados")
        session.delete(sector)
        session.commit()
        return {"result": True, "sector_id": sector_id}


@app.post("/tipos")
async def crear_tipo(request: Request):
    """Crear un nuevo tipo."""
    body = await request.json()
    nombre = body.get("nombre")
    descripcion = body.get("descripcion")
    empresa_nombre = body.get("empresa_nombre")
    if not nombre:
        raise HTTPException(status_code=400, detail="nombre es requerido")

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        empresa_id = None
        if empresa_nombre:
            emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_nombre)).first()
            if not emp:
                raise HTTPException(status_code=404, detail="Empresa no encontrada")
            empresa_id = emp.empresa_id

        existente = session.exec(
            select(Tipo).where(Tipo.nombre == nombre, Tipo.empresa_id == empresa_id)
        ).first()
        if existente:
            raise HTTPException(status_code=409, detail="Tipo ya existe en esta empresa")

        tipo = Tipo(nombre=nombre, descripcion=descripcion, empresa_id=empresa_id)
        session.add(tipo)
        session.commit()
        session.refresh(tipo)
        return {"tipo_id": tipo.tipo_id, "nombre": tipo.nombre, "descripcion": tipo.descripcion, "empresa_id": tipo.empresa_id}


@app.get("/tipos")
async def listar_tipos(empresa_id: str = Depends(get_current_empresa)):
    """Listar tipos."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_id)).first()
        if not emp:
            return []
        tipos = session.exec(select(Tipo).where(Tipo.empresa_id == emp.empresa_id)).all()
        result = []
        for t in tipos:
            activos_count = session.exec(select(Activo).where(Activo.tipo_id == t.tipo_id)).all()
            result.append({
                "tipo_id": t.tipo_id,
                "nombre": t.nombre,
                "descripcion": t.descripcion,
                "empresa_id": t.empresa_id,
                "total_activos": len(activos_count),
            })
        return result


@app.put("/tipos/{tipo_id}")
async def actualizar_tipo(tipo_id: int, request: Request):
    """Actualizar un tipo."""
    body = await request.json()
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        tipo = session.get(Tipo, tipo_id)
        if not tipo:
            raise HTTPException(status_code=404, detail="Tipo no encontrado")
        if "nombre" in body and body["nombre"]:
            tipo.nombre = body["nombre"]
        if "descripcion" in body:
            tipo.descripcion = body["descripcion"]
        session.add(tipo)
        session.commit()
        session.refresh(tipo)
        return {"tipo_id": tipo.tipo_id, "nombre": tipo.nombre, "descripcion": tipo.descripcion, "empresa_id": tipo.empresa_id}


@app.delete("/tipos/{tipo_id}")
async def eliminar_tipo(tipo_id: int):
    """Eliminar un tipo (verifica dependencias)."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        tipo = session.get(Tipo, tipo_id)
        if not tipo:
            raise HTTPException(status_code=404, detail="Tipo no encontrado")
        activos = session.exec(select(Activo).where(Activo.tipo_id == tipo_id)).all()
        if activos:
            raise HTTPException(status_code=409, detail=f"No se puede eliminar: tiene {len(activos)} activo(s) asociados")
        session.delete(tipo)
        session.commit()
        return {"result": True, "tipo_id": tipo_id}


@app.post("/planes-mantenimiento")
async def crear_plane_mantenimiento(request: Request):
    """Crear un nuevo plan de mantenimiento."""
    body = await request.json()
    activo_id = body.get("activo_id")
    frecuencia_tiempo = body.get("frecuencia_tiempo")
    frecuencia_uso = body.get("frecuencia_uso")
    notas = body.get("notas")
    if not activo_id:
        raise HTTPException(status_code=400, detail="activo_id es requerido")

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        activo = session.get(Activo, activo_id)
        if not activo:
            raise HTTPException(status_code=404, detail="Activo no encontrado")

        from datetime import date
        hoy = date.today()
        proximo = None
        if frecuencia_tiempo:
            proximo = date(hoy.year + frecuencia_tiempo, hoy.month, hoy.day)

        plan = PlanMantenimiento(
            activo_id=activo_id,
            frecuencia_tiempo=frecuencia_tiempo,
            frecuencia_uso=frecuencia_uso,
            proximo_mantenimiento=proximo or hoy,
            ultimo_mantenimiento=hoy,
            estado="programado",
            notas=notas,
        )
        session.add(plan)
        session.commit()
        session.refresh(plan)
        return {
            "plan_mantenimiento_id": plan.plan_mantenimiento_id,
            "activo_id": plan.activo_id,
            "frecuencia_tiempo": plan.frecuencia_tiempo,
            "frecuencia_uso": plan.frecuencia_uso,
            "proximo_mantenimiento": str(plan.proximo_mantenimiento),
            "ultimo_mantenimiento": str(plan.ultimo_mantenimiento) if plan.ultimo_mantenimiento else None,
            "estado": plan.estado,
            "notas": plan.notas,
        }


@app.get("/planes-mantenimiento")
async def listar_planes_mantenimiento(activo_id: int = None, empresa_id: str = Depends(get_current_empresa)):
    """Listar planes de mantenimiento."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_id)).first()
        if not emp:
            return []
        # Filtrar por activos de esta empresa
        activos_ids = [a.activo_id for a in session.exec(select(Activo).where(Activo.empresa_id == emp.empresa_id)).all()]
        stmt = select(PlanMantenimiento).where(PlanMantenimiento.activo_id.in_(activos_ids)) if activos_ids else select(PlanMantenimiento).where(PlanMantenimiento.activo_id == None)
        if activo_id:
            stmt = stmt.where(PlanMantenimiento.activo_id == activo_id)
        planes = session.exec(stmt).all()
        result = []
        for p in planes:
            activo = session.get(Activo, p.activo_id)
            activo_nombre = activo.nombre if activo else None
            result.append({
                "plan_mantenimiento_id": p.plan_mantenimiento_id,
                "activo_id": p.activo_id,
                "activo_nombre": activo_nombre,
                "frecuencia_tiempo": p.frecuencia_tiempo,
                "frecuencia_uso": p.frecuencia_uso,
                "proximo_mantenimiento": str(p.proximo_mantenimiento),
                "ultimo_mantenimiento": str(p.ultimo_mantenimiento) if p.ultimo_mantenimiento else None,
                "estado": p.estado,
                "notas": p.notas,
            })
        return result


@app.get("/planes-mantenimiento/proximo")
async def listar_proximo_mantenimiento(empresa_id: str = Depends(get_current_empresa)):
    """Listar planes de mantenimiento proximos a vencer."""
    from datetime import date
    hoy = date.today()

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        stmt = select(PlanMantenimiento).where(PlanMantenimiento.proximo_mantenimiento <= hoy)
        planes = session.exec(stmt).all()
        return [
            {
                "plan_mantenimiento_id": p.plan_mantenimiento_id,
                "activo_id": p.activo_id,
                "proximo_mantenimiento": p.proximo_mantenimiento,
                "ultimo_mantenimiento": p.ultimo_mantenimiento,
                "estado": p.estado,
                "notas": p.notas,
            }
            for p in planes
        ]


@app.put("/planes-mantenimiento/{plan_id}")
async def actualizar_plane_mantenimiento(plan_id: int, request: Request):
    """Actualizar un plan de mantenimiento."""
    body = await request.json()
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        plan = session.get(PlanMantenimiento, plan_id)
        if not plan:
            raise HTTPException(status_code=404, detail="Plan de mantenimiento no encontrado")
        if "estado" in body and body["estado"]:
            plan.estado = body["estado"]
        if "notas" in body:
            plan.notas = body["notas"]
        if "frecuencia_tiempo" in body:
            plan.frecuencia_tiempo = body["frecuencia_tiempo"]
        if "frecuencia_uso" in body:
            plan.frecuencia_uso = body["frecuencia_uso"]
        session.add(plan)
        session.commit()
        session.refresh(plan)
        return {
            "plan_mantenimiento_id": plan.plan_mantenimiento_id,
            "activo_id": plan.activo_id,
            "frecuencia_tiempo": plan.frecuencia_tiempo,
            "frecuencia_uso": plan.frecuencia_uso,
            "proximo_mantenimiento": str(plan.proximo_mantenimiento),
            "ultimo_mantenimiento": str(plan.ultimo_mantenimiento) if plan.ultimo_mantenimiento else None,
            "estado": plan.estado,
            "notas": plan.notas,
        }


@app.delete("/planes-mantenimiento/{plan_id}")
async def eliminar_plane_mantenimiento(plan_id: int):
    """Eliminar un plan de mantenimiento."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        plan = session.get(PlanMantenimiento, plan_id)
        if not plan:
            raise HTTPException(status_code=404, detail="Plan de mantenimiento no encontrado")
        ots = session.exec(select(OrdenTrabajo).where(OrdenTrabajo.plan_mantenimiento_id == plan_id)).all()
        if ots:
            raise HTTPException(status_code=409, detail=f"No se puede eliminar: tiene {len(ots)} orden(es) de trabajo asociadas")
        session.delete(plan)
        session.commit()
        return {"result": True, "plan_mantenimiento_id": plan_id}


@app.post("/fallas")
async def reportar_falla(request: Request):
    """Reportar una nueva falla."""
    body = await request.json()
    codigo = body.get("codigo")
    descripcion = body.get("descripcion")
    severity = body.get("severity", "media")
    empresa_nombre = body.get("empresa_nombre")
    activo_id = body.get("activo_id")
    if not codigo or not descripcion:
        raise HTTPException(status_code=400, detail="codigo y descripcion son requeridos")

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        empresa_id = None
        if empresa_nombre:
            emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_nombre)).first()
            if not emp:
                raise HTTPException(status_code=404, detail="Empresa no encontrada")
            empresa_id = emp.empresa_id
        if activo_id:
            activo = session.get(Activo, activo_id)
            if not activo or (empresa_id and activo.empresa_id != empresa_id):
                raise HTTPException(status_code=404, detail="Activo no encontrado o no pertenece a la empresa")

        fallo = Fallo(codigo=codigo, descripcion=descripcion, severity=severity, empresa_id=empresa_id or "", activo_id=activo_id)
        session.add(fallo)
        session.commit()
        session.refresh(fallo)
        return {
            "fallo_id": fallo.fallo_id,
            "codigo": fallo.codigo,
            "descripcion": fallo.descripcion,
            "severity": fallo.severity,
            "empresa_id": fallo.empresa_id,
            "activo_id": fallo.activo_id,
            "fecha_detectado": str(fallo.fecha_detectado) if fallo.fecha_detectado else None,
        }


@app.get("/fallas")
async def listar_fallas(activo_id: int = None, empresa_id: str = Depends(get_current_empresa), severity: str = None):
    """Listar fallas."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        emp = session.exec(select(Empresa).where(Empresa.nombre == empresa_id)).first()
        if not emp:
            return []
        stmt = select(Fallo).where(Fallo.empresa_id == emp.empresa_id)
        if activo_id:
            stmt = stmt.where(Fallo.activo_id == activo_id)
        if severity:
            stmt = stmt.where(Fallo.severity == severity)
        fallas = session.exec(stmt).all()
        result = []
        for f in fallas:
            activo_nombre = None
            if f.activo_id:
                activo = session.get(Activo, f.activo_id)
                if activo:
                    activo_nombre = activo.nombre
            result.append({
                "fallo_id": f.fallo_id,
                "codigo": f.codigo,
                "descripcion": f.descripcion,
                "severity": f.severity,
                "empresa_id": f.empresa_id,
                "activo_id": f.activo_id,
                "activo_nombre": activo_nombre,
                "fecha_detectado": str(f.fecha_detectado) if f.fecha_detectado else None,
                "fecha_creacion": str(f.fecha_creacion) if f.fecha_creacion else None,
            })
        return result


@app.get("/fallas/proby-activo/{activo_id}")
async def fallas_propor_activo(activo_id: int, empresa_id: str = Depends(get_current_empresa)):
    """Listar fallas por activo específico."""
    from models import Activo

    # Verificar que el activo pertenece a la empresa
    engine = create_engine(f"sqlite:///mantix_core.db")
    with Session(engine) as session:
        activo = session.get(Activo, activo_id)
        if not activo or activo.empresa_id != empresa_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activo no encontrado o no pertenece a la empresa",
            )
    # Ahora consultar la BD por empresa
    engine2 = create_engine(f"sqlite:///dbs/mantix_{empresa_id}.db")
    with Session(engine2) as session:
        stmt = select(Fallo).where(Fallo.activo_id == activo_id)
        fallas = session.exec(stmt).all()
        return [
            {
                "fallo_id": f.fallo_id,
                "codigo": f.codigo,
                "descripcion": f.descripcion,
                "severity": f.severity,
                "empresa_id": f.empresa_id,
                "activo_id": f.activo_id,
                "fecha_detectado": f.fecha_detectado,
            }
            for f in fallas
        ]


@app.put("/fallas/{fallo_id}")
async def actualizar_falla(fallo_id: int, request: Request):
    """Actualizar una falla."""
    body = await request.json()
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        fallo = session.get(Fallo, fallo_id)
        if not fallo:
            raise HTTPException(status_code=404, detail="Falla no encontrada")
        if "severity" in body and body["severity"]:
            fallo.severity = body["severity"]
        if "descripcion" in body and body["descripcion"]:
            fallo.descripcion = body["descripcion"]
        if "fecha_detectado" in body:
            fallo.fecha_detectado = body["fecha_detectado"]
        session.add(fallo)
        session.commit()
        session.refresh(fallo)
        return {
            "fallo_id": fallo.fallo_id,
            "codigo": fallo.codigo,
            "descripcion": fallo.descripcion,
            "severity": fallo.severity,
            "empresa_id": fallo.empresa_id,
            "activo_id": fallo.activo_id,
            "fecha_detectado": str(fallo.fecha_detectado) if fallo.fecha_detectado else None,
        }


@app.delete("/fallas/{fallo_id}")
async def eliminar_falla(fallo_id: int):
    """Eliminar una falla."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        fallo = session.get(Fallo, fallo_id)
        if not fallo:
            raise HTTPException(status_code=404, detail="Falla no encontrada")
        session.delete(fallo)
        session.commit()
        return {"result": True, "fallo_id": fallo_id}


@app.post("/ordenes-trabajo")
async def crear_orden_trabajo(activo_id: int, responsable_id: int, plan_mantenimiento_id: int = None, descripcion_tareas: str = "", priority: int = 3):
    """Crear una nueva orden de trabajo."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        # Verificar que el activo existe y pertenece a la empresa actual
        activo = session.get(Activo, activo_id)
        if not activo:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activo no encontrado",
            )
        # Verificar que el responsable existe
        from models import Usuario
        responsable = session.get(Usuario, responsable_id)
        if not responsable:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuario responsable no encontrado",
            )
        # Verificar que el plan de mantenimiento existe si se proporciona
        if plan_mantenimiento_id:
            plan = session.get(PlanMantenimiento, plan_mantenimiento_id)
            if not plan:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Plan de mantenimiento no encontrado",
                )
        # Crear OT con estado inicial "pendiente"
        ot = OrdenTrabajo(
            activo_id=activo_id,
            responsable_id=responsable_id,
            plan_mantenimiento_id=plan_mantenimiento_id,
            descripcion_tareas=descripcion_tareas,
            priority=priority,
            estado="pendiente",
        )
        session.add(ot)
        session.commit()
        session.refresh(ot)
        return {
            "orden_trabajo_id": ot.orden_trabajo_id,
            "activo_id": ot.activo_id,
            "responsable_id": ot.responsable_id,
            "plan_mantenimiento_id": ot.plan_mantenimiento_id,
            "fecha_inicio": ot.fecha_inicio,
            "fecha_fin": ot.fecha_fin,
            "estado": ot.estado,
            "descripcion_tareas": ot.descripcion_tareas,
            "priority": ot.priority,
        }


@app.get("/ordenes-trabajo")
async def listar_ordenes_trabajo(activo_id: int = None, estado: str = None, empresa_id: str = Depends(get_current_empresa)):
    """Listar órdenes de trabajo, filtradas por activo y/o estado."""
    from models import Activo, Usuario

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        stmt = select(OrdenTrabajo)
        if activo_id:
            # Verificar que el activo pertenece a esta empresa
            activo = session.get(Activo, activo_id)
            if not activo or activo.empresa_id != empresa_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Activo no encontrado o no pertenece a la empresa",
                )
            stmt = stmt.where(OrdenTrabajo.activo_id == activo_id)
        if estado:
            stmt = stmt.where(OrdenTrabajo.estado == estado)
        ots = session.exec(stmt).all()
        return [
            {
                "orden_trabajo_id": ot.orden_trabajo_id,
                "activo_id": ot.activo_id,
                "responsable_id": ot.responsable_id,
                "plan_mantenimiento_id": ot.plan_mantenimiento_id,
                "fecha_inicio": ot.fecha_inicio,
                "fecha_fin": ot.fecha_fin,
                "estado": ot.estado,
                "descripcion_tareas": ot.descripcion_tareas,
                "priority": ot.priority,
            }
            for ot in ots
        ]


@app.put("/ordenes-trabajo/{ot_id}")
async def actualizar_orden_trabajo(ot_id: int, estado: str = None, priority: int = None):
    """Actualizar el estado y/or priority de una orden de trabajo."""
    from datetime import datetime

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        ot = session.get(OrdenTrabajo, ot_id)
        if not ot:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Orden de trabajo no encontrada",
            )
        # Validar transiciones de estado unidireccional
        if estado:
            current_state = ot.estado
            if current_state == "finalizada" and estado != "finalizada":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No se puede cambiar el estado de 'finalizada' a otro valor",
                )
            if current_state == "en_curso" and estado == "pendiente":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="No se puede retroceder el estado a 'pendiente'",
                )
            if current_state == "pendiente" and estado == "finalizada":
                # Permitir salto directo o forzar paso por en_curso
                pass  # Design decision: allow direct transition or require en_curso
            ot.estado = estado
        if priority is not None:
            if priority < 1 or priority > 5:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Priority must be between 1 and 5",
                )
            ot.priority = priority
        session.add(ot)
        session.commit()
        session.refresh(ot)
        return {
            "orden_trabajo_id": ot.orden_trabajo_id,
            "activo_id": ot.activo_id,
            "responsable_id": ot.responsable_id,
            "plan_mantenimiento_id": ot.plan_mantenimiento_id,
            "fecha_inicio": ot.fecha_inicio,
            "fecha_fin": ot.fecha_fin,
            "estado": ot.estado,
            "descripcion_tareas": ot.descripcion_tareas,
            "priority": ot.priority,
        }


@app.delete("/ordenes-trabajo/{ot_id}")
async def eliminar_orden_trabajo(ot_id: int):
    """Eliminar una orden de trabajo."""
    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        ot = session.get(OrdenTrabajo, ot_id)
        if not ot:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Orden de trabajo no encontrada",
            )
        session.delete(ot)
        session.commit()
        return {"result": True, "orden_trabajo_id": ot_id}


@app.get("/health")
async def health(empresa: str = Depends(get_current_empresa)):
    """Health check that requires empresa context via X-Company-Id header."""
    return {
        "status": "ok",
        "empresa": empresa,
        "detail": "Tenancy middleware active - every request must include X-Company-Id"
    }


@app.get("/empresas")
async def list_empresas(request: Request):
    """List all companies (requiere token admin)."""
    require_admin(request)

    engine = create_engine("sqlite:///mantix_core.db")
    with Session(engine) as session:
        statement = select(Empresa)
        empresas = session.exec(statement).all()
        result = []
        for e in empresas:
            users = session.exec(
                select(Usuario).where(Usuario.empresa_id == e.empresa_id)
            ).all()
            result.append({
                "empresa_id": e.empresa_id,
                "nombre": e.nombre,
                "estado": e.estado,
                "ubicacion_db": e.ubicacion_db,
                "fecha_creacion": str(e.fecha_creacion) if e.fecha_creacion else None,
                "total_usuarios": len(users),
            })
        return result
        

# ──────────────────────────────────────────────
# Login y Autenticación JWT
# ──────────────────────────────────────────────

import jwt  # pip install PyJWT
from datetime import datetime, timedelta
from fastapi.security import OAuth2PasswordRequestForm
from models import hash_password, verify_password

# Configuración JWT
SECRET_KEY = "secreto-mantix-cambiar-despliegue"  # ⚠️ Cambiar en producción!
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30


def create_token(user_id: int, rol: str, company_id: str = None) -> str:
    """Crear JWT con sub, rol y company_id (opcional para admin)."""
    payload = {
        "sub": str(user_id),  # JWT spec: sub debe ser string
        "rol": rol,
        "exp": datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    if company_id:
        payload["company_id"] = company_id
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


@app.post("/login")
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """Login con email + password.

    Flujo:
    - Admin (empresa_id=NULL): retorna JWT SIN company_id → frontend redirige a /select-company
    - Operador: retorna JWT CON company_id → frontend redirige a /html/dashboard
    """
    engine = create_engine("sqlite:///mantix_core.db")
    from sqlmodel import Session as SQLSession
    from models import Usuario

    with SQLSession(engine) as session:
        user = session.exec(
            select(Usuario).where(Usuario.email == form_data.username)
        ).first()

        if not user or not verify_password(form_data.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email o contraseña incorrectos",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Admin: sin empresa asignada → necesita seleccionar empresa
        if user.rol == "admin" and user.empresa_id is None:
            token = create_token(user.usuario_id, user.rol)
            return {
                "access_token": token,
                "token_type": "bearer",
                "rol": "admin",
                "requires_company_selection": True,
            }

        # Operador o admin con empresa: resolver nombre de empresa
        company_id = None
        empresa_nombre = None
        if user.empresa_id:
            empresa = session.exec(
                select(Empresa).where(Empresa.empresa_id == user.empresa_id)
            ).first()
            if empresa:
                company_id = empresa.nombre
                empresa_nombre = empresa.nombre

        token = create_token(user.usuario_id, user.rol, company_id)
        return {
            "access_token": token,
            "token_type": "bearer",
            "rol": user.rol,
            "company_id": company_id,
            "empresa_nombre": empresa_nombre,
            "requires_company_selection": False,
        }


@app.post("/select-company")
async def select_company(request: Request):
    """Admin selecciona una empresa → retorna JWT con company_id."""
    import jwt as pyjwt

    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token requerido")

    try:
        payload = pyjwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido")

    user_id = payload.get("sub")
    rol = payload.get("rol")
    if rol != "admin":
        raise HTTPException(status_code=403, detail="Solo admins pueden seleccionar empresa")

    body = await request.json()
    empresa_nombre = body.get("empresa_nombre")
    if not empresa_nombre:
        raise HTTPException(status_code=400, detail="empresa_nombre requerido")

    engine = create_engine("sqlite:///mantix_core.db")
    from sqlmodel import Session as SQLSession
    from models import Usuario

    with SQLSession(engine) as session:
        empresa = session.exec(
            select(Empresa).where(Empresa.nombre == empresa_nombre)
        ).first()
        if not empresa:
            raise HTTPException(status_code=404, detail="Empresa no encontrada")

        token = create_token(user_id, rol, empresa.nombre)
        return {
            "access_token": token,
            "token_type": "bearer",
            "rol": rol,
            "company_id": empresa.nombre,
            "empresa_nombre": empresa.nombre,
        }


@app.get("/empresas-disponibles")
async def empresas_disponibles(request: Request):
    """Lista empresas disponibles (para selector de admin)."""
    import jwt as pyjwt

    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token requerido")

    try:
        payload = pyjwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido")

    engine = create_engine("sqlite:///mantix_core.db")
    from sqlmodel import Session as SQLSession

    with SQLSession(engine) as session:
        empresas = session.exec(select(Empresa)).all()
        return [
            {"empresa_id": e.empresa_id, "nombre": e.nombre, "estado": e.estado}
            for e in empresas
        ]


@app.post("/change-password")
async def change_password(request: Request):
    """Cambiar password del usuario autenticado."""
    import jwt as pyjwt

    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Token requerido")

    try:
        payload = pyjwt.decode(auth[7:], SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido")

    user_id = payload.get("sub")
    body = await request.json()
    current_password = body.get("current_password", "")
    new_password = body.get("new_password", "")

    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="Nuevo password debe tener al menos 6 caracteres")

    engine = create_engine("sqlite:///mantix_core.db")
    from sqlmodel import Session as SQLSession
    from models import Usuario

    with SQLSession(engine) as session:
        user = session.get(Usuario, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")

        if not verify_password(current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="Password actual incorrecto")

        user.password_hash = hash_password(new_password)
        session.add(user)
        session.commit()

        return {"message": "Password actualizado correctamente"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)