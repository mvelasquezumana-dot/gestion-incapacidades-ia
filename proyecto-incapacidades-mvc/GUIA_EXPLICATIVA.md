# Guía Explicativa Completa — Sistema de Gestión de Incapacidades y Licencias con IA

**Universidad Tecnológica de Pereira (UTP)** · **Caso de Estudio Aplicado:** Club Campestre de Pereira — Área de Alimentos y Bebidas (A y B)  
**Equipo:** Karol Juliana Trejos Carmona · Marlon Andrés Velásquez Umaña · Walter José Espinoza Rodríguez · **Diciembre de 2026**

Esta guía está escrita en un lenguaje claro y práctico para explicar **qué tecnologías usamos, por qué las elegimos, cómo funciona cada módulo del sistema (arquitectura MVC, Inteligencia Artificial, bóveda cifrada AES-256 y Analítica Estadística Avanzada), cómo ejecutarlo en tu computador y cómo demostrarlo paso a paso en la sustentación**.

---

## 1. Caso de Estudio: Club Campestre de Pereira — Alimentos y Bebidas (A y B)

Todo el sistema, los datos históricos de 6 meses y las cuentas institucionales (`@clubcampestrepereira.com`, radicados `CCP-2026-XXXX`) están ambientados en la operación real del área de **Alimentos y Bebidas (A y B)** del **Club Campestre de Pereira**, compuesta por cuatro subáreas críticas:

- **A y B — Cocina Caliente y Fría:** exposición a quemaduras térmicas (`T23.2`), heridas cortantes (`S61.0`) e infecciones respiratorias por cambios de temperatura en cuartos fríos (`J06.9`).
- **A y B — Servicio y Mesa:** lesiones de manguito rotador por manejo de bandejas (`M75.1`), lumbalgias por bipedestación (`M54.5`) y restricciones sanitarias temporales por gastroenteritis (`A09`).
- **A y B — Bar y Cafetería (Hoyo 19):** esguinces en pisos húmedos (`S93.4`) y sobrecarga lumbar al reponer barriles y cajas.
- **A y B — Eventos y Banquetes:** lumbalgias y trastornos de disco lumbar (`M51.1`) durante el montaje de salones, además de accidentes de tránsito en desplazamientos por la vía Cerritos (`S82.2`).

El sistema articula el recobro frente a las aseguradoras activas en Risaralda (**EPS SURA, Nueva EPS, EPS Sanitas, Salud Total EPS, SOS EPS, Asmet Salud EPS, ARL SURA y ARL Positiva**).

---

## 2. ¿Qué tecnologías usamos y por qué? (Explicado desde cero)

Cuando construyes una aplicación web en Python necesitas dos piezas principales trabajando en equipo: un motor en el servidor que reciba las solicitudes del navegador, valide permisos, consulte la base de datos y aplique las reglas de negocio; y una capa de presentación que renderice pantallas claras, rápidas y con gráficas interactivas.

| Tecnología | ¿Qué es? | Rol en el proyecto | Analogía práctica (A y B) |
| --- | --- | --- | --- |
| **FastAPI** | Framework web y API REST en Python | Recibe peticiones HTTP (`GET`/`POST`), gestiona sesiones RBAC y expone el microservicio REST de IA (`:8000`). | El capitán de meseros que toma el pedido, coordina con cocina y entrega el plato exacto. |
| **Jinja2** | Motor de plantillas HTML para Python | Rellena plantillas HTML con datos reales de SQLite/PostgreSQL (`{{ user.nombre }}`, ciclos `{% for %}` y condicionales `{% if %}`). | La carta y el emplatado final que adapta cada orden según el comensal (rol). |
| **Tailwind CSS** | Framework de estilos CSS por clases | Diseña la interfaz moderna en **paleta Teal / Esmeralda y blanco** (`bg-teal-700`, tarjetas, insignias y tablas responsivas). | El montaje elegante del salón principal sin tener que fabricar mobiliario desde cero. |
| **Chart.js** | Librería de gráficas interactivas HTML5 | Dibuja las **6 gráficas interactivas** del módulo de Analítica Estadística Avanzada (barras, líneas, dona y dispersión). | El tablero ejecutivo de gerencia para ver tendencias de un vistazo. |

