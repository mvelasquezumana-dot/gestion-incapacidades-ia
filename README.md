# Sistema de Gestión de Incapacidades y Licencias con Inteligencia Artificial

Proyecto académico — **Universidad Tecnológica de Pereira (UTP)**  
**Integrantes:** Karol Juliana Trejos Carmona · Marlon Andrés Velásquez Umaña · Walter José Espinoza Rodríguez

---

## Contenido del Repositorio

- `Documento Tecnico Gestion de Incapacidades.pdf` — Análisis, reglas de negocio (`RN-01` a `RN-10`) y especificación técnica UML.
- `Casos de uso (Plantilla).pdf` — Fichas detalladas de los 12 casos de uso (`CU-01` a `CU-12`).
- `Incapacidades.drawio` — Los 11 diagramas UML editables (Casos de Uso, Actividades, Estados, Secuencia, Colaboración, Clases, Componentes, Despliegue y MVC).
- `proyecto-incapacidades-mvc/` — Aplicación web completa en **FastAPI + Jinja2 + SQLite/PostgreSQL + Modelo de IA + Bóveda Cifrada AES-256**.
  - Incluye `GUIA_EXPLICATIVA.md` explicando cómo funciona cada parte del código.

---

## Requisitos previos

- Tener instalado **Python 3.11 o superior** ([descargar Python](https://www.python.org/downloads/) — en Windows marcar la casilla **"Add Python to PATH"** al instalar).
- **Git** instalado para clonar el repositorio.

---

## Cómo ejecutar el proyecto en tu computador

### Opción rápida en Windows (1 clic)
1. Clona o descarga este repositorio.
2. Entra a la carpeta `proyecto-incapacidades-mvc/`.
3. Haz **doble clic en `iniciar.bat`**.
   - El script crea el entorno virtual `.venv`, instala las dependencias automáticamente, verifica el modelo de IA y abre `http://127.0.0.1:8080` en tu navegador.

### Opción manual (Windows PowerShell)
```powershell
cd proyecto-incapacidades-mvc
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe ml_models\train_model.py
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```

### Opción manual (macOS / Linux)
```bash
cd proyecto-incapacidades-mvc
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python ml_models/train_model.py
./.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```

Luego abre tu navegador en **http://127.0.0.1:8080**.

---

## Microservicio de IA (opcional, puerto 8000) y Pruebas

- **Levantar la API REST independiente de IA (Swagger UI en `http://127.0.0.1:8000/docs`):**
  ```powershell
  .\.venv\Scripts\python.exe -m uvicorn ia_api:app --host 127.0.0.1 --port 8000 --reload
  ```
- **Correr las pruebas automatizadas:**
  ```powershell
  .\.venv\Scripts\python.exe -m pytest -v
  ```

---

## Usuarios de prueba — Club Campestre de Pereira (clave: `Demo2026*`)

Caso de estudio enfocado en el área de **Alimentos y Bebidas (A y B)**: Cocina Caliente y Fría, Servicio y Mesa, Bar Hoyo 19 y Eventos y Banquetes. En la pantalla de login hay botones de un clic resaltando los 4 perfiles clave para la exposición:

| Rol | Correo | Módulos principales |
|---|---|---|
| ★ Colaborador (Chef de Partida A y B) | `colaborador@clubcampestrepereira.com` | Reportar incapacidad, Historial y Subsanación |
| ★ Auxiliar Admin. de Personal | `auxiliar@clubcampestrepereira.com` | Verificación con IA, Radicación/Cobro, Tablero IA, Largas y Analítica |
| ★ Contabilidad / Tesorería | `contabilidad@clubcampestrepereira.com` | Conciliación contable, purga de Epicrisis y Analítica |
| ★ Administrador | `admin@clubcampestrepereira.com` | Gestión exclusiva de cuentas de usuario, roles y auditoría |
| Recepcionista | `recepcion@clubcampestrepereira.com` | Reporte presencial para colaboradores |
| SG-SST | `sgsst@clubcampestrepereira.com` | Informe mensual estadístico, Analítica Avanzada y CSV |
| Cartera / Jurídica | `juridica@clubcampestrepereira.com` | Derecho de Petición, Tutela, Analítica y Paquete Probatorio ZIP |
