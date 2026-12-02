from datetime import date

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.controllers.common import base_context, require_roles, set_flash, templates
from app.models.EntidadSalud import EntidadSalud
from app.models.Incapacidad import EstadoIncapacidad
from app.models.SoporteDocumental import EstadoDocumento, soportes_obligatorios_rn02
from app.services.AnalizadorIA import AnalizadorIA
from app.services.CustodiaDocumentalService import CustodiaDocumentalService
from app.services.LiquidadorIBCService import LiquidadorIBCService
from app.services.NotificacionService import NotificacionService
from database.db import get_connection, registrar_auditoria


router = APIRouter()
analizador_ia = AnalizadorIA()
custodia = CustodiaDocumentalService()


@router.get("/gestion/verificacion")
def bandeja_verificacion(request: Request):
    """CU-04 y CU-11: Bandeja de verificación documental con evaluación IA (CU-12)."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT i.*, u.nombre_completo, e.nombre_eps_arl, e.plazo_maximo_dias, e.tasa_glosa_historica
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE i.estado_actual = 'Transcrita'
            ORDER BY i.id_incapacidad DESC
            """
        ).fetchall()

        expedientes = []
        for r in rows:
            sops = conn.execute(
                "SELECT * FROM soportes_documentales WHERE id_incapacidad = ?", (r["id_incapacidad"],)
            ).fetchall()
            obligatorios = soportes_obligatorios_rn02(r["tipo_contingencia"], int(r["dias_totales"]))
            cargados = {s["tipo_documento"] for s in sops}
            faltantes = [o for o in obligatorios if o not in cargados]

            ent_obj = EntidadSalud(r["nit_entidad"], r["nombre_eps_arl"], "EPS", int(r["plazo_maximo_dias"]), "", float(r["tasa_glosa_historica"]))
            en_plazo, dias_restantes = ent_obj.verificar_vigencia_plazo(r["fecha_expedicion"])

            res_ia = analizador_ia.calcular_probabilidad_rechazo(
                tipo_contingencia=r["tipo_contingencia"],
                dias_totales=int(r["dias_totales"]),
                soportes_faltantes=len(faltantes),
                dias_restantes_vigencia=dias_restantes,
                tasa_glosa_eps=float(r["tasa_glosa_historica"]),
                reporte_extemporaneo=bool(r["reporte_extemporaneo"]),
                valor_liquidado=float(r["valor_entidad"]),
            )
            validado = len(sops) > 0 and all(s["estado_documento"] == EstadoDocumento.VALIDADO.value for s in sops)
            expedientes.append({
                "inc": r,
                "soportes": sops,
                "obligatorios": obligatorios,
                "faltantes": faltantes,
                "en_plazo": en_plazo,
                "dias_restantes": dias_restantes,
                "ia": res_ia,
                "ya_validado": validado,
            })
    finally:
        conn.close()

    ctx = base_context(request, user, "verificacion")
    ctx.update({"expedientes": expedientes})
    return templates.TemplateResponse(request, "gestion_humana/verificacion_soportes.html", ctx)


