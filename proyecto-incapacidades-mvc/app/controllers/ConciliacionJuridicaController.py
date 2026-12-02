import csv
import io
import zipfile
from datetime import date

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, StreamingResponse

from app.controllers.common import base_context, require_roles, set_flash, templates
from app.models.Incapacidad import EstadoIncapacidad
from app.models.SoporteDocumental import EstadoDocumento
from app.services.AnaliticaEstadisticaService import AnaliticaEstadisticaService
from app.services.CustodiaDocumentalService import CustodiaDocumentalService
from app.services.NotificacionService import NotificacionService
from database.db import get_connection, registrar_auditoria


router = APIRouter()
custodia = CustodiaDocumentalService()


def _ejecutar_depuracion_rn10(conn, id_incapacidad: int, numero_caso: str, usuario_correo: str) -> tuple[int, int]:
    """RN-10: Archiva certificados en Gestión Documental y destruye Epicrisis / Historia Clínica."""
    soportes = conn.execute(
        "SELECT * FROM soportes_documentales WHERE id_incapacidad = ?", (id_incapacidad,)
    ).fetchall()
    archivados = 0
    purgados = 0
    for s in soportes:
        tipo_low = s["tipo_documento"].lower()
        if "epicrisis" in tipo_low or "historia" in tipo_low:
            acta_path = custodia.purgar_historia_clinica(
                s["ruta_cifrada"], numero_caso, int(s["id_soporte"]), usuario_correo
            )
            conn.execute(
                """
                UPDATE soportes_documentales
                SET estado_documento = ?, acta_destruccion = ?
                WHERE id_soporte = ?
                """,
                (EstadoDocumento.DESTRUIDO.value, acta_path, s["id_soporte"]),
            )
            purgados += 1
        else:
            nueva_ruta = custodia.archivar_certificado(s["ruta_cifrada"])
            conn.execute(
                """
                UPDATE soportes_documentales
                SET estado_documento = ?, ruta_cifrada = ?
                WHERE id_soporte = ?
                """,
                (EstadoDocumento.ARCHIVADO.value, nueva_ruta, s["id_soporte"]),
            )
            archivados += 1
    return archivados, purgados


@router.get("/contabilidad/conciliacion")
def panel_conciliacion(request: Request):
    """CU-07: Conciliación contable mensual de pagos EPS/ARL y purga RN-10."""
    user, redir = require_roles(request, ["Contabilidad / Tesorería", "Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        cobradas = conn.execute(
            """
            SELECT i.*, u.nombre_completo, e.nombre_eps_arl
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE i.estado_actual = 'Cobrada'
            ORDER BY i.id_incapacidad DESC
            """
        ).fetchall()
        conciliaciones = conn.execute(
            """
            SELECT c.*, i.numero_caso
            FROM conciliaciones_pagos c
            LEFT JOIN incapacidades i ON i.id_incapacidad = c.id_incapacidad
            ORDER BY c.id_conciliacion DESC LIMIT 30
            """
        ).fetchall()
        actas_purga = conn.execute(
            """
            SELECT s.id_soporte, s.tipo_documento, s.acta_destruccion, i.numero_caso
            FROM soportes_documentales s
            JOIN incapacidades i ON i.id_incapacidad = s.id_incapacidad
            WHERE s.estado_documento = ?
            ORDER BY s.id_soporte DESC LIMIT 15
            """,
            (EstadoDocumento.DESTRUIDO.value,),
        ).fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "conciliacion")
    ctx.update({
        "cobradas": cobradas,
        "conciliaciones": conciliaciones,
        "actas_purga": actas_purga,
        "hoy": date.today().isoformat(),
    })
    return templates.TemplateResponse(request, "contabilidad_sgsst/conciliacion_pagos.html", ctx)


