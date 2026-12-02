"""
Punto de entrada principal del Sistema de Gestión de Incapacidades y Licencias con IA
Arquitectura MVC (FastAPI + Jinja2 + SQLite/PostgreSQL + Bóveda AES-256 + Modelo IA)
"""
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from app.controllers import (
    ConciliacionJuridicaController,
    GestionIncapacidadController,
    RecepcionController,
    SeguridadAuthController,
)
from app.controllers.common import default_home_for_role, get_current_user
from database.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(seed=True)
    yield


app = FastAPI(
    title="Sistema de Gestión de Incapacidades y Licencias con IA",
    version="1.0.0",
    lifespan=lifespan,
)

SECRET_KEY = os.environ.get("APP_SECRET_KEY", "utp-incapacidades-ia-secret-2026-colombia")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, max_age=1200)  # 20 min de inactividad (CU-10)

# Registro de los 4 controladores MVC
app.include_router(SeguridadAuthController.router)
app.include_router(RecepcionController.router)
app.include_router(GestionIncapacidadController.router)
app.include_router(ConciliacionJuridicaController.router)


@app.get("/")
def root(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    return RedirectResponse(url=default_home_for_role(user["rol"]), status_code=303)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8080, reload=True)