@router.post("/gestion/verificacion/{id_incapacidad}/aprobar")
def aprobar_verificacion(request: Request, id_incapacidad: int):
    """CU-04: Aprueba soportes ('Validado'), valida plazo legal RN-04 y actualiza puntaje IA."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        inc = conn.execute(
            """
            SELECT i.*, e.plazo_maximo_dias, e.tasa_glosa_historica, e.nombre_eps_arl
            FROM incapacidades i
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE i.id_incapacidad = ?
            """,
            (id_incapacidad,),
        ).fetchone()
        if not inc:
            set_flash(request, "error", "Expediente no encontrado.")
            return RedirectResponse(url="/gestion/verificacion", status_code=303)

        ent_obj = EntidadSalud(inc["nit_entidad"], inc["nombre_eps_arl"], "EPS", int(inc["plazo_maximo_dias"]), "", float(inc["tasa_glosa_historica"]))
        en_plazo, dias_restantes = ent_obj.verificar_vigencia_plazo(inc["fecha_expedicion"])

        if not en_plazo:
            conn.execute("UPDATE incapacidades SET perdida_vigencia = 1 WHERE id_incapacidad = ?", (id_incapacidad,))
            conn.execute(
                "INSERT INTO notificaciones (destinatario_rol, id_incapacidad, tipo_alerta, mensaje) VALUES (?, ?, 'PERDIDA_VIGENCIA', ?)",
                ("Auxiliar Admin. de Personal", id_incapacidad, f"[{inc['numero_caso']}] Pérdida de vigencia ante {inc['nombre_eps_arl']} (RN-04). Radicación bloqueada."),
            )
            registrar_auditoria(conn, user["correo"], user["rol"], "PERDIDA_VIGENCIA", "incapacidades", id_incapacidad, "Bloqueado por plazo vencido RN-04")
            conn.commit()
            set_flash(request, "error", f"Alerta de Pérdida de Vigencia (RN-04): el caso {inc['numero_caso']} superó el plazo legal ante {inc['nombre_eps_arl']}.")
            return RedirectResponse(url="/gestion/verificacion", status_code=303)

        # Recalcular IA y liquidación IBC
        res_ia = analizador_ia.calcular_probabilidad_rechazo(
            tipo_contingencia=inc["tipo_contingencia"],
            dias_totales=int(inc["dias_totales"]),
            soportes_faltantes=0,
            dias_restantes_vigencia=dias_restantes,
            tasa_glosa_eps=float(inc["tasa_glosa_historica"]),
            reporte_extemporaneo=bool(inc["reporte_extemporaneo"]),
            valor_liquidado=float(inc["valor_entidad"]),
        )
        conn.execute(
            """
            UPDATE incapacidades
            SET puntaje_riesgo_ia = ?, nivel_riesgo_ia = ?, prioridad_cobro_ia = ?, alertas_ia = ?
            WHERE id_incapacidad = ?
            """,
            (res_ia.puntaje_riesgo, res_ia.nivel_riesgo, res_ia.prioridad_cobro, " | ".join(res_ia.alertas), id_incapacidad),
        )
        conn.execute(
            "UPDATE soportes_documentales SET estado_documento = ? WHERE id_incapacidad = ?",
            (EstadoDocumento.VALIDADO.value, id_incapacidad),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "VALIDAR_SOPORTES", "incapacidades", id_incapacidad, f"Riesgo IA: {res_ia.puntaje_riesgo} ({res_ia.nivel_riesgo})")
        conn.commit()
        set_flash(request, "success", f"Caso {inc['numero_caso']} validado. Listo para liquidar IBC y radicar ante {inc['nombre_eps_arl']}.")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/radicacion", status_code=303)


@router.post("/gestion/verificacion/{id_incapacidad}/faltantes")
def notificar_faltantes(request: Request, id_incapacidad: int, motivo: str = Form(...)):
    """CU-11: Notificar faltantes activando plazo de 3 días hábiles (RN-03)."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        inc = conn.execute("SELECT * FROM incapacidades WHERE id_incapacidad = ?", (id_incapacidad,)).fetchone()
        if not inc:
            set_flash(request, "error", "Expediente no encontrado.")
            return RedirectResponse(url="/gestion/verificacion", status_code=303)

        fecha_limite = NotificacionService.fecha_limite_subsanacion_rn03()
        conn.execute(
            """
            UPDATE soportes_documentales
            SET estado_documento = ?, fecha_limite_subsanacion = ?, observacion_validacion = ?
            WHERE id_incapacidad = ?
            """,
            (EstadoDocumento.INCOMPLETO.value, fecha_limite, motivo.strip(), id_incapacidad),
        )
        conn.execute(
            """
            INSERT INTO notificaciones (destinatario_cedula, id_incapacidad, tipo_alerta, mensaje, fecha_limite)
            VALUES (?, ?, 'FALTANTES_3D', ?, ?)
            """,
            (
                inc["cedula_colaborador"],
                id_incapacidad,
                f"[{inc['numero_caso']}] Soportes incompletos: {motivo.strip()}. Plazo máximo de subsanación (3 días hábiles): {fecha_limite}.",
                fecha_limite,
            ),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "NOTIFICAR_FALTANTES_3D", "incapacidades", id_incapacidad, f"Límite: {fecha_limite} | {motivo}")
        conn.commit()
        set_flash(request, "warning", f"Se notificó al colaborador del caso {inc['numero_caso']}. Plazo de 3 días hábiles hasta {fecha_limite}.")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/verificacion", status_code=303)