@router.post("/contabilidad/conciliacion")
def ejecutar_conciliacion(
    request: Request,
    cedula_colaborador: str = Form(...),
    dias_consignados: int = Form(...),
    valor_consignado: float = Form(...),
    fecha_pago: str = Form(...),
    entidad_pagadora: str = Form(...),
):
    """CU-07 / RN-07 / RN-10: Cruza pago contra 'Cobrada', pasa a 'Pagada' y purga Epicrisis."""
    user, redir = require_roles(request, ["Contabilidad / Tesorería", "Auxiliar Admin. de Personal"])
    if redir:
        return redir

    conn = get_connection()
    try:
        # Buscar coincidencia exacta por cédula, días y valor (tolerancia $500 por redondeo bancario)
        match = conn.execute(
            """
            SELECT * FROM incapacidades
            WHERE cedula_colaborador = ?
              AND estado_actual = 'Cobrada'
              AND dias_totales = ?
              AND ABS(valor_entidad - ?) <= 500
            ORDER BY id_incapacidad ASC LIMIT 1
            """,
            (cedula_colaborador.strip(), dias_consignados, valor_consignado),
        ).fetchone()

        if match:
            conn.execute(
                """
                INSERT INTO conciliaciones_pagos (
                    id_incapacidad, cedula_colaborador, dias_consignados, valor_consignado,
                    fecha_pago, entidad_pagadora, estado_cartera, observaciones, registrado_por
                ) VALUES (?, ?, ?, ?, ?, ?, 'Conciliado', 'Cruce contable exacto exitoso', ?)
                """,
                (match["id_incapacidad"], cedula_colaborador.strip(), dias_consignados, valor_consignado, fecha_pago, entidad_pagadora.strip(), user["id_usuario"]),
            )
            conn.execute(
                "UPDATE incapacidades SET estado_actual = ? WHERE id_incapacidad = ?",
                (EstadoIncapacidad.PAGADA.value, match["id_incapacidad"]),
            )
            archivados, purgados = _ejecutar_depuracion_rn10(conn, int(match["id_incapacidad"]), match["numero_caso"], user["correo"])
            registrar_auditoria(
                conn, user["correo"], user["rol"], "CONCILIAR_Y_PURGAR", "incapacidades", match["id_incapacidad"],
                f"Pago conciliado ${valor_consignado:,.0f} | Archivados={archivados}, Epicrisis destruidas={purgados}"
            )
            conn.commit()
            set_flash(
                request,
                "success",
                f"Pago conciliado con caso {match['numero_caso']} ('Pagada'). Depuración de privacidad ejecutada: {archivados} certificado(s) archivado(s) y {purgados} Epicrisis destruida(s) con acta digital.",
            )
        else:
            conn.execute(
                """
                INSERT INTO conciliaciones_pagos (
                    id_incapacidad, cedula_colaborador, dias_consignados, valor_consignado,
                    fecha_pago, entidad_pagadora, estado_cartera, observaciones, registrado_por
                ) VALUES (NULL, ?, ?, ?, ?, ?, 'Saldo no identificado', 'Requiere aclaración con asesor de la EPS', ?)
                """,
                (cedula_colaborador.strip(), dias_consignados, valor_consignado, fecha_pago, entidad_pagadora.strip(), user["id_usuario"]),
            )
            registrar_auditoria(conn, user["correo"], user["rol"], "SALDO_NO_IDENTIFICADO", "conciliaciones_pagos", "", f"Cédula {cedula_colaborador} | ${valor_consignado:,.0f}")
            conn.commit()
            set_flash(request, "warning", "Saldo no identificado: no coincide con ninguna incapacidad 'Cobrada'. Registrado para aclaración con la EPS.")
    finally:
        conn.close()
    return RedirectResponse(url="/contabilidad/conciliacion", status_code=303)


