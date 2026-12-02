import sqlite3
from datetime import date, timedelta
from pathlib import Path

from app.models.UsuarioRol import RolSistema, hash_password
from app.models.SoporteDocumental import EstadoDocumento
from app.services.CustodiaDocumentalService import CustodiaDocumentalService
from app.services.LiquidadorIBCService import LiquidadorIBCService


BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "database" / "bd_incapacidades.sqlite3"
SCHEMA_PATH = BASE_DIR / "database" / "schema_incapacidades.sql"


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path or DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def registrar_auditoria(
    conn: sqlite3.Connection,
    usuario_correo: str | None,
    rol: str | None,
    accion: str,
    entidad_afectada: str,
    id_registro: str | int | None = None,
    detalle: str = "",
    ip_origen: str = "127.0.0.1",
) -> None:
    conn.execute(
        """
        INSERT INTO auditoria (usuario_correo, rol, accion, entidad_afectada, id_registro, detalle, ip_origen)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (usuario_correo, rol, accion, entidad_afectada, str(id_registro or ""), detalle, ip_origen),
    )


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    target = db_path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection(target)
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)
        if seed:
            _seed_initial_data(conn)
        conn.commit()
    finally:
        conn.close()


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM usuarios_roles").fetchone()[0]
    if count > 0:
        return

    pwd = hash_password("Demo2026*")

    # Club Campestre de Pereira — 7 roles internos + personal operativo de Alimentos y Bebidas (A y B)
    usuarios = [
        ("1000000001", "Karol Juliana Trejos", "admin@clubcampestrepereira.com", "Sistemas / TI", "Administradora de Plataforma", 4_500_000, RolSistema.ADMINISTRADOR.value),
        ("1000000002", "Marlon Andrés Velásquez", "colaborador@clubcampestrepereira.com", "A y B — Cocina Caliente y Fría", "Chef de Partida", 2_800_000, RolSistema.COLABORADOR.value),
        ("1000000003", "Laura Sofía Gómez", "recepcion@clubcampestrepereira.com", "Recepción / Atención a Socios", "Recepcionista Administrativa", 1_900_000, RolSistema.RECEPCIONISTA.value),
        ("1000000004", "Walter José Espinoza", "auxiliar@clubcampestrepereira.com", "Gestión Humana", "Auxiliar Admin. de Personal", 2_600_000, RolSistema.AUXILIAR_GH.value),
        ("1000000005", "Camila Andrea Rojas", "contabilidad@clubcampestrepereira.com", "Contabilidad / Tesorería", "Analista Contable y Tesorería", 3_400_000, RolSistema.CONTABILIDAD.value),
        ("1000000006", "Andrés Felipe Mejía", "sgsst@clubcampestrepereira.com", "SG-SST", "Coordinador SG-SST", 3_600_000, RolSistema.SGSST.value),
        ("1000000007", "Valentina Ospina", "juridica@clubcampestrepereira.com", "Cartera y Jurídica", "Abogada de Cartera", 4_200_000, RolSistema.CARTERA_JURIDICA.value),
        # Colaboradores adicionales de las subáreas de Alimentos y Bebidas (A y B) del Club Campestre de Pereira
        ("1088234567", "Carlos Alberto Patiño", "c.patino@clubcampestrepereira.com", "A y B — Eventos y Banquetes", "Steward / Montaje de Salones", 1_950_000, RolSistema.COLABORADOR.value),
        ("1088345678", "Diana Marcela Cardona", "d.cardona@clubcampestrepereira.com", "A y B — Cocina Caliente y Fría", "Sous Chef Restaurante Principal", 3_200_000, RolSistema.COLABORADOR.value),
        ("1088456789", "Julián Esteban Morales", "j.morales@clubcampestrepereira.com", "A y B — Servicio y Mesa", "Capitán de Meseros", 2_400_000, RolSistema.COLABORADOR.value),
        ("1088567890", "Paula Andrea Restrepo", "p.restrepo@clubcampestrepereira.com", "A y B — Bar y Cafetería (Hoyo 19)", "Bartender / Barista", 2_050_000, RolSistema.COLABORADOR.value),
        ("1088678901", "Santiago Ríos Arango", "s.rios@clubcampestrepereira.com", "A y B — Cocina Caliente y Fría", "Auxiliar de Cocina y Parrilla", 1_750_000, RolSistema.COLABORADOR.value),
        ("1088789012", "Natalia Giraldo Londoño", "n.giraldo@clubcampestrepereira.com", "A y B — Servicio y Mesa", "Mesera Restaurante Principal", 1_680_000, RolSistema.COLABORADOR.value),
    ]
    conn.executemany(
        """
        INSERT INTO usuarios_roles (cedula, nombre_completo, correo_institucional, area, cargo, salario_ibc, rol_asignado, password_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [(*u, pwd) for u in usuarios],
    )

    # Entidades EPS / ARL con operación en Pereira / Risaralda
    entidades = [
        ("800130907-4", "EPS SURA", "EPS", 180, "https://portal.epssura.com", 12.5),
        ("900156264-2", "Nueva EPS", "EPS", 180, "https://portal.nuevaeps.com.co", 28.0),
        ("800251440-6", "EPS Sanitas", "EPS", 180, "https://oficinavirtual.epssanitas.com", 18.5),
        ("800140949-6", "Salud Total EPS", "EPS", 180, "https://transaccional.saludtotal.com.co", 22.0),
        ("805001157-2", "SOS EPS", "EPS", 180, "https://portal.sos.com.co", 24.5),
        ("817000248-3", "Asmet Salud EPS", "EPS", 180, "radicaciones@asmetsalud.org.co", 34.0),
        ("860002183-9", "ARL SURA", "ARL", 180, "https://arlsura.com/radicacion", 9.0),
        ("860011153-6", "ARL Positiva", "ARL", 180, "https://positiva.gov.co", 14.0),
    ]
    conn.executemany(
        """
        INSERT INTO entidades_salud (nit_entidad, nombre_eps_arl, tipo_entidad, plazo_maximo_dias, canal_radicacion, tasa_glosa_historica)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        entidades,
    )

    hoy = date.today()
    custodia = CustodiaDocumentalService()

    # Caso 1: Transcrita pendiente de verificación (Chef de Partida — quemadura/infección respiratoria por cuarto frío)
    f1_ini = (hoy - timedelta(days=1)).isoformat()
    f1_fin = (hoy + timedelta(days=4)).isoformat()
    liq1 = LiquidadorIBCService.calcular(2_800_000, "Enfermedad General", 6, 0)
    cur = conn.execute(
        """
        INSERT INTO incapacidades (
            numero_caso, cedula_colaborador, nit_entidad, tipo_contingencia, codigo_cie10,
            fecha_expedicion, fecha_inicio, fecha_fin, dias_totales, es_prorroga, dias_acumulados,
            ibc_base, valor_liquidado, valor_empleador, valor_entidad, estado_actual,
            puntaje_riesgo_ia, nivel_riesgo_ia, prioridad_cobro_ia, alertas_ia, observaciones, creado_por
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, 'Transcrita', 24.5, 'Bajo', 42.0, ?, ?, 2)
        """,
        (
            "CCP-2026-0001", "1000000002", "800130907-4", "Enfermedad General", "J06.9",
            f1_ini, f1_ini, f1_fin, 6, 6, 2_800_000, liq1.valor_total, liq1.valor_empleador, liq1.valor_entidad,
            "Documentación y plazos consistentes. Riesgo controlado para radicación.",
            "Chef de Partida (A y B Cocina): infección respiratoria aguda tras exposición a cuarto frío. Pendiente verificación documental."
        ),
    )
    id1 = cur.lastrowid
    r_cert1 = custodia.guardar_cifrado("CCP-2026-0001", "Certificado Médico", "certificado_cocina_01.pdf", b"%PDF-1.4 Certificado Medico Club Campestre CCP-2026-0001")
    r_epi1 = custodia.guardar_cifrado("CCP-2026-0001", "Epicrisis / Historia Clínica", "epicrisis_cocina_01.pdf", b"%PDF-1.4 Epicrisis Confidencial Club Campestre CCP-2026-0001")
    conn.execute(
        "INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento) VALUES (?, ?, ?, ?, ?)",
        (id1, "Certificado Médico", "certificado_cocina_01.pdf", r_cert1, EstadoDocumento.RECIBIDO_DIGITALMENTE.value),
    )
    conn.execute(
        "INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento) VALUES (?, ?, ?, ?, ?)",
        (id1, "Epicrisis / Historia Clínica", "epicrisis_cocina_01.pdf", r_epi1, EstadoDocumento.RECIBIDO_DIGITALMENTE.value),
    )

    # Caso 2: Cobrada (Steward Eventos y Banquetes — lumbago agudo por montaje de salones, lista para conciliación en Contabilidad)
    f2_ini = (hoy - timedelta(days=25)).isoformat()
    f2_fin = (hoy - timedelta(days=11)).isoformat()
    liq2 = LiquidadorIBCService.calcular(1_950_000, "Enfermedad General", 15, 0)
    cur2 = conn.execute(
        """
        INSERT INTO incapacidades (
            numero_caso, cedula_colaborador, nit_entidad, tipo_contingencia, codigo_cie10,
            fecha_expedicion, fecha_inicio, fecha_fin, dias_totales, es_prorroga, dias_acumulados,
            ibc_base, valor_liquidado, valor_empleador, valor_entidad, estado_actual,
            numero_radicado, fecha_radicacion, puntaje_riesgo_ia, nivel_riesgo_ia, prioridad_cobro_ia,
            alertas_ia, observaciones, creado_por
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, 'Cobrada', 'RAD-NEPS-90451', ?, 41.0, 'Medio', 68.5, ?, ?, 4)
        """,
        (
            "CCP-2026-0002", "1088234567", "900156264-2", "Enfermedad General", "M54.5",
            f2_ini, f2_ini, f2_fin, 15, 15, 1_950_000, liq2.valor_total, liq2.valor_empleador, liq2.valor_entidad,
            (hoy - timedelta(days=20)).isoformat(),
            "Tasa histórica media de glosa en Nueva EPS; hacer seguimiento activo.",
            "Steward (A y B Eventos y Banquetes): lumbago agudo durante montaje de evento social. Radicada ante Nueva EPS, lista para cruce en Contabilidad."
        ),
    )
    id2 = cur2.lastrowid
    r_cert2 = custodia.guardar_cifrado("CCP-2026-0002", "Certificado Médico", "certificado_banquetes_02.pdf", b"%PDF-1.4 Certificado Medico Club Campestre CCP-2026-0002")
    r_epi2 = custodia.guardar_cifrado("CCP-2026-0002", "Epicrisis / Historia Clínica", "epicrisis_banquetes_02.pdf", b"%PDF-1.4 Epicrisis Confidencial Club Campestre CCP-2026-0002")
    conn.execute(
        "INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento) VALUES (?, ?, ?, ?, ?)",
        (id2, "Certificado Médico", "certificado_banquetes_02.pdf", r_cert2, EstadoDocumento.RADICADO_ENTIDAD.value),
    )
    conn.execute(
        "INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento) VALUES (?, ?, ?, ?, ?)",
        (id2, "Epicrisis / Historia Clínica", "epicrisis_banquetes_02.pdf", r_epi2, EstadoDocumento.RADICADO_ENTIDAD.value),
    )

    # Caso 3: Rechazada con 2 cobros persuasivos (Accidente en moto vía Cerritos regresando de turno nocturno — lista para Cartera / Jurídica)
    f3_ini = (hoy - timedelta(days=95)).isoformat()
    f3_fin = (hoy - timedelta(days=66)).isoformat()
    liq3 = LiquidadorIBCService.calcular(2_800_000, "Accidente de Tránsito", 30, 0)
    cur3 = conn.execute(
        """
        INSERT INTO incapacidades (
            numero_caso, cedula_colaborador, nit_entidad, tipo_contingencia, codigo_cie10,
            fecha_expedicion, fecha_inicio, fecha_fin, dias_totales, es_prorroga, dias_acumulados,
            ibc_base, valor_liquidado, valor_empleador, valor_entidad, estado_actual,
            numero_radicado, fecha_radicacion, puntaje_riesgo_ia, nivel_riesgo_ia, prioridad_cobro_ia,
            alertas_ia, causal_rechazo, rechazo_subsanable, cobros_persuasivos, en_cobro_juridico,
            observaciones, creado_por
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, 'Rechazada', 'RAD-ASMET-77210', ?, 79.5, 'Alto', 91.0, ?, ?, 0, 2, 1, ?, 4)
        """,
        (
            "CCP-2026-0003", "1000000002", "817000248-3", "Accidente de Tránsito", "S82.2",
            f3_ini, f3_ini, f3_fin, 30, 30, 2_800_000, liq3.valor_total, liq3.valor_empleador, liq3.valor_entidad,
            (hoy - timedelta(days=90)).isoformat(),
            "Alta probabilidad de glosa en Asmet Salud y mora prolongada.",
            "Negativa injustificada tras radicación completa con FURIPS (accidente en vía Cerritos).",
            "Chef de Partida (A y B): agotados 2 cobros persuasivos. Trasladada a Cartera / Jurídica."
        ),
    )
    id3 = cur3.lastrowid
    r_cert3 = custodia.guardar_cifrado("CCP-2026-0003", "Certificado Médico", "certificado_transito_03.pdf", b"%PDF-1.4 Certificado Medico Club Campestre CCP-2026-0003")
    conn.execute(
        "INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento) VALUES (?, ?, ?, ?, ?)",
        (id3, "Certificado Médico", "certificado_transito_03.pdf", r_cert3, EstadoDocumento.RADICADO_ENTIDAD.value),
    )

    # Caso 4: Incapacidad prolongada (135 días acumulados -> Steward Eventos y Banquetes con hernia discal M51.1)
    f4_ini = (hoy - timedelta(days=30)).isoformat()
    f4_fin = (hoy + timedelta(days=0)).isoformat()
    liq4 = LiquidadorIBCService.calcular(1_950_000, "Enfermedad General", 30, 105)
    conn.execute(
        """
        INSERT INTO incapacidades (
            numero_caso, cedula_colaborador, nit_entidad, tipo_contingencia, codigo_cie10,
            fecha_expedicion, fecha_inicio, fecha_fin, dias_totales, es_prorroga, dias_acumulados,
            ibc_base, valor_liquidado, valor_empleador, valor_entidad, estado_actual,
            numero_radicado, fecha_radicacion, puntaje_riesgo_ia, nivel_riesgo_ia, prioridad_cobro_ia,
            alertas_ia, observaciones, creado_por
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, 'Cobrada', 'RAD-SAN-33102', ?, 55.0, 'Medio', 82.0, ?, ?, 4)
        """,
        (
            "CCP-2026-0004", "1088234567", "800251440-6", "Enfermedad General", "M51.1",
            f4_ini, f4_ini, f4_fin, 30, 135, 1_950_000, liq4.valor_total, liq4.valor_empleador, liq4.valor_entidad,
            (hoy - timedelta(days=25)).isoformat(),
            "Ausentismo prolongado (135 días acumulados). Requiere Concepto de Rehabilitación (día 120).",
            "Prórroga #4 acumulada en A y B Eventos y Banquetes (lesión lumbar). Monitoreo activo de ausentismo prolongado."
        ),
    )

    # Notificación inicial de alerta por incapacidad prolongada
    conn.execute(
        """
        INSERT INTO notificaciones (destinatario_rol, id_incapacidad, tipo_alerta, mensaje)
        VALUES ('Auxiliar Admin. de Personal', 4, 'UMBRAL_120',
                'IMPORTANTE (135 días): Solicitar Concepto de Rehabilitación ante EPS Sanitas para caso CCP-2026-0004 (A y B — Eventos y Banquetes).')
        """
    )

    # Histórico realista adicional de Alimentos y Bebidas (últimos 6 meses en Club Campestre de Pereira)
    # Diagnósticos reales de A y B: T23.2 (quemadura mano cocina), S61.0 (corte cuchillo), M54.5 (lumbago),
    # M75.1 (manguito rotador por bandejas), S93.4 (esguince piso húmedo), J06.9 (respiratoria cuarto frío),
    # A09 (gastroenteritis manipulador de alimentos), K29.7 (gastritis), O80 (maternidad), Z76.3 (paternidad), Z63.4 (luto)
    historicos = [
        ("CCP-2026-0005", "1088345678", 3_200_000, "860002183-9", "Accidente de Trabajo/ARL", "T23.2", 165, 12, 0, 12, "Pagada", 0, 16.0, "Bajo", 48.0, "RAD-ARLS-10112", "Quemadura de segundo grado en mano con aceite caliente en cocina principal."),
        ("CCP-2026-0006", "1088678901", 1_750_000, "860002183-9", "Accidente de Trabajo/ARL", "S61.0", 152, 10, 0, 10, "Pagada", 0, 14.5, "Bajo", 42.0, "RAD-ARLS-20314", "Herida cortante en dedo índice durante porcionamiento de carnes en parrilla."),
        ("CCP-2026-0007", "1088567890", 2_050_000, "900156264-2", "Enfermedad General", "J06.9", 140, 5, 0, 5, "Pagada", 0, 29.0, "Bajo", 38.0, "RAD-NEPS-44108", "Infección respiratoria aguda en Bar Hoyo 19."),
        ("CCP-2026-0008", "1088456789", 2_400_000, "800251440-6", "Enfermedad General", "A09", 128, 4, 0, 4, "Pagada", 0, 21.0, "Bajo", 30.0, "RAD-SAN-55210", "Gastroenteritis aguda: aislamiento obligatorio por manipulación de alimentos."),
        ("CCP-2026-0009", "1088789012", 1_680_000, "800140949-6", "Enfermedad General", "M75.1", 118, 15, 1, 25, "Pagada", 1, 46.5, "Medio", 61.0, "RAD-ST-66120", "Tendinitis de manguito rotador por carga continua de bandejas en servicio de mesa."),
        ("CCP-2026-0010", "1088345678", 3_200_000, "800130907-4", "Maternidad", "O80", 110, 126, 0, 126, "Pagada", 0, 12.0, "Bajo", 88.0, "RAD-SURA-70001", "Licencia de maternidad — Sous Chef Restaurante Principal."),
        ("CCP-2026-0011", "1088678901", 1_750_000, "805001157-2", "Enfermedad General", "K29.7", 98, 6, 0, 6, "Pagada", 0, 31.0, "Bajo", 41.0, "RAD-SOS-71204", "Gastritis aguda por turnos extendidos en temporada de torneos de golf."),
        ("CCP-2026-0012", "1000000002", 2_800_000, "900156264-2", "Enfermedad General", "J06.9", 88, 7, 0, 7, "Pagada", 0, 27.5, "Bajo", 45.0, "RAD-NEPS-75901", "Cuadro gripal agudo en Cocina Caliente y Fría."),
        ("CCP-2026-0013", "1088567890", 2_050_000, "860011153-6", "Accidente de Trabajo/ARL", "S93.4", 76, 18, 0, 18, "Pagada", 0, 19.0, "Bajo", 55.0, "RAD-POS-80115", "Esguince de tobillo por deslizamiento en piso húmedo detrás de barra Hoyo 19."),
        ("CCP-2026-0014", "1088456789", 2_400_000, "800140949-6", "Paternidad", "Z76.3", 68, 14, 0, 14, "Pagada", 0, 15.0, "Bajo", 52.0, "RAD-ST-81904", "Licencia de paternidad — Capitán de Meseros."),
        ("CCP-2026-0015", "1088234567", 1_950_000, "817000248-3", "Enfermedad General", "M54.5", 60, 20, 1, 50, "Rechazada", 1, 74.0, "Alto", 84.5, "RAD-ASMET-84502", "Lumbago recurrente tras montaje de boda en Salón Principal; glosada por Asmet Salud."),
        ("CCP-2026-0016", "1088678901", 1_750_000, "900156264-2", "Accidente de Tránsito", "S82.2", 52, 25, 0, 25, "Cobrada", 0, 62.0, "Medio", 78.0, "RAD-NEPS-88120", "Accidente de tránsito en vía Cerritos–Pereira en trayecto laboral."),
        ("CCP-2026-0017", "1000000003", 1_900_000, "800130907-4", "Luto", "Z63.4", 45, 5, 0, 5, "Pagada", 0, 10.0, "Bajo", 20.0, "RAD-INT-00017", "Licencia de luto — Recepción del Club."),
        ("CCP-2026-0018", "1088789012", 1_680_000, "805001157-2", "Enfermedad General", "M54.5", 38, 14, 0, 14, "Cobrada", 0, 44.0, "Medio", 64.0, "RAD-SOS-91220", "Lumbalgia por bipedestación prolongada en servicio de fin de semana."),
        ("CCP-2026-0019", "1088345678", 3_200_000, "800251440-6", "Enfermedad General", "A09", 30, 5, 0, 5, "Pagada", 0, 22.0, "Bajo", 44.0, "RAD-SAN-93410", "Gastroenteritis infecciosa — restricción sanitaria temporal en cocina."),
        ("CCP-2026-0020", "1088456789", 2_400_000, "900156264-2", "Enfermedad General", "M75.1", 18, 10, 0, 10, "Cobrada", 1, 58.5, "Medio", 66.0, "RAD-NEPS-96102", "Lesión de hombro derecho por manejo de vajilla en eventos masivos."),
        ("CCP-2026-0021", "1088678901", 1_750_000, "860002183-9", "Accidente de Trabajo/ARL", "T23.2", 12, 14, 0, 14, "Cobrada", 0, 17.5, "Bajo", 53.0, "RAD-ARLS-98114", "Quemadura térmica con vapor de horno combinador en Cocina Caliente."),
        ("CCP-2026-0022", "1088567890", 2_050_000, "817000248-3", "Enfermedad General", "M54.5", 6, 12, 1, 27, "Transcrita", 1, 69.0, "Alto", 72.0, None, "Sobrecarga lumbar en reposición de barriles y cajas de bebidas en Hoyo 19."),
    ]

    for (num, ced, ibc, nit, cont, cie10, atras, dur, pror, acum, est, extemp, riesgo, nivel, prio, rad, obs) in historicos:
        f_ini = hoy - timedelta(days=atras)
        f_fin = f_ini + timedelta(days=dur - 1)
        prev_d = max(0, acum - dur) if pror else 0
        liq = LiquidadorIBCService.calcular(ibc, cont, dur, prev_d)
        f_rad = (f_ini + timedelta(days=3)).isoformat() if rad else None
        alerta_txt = (
            "Riesgo elevado por tasa histórica de glosa y/o reporte extemporáneo."
            if nivel == "Alto"
            else ("Seguimiento recomendado de vigencia y cartera." if nivel == "Medio" else "Documentación y plazos consistentes.")
        )
        causal = "Glosa administrativa por inconsistencia en formato de radicación." if est == "Rechazada" else None
        cur_h = conn.execute(
            """
            INSERT INTO incapacidades (
                numero_caso, cedula_colaborador, nit_entidad, tipo_contingencia, codigo_cie10,
                fecha_expedicion, fecha_inicio, fecha_fin, dias_totales, es_prorroga, dias_acumulados,
                ibc_base, valor_liquidado, valor_empleador, valor_entidad, estado_actual,
                reporte_extemporaneo, numero_radicado, fecha_radicacion,
                puntaje_riesgo_ia, nivel_riesgo_ia, prioridad_cobro_ia, alertas_ia,
                causal_rechazo, rechazo_subsanable, cobros_persuasivos, observaciones, creado_por
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 4)
            """,
            (
                num, ced, nit, cont, cie10, f_ini.isoformat(), f_ini.isoformat(), f_fin.isoformat(),
                dur, pror, acum, ibc, liq.valor_total, liq.valor_empleador, liq.valor_entidad,
                est, extemp, rad, f_rad, riesgo, nivel, prio, alerta_txt,
                causal, 1 if est == "Rechazada" else None, 1 if est == "Rechazada" else 0, obs,
            ),
        )
        if est == "Pagada" and liq.valor_entidad > 0:
            ent_name = conn.execute("SELECT nombre_eps_arl FROM entidades_salud WHERE nit_entidad = ?", (nit,)).fetchone()[0]
            conn.execute(
                """
                INSERT INTO conciliaciones_pagos (
                    id_incapacidad, cedula_colaborador, dias_consignados, valor_consignado,
                    fecha_pago, entidad_pagadora, estado_cartera, observaciones, registrado_por
                ) VALUES (?, ?, ?, ?, ?, ?, 'Conciliado', 'Cruce contable histórico conciliado', 5)
                """,
                (cur_h.lastrowid, ced, dur, liq.valor_entidad, (f_ini + timedelta(days=25)).isoformat(), ent_name),
            )

    registrar_auditoria(conn, "sistema@clubcampestrepereira.com", "Sistema", "SEED_INICIAL", "base_datos", "ALL", "Datos iniciales del Club Campestre de Pereira (A y B) cargados.")