@router.get("/gestion/radicacion")
def panel_radicacion_cobro(request: Request):
    """CU-05 y CU-06: Liquidar IBC, radicar ante EPS/ARL y gestionar rechazos/cobros persuasivos."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        # Expedientes validados listos para radicar (CU-05)
        para_radicar = conn.execute(
            """
            SELECT DISTINCT i.*, u.nombre_completo, e.nombre_eps_arl, e.canal_radicacion
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            JOIN soportes_documentales s ON s.id_incapacidad = i.id_incapacidad
            WHERE i.estado_actual = 'Transcrita' AND i.perdida_vigencia = 0
              AND s.estado_documento = ?
            ORDER BY i.prioridad_cobro_ia DESC
            """,
            (EstadoDocumento.VALIDADO.value,),
        ).fetchall()

        # Cartera activa: Cobrada y Rechazada (CU-06)
        cartera = conn.execute(
            """
            SELECT i.*, u.nombre_completo, e.nombre_eps_arl
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE i.estado_actual IN ('Cobrada', 'Rechazada')
            ORDER BY i.prioridad_cobro_ia DESC, i.id_incapacidad DESC
            """
        ).fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "radicacion")
    ctx.update({"para_radicar": para_radicar, "cartera": cartera, "hoy": date.today().isoformat()})
    return templates.TemplateResponse(request, "gestion_humana/radicacion_cobro_eps.html", ctx)


@router.post("/gestion/radicar/{id_incapacidad}")
async def registrar_radicacion(
    request: Request,
    id_incapacidad: int,
    numero_radicado: str = Form(...),
    fecha_radicacion: str = Form(...),
    comprobante: UploadFile | None = File(None),
):
    """CU-05: Liquida IBC definitivamente (RN-05), guarda radicado y pasa a 'Cobrada'."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        inc = conn.execute("SELECT * FROM incapacidades WHERE id_incapacidad = ?", (id_incapacidad,)).fetchone()
        if not inc or inc["perdida_vigencia"]:
            set_flash(request, "error", "El expediente no es elegible para radicación.")
            return RedirectResponse(url="/gestion/radicacion", status_code=303)

        dias_previos = max(0, int(inc["dias_acumulados"]) - int(inc["dias_totales"]))
        liq = LiquidadorIBCService.calcular(float(inc["ibc_base"]), inc["tipo_contingencia"], int(inc["dias_totales"]), dias_previos)

        if comprobante and comprobante.filename:
            contenido = await comprobante.read()
            ok, msg = custodia.validar_archivo(comprobante.filename, contenido)
            if ok:
                ruta = custodia.guardar_cifrado(inc["numero_caso"], "Comprobante Radicación", comprobante.filename, contenido)
                conn.execute(
                    """
                    INSERT INTO soportes_documentales (id_incapacidad, tipo_documento, nombre_original, ruta_cifrada, estado_documento)
                    VALUES (?, 'Comprobante Radicación', ?, ?, ?)
                    """,
                    (id_incapacidad, comprobante.filename, ruta, EstadoDocumento.RADICADO_ENTIDAD.value),
                )

        conn.execute(
            """
            UPDATE incapacidades
            SET estado_actual = ?, numero_radicado = ?, fecha_radicacion = ?,
                valor_liquidado = ?, valor_empleador = ?, valor_entidad = ?
            WHERE id_incapacidad = ?
            """,
            (
                EstadoIncapacidad.COBRADA.value, numero_radicado.strip(), fecha_radicacion,
                liq.valor_total, liq.valor_empleador, liq.valor_entidad, id_incapacidad,
            ),
        )
        conn.execute(
            "UPDATE soportes_documentales SET estado_documento = ? WHERE id_incapacidad = ?",
            (EstadoDocumento.RADICADO_ENTIDAD.value, id_incapacidad),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "RADICAR_Y_LIQUIDAR", "incapacidades", id_incapacidad, f"Radicado {numero_radicado} | Entidad: ${liq.valor_entidad:,.0f}")
        conn.commit()
        set_flash(request, "success", f"Caso {inc['numero_caso']} liquidado (${liq.valor_entidad:,.0f} a recobrar) y radicado como 'Cobrada' (# {numero_radicado}).")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/radicacion", status_code=303)