@router.get("/sgsst/reporte")
def reporte_mensual_sgsst(request: Request):
    """CU-07 / RN-09: Informe mensual estadístico de ausentismo para SG-SST."""
    user, redir = require_roles(request, ["SG-SST", "Auxiliar Admin. de Personal", "Contabilidad / Tesorería"])
    if redir:
        return redir

    hoy = date.today()
    fecha_limite_mes = NotificacionService.fecha_limite_sgsst_mes(hoy.year, hoy.month)

    conn = get_connection()
    try:
        resumen_general = conn.execute(
            """
            SELECT COUNT(*) AS total_casos,
                   COALESCE(SUM(dias_totales), 0) AS total_dias,
                   COALESCE(SUM(valor_entidad), 0) AS total_recobro,
                   SUM(CASE WHEN dias_acumulados >= 90 THEN 1 ELSE 0 END) AS casos_prolongados
            FROM incapacidades
            """
        ).fetchone()
        por_contingencia = conn.execute(
            """
            SELECT tipo_contingencia, COUNT(*) AS casos, SUM(dias_totales) AS dias, SUM(valor_entidad) AS valor
            FROM incapacidades
            GROUP BY tipo_contingencia ORDER BY dias DESC
            """
        ).fetchall()
        por_entidad = conn.execute(
            """
            SELECT e.nombre_eps_arl, COUNT(*) AS casos, SUM(i.dias_totales) AS dias,
                   SUM(CASE WHEN i.estado_actual = 'Pagada' THEN i.valor_entidad ELSE 0 END) AS pagado,
                   SUM(CASE WHEN i.estado_actual IN ('Cobrada', 'Rechazada') THEN i.valor_entidad ELSE 0 END) AS cartera_pendiente
            FROM incapacidades i
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            GROUP BY e.nombre_eps_arl ORDER BY casos DESC
            """
        ).fetchall()
        top_cie10 = conn.execute(
            """
            SELECT codigo_cie10, COUNT(*) AS casos, SUM(dias_totales) AS dias
            FROM incapacidades GROUP BY codigo_cie10 ORDER BY dias DESC LIMIT 10
            """
        ).fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "sgsst")
    ctx.update({
        "resumen": resumen_general,
        "por_contingencia": por_contingencia,
        "por_entidad": por_entidad,
        "top_cie10": top_cie10,
        "fecha_limite_sgsst": fecha_limite_mes,
    })
    return templates.TemplateResponse(request, "contabilidad_sgsst/reporte_ausentismo_sgsst.html", ctx)


@router.get("/sgsst/reporte/exportar-csv")
def exportar_csv_sgsst(request: Request):
    user, redir = require_roles(request, ["SG-SST", "Auxiliar Admin. de Personal", "Contabilidad / Tesorería"])
    if redir:
        return redir
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT i.numero_caso, i.cedula_colaborador, u.nombre_completo, u.area, e.nombre_eps_arl,
                   i.tipo_contingencia, i.codigo_cie10, i.fecha_inicio, i.fecha_fin, i.dias_totales,
                   i.dias_acumulados, i.valor_entidad, i.estado_actual
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            ORDER BY i.id_incapacidad DESC
            """
        ).fetchall()
    finally:
        conn.close()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["NumeroCaso", "Cedula", "Colaborador", "Area", "Entidad", "Contingencia", "CIE10", "Inicio", "Fin", "Dias", "Acumulados", "ValorRecobro", "Estado"])
    for r in rows:
        writer.writerow(list(r))
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=informe_sgsst_{date.today().isoformat()}.csv"},
    )


@router.get("/juridica/cartera")
def panel_cartera_juridica(request: Request):
    """CU-09: Gestión de cobro jurídico (Derecho de Petición / Acción de Tutela)."""
    user, redir = require_roles(request, ["Cartera / Jurídica", "Auxiliar Admin. de Personal"])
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
            WHERE i.en_cobro_juridico = 1
            ORDER BY i.prioridad_cobro_ia DESC
            """
        ).fetchall()
        actuaciones = conn.execute(
            """
            SELECT c.*, i.numero_caso
            FROM conciliaciones_pagos c
            JOIN incapacidades i ON i.id_incapacidad = c.id_incapacidad
            WHERE c.tipo_actuacion_juridica IS NOT NULL
            ORDER BY c.id_conciliacion DESC
            """
        ).fetchall()
    finally:
        conn.close()

    ctx = base_context(request, user, "juridica")
    ctx.update({"casos": casos, "actuaciones": actuaciones, "hoy": date.today().isoformat()})
    return templates.TemplateResponse(request, "cartera_juridica/cobro_persuasivo_juridico.html", ctx)


