from datetime import date, datetime, timedelta


def sumar_dias_habiles(fecha_base: date, dias_habiles: int) -> date:
    """Suma días hábiles (lunes a viernes) a una fecha."""
    actual = fecha_base
    sumados = 0
    while sumados < dias_habiles:
        actual += timedelta(days=1)
        if actual.weekday() < 5:
            sumados += 1
    return actual


def contar_dias_habiles(fecha_inicio: date, fecha_fin: date) -> int:
    if fecha_fin <= fecha_inicio:
        return 0
    actual = fecha_inicio
    cuenta = 0
    while actual < fecha_fin:
        actual += timedelta(days=1)
        if actual.weekday() < 5:
            cuenta += 1
    return cuenta


class NotificacionService:
    """
    Motor de reglas temporales y notificaciones (RN-01, RN-03, RN-08, RN-09):
    - RN-01: Verifica si el reporte se hizo dentro de los 2 días hábiles posteriores a expedición.
    - RN-03: Calcula fecha límite de 3 días hábiles para subsanar soportes faltantes.
    - RN-08: Evalúa hitos legales de ausentismo prolongado (90, 120, 150, 180 días).
    - RN-09: Verifica ventana de entrega del informe mensual SG-SST (primeros 3 días hábiles del mes).
    """

    @staticmethod
    def es_reporte_extemporaneo(fecha_expedicion: str, fecha_registro: date | None = None) -> bool:
        ref = fecha_registro or date.today()
        f_exp = datetime.strptime(fecha_expedicion, "%Y-%m-%d").date()
        return contar_dias_habiles(f_exp, ref) > 2

    @staticmethod
    def fecha_limite_subsanacion_rn03(fecha_base: date | None = None) -> str:
        ref = fecha_base or date.today()
        return sumar_dias_habiles(ref, 3).isoformat()

    @staticmethod
    def evaluar_umbral_rn08(dias_acumulados: int) -> tuple[str | None, str | None]:
        """Retorna (codigo_alerta, mensaje) si el colaborador alcanza un hito legal."""
        if dias_acumulados >= 180:
            return (
                "UMBRAL_180",
                f"CRÍTICO ({dias_acumulados} días): Superó 180 días. Gestionar traslado económico al Fondo de Pensiones (AFP).",
            )
        if dias_acumulados >= 150:
            return (
                "UMBRAL_150",
                f"ALTA ({dias_acumulados} días): Verificar emisión del Concepto de Rehabilitación por la EPS antes del día 150.",
            )
        if dias_acumulados >= 120:
            return (
                "UMBRAL_120",
                f"IMPORTANTE ({dias_acumulados} días): Solicitar Concepto de Rehabilitación ante la EPS (hito día 120).",
            )
        if dias_acumulados >= 90:
            return (
                "UMBRAL_90",
                f"PREVENTIVA ({dias_acumulados} días): Seguimiento preventivo de ausentismo prolongado y copia a SG-SST.",
            )
        return (None, None)

    @staticmethod
    def fecha_limite_sgsst_mes(anio: int, mes: int) -> str:
        primer_dia = date(anio, mes, 1)
        # Primeros 3 días hábiles del mes
        dia = primer_dia
        habiles = 0
        while True:
            if dia.weekday() < 5:
                habiles += 1
                if habiles == 3:
                    return dia.isoformat()
            dia += timedelta(days=1)
