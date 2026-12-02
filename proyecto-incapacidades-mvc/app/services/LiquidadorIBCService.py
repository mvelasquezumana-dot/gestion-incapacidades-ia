from dataclasses import dataclass

# SMLMV Colombia de referencia (configurable; 2026 estimado / parametrizable)
SMLMV_VIGENTE = 1_423_500.0


@dataclass
class ResultadoLiquidacionIBC:
    ibc_base: float
    valor_diario_base: float
    valor_empleador: float
    valor_entidad: float
    valor_total: float
    detalle_tramos: list[str]
    ajuste_smlmv_aplicado: bool


class LiquidadorIBCService:
    """
    Motor de Liquidación de IBC conforme a RN-05 y normativa colombiana:
    - Enfermedad General:
        * Días 1-2: 100% a cargo del empleador
        * Días 3-90: 66,67% a cargo de la EPS (sin bajar de 1 SMLMV diario)
        * Días 91-180: 50% a cargo de la EPS (sin bajar de 1 SMLMV diario)
        * Día 181+: 50% a cargo de la AFP (sin bajar de 1 SMLMV diario)
    - Origen Laboral (Accidente de Trabajo/ARL) y Licencias (Maternidad, Paternidad, Luto):
        * 100% desde el día 1.
    - Accidente de Tránsito: sigue reglas de enfermedad general / SOAT-EPS (con piso SMLMV).
    """

    @staticmethod
    def calcular(
        ibc_base: float,
        tipo_contingencia: str,
        dias_totales: int,
        dias_previos_prorroga: int = 0,
        smlmv: float = SMLMV_VIGENTE,
    ) -> ResultadoLiquidacionIBC:
        if dias_totales <= 0:
            raise ValueError("Los días de incapacidad deben ser mayores a 0.")

        valor_diario_base = ibc_base / 30.0
        piso_diario = smlmv / 30.0
        ajuste_smlmv = False
        detalle: list[str] = []

        # ARL y Licencias remuneradas: 100% desde el día 1
        if tipo_contingencia in ("Accidente de Trabajo/ARL", "Maternidad", "Paternidad", "Luto"):
            valor_dia = max(valor_diario_base, piso_diario)
            if valor_dia > valor_diario_base:
                ajuste_smlmv = True
            total = round(valor_dia * dias_totales, 2)
            if tipo_contingencia == "Luto":
                # Licencia de luto la asume el empleador al 100%
                detalle.append(f"Días 1-{dias_totales}: 100% Empleador (${total:,.0f})")
                return ResultadoLiquidacionIBC(
                    ibc_base=ibc_base,
                    valor_diario_base=round(valor_diario_base, 2),
                    valor_empleador=total,
                    valor_entidad=0.0,
                    valor_total=total,
                    detalle_tramos=detalle,
                    ajuste_smlmv_aplicado=ajuste_smlmv,
                )
            else:
                entidad_lbl = "ARL" if "ARL" in tipo_contingencia else "EPS"
                detalle.append(f"Días 1-{dias_totales}: 100% {entidad_lbl} (${total:,.0f})")
                return ResultadoLiquidacionIBC(
                    ibc_base=ibc_base,
                    valor_diario_base=round(valor_diario_base, 2),
                    valor_empleador=0.0,
                    valor_entidad=total,
                    valor_total=total,
                    detalle_tramos=detalle,
                    ajuste_smlmv_aplicado=ajuste_smlmv,
                )

        # Enfermedad General / Accidente de Tránsito por tramos acumulados
        valor_empleador = 0.0
        valor_entidad = 0.0
        dias_tramo_1_2 = 0
        dias_tramo_3_90 = 0
        dias_tramo_91_180 = 0
        dias_tramo_181_mas = 0

        for i in range(1, dias_totales + 1):
            dia_acum = dias_previos_prorroga + i
            if dia_acum <= 2:
                valor_dia = max(valor_diario_base, piso_diario)
                if valor_dia > valor_diario_base:
                    ajuste_smlmv = True
                valor_empleador += valor_dia
                dias_tramo_1_2 += 1
            elif dia_acum <= 90:
                calc = valor_diario_base * (2.0 / 3.0)  # 66,67% exacto (2/3)
                if calc < piso_diario:
                    calc = piso_diario
                    ajuste_smlmv = True
                valor_entidad += calc
                dias_tramo_3_90 += 1
            elif dia_acum <= 180:
                calc = valor_diario_base * 0.50
                if calc < piso_diario:
                    calc = piso_diario
                    ajuste_smlmv = True
                valor_entidad += calc
                dias_tramo_91_180 += 1
            else:
                calc = valor_diario_base * 0.50
                if calc < piso_diario:
                    calc = piso_diario
                    ajuste_smlmv = True
                valor_entidad += calc
                dias_tramo_181_mas += 1

        if dias_tramo_1_2:
            detalle.append(f"{dias_tramo_1_2} día(s) al 100% (Empleador)")
        if dias_tramo_3_90:
            detalle.append(f"{dias_tramo_3_90} día(s) al 66,67% (EPS)")
        if dias_tramo_91_180:
            detalle.append(f"{dias_tramo_91_180} día(s) al 50% (EPS)")
        if dias_tramo_181_mas:
            detalle.append(f"{dias_tramo_181_mas} día(s) al 50% (AFP >180d)")
        if ajuste_smlmv:
            detalle.append("Ajustado al piso legal de 1 SMLMV diario")

        valor_empleador = round(valor_empleador, 2)
        valor_entidad = round(valor_entidad, 2)
        return ResultadoLiquidacionIBC(
            ibc_base=ibc_base,
            valor_diario_base=round(valor_diario_base, 2),
            valor_empleador=valor_empleador,
            valor_entidad=valor_entidad,
            valor_total=round(valor_empleador + valor_entidad, 2),
            detalle_tramos=detalle,
            ajuste_smlmv_aplicado=ajuste_smlmv,
        )