@router.post("/juridica/cartera/{id_incapacidad}/actuacion")
def registrar_actuacion_juridica(
    request: Request,
    id_incapacidad: int,
    tipo_actuacion: str = Form(...),
    numero_proceso: str = Form(...),
    observaciones: str = Form(""),
):
    """CU-09: Radica Derecho de Petición o Acción de Tutela."""
    user, redir = require_roles(request, ["Cartera / Jurídica"])
    if redir:
        return redir
    conn = get_connection()
    try:
        inc = conn.execute(
            """
            SELECT i.*, e.nombre_eps_arl FROM incapacidades i
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE i.id_incapacidad = ?
            """,
            (id_incapacidad,),
        ).fetchone()
        if not inc:
            return RedirectResponse(url="/juridica/cartera", status_code=303)
        conn.execute(
            """
            INSERT INTO conciliaciones_pagos (
                id_incapacidad, cedula_colaborador, dias_consignados, valor_consignado,
                fecha_pago, entidad_pagadora, estado_cartera, tipo_actuacion_juridica,
                numero_proceso_juridico, observaciones, registrado_por
            ) VALUES (?, ?, ?, ?, ?, ?, 'En Cobro Jurídico', ?, ?, ?, ?)
            """,
            (
                id_incapacidad, inc["cedula_colaborador"], inc["dias_totales"], inc["valor_entidad"],
                date.today().isoformat(), inc["nombre_eps_arl"], tipo_actuacion, numero_proceso.strip(),
                observaciones.strip(), user["id_usuario"],
            ),
        )
        registrar_auditoria(conn, user["correo"], user["rol"], "ACTUACION_JURIDICA", "incapacidades", id_incapacidad, f"{tipo_actuacion} #{numero_proceso}")
        conn.commit()
        set_flash(request, "success", f"{tipo_actuacion} (# {numero_proceso}) registrado para {inc['numero_caso']}.")
    finally:
        conn.close()
    return RedirectResponse(url="/juridica/cartera", status_code=303)


@router.post("/juridica/cartera/{id_incapacidad}/recaudo")
def registrar_recaudo_juridico(request: Request, id_incapacidad: int, valor_recaudado: float = Form(...)):
    """CU-09: Tras fallo favorable o acuerdo, pasa a 'Pagada' y ejecuta purga RN-10."""
    user, redir = require_roles(request, ["Cartera / Jurídica"])
    if redir:
        return redir
    conn = get_connection()
    try:
        inc = conn.execute(
            "SELECT i.*, e.nombre_eps_arl FROM incapacidades i JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad WHERE i.id_incapacidad = ?",
            (id_incapacidad,),
        ).fetchone()
        if not inc:
            return RedirectResponse(url="/juridica/cartera", status_code=303)

        conn.execute(
            "UPDATE incapacidades SET estado_actual = ?, en_cobro_juridico = 0 WHERE id_incapacidad = ?",
            (EstadoIncapacidad.PAGADA.value, id_incapacidad),
        )
        conn.execute(
            """
            INSERT INTO conciliaciones_pagos (
                id_incapacidad, cedula_colaborador, dias_consignados, valor_consignado,
                fecha_pago, entidad_pagadora, estado_cartera, tipo_actuacion_juridica, observaciones, registrado_por
            ) VALUES (?, ?, ?, ?, ?, ?, 'Conciliado', 'Fallo Favorable / Acuerdo', 'Cartera recuperada vía jurídica', ?)
            """,
            (id_incapacidad, inc["cedula_colaborador"], inc["dias_totales"], valor_recaudado, date.today().isoformat(), inc["nombre_eps_arl"], user["id_usuario"]),
        )
        archivados, purgados = _ejecutar_depuracion_rn10(conn, id_incapacidad, inc["numero_caso"], user["correo"])
        registrar_auditoria(conn, user["correo"], user["rol"], "RECAUDO_JURIDICO", "incapacidades", id_incapacidad, f"Recaudo ${valor_recaudado:,.0f} | Purgados={purgados}")
        conn.commit()
        set_flash(request, "success", f"Recaudo jurídico confirmado para {inc['numero_caso']} ('Pagada'). Depuración de privacidad ejecutada ({archivados} archivados, {purgados} purgados).")
    finally:
        conn.close()
    return RedirectResponse(url="/juridica/cartera", status_code=303)


