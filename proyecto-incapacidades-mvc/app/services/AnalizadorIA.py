import math
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import List


BASE_DIR = Path(__file__).resolve().parents[2]
MODEL_PATH = BASE_DIR / "ml_models" / "modelo_rechazo_eps.pkl"


@dataclass
class ResultadoAnalisisIA:
    puntaje_riesgo: float       # 0 a 100
    nivel_riesgo: str           # Bajo, Medio, Alto
    prioridad_cobro: float      # Índice 0 a 100
    alertas: List[str]
    origen_evaluacion: str      # "Modelo ML (modelo_rechazo_eps.pkl)" o "Basado en Reglas Base"


class AnalizadorIA:
    """
    CU-12: Evalúa probabilidad de rechazo documental (0-100) antes de radicar (CU-04)
    y calcula el índice de prioridad de cobro de la cartera radicada (CU-06).
    Usa el modelo entrenado en ml_models/modelo_rechazo_eps.pkl con respaldo heurístico
    cuando la entidad no tiene historial previo o ante fallos del servicio ML.
    """

    def __init__(self) -> None:
        self._model = self._cargar_modelo()

    @staticmethod
    def _cargar_modelo() -> dict | None:
        if MODEL_PATH.exists():
            try:
                with open(MODEL_PATH, "rb") as f:
                    return pickle.load(f)
            except Exception:
                return None
        return None

    @staticmethod
    def _sigmoid(z: float) -> float:
        z = max(-20.0, min(20.0, z))
        return 1.0 / (1.0 + math.exp(-z))

    def calcular_probabilidad_rechazo(
        self,
        tipo_contingencia: str,
        dias_totales: int,
        soportes_faltantes: int,
        dias_restantes_vigencia: int,
        tasa_glosa_eps: float | None,
        reporte_extemporaneo: bool = False,
        valor_liquidado: float = 0.0,
    ) -> ResultadoAnalisisIA:
        alertas: List[str] = []

        if soportes_faltantes > 0:
            alertas.append(f"Faltan {soportes_faltantes} soporte(s) obligatorio(s) por contingencia (alta probabilidad de glosa).")
        if dias_restantes_vigencia < 0:
            alertas.append("Pérdida de vigencia: superó el plazo máximo legal ante la EPS/ARL.")
        elif dias_restantes_vigencia <= 10:
            alertas.append(f"Vigencia crítica: solo quedan {dias_restantes_vigencia} días para radicar ante la entidad.")
        if reporte_extemporaneo:
            alertas.append("Reporte extemporáneo (superó los 2 días hábiles desde la expedición).")
        if dias_totales > 15 and tipo_contingencia == "Enfermedad General":
            alertas.append("Incapacidad prolongada (>15 días): validar coherencia de código CIE-10 y Epicrisis completa.")
        if tipo_contingencia == "Accidente de Tránsito":
            alertas.append("Accidente de tránsito: verificar consistencia entre FURIPS y certificado médico.")

        # Si la entidad es nueva sin historial previo o no existe .pkl -> fallback a Reglas Base
        if self._model is None or tasa_glosa_eps is None:
            score = 12.0
            score += min(45.0, soportes_faltantes * 28.0)
            if dias_restantes_vigencia < 0:
                score = 98.0
            elif dias_restantes_vigencia <= 5:
                score += 30.0
            elif dias_restantes_vigencia <= 15:
                score += 15.0
            if reporte_extemporaneo:
                score += 12.0
            if tipo_contingencia == "Accidente de Tránsito":
                score += 8.0
            score = round(min(100.0, max(0.0, score)), 1)
            origen = "Basado en Reglas Base"
        else:
            # Inferencia con modelo logístico entrenado (modelo_rechazo_eps.pkl)
            w = self._model["weights"]
            b = self._model["bias"]
            x = [
                1.0 if soportes_faltantes > 0 else 0.0,
                min(soportes_faltantes, 3) / 3.0,
                1.0 if dias_restantes_vigencia <= 10 else 0.0,
                1.0 if dias_restantes_vigencia < 0 else 0.0,
                min(max(tasa_glosa_eps, 0.0), 60.0) / 60.0,
                1.0 if reporte_extemporaneo else 0.0,
                min(dias_totales, 90) / 90.0,
                1.0 if tipo_contingencia == "Accidente de Tránsito" else 0.0,
            ]
            z = b + sum(wi * xi for wi, xi in zip(w, x))
            prob = self._sigmoid(z)
            if dias_restantes_vigencia < 0:
                prob = max(prob, 0.96)
            score = round(prob * 100.0, 1)
            origen = "Modelo ML (modelo_rechazo_eps.pkl)"

        if score >= 65:
            nivel = "Alto"
        elif score >= 35:
            nivel = "Medio"
        else:
            nivel = "Bajo"

        if not alertas:
            alertas.append("Documentación y plazos consistentes. Riesgo controlado para radicación.")

        prioridad = self.calcular_prioridad_cobro(
            valor_liquidado=valor_liquidado,
            dias_restantes_vigencia=dias_restantes_vigencia,
            tasa_glosa_eps=tasa_glosa_eps or 15.0,
            riesgo_rechazo=score,
        )

        return ResultadoAnalisisIA(
            puntaje_riesgo=score,
            nivel_riesgo=nivel,
            prioridad_cobro=prioridad,
            alertas=alertas,
            origen_evaluacion=origen,
        )

    @staticmethod
    def calcular_prioridad_cobro(
        valor_liquidado: float,
        dias_restantes_vigencia: int,
        tasa_glosa_eps: float = 15.0,
        riesgo_rechazo: float = 20.0,
        dias_mora: int = 0,
    ) -> float:
        """Pondera valor económico del IBC, cercanía a vencimiento, tasa de glosa y mora."""
        comp_valor = min(40.0, (valor_liquidado / 5_000_000.0) * 40.0)
        if dias_restantes_vigencia <= 0:
            comp_plazo = 30.0
        elif dias_restantes_vigencia <= 15:
            comp_plazo = 26.0
        elif dias_restantes_vigencia <= 45:
            comp_plazo = 16.0
        else:
            comp_plazo = 8.0
        comp_mora = min(20.0, (dias_mora / 90.0) * 20.0)
        comp_eps = min(10.0, (tasa_glosa_eps / 40.0) * 10.0)
        return round(min(100.0, comp_valor + comp_plazo + comp_mora + comp_eps), 1)
