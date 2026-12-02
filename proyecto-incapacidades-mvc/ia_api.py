"""
Microservicio REST independiente de Inteligencia Artificial (Puerto 8000)
Corresponde al Contenedor Servicio IA (analizador-ia-api) del Diagrama de Despliegue.
"""
from fastapi import FastAPI
from pydantic import BaseModel

from app.services.AnalizadorIA import AnalizadorIA


app = FastAPI(
    title="Servicio IA — Gestión de Incapacidades y Licencias (CU-12)",
    version="1.0.0",
    description="API REST para predicción de riesgo de rechazo documental y prioridad de cobro por entidad EPS/ARL.",
)

analizador = AnalizadorIA()


class SolicitudAnalisisIA(BaseModel):
    tipo_contingencia: str
    dias_totales: int
    soportes_faltantes: int = 0
    dias_restantes_vigencia: int = 120
    tasa_glosa_eps: float | None = 18.0
    reporte_extemporaneo: bool = False
    valor_liquidado: float = 0.0


@app.get("/health")
def health():
    return {"status": "ok", "service": "analizador-ia-api", "model_loaded": analizador._model is not None}


@app.post("/api/v1/analizar")
def analizar_incapacidad(req: SolicitudAnalisisIA):
    res = analizador.calcular_probabilidad_rechazo(
        tipo_contingencia=req.tipo_contingencia,
        dias_totales=req.dias_totales,
        soportes_faltantes=req.soportes_faltantes,
        dias_restantes_vigencia=req.dias_restantes_vigencia,
        tasa_glosa_eps=req.tasa_glosa_eps,
        reporte_extemporaneo=req.reporte_extemporaneo,
        valor_liquidado=req.valor_liquidado,
    )
    return {
        "puntaje_riesgo": res.puntaje_riesgo,
        "nivel_riesgo": res.nivel_riesgo,
        "prioridad_cobro": res.prioridad_cobro,
        "alertas": res.alertas,
        "origen_evaluacion": res.origen_evaluacion,
    }