@router.post("/gestion/seguimiento/{id_incapacidad}/rechazo")
def registrar_rechazo(
    request: Request,
    id_incapacidad: int,
    causal_rechazo: str = Form(...),
    subsanable: int = Form(1),
):
    """CU-06: Registra glosa/rechazo de EPS/ARL pasando el expediente a 'Rechazada'."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir
    conn = get_connection()
    try:
        conn.execute(
            """
            UPDATE incapacidades
            SET estado_actual = ?, causal_rechazo = ?, rechazo_subsanable = ?
            WHERE id_incapacidad = ?
            """,
            (EstadoIncapacidad.RECHAZADA.value, causal_rechazo.strip(), subsanable, id_incapacidad),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "REGISTRAR_RECHAZO", "incapacidades", id_incapacidad, f"Subsanable={bool(subsanable)} | {causal_rechazo}")
        conn.commit()
        set_flash(request, "warning", "Rechazo/glosa registrado. El expediente pasó a estado 'Rechazada'.")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/radicacion", status_code=303)


@router.post("/gestion/seguimiento/{id_incapacidad}/subsanar-reradicar")
def subsanar_y_reradicar(request: Request, id_incapacidad: int, nuevo_radicado: str = Form(...)):
    """CU-06: Para rechazo subsanable, corrige y re-radica ('Rechazada' -> 'Cobrada')."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir
    conn = get_connection()
    try:
        conn.execute(
            """
            UPDATE incapacidades
            SET estado_actual = ?, numero_radicado = ?, fecha_radicacion = ?
            WHERE id_incapacidad = ?
            """,
            (EstadoIncapacidad.COBRADA.value, nuevo_radicado.strip(), date.today().isoformat(), id_incapacidad),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "RERADICAR_SUBSANABLE", "incapacidades", id_incapacidad, f"Nuevo radicado: {nuevo_radicado}")
        conn.commit()
        set_flash(request, "success", f"Expediente corregido y re-radicado (# {nuevo_radicado}) en estado 'Cobrada'.")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/radicacion", status_code=303)


@router.post("/gestion/seguimiento/{id_incapacidad}/persuasivo")
def registrar_cobro_persuasivo(request: Request, id_incapacidad: int):
    """CU-06 / RN-06: Registra hasta 2 cobros persuasivos antes de habilitar traslado jurídico."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir
    conn = get_connection()
    try:
        inc = conn.execute("SELECT cobros_persuasivos, numero_caso FROM incapacidades WHERE id_incapacidad = ?", (id_incapacidad,)).fetchone()
        if not inc:
            return RedirectResponse(url="/gestion/radicacion", status_code=303)
        actual = int(inc["cobros_persuasivos"])
        if actual >= 2:
            set_flash(request, "warning", "Ya se agotaron los 2 cobros persuasivos (RN-06). Debes trasladar el caso a Cartera / Jurídica.")
            return RedirectResponse(url="/gestion/radicacion", status_code=303)
        nuevo = actual + 1
        conn.execute("UPDATE incapacidades SET cobros_persuasivos = ? WHERE id_incapacidad = ?", (nuevo, id_incapacidad))
        registrar_auditoria(conn, user["correo"], user["rol"], "COBRO_PERSUASIVO", "incapacidades", id_incapacidad, f"Cobro persuasivo {nuevo}/2")
        conn.commit()
        msg = f"Cobro persuasivo {nuevo}/2 registrado para {inc['numero_caso']}."
        if nuevo == 2:
            msg += " Caso listo para traslado a Cartera / Jurídica (CU-09)."
        set_flash(request, "success", msg)
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/radicacion", status_code=303)


@router.post("/gestion/seguimiento/{id_incapacidad}/trasladar-juridica")
def trasladar_a_juridica(request: Request, id_incapacidad: int):
    """CU-06 / CU-09: Traslada expediente con 2 cobros persuasivos a Cartera / Jurídica."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir
    conn = get_connection()
    try:
        inc = conn.execute("SELECT cobros_persuasivos, numero_caso FROM incapacidades WHERE id_incapacidad = ?", (id_incapacidad,)).fetchone()
        if not inc or int(inc["cobros_persuasivos"]) < 2:
            set_flash(request, "error", "Según RN-06 debes registrar 2 cobros persuasivos antes de trasladar a Jurídica.")
            return RedirectResponse(url="/gestion/radicacion", status_code=303)
        conn.execute("UPDATE incapacidades SET en_cobro_juridico = 1, estado_actual = 'Rechazada' WHERE id_incapacidad = ?", (id_incapacidad,))
        conn.execute(
            "INSERT INTO notificaciones (destinatario_rol, id_incapacidad, tipo_alerta, mensaje) VALUES ('Cartera / Jurídica', ?, 'TRASLADO_JURIDICO', ?)",
            (id_incapacidad, f"[{inc['numero_caso']}] Expediente trasladado a Cartera / Jurídica tras agotar 2 cobros persuasivos."),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "TRASLADO_JURIDICO", "incapacidades", id_incapacidad, "Habilitado para Cartera / Jurídica")
        conn.commit()
        set_flash(request, "success", f"Caso {inc['numero_caso']} trasladado a Cartera / Jurídica (CU-09).")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/radicacion", status_code=303)


