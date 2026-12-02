from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.controllers.common import (
    base_context,
    default_home_for_role,
    require_roles,
    set_flash,
    templates,
)
from app.models.UsuarioRol import ROLES_PERMITIDOS, hash_password, verify_password
from database.db import get_connection, registrar_auditoria


router = APIRouter()


@router.get("/login")
def login_form(request: Request):
    ctx = base_context(request, None, "login")
    return templates.TemplateResponse(request, "auth/login.html", ctx)


@router.post("/login")
def login_submit(
    request: Request,
    correo: str = Form(...),
    password: str = Form(...),
):
    """CU-10: Autenticar usuario con control RBAC, bloqueo tras 5 intentos y auditoría."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM usuarios_roles WHERE LOWER(correo_institucional) = LOWER(?)",
            (correo.strip(),),
        ).fetchone()

        if not row:
            registrar_auditoria(conn, correo, None, "LOGIN_FALLIDO", "usuarios_roles", "", "Usuario inexistente")
            conn.commit()
            set_flash(request, "error", "Credenciales inválidas. Verifica tu correo y contraseña.")
            return RedirectResponse(url="/login", status_code=303)

        if row["estado_cuenta"] != "Activo":
            registrar_auditoria(conn, correo, row["rol_asignado"], "LOGIN_BLOQUEADO", "usuarios_roles", row["id_usuario"], "Cuenta inactiva o bloqueada")
            conn.commit()
            set_flash(request, "error", "Tu cuenta se encuentra Inactiva o bloqueada. Contacta al Administrador.")
            return RedirectResponse(url="/login", status_code=303)

        if not verify_password(password, row["password_hash"]):
            intentos = row["intentos_fallidos"] + 1
            nuevo_estado = "Bloqueado" if intentos >= 5 else row["estado_cuenta"]
            conn.execute(
                "UPDATE usuarios_roles SET intentos_fallidos = ?, estado_cuenta = ? WHERE id_usuario = ?",
                (intentos, nuevo_estado, row["id_usuario"]),
            )
            registrar_auditoria(conn, correo, row["rol_asignado"], "LOGIN_FALLIDO", "usuarios_roles", row["id_usuario"], f"Intento {intentos}/5")
            conn.commit()
            msg = "Cuenta bloqueada tras 5 intentos fallidos." if intentos >= 5 else f"Credenciales inválidas (intento {intentos}/5)."
            set_flash(request, "error", msg)
            return RedirectResponse(url="/login", status_code=303)

        # Login exitoso
        conn.execute("UPDATE usuarios_roles SET intentos_fallidos = 0 WHERE id_usuario = ?", (row["id_usuario"],))
        registrar_auditoria(
            conn,
            row["correo_institucional"],
            row["rol_asignado"],
            "LOGIN_EXITOSO",
            "usuarios_roles",
            row["id_usuario"],
            "Inicio de sesión autenticado",
            request.client.host if request.client else "127.0.0.1",
        )
        conn.commit()

        request.session["user"] = {
            "id_usuario": row["id_usuario"],
            "cedula": row["cedula"],
            "nombre": row["nombre_completo"],
            "correo": row["correo_institucional"],
            "rol": row["rol_asignado"],
            "area": row["area"],
        }
        return RedirectResponse(url=default_home_for_role(row["rol_asignado"]), status_code=303)
    finally:
        conn.close()


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@router.get("/admin/usuarios")
def listar_usuarios(request: Request):
    """CU-01: Panel de gestión de usuarios y roles."""
    user, redir = require_roles(request, ["Administrador"])
    if redir:
        return redir
    conn = get_connection()
    try:
        usuarios = conn.execute("SELECT * FROM usuarios_roles ORDER BY id_usuario DESC").fetchall()
        auditoria = conn.execute("SELECT * FROM auditoria ORDER BY id_auditoria DESC LIMIT 20").fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "admin")
    ctx.update({"usuarios": usuarios, "roles": ROLES_PERMITIDOS, "auditoria": auditoria})
    return templates.TemplateResponse(request, "auth/gestion_roles.html", ctx)


@router.post("/admin/usuarios")
def crear_usuario(
    request: Request,
    cedula: str = Form(...),
    nombre_completo: str = Form(...),
    correo_institucional: str = Form(...),
    area: str = Form(...),
    cargo: str = Form(...),
    salario_ibc: float = Form(...),
    rol_asignado: str = Form(...),
    password: str = Form(...),
):
    """CU-01: Crear nuevo usuario validando duplicados de cédula y correo."""
    user, redir = require_roles(request, ["Administrador"])
    if redir:
        return redir

    if rol_asignado not in ROLES_PERMITIDOS:
        set_flash(request, "error", "Rol no permitido.")
        return RedirectResponse(url="/admin/usuarios", status_code=303)

    conn = get_connection()
    try:
        dup = conn.execute(
            "SELECT id_usuario FROM usuarios_roles WHERE cedula = ? OR LOWER(correo_institucional) = LOWER(?)",
            (cedula.strip(), correo_institucional.strip()),
        ).fetchone()
        if dup:
            set_flash(request, "error", "Ya existe un usuario con esa cédula o correo institucional.")
            return RedirectResponse(url="/admin/usuarios", status_code=303)

        cur = conn.execute(
            """
            INSERT INTO usuarios_roles (cedula, nombre_completo, correo_institucional, area, cargo, salario_ibc, rol_asignado, password_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cedula.strip(),
                nombre_completo.strip(),
                correo_institucional.strip().lower(),
                area.strip(),
                cargo.strip(),
                salario_ibc,
                rol_asignado,
                hash_password(password),
            ),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "CREAR_USUARIO", "usuarios_roles", cur.lastrowid, f"Rol: {rol_asignado}")
        conn.commit()
        set_flash(request, "success", f"Usuario {nombre_completo} registrado con rol {rol_asignado}.")
    finally:
        conn.close()
    return RedirectResponse(url="/admin/usuarios", status_code=303)


