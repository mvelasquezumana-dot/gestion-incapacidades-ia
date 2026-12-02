# Guía Explicativa Completa — Sistema de Gestión de Incapacidades y Licencias con IA

Esta guía está escrita en un lenguaje claro y práctico para que entiendas **exactamente qué tecnología usamos, por qué la elegimos, cómo funciona cada parte del código y cómo ejecutar y demostrar el sistema** (por ejemplo, en una sustentación de la UTP).

---

## 1. ¿Qué es FastAPI y qué es Jinja2? (Explicado desde cero)

Cuando construyes una aplicación web en Python, necesitas dos cosas principales:
1. **Un "cerebro" en el servidor** que reciba las peticiones del navegador (cuando haces clic en un botón o envías un formulario), valide permisos, consulte la base de datos y aplique las reglas de negocio.
2. **Un "pintor" de pantallas HTML** que muestre los datos al usuario de forma bonita y ordenada.

### ¿Qué es FastAPI?
**FastAPI** es un framework moderno de Python para crear aplicaciones web y APIs REST.
- **Analogía sencilla:** Imagina un restaurante. El navegador del usuario es el cliente en la mesa, y **FastAPI es el mesero súper rápido** que recibe el pedido (`GET /mis-incapacidades`, `POST /reportar`), lo lleva a la cocina (tus servicios de negocio, base de datos e IA) y devuelve el plato listo.
- **¿Por qué lo elegimos para este proyecto?**
  - Es muy rápido, limpio y fácil de leer.
  - Valida los datos automáticamente (si alguien manda un texto donde iba un número, FastAPI lo detiene).
  - Sirve tanto para la **aplicación web MVC** (`main.py`) como para el **microservicio REST de Inteligencia Artificial** (`ia_api.py` en el puerto `8000`), exactamente como está en tu Diagrama de Despliegue.
  - Genera documentación interactiva automática de tu API en `/docs` (Swagger UI).

### ¿Qué es Jinja2?
**Jinja2** es un **motor de plantillas HTML** para Python.
- **Analogía sencilla:** Un archivo HTML normal es estático (siempre dice lo mismo). **Jinja2 te permite dejar "huecos" y reglas dentro del HTML** para que Python los llene con datos reales de la base de datos antes de enviar la página al navegador.
- **Ejemplo real de tu proyecto:**
  - `{{ user.nombre }}` → Jinja2 lo reemplaza por `"Walter José Espinoza"`.
  - `{% for inc in incapacidades %} ... {% endfor %}` → Jinja2 repite una tarjeta HTML por cada incapacidad que haya en la base de datos.
  - `{% if user.rol == 'Administrador' %} ... {% endif %}` → Muestra ciertos botones del menú **solo** si el usuario tiene ese rol.
  - `{% extends "base.html" %}` → Todas las pantallas heredan la misma barra superior y pie de página sin repetir código.

### ¿Qué es Tailwind CSS?
En `app/views/base.html` incluimos **Tailwind CSS**, una librería de estilos visuales que nos permite diseñar tablas, botones, tarjetas y alertas modernas directamente con clases CSS (como `bg-blue-900 text-white rounded-lg`) sin tener que mantener archivos CSS gigantes.

---

## 2. Cómo encaja el Patrón MVC en tu proyecto

Tu documentación UML define una arquitectura **MVC (Modelo – Vista – Controlador) + Capa de Servicios**. Así quedó organizada exactamente en la carpeta `proyecto-incapacidades-mvc/`:

```text
Navegador Web (HTML + Tailwind)
       │  Peticiones HTTP (GET / POST)
       ▼
app/controllers/   ◄── CONTROLADORES (reciben peticiones, validan rol/sesión y coordinan)
   │        │
   │        ▼
   │   app/services/  ◄── SERVICIOS (lógica pesada: IBC, IA, Cifrado AES-256, Alertas)
   ▼
app/models/ + database/ ◄── MODELOS Y BD (entidades, estados, SQLite / PostgreSQL)
       │
       ▼
app/views/         ◄── VISTAS JINJA2 (renderizan el HTML final con los datos)
```

### Mapa de carpetas y qué hace cada archivo