@router.get("/gestion/tablero-ia")
def tablero_alertas_ia(request: Request):
    """CU-12: Tablero de análisis predictivo de riesgo de rechazo y prioridad de cobro."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal", "Contabilidad / Tesorería", "Cartera / Jurídica"])
    if redir:
        return redir

    conn = get_connection()
    try:
        casos = conn.execute(
            """
            SELECT i.*, u.nombre_completo, e.nombre_eps_arl, e.tasa_glosa_historica
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE i.estado_actual != 'Pagada'
            ORDER BY i.prioridad_cobro_ia DESC, i.puntaje_riesgo_ia DESC
            """
        ).fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "tablero_ia")
    ctx.update({
        "casos": casos,
        "modelo_info": analizador_ia._model,
    })
    return templates.TemplateResponse(request, "gestion_humana/tablero_alertas_ia.html", ctx)


@router.get("/gestion/monitoreo-largas")
def monitoreo_incapacidades_largas(request: Request):
    """CU-08: Monitoreo de incapacidades prolongadas (>90/120/150/180 días)."""
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal", "SG-SST"])
    if redir:
        return redir

    conn = get_connection()
    try:
        casos = conn.execute(
            """
            SELECT i.*, u.nombre_completo, e.nombre_eps_arl
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE i.estado_actual IN ('Transcrita', 'Cobrada')
            ORDER BY i.dias_acumulados DESC
            """
        ).fetchall()
        evaluados = []
        for c in casos:
            cod, msg = NotificacionService.evaluar_umbral_rn08(int(c["dias_acumulados"]))
            evaluados.append({"inc": c, "umbral": cod, "alerta": msg})
    finally:
        conn.close()

    ctx = base_context(request, user, "monitoreo")
    ctx.update({"evaluados": evaluados})
    return templates.TemplateResponse(request, "gestion_humana/monitoreo_largas.html", ctx)


@router.post("/gestion/monitoreo-largas/{id_incapacidad}/rehabilitacion")
def registrar_concepto_rehabilitacion(request: Request, id_incapacidad: int):
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir
    conn = get_connection()
    try:
        conn.execute("UPDATE incapacidades SET concepto_rehabilitacion_solicitado = 1 WHERE id_incapacidad = ?", (id_incapacidad,))
        registrar_auditoria(conn, user["correo"], user["rol"], "SOLICITAR_CONCEPTO_REHAB", "incapacidades", id_incapacidad, "Hito día 120 gestionado ante EPS")
        conn.commit()
        set_flash(request, "success", "Solicitud de Concepto de Rehabilitación (día 120) registrada.")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/monitoreo-largas", status_code=303)


@router.post("/gestion/monitoreo-largas/{id_incapacidad}/traslado-afp")
def registrar_traslado_afp(request: Request, id_incapacidad: int):
    user, redir = require_roles(request, ["Auxiliar Admin. de Personal"])
    if redir:
        return redir
    conn = get_connection()
    try:
        conn.execute("UPDATE incapacidades SET trasladado_afp = 1 WHERE id_incapacidad = ?", (id_incapacidad,))
        registrar_auditoria(conn, user["correo"], user["rol"], "TRASLADO_AFP", "incapacidades", id_incapacidad, "Traslado económico a AFP >180 días")
        conn.commit()
        set_flash(request, "success", "Traslado económico del expediente a AFP (>180 días) documentado.")
    finally:
        conn.close()
    return RedirectResponse(url="/gestion/monitoreo-largas", status_code=303)