### Aspectos clave de diseño para la exposición
- **Interfaz limpia para usuarios finales:** Ninguna pantalla de la aplicación muestra códigos técnicos internos (`CU-XX` ni `RN-XX`); esos códigos se reservan exclusivamente para la documentación académica (PDFs) y las pruebas.
- **Inicio de sesión guiado:** La pantalla de login resalta visualmente los **4 perfiles clave para la exposición** (*Colaborador*, *Auxiliar Admin. de Personal*, *Contabilidad / Tesorería* y *Administrador*) y agrupa aparte los 3 perfiles complementarios (*Recepcionista*, *SG-SST* y *Cartera / Jurídica*).
- **Aislamiento estricto del Administrador:** Por privacidad de datos clínicos (Ley 1581 de 2012), el rol **Administrador** solo tiene acceso a la gestión de cuentas de usuario, roles y bitácora de auditoría —no puede consultar expedientes médicos, soportes ni analítica— y el sistema le impide inactivar o degradar al único Administrador activo.

---

## 3. Cómo encaja el Patrón MVC + Servicios en el proyecto

La carpeta `proyecto-incapacidades-mvc/` sigue una arquitectura **MVC (Modelo – Vista – Controlador) + Capa de Servicios** alineada con la documentación técnica:

```text
Navegador Web (HTML5 + Tailwind Teal/Esmeralda + Chart.js)
       │  Peticiones HTTP (GET / POST)
       ▼
app/controllers/     ◄── 4 Controladores (FastAPI, sesión 20m, RBAC)
   │        │
   │        ▼
   │   app/services/ ◄── 5 Servicios (IBC, IA, AES-256, Alertas, Analítica)
   ▼
app/models/ + BD     ◄── Entidades, 4 y 7 estados, SQLite / PostgreSQL
       │
       ▼
app/views/           ◄── Vistas Jinja2 limpias por perfil
```

### Mapa de carpetas y responsabilidad de cada archivo