| Carpeta / Archivo | Responsabilidad |
|---|---|
| `main.py` | **Punto de entrada** de la aplicación web MVC. Configura FastAPI, sesiones (expiración a 20 min según `CU-10`), inicializa la base de datos y conecta los 4 controladores. |
| `ia_api.py` | **Microservicio REST independiente de IA (puerto 8000)**. Expone `POST /api/v1/analizar` y `GET /health` tal como en el Diagrama de Despliegue. |
| `database/schema_incapacidades.sql` | **Esquema DDL relacional** con las 7 tablas (`usuarios_roles`, `entidades_salud`, `incapacidades`, `soportes_documentales`, `conciliaciones_pagos`, `notificaciones`, `auditoria`). Compatible con PostgreSQL/MySQL/SQLite. |
| `database/db.py` | Conecta a SQLite local (`bd_incapacidades.sqlite3`), crea las tablas automáticamente y carga **datos demo** (los 7 roles, 8 EPS/ARL colombianas y 4 casos en distintos estados). |
| `app/models/` | **Entidades y Máquinas de Estado:** `Incapacidad.py` (4 estados), `SoporteDocumental.py` (7 estados y regla `RN-02`), `UsuarioRol.py` (7 roles internos + hash seguro PBKDF2-SHA256), `EntidadSalud.py` (`RN-04` vigencia) y `ConciliacionPago.py`. |
| `app/services/LiquidadorIBCService.py` | **Motor `RN-05`:** calcula 100% días 1–2 (empleador), 66,67% días 3–90 (EPS), 50% días 91–180 (EPS/AFP), 100% ARL/licencias y ajusta automáticamente al piso legal de **1 SMLMV diario**. |
| `app/services/AnalizadorIA.py` | **Módulo IA (`CU-12`):** carga `ml_models/modelo_rechazo_eps.pkl` para calcular riesgo de rechazo (0–100: Bajo/Medio/Alto), alertas preventivas e índice de prioridad de cobro. Incluye fallback heurístico (`Basado en Reglas Base`) para entidades nuevas. |
| `app/services/CustodiaDocumentalService.py` | **Bóveda Cifrada AES-256-GCM (`RN-10` / Ley 1581 de 2012):** cifra los archivos al subirlos, archiva certificados en `storage/gestion_documental/` y **destruye física y digitalmente** las Epicrisis generando un acta JSON en `storage/purga_historias_clinicas/`. |
| `app/services/NotificacionService.py` | **Reglas de tiempo:** días hábiles para reporte (`RN-01`: 2 días), subsanación (`RN-03`: 3 días), alertas prolongadas (`RN-08`: 90/120/150/180 días) y plazo `SG-SST` (`RN-09`: primeros 3 días hábiles del mes). |
| `app/controllers/` | Los **4 controladores** alineados 1-a-1 con tu Diagrama de Componentes: `SeguridadAuthController.py` (`CU-01, CU-10`), `RecepcionController.py` (`CU-02, CU-03`), `GestionIncapacidadController.py` (`CU-04..CU-06, CU-08, CU-11, CU-12`) y `ConciliacionJuridicaController.py` (`CU-07, CU-09`). |
| `app/views/` | Las **plantillas HTML Jinja2** organizadas por rol (`auth/`, `colaborador_recepcion/`, `gestion_humana/`, `contabilidad_sgsst/`, `cartera_juridica/`). |
| `ml_models/` | `train_model.py` (entrena la Regresión Logística), `historico_radicaciones_eps.csv` (400 registros históricos) y `modelo_rechazo_eps.pkl` (modelo serializado listo para inferencia). |
| `Dockerfile`, `Dockerfile.ia`, `docker-compose.yml` | Archivos listos para desplegar los contenedores Docker (Web MVC + Servicio IA `:8000` + PostgreSQL) cuando se use en un servidor con Docker. |

---

## 3. ¿Cómo funciona la Inteligencia Artificial del sistema? (`CU-12`)

1. El script `ml_models/train_model.py` genera un dataset histórico de 400 radicaciones (`historico_radicaciones_eps.csv`) con variables reales del proceso:
   - ¿Faltan soportes obligatorios según `RN-02`?
   - Cantidad de soportes faltantes.
   - Días restantes de vigencia ante la EPS/ARL (`RN-04`).
   - Tasa histórica de glosas de esa EPS/ARL.
   - Si el reporte fue extemporáneo (`>2` días hábiles, `RN-01`).
   - Duración en días y si es accidente de tránsito (FURIPS).
