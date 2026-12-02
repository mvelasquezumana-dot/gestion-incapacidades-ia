from datetime import date, datetime, timedelta
from typing import List

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.controllers.common import base_context, require_roles, set_flash, templates
from app.models.EntidadSalud import EntidadSalud
from app.models.Incapacidad import CONTINGENCIAS, EstadoIncapacidad
from app.models.SoporteDocumental import EstadoDocumento, soportes_obligatorios_rn02
from app.services.AnalizadorIA import AnalizadorIA
from app.services.CustodiaDocumentalService import CustodiaDocumentalService
from app.services.LiquidadorIBCService import LiquidadorIBCService
from app.services.NotificacionService import NotificacionService
from database.db import get_connection, registrar_auditoria


router = APIRouter()
custodia = CustodiaDocumentalService()
analizador_ia = AnalizadorIA()


@router.get("/reportar")
def formulario_reporte(request: Request):
    """CU-02: Formulario web para reportar incapacidad o licencia."""
    user, redir = require_roles(request, ["Colaborador", "Recepcionista", "Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        entidades = conn.execute("SELECT * FROM entidades_salud ORDER BY nombre_eps_arl").fetchall()
        colaboradores = conn.execute("SELECT cedula, nombre_completo, salario_ibc FROM usuarios_roles WHERE estado_cuenta = 'Activo' ORDER BY nombre_completo").fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "reportar")
    ctx.update({
        "entidades": entidades,
        "colaboradores": colaboradores,
        "contingencias": CONTINGENCIAS,
        "hoy": date.today().isoformat(),
    })
    return templates.TemplateResponse(request, "colaborador_recepcion/reporte_incapacidad.html", ctx)


@router.post("/reportar")
async def radicar_reporte(
    request: Request,
    cedula_colaborador: str = Form(...),
    nit_entidad: str = Form(...),
    tipo_contingencia: str = Form(...),
    codigo_cie10: str = Form(...),
    fecha_expedicion: str = Form(...),
    fecha_inicio: str = Form(...),
    dias_totales: int = Form(...),
    es_prorroga: int = Form(0),
    observaciones: str = Form(""),
    certificado: UploadFile | None = File(None),
    epicrisis: UploadFile | None = File(None),
    furips: UploadFile | None = File(None),
    registro_civil: UploadFile | None = File(None),
):
    """CU-02: Registra incapacidad en estado 'Transcrita' y cifra soportes en AES-256."""
    user, redir = require_roles(request, ["Colaborador", "Recepcionista", "Auxiliar Admin. de Personal"])
    if redir:
        return redir

    # Si es Colaborador, solo puede reportar a su propia cédula
    if user["rol"] == "Colaborador":
        cedula_colaborador = user["cedula"]

    if dias_totales <= 0 or dias_totales > 180:
        set_flash(request, "error", "Los días de duración deben estar entre 1 y 180.")
        return RedirectResponse(url="/reportar", status_code=303)

    conn = get_connection()
    try:
        colab = conn.execute("SELECT * FROM usuarios_roles WHERE cedula = ?", (cedula_colaborador,)).fetchone()
        ent = conn.execute("SELECT * FROM entidades_salud WHERE nit_entidad = ?", (nit_entidad,)).fetchone()
        if not colab or not ent:
            set_flash(request, "error", "Colaborador o entidad EPS/ARL no encontrados.")
            return RedirectResponse(url="/reportar", status_code=303)

        # Validar archivos cargados antes de insertar
        archivos_a_guardar: list[tuple[str, str, bytes]] = []
        pares = [
            ("Certificado Médico", certificado),
            ("Epicrisis / Historia Clínica", epicrisis),
            ("FURIPS", furips),
            ("Registro Civil / Nacido Vivo", registro_civil),
        ]
        for tipo_doc, up in pares:
            if up and up.filename:
                contenido = await up.read()
                ok, msg = custodia.validar_archivo(up.filename, contenido)
                if not ok:
                    set_flash(request, "error", f"{tipo_doc}: {msg}")
                    return RedirectResponse(url="/reportar", status_code=303)
                archivos_a_guardar.append((tipo_doc, up.filename, contenido))

        # Calcular fecha_fin y días acumulados de prórroga
        f_ini = datetime.strptime(fecha_inicio, "%Y-%m-%d").date()
        f_fin = f_ini + timedelta(days=dias_totales - 1)

        dias_previos = 0
        if es_prorroga:
            prev = conn.execute(
                """
                SELECT COALESCE(MAX(dias_acumulados), 0) AS acum
                FROM incapacidades
                WHERE cedula_colaborador = ? AND estado_actual IN ('Transcrita', 'Cobrada')
                """,
                (cedula_colaborador,),
            ).fetchone()
            dias_previos = int(prev["acum"] or 0)
        dias_acumulados = dias_previos + dias_totales

        # RN-01: verificar si supera 2 días hábiles desde expedición
        extemp = NotificacionService.es_reporte_extemporaneo(fecha_expedicion)

        # Liquidación estimada preliminar IBC (RN-05)
        liq = LiquidadorIBCService.calcular(float(colab["salario_ibc"]), tipo_contingencia, dias_totales, dias_previos)

        # Evaluación preventiva inicial con IA (CU-12)
        obligatorios = soportes_obligatorios_rn02(tipo_contingencia, dias_totales)
        tipos_cargados = {t for t, _, _ in archivos_a_guardar}
        faltantes = len([req for req in obligatorios if req not in tipos_cargados])
        ent_obj = EntidadSalud(
            ent["nit_entidad"], ent["nombre_eps_arl"], ent["tipo_entidad"],
            int(ent["plazo_maximo_dias"]), ent["canal_radicacion"], float(ent["tasa_glosa_historica"])
        )
        _, dias_rest = ent_obj.verificar_vigencia_plazo(fecha_expedicion)
        res_ia = analizador_ia.calcular_probabilidad_rechazo(
            tipo_contingencia=tipo_contingencia,
            dias_totales=dias_totales,
            soportes_faltantes=faltantes,
            dias_restantes_vigencia=dias_rest,
            tasa_glosa_eps=float(ent["tasa_glosa_historica"]),
            reporte_extemporaneo=extemp,
            valor_liquidado=liq.valor_entidad,
        )

        # Generar número de caso único (Club Campestre de Pereira)
        seq = conn.execute("SELECT COALESCE(MAX(id_incapacidad), 0) + 1 FROM incapacidades").fetchone()[0]
        numero_caso = f"CCP-{date.today().year}-{seq:04d}"

        cur = conn.execute(
            """
            INSERT INTO incapacidades (
                numero_caso, cedula_colaborador, nit_entidad, tipo_contingencia, codigo_cie10,
                fecha_expedicion, fecha_inicio, fecha_fin, dias_totales, es_prorroga, dias_acumulados,
                ibc_base, valor_liquidado, valor_empleador, valor_entidad, estado_actual,
                reporte_extemporaneo, puntaje_riesgo_ia, nivel_riesgo_ia, prioridad_cobro_ia,
                alertas_ia, observaciones, creado_por
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                numero_caso, cedula_colaborador, nit_entidad, tipo_contingencia, codigo_cie10.strip().upper(),
                fecha_expedicion, fecha_inicio, f_fin.isoformat(), dias_totales, es_prorroga, dias_acumulados,
                float(colab["salario_ibc"]), liq.valor_total, liq.valor_empleador, liq.valor_entidad,
                EstadoIncapacidad.TRANSCRITA.value, 1 if extemp else 0,
                res_ia.puntaje_riesgo, res_ia.nivel_riesgo, res_ia.prioridad_cobro,
                " | ".join(res_ia.alertas), observaciones.strip(), user["id_usuario"],
            ),
        )
        id_inc = cur.lastrowid

        # Guardar soportes cifrados AES-256 en estado 'Recibido Digitalmente'
        for tipo_doc, fname, contenido in archivos_a_guardar:
            ruta = custodia.guardar_cifrado(numero_caso, tipo_doc, fname, contenido)
            conn.execute(
                """
                INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento)
                VALUES (?, ?, ?, ?, ?)
                """,
                (id_inc, tipo_doc, fname, ruta, EstadoDocumento.RECIBIDO_DIGITALMENTE.value),
            )

        # RN-08: evaluar umbrales 90/120/150/180 días
        cod_alerta, msg_alerta = NotificacionService.evaluar_umbral_rn08(dias_acumulados)
        if cod_alerta:
            conn.execute(
                "INSERT INTO notificaciones (destinatario_rol, id_incapacidad, tipo_alerta, mensaje) VALUES (?, ?, ?, ?)",
                ("Auxiliar Admin. de Personal", id_inc, cod_alerta, f"[{numero_caso}] {msg_alerta}"),
            )

        registrar_auditoria(conn, user["correo"], user["rol"], "REPORTAR_INCAPACIDAD", "incapacidades", id_inc, f"Caso {numero_caso}, extemp={extemp}")
        conn.commit()

        aviso = " (Etiquetado como Reporte Extemporáneo: superó los 2 días hábiles desde la expedición)." if extemp else "."
        set_flash(request, "success", f"Caso {numero_caso} radicado en estado 'Transcrita' con {len(archivos_a_guardar)} soporte(s) cifrado(s){aviso}")
    finally:
        conn.close()
    return RedirectResponse(url="/mis-incapacidades", status_code=303)


@router.get("/mis-incapacidades")
def consultar_historial(
    request: Request,
    estado: str = "",
    cedula: str = "",
    entidad: str = "",
):
    """Consultar estado e historial con filtro estricto de privacidad por rol."""
    user, redir = require_roles(
        request,
        [
            "Colaborador",
            "Recepcionista",
            "Auxiliar Admin. de Personal",
            "Contabilidad / Tesorería",
            "SG-SST",
            "Cartera / Jurídica",
        ],
    )
    if redir:
        return redir

    conn = get_connection()
    try:
        query = """
            SELECT i.*, u.nombre_completo, e.nombre_eps_arl
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE 1=1
        """
        params: List = []
        if user["rol"] == "Colaborador":
            query += " AND i.cedula_colaborador = ?"
            params.append(user["cedula"])
        elif cedula.strip():
            query += " AND i.cedula_colaborador LIKE ?"
            params.append(f"%{cedula.strip()}%")

        if estado.strip():
            query += " AND i.estado_actual = ?"
            params.append(estado.strip())
        if entidad.strip():
            query += " AND i.nit_entidad = ?"
            params.append(entidad.strip())

        query += " ORDER BY i.id_incapacidad DESC"
        incapacidades = conn.execute(query, params).fetchall()

        # Cargar soportes por incapacidad
        soportes_map: dict[int, list] = {}
        for inc in incapacidades:
            sops = conn.execute(
                "SELECT * FROM soportes_documentales WHERE id_incapacidad = ? ORDER BY id_soporte",
                (inc["id_incapacidad"],),
            ).fetchall()
            soportes_map[inc["id_incapacidad"]] = sops

        notifs = conn.execute(
            """
            SELECT * FROM notificaciones
            WHERE destinatario_cedula = ? OR destinatario_rol = ?
            ORDER BY id_notificacion DESC LIMIT 10
            """,
            (user["cedula"], user["rol"]),
        ).fetchall()
        entidades = conn.execute("SELECT nit_entidad, nombre_eps_arl FROM entidades_salud ORDER BY nombre_eps_arl").fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "consulta")
    ctx.update({
        "incapacidades": incapacidades,
        "soportes_map": soportes_map,
        "notificaciones": notifs,
        "entidades": entidades,
        "filtro_estado": estado,
        "filtro_cedula": cedula,
        "filtro_entidad": entidad,
    })
    return templates.TemplateResponse(request, "colaborador_recepcion/consulta_subsanacion.html", ctx)


@router.post("/subsanar/{id_incapacidad}")
async def subsanar_soportes(
    request: Request,
    id_incapacidad: int,
    tipo_documento: str = Form(...),
    archivo: UploadFile = File(...),
):
    """CU-02 Flujo Alterno 3: Carga soportes faltantes y pasa a 'En Verificación Documental'."""
    user, redir = require_roles(request, ["Colaborador", "Recepcionista", "Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        inc = conn.execute("SELECT * FROM incapacidades WHERE id_incapacidad = ?", (id_incapacidad,)).fetchone()
        if not inc:
            set_flash(request, "error", "Expediente no encontrado.")
            return RedirectResponse(url="/mis-incapacidades", status_code=303)
        if user["rol"] == "Colaborador" and inc["cedula_colaborador"] != user["cedula"]:
            set_flash(request, "error", "Autorización denegada: no puedes modificar expedientes de otro colaborador.")
            return RedirectResponse(url="/mis-incapacidades", status_code=303)

        contenido = await archivo.read()
        ok, msg = custodia.validar_archivo(archivo.filename or "", contenido)
        if not ok:
            set_flash(request, "error", msg)
            return RedirectResponse(url="/mis-incapacidades", status_code=303)

        ruta = custodia.guardar_cifrado(inc["numero_caso"], tipo_documento, archivo.filename or "subsanacion.pdf", contenido)
        conn.execute(
            """
            INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento)
            VALUES (?, ?, ?, ?, ?)
            """,
            (id_incapacidad, tipo_documento, archivo.filename, ruta, EstadoDocumento.EN_VERIFICACION.value),
        )
        # Actualizar soportes incompletos existentes a En Verificación Documental
        conn.execute(
            "UPDATE soportes_documentales SET estado_documento = ? WHERE id_incapacidad = ? AND estado_documento = ?",
            (EstadoDocumento.EN_VERIFICACION.value, id_incapacidad, EstadoDocumento.INCOMPLETO.value),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "SUBSANAR_SOPORTE", "soportes_documentales", id_incapacidad, f"Adjuntado: {tipo_documento}")
        conn.commit()
        set_flash(request, "success", f"Soporte '{tipo_documento}' cargado y enviado nuevamente a verificación documental.")
    finally:
        conn.close()
    return RedirectResponse(url="/mis-incapacidades", status_code=303)
