-- ============================================================================
-- Esquema Relacional DDL — Sistema de Gestión de Incapacidades y Licencias con IA
-- Compatible con PostgreSQL / MySQL / SQLite (con tipos estándar ANSI SQL)
-- Cumple reglas RN-01 a RN-10 y auditoría transaccional ISO/IEC 25010
-- ============================================================================

CREATE TABLE IF NOT EXISTS usuarios_roles (
    id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
    cedula VARCHAR(20) UNIQUE NOT NULL,
    nombre_completo VARCHAR(150) NOT NULL,
    correo_institucional VARCHAR(150) UNIQUE NOT NULL,
    area VARCHAR(100) NOT NULL,
    cargo VARCHAR(100) NOT NULL,
    salario_ibc DECIMAL(14, 2) NOT NULL DEFAULT 1750905.00,
    rol_asignado VARCHAR(50) NOT NULL,
    -- 7 roles internos: Administrador, Colaborador, Recepcionista,
    -- Auxiliar Admin. de Personal, Contabilidad / Tesorería, SG-SST, Cartera / Jurídica
    password_hash VARCHAR(255) NOT NULL,
    estado_cuenta VARCHAR(20) NOT NULL DEFAULT 'Activo',
    intentos_fallidos INTEGER NOT NULL DEFAULT 0,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS entidades_salud (
    nit_entidad VARCHAR(30) PRIMARY KEY,
    nombre_eps_arl VARCHAR(120) NOT NULL,
    tipo_entidad VARCHAR(20) NOT NULL, -- EPS, ARL, AFP
    plazo_maximo_dias INTEGER NOT NULL DEFAULT 180,
    canal_radicacion VARCHAR(150) NOT NULL,
    tasa_glosa_historica DECIMAL(5, 2) NOT NULL DEFAULT 15.00
);

CREATE TABLE IF NOT EXISTS incapacidades (
    id_incapacidad INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_caso VARCHAR(30) UNIQUE NOT NULL,
    cedula_colaborador VARCHAR(20) NOT NULL,
    nit_entidad VARCHAR(30) NOT NULL,
    tipo_contingencia VARCHAR(60) NOT NULL,
    -- Enfermedad General, Accidente de Trabajo/ARL, Accidente de Tránsito,
    -- Maternidad, Paternidad, Luto
    codigo_cie10 VARCHAR(20) NOT NULL,
    fecha_expedicion DATE NOT NULL,
    fecha_inicio DATE NOT NULL,
    fecha_fin DATE NOT NULL,
    dias_totales INTEGER NOT NULL,
    es_prorroga BOOLEAN NOT NULL DEFAULT 0,
    dias_acumulados INTEGER NOT NULL,
    ibc_base DECIMAL(14, 2) NOT NULL,
    valor_liquidado DECIMAL(14, 2) NOT NULL DEFAULT 0.00,
    valor_empleador DECIMAL(14, 2) NOT NULL DEFAULT 0.00,
    valor_entidad DECIMAL(14, 2) NOT NULL DEFAULT 0.00,
    estado_actual VARCHAR(30) NOT NULL DEFAULT 'Transcrita',
    -- 4 estados: Transcrita, Cobrada, Rechazada, Pagada
    reporte_extemporaneo BOOLEAN NOT NULL DEFAULT 0,
    perdida_vigencia BOOLEAN NOT NULL DEFAULT 0,
    numero_radicado VARCHAR(60),
    fecha_radicacion DATE,
    puntaje_riesgo_ia DECIMAL(5, 2),
    nivel_riesgo_ia VARCHAR(20),
    prioridad_cobro_ia DECIMAL(6, 2),
    alertas_ia TEXT,
    causal_rechazo TEXT,
    rechazo_subsanable BOOLEAN,
    cobros_persuasivos INTEGER NOT NULL DEFAULT 0,
    en_cobro_juridico BOOLEAN NOT NULL DEFAULT 0,
    concepto_rehabilitacion_solicitado BOOLEAN NOT NULL DEFAULT 0,
    trasladado_afp BOOLEAN NOT NULL DEFAULT 0,
    observaciones TEXT,
    creado_por INTEGER,
    fecha_registro TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (cedula_colaborador) REFERENCES usuarios_roles(cedula),
    FOREIGN KEY (nit_entidad) REFERENCES entidades_salud(nit_entidad)
);

CREATE TABLE IF NOT EXISTS soportes_documentales (
    id_soporte INTEGER PRIMARY KEY AUTOINCREMENT,
    id_incapacidad INTEGER NOT NULL,
    tipo_documento VARCHAR(60) NOT NULL,
    -- Certificado Médico, Epicrisis / Historia Clínica, FURIPS,
    -- Registro Civil / Nacido Vivo, Comprobante Radicación, Soporte Subsanación
    nombre_original VARCHAR(255) NOT NULL,
    ruta_cifrada VARCHAR(255) NOT NULL,
    fecha_carga TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_limite_subsanacion DATE,
    estado_documento VARCHAR(50) NOT NULL DEFAULT 'Recibido Digitalmente',
    -- 7 estados: Recibido Digitalmente, En Verificación Documental,
    -- Incompleto (Plazo 3 días hábiles), Validado, Radicado en Entidad EPS/ARL,
    -- Archivado en Gestión Documental, Destruido (Política de privacidad)
    observacion_validacion TEXT,
    acta_destruccion VARCHAR(255),
    FOREIGN KEY (id_incapacidad) REFERENCES incapacidades(id_incapacidad)
);

CREATE TABLE IF NOT EXISTS conciliaciones_pagos (
    id_conciliacion INTEGER PRIMARY KEY AUTOINCREMENT,
    id_incapacidad INTEGER,
    cedula_colaborador VARCHAR(20) NOT NULL,
    dias_consignados INTEGER NOT NULL,
    valor_consignado DECIMAL(14, 2) NOT NULL,
    fecha_pago DATE NOT NULL,
    entidad_pagadora VARCHAR(120) NOT NULL,
    estado_cartera VARCHAR(40) NOT NULL DEFAULT 'Conciliado',
    -- Conciliado, Saldo no identificado, En Cobro Jurídico, Castigado / Cerrado Contablemente
    tipo_actuacion_juridica VARCHAR(60), -- Derecho de Petición, Acción de Tutela
    numero_proceso_juridico VARCHAR(80),
    observaciones TEXT,
    registrado_por INTEGER,
    fecha_registro TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_incapacidad) REFERENCES incapacidades(id_incapacidad)
);

CREATE TABLE IF NOT EXISTS notificaciones (
    id_notificacion INTEGER PRIMARY KEY AUTOINCREMENT,
    destinatario_cedula VARCHAR(20),
    destinatario_rol VARCHAR(50),
    id_incapacidad INTEGER,
    tipo_alerta VARCHAR(60) NOT NULL,
    -- FALTANTES_3D, PERDIDA_VIGENCIA, UMBRAL_90, UMBRAL_120, UMBRAL_150, UMBRAL_180,
    -- REPORTE_SGSST, TRASLADO_JURIDICO, CONCILIACION
    mensaje TEXT NOT NULL,
    fecha_limite DATE,
    leida BOOLEAN NOT NULL DEFAULT 0,
    fecha_creacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS auditoria (
    id_auditoria INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_correo VARCHAR(150),
    rol VARCHAR(50),
    accion VARCHAR(100) NOT NULL,
    entidad_afectada VARCHAR(60) NOT NULL,
    id_registro VARCHAR(60),
    detalle TEXT,
    ip_origen VARCHAR(45),
    fecha_evento TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