@router.post("/admin/usuarios/{id_usuario}/estado")
def cambiar_estado_usuario(request: Request, id_usuario: int, nuevo_estado: str = Form(...)):
    """CU-01 Flujo Alterno 2: Activar o inactivar cuenta conservando historial."""
    user, redir = require_roles(request, ["Administrador"])
    if redir:
        return redir
    if id_usuario == user["id_usuario"] and nuevo_estado != "Activo":
        set_flash(request, "error", "No puedes inactivar tu propia cuenta de Administrador mientras tienes la sesión abierta.")
        return RedirectResponse(url="/admin/usuarios", status_code=303)
    conn = get_connection()
    try:
        if nuevo_estado != "Activo":
            objetivo = conn.execute("SELECT rol_asignado FROM usuarios_roles WHERE id_usuario = ?", (id_usuario,)).fetchone()
            admins_activos = conn.execute(
                "SELECT COUNT(*) FROM usuarios_roles WHERE rol_asignado = 'Administrador' AND estado_cuenta = 'Activo'"
            ).fetchone()[0]
            if objetivo and objetivo["rol_asignado"] == "Administrador" and admins_activos <= 1:
                set_flash(request, "error", "Debe permanecer al menos un Administrador activo en la plataforma.")
                return RedirectResponse(url="/admin/usuarios", status_code=303)
        conn.execute(
            "UPDATE usuarios_roles SET estado_cuenta = ?, intentos_fallidos = 0 WHERE id_usuario = ?",
            (nuevo_estado, id_usuario),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "CAMBIO_ESTADO_USUARIO", "usuarios_roles", id_usuario, f"Nuevo estado: {nuevo_estado}")
        conn.commit()
        set_flash(request, "success", f"Estado del usuario #{id_usuario} actualizado a {nuevo_estado}.")
    finally:
        conn.close()
    return RedirectResponse(url="/admin/usuarios", status_code=303)


@router.post("/admin/usuarios/{id_usuario}/rol")
def cambiar_rol_usuario(request: Request, id_usuario: int, nuevo_rol: str = Form(...)):
    user, redir = require_roles(request, ["Administrador"])
    if redir:
        return redir
    if nuevo_rol not in ROLES_PERMITIDOS:
        set_flash(request, "error", "Rol inválido.")
        return RedirectResponse(url="/admin/usuarios", status_code=303)
    conn = get_connection()
    try:
        if id_usuario == user["id_usuario"] and nuevo_rol != "Administrador":
            admins_activos = conn.execute(
                "SELECT COUNT(*) FROM usuarios_roles WHERE rol_asignado = 'Administrador' AND estado_cuenta = 'Activo'"
            ).fetchone()[0]
            if admins_activos <= 1:
                set_flash(request, "error", "No puedes quitar el rol de Administrador al único administrador activo.")
                return RedirectResponse(url="/admin/usuarios", status_code=303)
        conn.execute("UPDATE usuarios_roles SET rol_asignado = ? WHERE id_usuario = ?", (nuevo_rol, id_usuario))
        registrar_auditoria(conn, user["correo"], user["rol"], "CAMBIO_ROL", "usuarios_roles", id_usuario, f"Nuevo rol: {nuevo_rol}")
        conn.commit()
        set_flash(request, "success", f"Rol del usuario #{id_usuario} cambiado a {nuevo_rol}.")
    finally:
        conn.close()
    return RedirectResponse(url="/admin/usuarios", status_code=303)
