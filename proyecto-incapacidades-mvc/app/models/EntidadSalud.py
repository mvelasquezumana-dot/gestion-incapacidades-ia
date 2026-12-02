from dataclasses import dataclass
from datetime import date, datetime


@dataclass
class EntidadSalud:
    nit_entidad: str
    nombre_eps_arl: str
    tipo_entidad: str  # EPS, ARL, AFP
    plazo_maximo_dias: int
    canal_radicacion: str
    tasa_glosa_historica: float = 15.0

    def verificar_vigencia_plazo(self, fecha_expedicion: str, fecha_referencia: date | None = None) -> tuple[bool, int]:
        """RN-04: Valida si la incapacidad está dentro del plazo máximo legal ante la entidad."""
        ref = fecha_referencia or date.today()
        f_exp = datetime.strptime(fecha_expedicion, "%Y-%m-%d").date()
        dias_transcurridos = (ref - f_exp).days
        dias_restantes = self.plazo_maximo_dias - dias_transcurridos
        return (dias_restantes >= 0, dias_restantes)