2. Entrena un modelo de **Regresión Logística** (aprendizaje supervisado) y lo guarda en `ml_models/modelo_rechazo_eps.pkl`.
3. Cuando el Auxiliar entra a **Verificación (`CU-04`)** o al **Tablero IA (`CU-12`)**, `AnalizadorIA.py` evalúa el expediente y entrega:
   - **Puntaje de riesgo de rechazo (0–100)** clasificado en `Bajo`, `Medio` o `Alto`.
   - **Alertas preventivas específicas** (ej. falta Epicrisis, vigencia crítica, alta glosa de la entidad).
   - **Índice de prioridad de cobro (0–100)** ponderando el valor del IBC y la cercanía a vencimientos.

---

## 4. ¿Cómo ejecutar el proyecto en tu computador?

Ya dejé creado el entorno virtual `.venv` con todas las librerías instaladas. Solo abre una terminal (PowerShell) en la carpeta `proyecto-incapacidades-mvc` y ejecuta:

### Opción A: Iniciar la aplicación web principal (puerto 8080)
```powershell
cd proyecto-incapacidades-mvc
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```
Luego abre tu navegador en: **http://127.0.0.1:8080**

### Opción B: Iniciar también el microservicio REST de IA (puerto 8000)
En una segunda terminal:
```powershell
cd proyecto-incapacidades-mvc
.\.venv\Scripts\python.exe -m uvicorn ia_api:app --host 127.0.0.1 --port 8000 --reload
```
Puedes ver la documentación automática Swagger de la API de IA en: **http://127.0.0.1:8000/docs**

### Correr las pruebas automatizadas (`pytest`)
```powershell
cd proyecto-incapacidades-mvc
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 5. Guion rápido para demostrar todos los casos de uso (`CU-01` a `CU-12`)

Todos los usuarios de prueba tienen la contraseña **`Demo2026*`** (y en la pantalla de Login hay botones de un clic para llenarlos rápido):

1. **Administrador (`admin@empresa.co`):** Entra a *Usuarios y Roles* (`CU-01`), crea un usuario, cambia un rol o inactiva una cuenta y muestra la **bitácora de auditoría** en tiempo real.
2. **Colaborador (`colaborador@empresa.co`):** Entra a *Reportar* (`CU-02`). Cambia los días a `5` o la contingencia a `Accidente de Tránsito` para mostrar cómo los requisitos `RN-02` cambian dinámicamente (Epicrisis / FURIPS). Sube un PDF y radica. Luego revisa *Historial* (`CU-03`).
3. **Auxiliar Admin. de Personal (`auxiliar@empresa.co`):**
   - En *Verificación* (`CU-04` / `CU-11` / `CU-12`): muestra el puntaje de riesgo IA y prueba tanto *Notificar Faltantes (plazo 3 días)* como *Aprobar Verificación*.
   - En *Radicación y Cobro* (`CU-05` / `CU-06`): liquida el IBC (`100% / 66,67% / 50%`), registra un radicado para pasar a `'Cobrada'`, o prueba registrar rechazos y cobros persuasivos (`1/2`, `2/2` y traslado jurídico).
   - En *Tablero IA* (`CU-12`): muestra el ranking de cartera priorizado por el modelo `modelo_rechazo_eps.pkl`.
   - En *Largas (>90d)* (`CU-08`): muestra el caso `INC-2026-0004` (135 días acumulados) y registra la solicitud de Concepto de Rehabilitación (día 120).
4. **Contabilidad (`contabilidad@empresa.co`):** Entra a *Conciliación* (`CU-07`), haz clic en **Precargar** en el caso `INC-2026-0002` y ejecuta el cruce. Verás cómo pasa a `'Pagada'`, archiva el certificado en `storage/gestion_documental/` y **destruye la Epicrisis generando el acta digital** en `storage/purga_historias_clinicas/` (`RN-10` / Ley 1581).
5. **SG-SST (`sgsst@empresa.co`):** Entra a *SG-SST* (`RN-09`), muestra los indicadores por contingencia, entidad y CIE-10, y descarga el informe CSV.
6. **Cartera / Jurídica (`juridica@empresa.co`):** Entra a *Jurídica* (`CU-09`), descarga el **Paquete Probatorio ZIP** del caso `INC-2026-0003`, radica un Derecho de Petición o Tutela y confirma el recaudo final.