@router.get("/juridica/cartera/{id_incapacidad}/paquete-zip")
def descargar_paquete_probatorio(request: Request, id_incapacidad: int):
    """CU-09 (Sugerencia): Genera archivo ZIP con resumen y soportes descifrados para anexar a Tutela."""
    user, redir = require_roles(request, ["Cartera / Jurídica", "Auxiliar Admin. de Personal"])
    if redir:
        return redir
    conn = get_connection()
    try:
        inc = conn.execute(
            "SELECT i.*, u.nombre_completo, e.nombre_eps_arl FROM incapacidades i JOIN usuarios_roles u ON u.cedula=i.cedula_colaborador JOIN entidades_salud e ON e.nit_entidad=i.nit_entidad WHERE i.id_incapacidad = ?",
            (id_incapacidad,),
        ).fetchone()
        sops = conn.execute("SELECT * FROM soportes_documentales WHERE id_incapacidad = ?", (id_incapacidad,)).fetchall()
        registrar_auditoria(conn, user["correo"], user["rol"], "DESCARGA_PAQUETE_PROBATORIO", "incapacidades", id_incapacidad, "ZIP probatorio generado")
        conn.commit()
    finally:
        conn.close()

    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
        resumen = (
            f"PAQUETE PROBATORIO - {inc['numero_caso']}\n"
            f"Colaborador: {inc['nombre_completo']} (CC {inc['cedula_colaborador']})\n"
            f"Entidad: {inc['nombre_eps_arl']}\n"
            f"Contingencia: {inc['tipo_contingencia']} | CIE-10: {inc['codigo_cie10']}\n"
            f"Fechas: {inc['fecha_inicio']} a {inc['fecha_fin']} ({inc['dias_totales']} días)\n"
            f"Valor Liquidado IBC a Recobrar: ${inc['valor_entidad']:,.0f}\n"
            f"Radicado EPS: {inc['numero_radicado']} ({inc['fecha_radicacion']})\n"
            f"Cobros Persuasivos Realizados: {inc['cobros_persuasivos']}/2\n"
            f"Causal de Rechazo: {inc['causal_rechazo']}\n"
        )
        zf.writestr("00_RESUMEN_PROBATORIO.txt", resumen)
        for idx, s in enumerate(sops, 1):
            try:
                data = custodia.leer_descifrado(s["ruta_cifrada"])
                zf.writestr(f"{idx:02d}_{s['nombre_original']}", data)
            except FileNotFoundError:
                pass
    mem.seek(0)
    return StreamingResponse(
        mem,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename=paquete_probatorio_{inc['numero_caso']}.zip"},
    )


@router.get("/analitica")
def tablero_analitica_estadistica(
    request: Request,
    entidad: str = "",
    area: str = "",
    contingencia: str = "",
    estado: str = "",
):
    """Tablero estadístico exhaustivo para toma de decisiones gerenciales."""
    user, redir = require_roles(
        request,
        [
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
        datos = AnaliticaEstadisticaService.construir_tablero(
            conn,
            filtro_entidad=entidad,
            filtro_area=area,
            filtro_contingencia=contingencia,
            filtro_estado=estado,
        )
    finally:
        conn.close()

    ctx = base_context(request, user, "analitica")
    ctx.update({
        "datos": datos,
        "filtro_entidad": entidad,
        "filtro_area": area,
        "filtro_contingencia": contingencia,
        "filtro_estado": estado,
    })
    return templates.TemplateResponse(request, "contabilidad_sgsst/analitica_estadistica.html", ctx)


@router.get("/analitica/exportar-csv")
def exportar_analitica_csv(
    request: Request,
    entidad: str = "",
    area: str = "",
    contingencia: str = "",
    estado: str = "",
):
    user, redir = require_roles(
        request,
        [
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
            SELECT i.numero_caso, i.fecha_inicio, i.fecha_fin, u.area, u.nombre_completo,
                   e.nombre_eps_arl, i.tipo_contingencia, i.codigo_cie10, i.dias_totales,
                   i.dias_acumulados, i.valor_empleador, i.valor_entidad, i.valor_liquidado,
                   i.estado_actual, i.reporte_extemporaneo, i.puntaje_riesgo_ia, i.nivel_riesgo_ia
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE 1=1
        """
        params = []
        if entidad.strip():
            query += " AND i.nit_entidad = ?"
            params.append(entidad.strip())
        if area.strip():
            query += " AND u.area = ?"
            params.append(area.strip())
        if contingencia.strip():
            query += " AND i.tipo_contingencia = ?"
            params.append(contingencia.strip())
        if estado.strip():
            query += " AND i.estado_actual = ?"
            params.append(estado.strip())
        query += " ORDER BY i.fecha_inicio DESC"
        rows = conn.execute(query, params).fetchall()
    finally:
        conn.close()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Caso", "FechaInicio", "FechaFin", "Area", "Colaborador", "Entidad",
        "Contingencia", "CIE10", "Dias", "Acumulados", "ValorEmpleador",
        "ValorEntidad", "ValorTotal", "Estado", "Extemporaneo", "RiesgoIA", "NivelRiesgo"
    ])
    for r in rows:
        writer.writerow(list(r))
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=analitica_incapacidades_{date.today().isoformat()}.csv"},
    )