| Carpeta / Archivo | Responsabilidad principal |
| --- | --- |
| `main.py` | **Punto de entrada** de la aplicación web MVC. Configura FastAPI, sesiones con expiración a 20 minutos, inicializa la base de datos y registra los 4 controladores. |
| `ia_api.py` | **Microservicio REST independiente de IA (puerto 8000)**. Expone `POST /api/v1/analizar`, `GET /health` y documentación interactiva Swagger en `/docs`. |
| `iniciar.bat` | **Lanzador de 1 clic en Windows**: crea el entorno virtual `.venv`, instala `requirements.txt`, verifica el modelo de IA y abre `http://127.0.0.1:8080`. |
| `database/` (`schema_*.sql`, `db.py`) | **Esquema DDL relacional** de 7 tablas (`usuarios_roles`, `entidades_salud`, `incapacidades`, `soportes_documentales`, `conciliaciones_pagos`, `notificaciones`, `auditoria`) y carga inicial del **Club Campestre de Pereira (A y B)**: 13 usuarios, 8 EPS/ARL de Risaralda y **22 expedientes de 6 meses** (`CCP-2026-0001` a `CCP-2026-0022`). |
| `app/models/` | **Entidades y Máquinas de Estado:** `Incapacidad.py` (4 estados: `Transcrita`, `Cobrada`, `Rechazada`, `Pagada`), `SoporteDocumental.py` (7 estados y requisitos por contingencia), `UsuarioRol.py` (7 roles + PBKDF2-HMAC-SHA256), `EntidadSalud.py` (vigencia 180 días) y `ConciliacionPago.py`. |
| `LiquidadorIBCService.py` (`app/services/`) | **Motor de liquidación IBC (`RN-05`):** calcula 100% días 1–2 (empleador), **66,67% exacto (2/3)** días 3–90 (EPS), 50% días 91–180 (EPS) y 181+ (AFP), 100% para ARL y licencias remuneradas, aplicando siempre el piso legal de **1 SMLMV diario**. |
| `AnalizadorIA.py` (`app/services/`) | **Módulo predictivo de IA (`CU-12`):** carga `ml_models/modelo_rechazo_eps.pkl` para estimar probabilidad de rechazo (0–100: Bajo/Medio/Alto), alertas preventivas y prioridad de cobro, con respaldo heurístico (`Basado en Reglas Base`). |
| `CustodiaDocumentalService.py` (`app/services/`) | **Bóveda cifrada AES-256-GCM (`RN-10` / Ley 1581 de 2012):** cifra soportes al cargarlos en `storage/activos_en_tramite/`, archiva certificados en `storage/gestion_documental/` y **sobrescribe y destruye físicamente** la Epicrisis generando un acta digital JSON en `storage/purga_historias_clinicas/`. |
| `NotificacionService.py` (`app/services/`) | **Control de plazos y umbrales:** días hábiles de reporte (2 días), subsanación (3 días), hitos de ausentismo prolongado (**90, 120, 150 y 180 días**) y ventana mensual de SG-SST (primeros 3 días hábiles). |
| `AnaliticaEstadisticaService.py` (`app/services/`) | **Motor de Analítica Estadística Avanzada:** calcula estadística descriptiva (mínimo, mediana P50, media, desviación estándar, P75, P90 y máximo), recuperación financiera, series para 6 gráficas Chart.js, descripciones clínicas CIE-10 de A y B y recomendaciones gerenciales automáticas. |
| `app/controllers/` | **4 controladores MVC:** `SeguridadAuthController.py`, `RecepcionController.py`, `GestionIncapacidadController.py` y `ConciliacionJuridicaController.py` (más utilidades compartidas en `common.py`). |
| `app/views/` | **Plantillas Jinja2** organizadas en `auth/`, `colaborador_recepcion/`, `gestion_humana/`, `contabilidad_sgsst/` (incluyendo `analitica_estadistica.html`) y `cartera_juridica/`. |
| `ml_models/` | `train_model.py`, `historico_radicaciones_eps.csv` (400 radicaciones históricas) y `modelo_rechazo_eps.pkl` (Regresión Logística serializada). |
| `Dockerfile`, `Dockerfile.ia`, `docker-compose.yml` | Configuración lista para despliegue en contenedores (Web MVC `:8080`, Servicio IA `:8000` y PostgreSQL 16). |

---

## 4. Inteligencia Artificial y Analítica Estadística para Toma de Decisiones

### 4.1. Modelo Predictivo de Rechazo y Prioridad de Cobro (`CU-12`)
1. El script `ml_models/train_model.py` genera un histórico de **400 radicaciones** (`historico_radicaciones_eps.csv`) evaluando 7 variables reales: falta de soportes obligatorios, cantidad de faltantes, días restantes de vigencia ante EPS/ARL, tasa histórica de glosa de la aseguradora, reporte extemporáneo (más de 2 días hábiles), duración en días y si corresponde a accidente de tránsito (FURIPS).
2. Entrena un modelo de **Regresión Logística** (77,0% de exactitud en entrenamiento) guardado en `ml_models/modelo_rechazo_eps.pkl`.
3. Durante la verificación documental y en el tablero de cartera, `AnalizadorIA.py` devuelve el **puntaje de riesgo (0–100)**, su clasificación (`Bajo`, `Medio` o `Alto`), alertas accionables y el **índice de prioridad de cobro**. Si llega una aseguradora sin historial suficiente, activa automáticamente el modo de respaldo `Basado en Reglas Base`.

### 4.2. Módulo de Analítica Estadística Avanzada (`/analitica`)
Accesible para los roles con responsabilidad analítica (*Auxiliar Admin. de Personal*, *Contabilidad / Tesorería*, *SG-SST* y *Cartera / Jurídica*), consolida los **22 casos de 6 meses del área de A y B** en indicadores listos para decisión gerencial:

- **Indicadores clave del caso base:** `22` expedientes · `403` días perdidos acumulados · `71,7%` de tasa de recuperación financiera (aprox. COP 19,3 millones recaudados) · duración media de `18,3` días, mediana (P50) de `13,0` días y percentil 90 (P90) de `29,5` días.
- **6 gráficas interactivas (Chart.js):** evolución mensual de casos y días, cartera cobrada vs. recaudada y glosada por aseguradora, días perdidos por subárea de A y B, distribución por contingencia, Top diagnósticos CIE-10 y matriz de riesgo IA vs. valor económico.
- **Recomendaciones estratégicas automáticas:**
  - *Operación y EPP:* **Cocina Caliente y Fría** concentra el mayor volumen de días perdidos, sugiriendo reforzar EPP térmico/anticorte y control de choques térmicos en cuartos fríos.
  - *Cartera y Recobro:* **Asmet Salud EPS** lidera la tasa de glosa y cartera rechazada, priorizando seguimiento persuasivo y jurídico.
  - *Ergonomía SG-SST:* El diagnóstico predominante es **`M54.5` (Lumbago no especificado)**, orientando pausas activas y ayudas mecánicas en *Eventos y Banquetes* y *Servicio y Mesa*.

---

## 5. ¿Cómo ejecutar el proyecto en tu computador?

### Opción rápida en Windows (1 clic)
1. Abre la carpeta `proyecto-incapacidades-mvc/`.
2. Haz doble clic en **`iniciar.bat`**.
   - El script crea el entorno virtual `.venv`, instala las dependencias automáticamente, verifica `modelo_rechazo_eps.pkl` y abre **http://127.0.0.1:8080** en tu navegador.

### Opción manual en PowerShell (Windows)
```powershell
cd proyecto-incapacidades-mvc
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe ml_models\train_model.py
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```

### Opción manual en macOS / Linux
```bash
cd proyecto-incapacidades-mvc
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./.venv/bin/python ml_models/train_model.py
./.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```

### Microservicio REST de IA (opcional, puerto 8000) y Pruebas (`pytest`)
En una segunda terminal dentro de `proyecto-incapacidades-mvc/`:

```powershell
# Levantar la API REST independiente de IA (Swagger UI en http://127.0.0.1:8000/docs)
.\.venv\Scripts\python.exe -m uvicorn ia_api:app --host 127.0.0.1 --port 8000 --reload

# Correr las pruebas automatizadas (5/5 pruebas de IBC, IA, AES-256 y flujo E2E)
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 6. Guion paso a paso para la exposición (Club Campestre de Pereira — A y B)

Todas las cuentas de demostración usan la contraseña **`Demo2026*`** y cuentan con botones de acceso rápido de un clic en la pantalla de inicio de sesión.

### Tabla de usuarios de demostración

| Perfil | Correo institucional | Enfoque en la demo |
| --- | --- | --- |
| **★ Colaborador (Chef de Partida — A y B)** | `colaborador@clubcampestrepereira.com` | Reporte de incapacidad, requisitos dinámicos por contingencia, historial y subsanación. |
| **★ Auxiliar Admin. de Personal** | `auxiliar@clubcampestrepereira.com` | Verificación con IA, liquidación IBC, radicación, cobros persuasivos, incapacidades largas y analítica. |
| **★ Contabilidad / Tesorería** | `contabilidad@clubcampestrepereira.com` | Cruce contable mensual, paso a `Pagada`, purga certificada de Epicrisis y analítica financiera. |
| **★ Administrador** | `admin@clubcampestrepereira.com` | Gestión exclusiva de cuentas, roles y auditoría (aislado de datos clínicos y operativos). |
| Recepcionista | `recepcion@clubcampestrepereira.com` | Registro presencial a nombre de colaboradores de A y B. |
| SG-SST | `sgsst@clubcampestrepereira.com` | Informe mensual estadístico de ausentismo (CSV) y Analítica Avanzada por subárea/CIE-10. |
| Cartera / Jurídica | `juridica@clubcampestrepereira.com` | Paquete Probatorio ZIP, Derecho de Petición, Acción de Tutela y recaudo jurídico. |

### Recorrido sugerido en vivo (5 a 8 minutos)

1. **Colaborador (`colaborador@clubcampestrepereira.com` — Marlon Andrés Velásquez, Chef de Partida):**
   - Entra a **Reportar**. Cambia la duración a `5` días o la contingencia a `Accidente de Tránsito` para demostrar cómo se activan automáticamente los soportes obligatorios (Epicrisis / FURIPS).
   - Adjunta un PDF, radica el caso y pasa a **Historial** para mostrar la barra de avance de los 4 estados y el expediente existente `CCP-2026-0001`.
2. **Auxiliar Admin. de Personal (`auxiliar@clubcampestrepereira.com` — Walter José Espinoza):**
   - **Verificación:** Revisa `CCP-2026-0001` (infección respiratoria por cuarto frío, `J06.9`) o `CCP-2026-0022` (sobrecarga lumbar en Bar Hoyo 19 con riesgo IA **Alto**). Muestra el puntaje de riesgo IA y prueba tanto *Notificar Faltantes (3 días hábiles)* como *Aprobar Verificación*.
   - **Radicación y Cobro:** Liquida el IBC (`100% / 66,67% / 50%` con piso de 1 SMLMV), registra un número de radicado para cambiar el estado a `Cobrada` o demuestra el registro de glosa y cobros persuasivos (`1/2`, `2/2` y escalamiento jurídico).
   - **Tablero IA:** Presenta el ranking de cartera priorizado por `modelo_rechazo_eps.pkl`.
   - **Largas (>90 días):** Muestra el caso `CCP-2026-0004` (`135` días acumulados, Steward de Eventos y Banquetes con hernia discal `M51.1`) y registra la solicitud de Concepto de Rehabilitación (hito día 120).
   - **Analítica Estadística:** Abre el panel de decisiones con KPIs descriptivos (media `18,3` días, mediana `13,0` días, P90 `29,5` días, `71,7%` de recobro), las 6 gráficas interactivas de A y B y las recomendaciones gerenciales automáticas.
3. **Contabilidad / Tesorería (`contabilidad@clubcampestrepereira.com` — Camila Andrea Rojas):**
   - Entra a **Conciliación**, hace clic en **Precargar** en el caso `CCP-2026-0002` (Steward Eventos y Banquetes, lumbago `M54.5`, Nueva EPS) y ejecuta el cruce.
   - El caso pasa a **`Pagada`**, el certificado se archiva en `storage/gestion_documental/` y la **Epicrisis se destruye física y digitalmente generando su acta JSON** en `storage/purga_historias_clinicas/` (cumplimiento de Ley 1581 de 2012).
4. **Administrador (`admin@clubcampestrepereira.com` — Karol Juliana Trejos):**
   - Muestra que su menú está **estrictamente aislado** a *Usuarios y Roles* y *Bitácora de Auditoría* (no visualiza incapacidades, historias clínicas ni analítica).
   - Crea o edita una cuenta, demuestra la protección que impide inactivar/degradar al único Administrador activo y revisa el registro en auditoría.
5. **Cierre opcional con perfiles complementarios:**
   - **SG-SST (`sgsst@clubcampestrepereira.com`):** Descarga el informe CSV mensual de ausentismo y muestra los perfiles CIE-10 del área de A y B.
   - **Cartera / Jurídica (`juridica@clubcampestrepereira.com`):** Descarga el **Paquete Probatorio ZIP** del caso `CCP-2026-0003` (accidente de tránsito vía Cerritos `S82.2`, Asmet Salud EPS con 2 cobros persuasivos agotados), radica un Derecho de Petición o Tutela y confirma el recaudo final.
