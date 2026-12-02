from pathlib import Path
from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates


VIEWS_DIR = Path(__file__).resolve().parents[1] / "views"
templates = Jinja2Templates(directory=str(VIEWS_DIR))


def format_cop(value: float | int | None) -> str:
    if value is None:
        return "$0"
    return f"${value:,.0f}".replace(",", ".")


templates.env.filters["cop"] = format_cop


def get_current_user(request: Request) -> dict | None:
    return request.session.get("user")


def require_roles(request: Request, allowed_roles: list[str] | None = None) -> tuple[dict | None, RedirectResponse | None]:
    user = get_current_user(request)
    if not user:
        return None, RedirectResponse(url="/login", status_code=303)
    if allowed_roles and user["rol"] not in allowed_roles and user["rol"] != "Administrador":
        set_flash(request, "error", "Acceso denegado: tu rol no tiene permisos para este módulo.")
        return None, RedirectResponse(url=default_home_for_role(user["rol"]), status_code=303)
    return user, None


def default_home_for_role(rol: str) -> str:
    mapping = {
        "Administrador": "/admin/usuarios",
        "Colaborador": "/mis-incapacidades",
        "Recepcionista": "/reportar",
        "Auxiliar Admin. de Personal": "/gestion/verificacion",
        "Contabilidad / Tesorería": "/contabilidad/conciliacion",
        "SG-SST": "/sgsst/reporte",
        "Cartera / Jurídica": "/juridica/cartera",
    }
    return mapping.get(rol, "/mis-incapacidades")


def set_flash(request: Request, category: str, message: str) -> None:
    request.session["flash"] = {"category": category, "message": message}


def pop_flash(request: Request) -> dict | None:
    return request.session.pop("flash", None)


def base_context(request: Request, user: dict | None, active_nav: str = "") -> dict:
    return {
        "request": request,
        "user": user,
        "flash": pop_flash(request),
        "active_nav": active_nav,
    }
