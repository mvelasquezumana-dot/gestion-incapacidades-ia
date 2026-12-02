from enum import Enum
from dataclasses import dataclass
from typing import List, Optional


class EstadoDocumento(str, Enum):
    """7 estados oficiales del ciclo de vida del Soporte Documental (Diagrama 3.1)."""
    RECIBIDO_DIGITALMENTE = "Recibido Digitalmente"
    EN_VERIFICACION = "En Verificación Documental"
    INCOMPLETO = "Incompleto (Plazo 3 días hábiles)"
    VALIDADO = "Validado"
    RADICADO_ENTIDAD = "Radicado en Entidad EPS/ARL"
    ARCHIVADO = "Archivado en Gestión Documental"
    DESTRUIDO = "Destruido (Política de privacidad)"


TIPOS_DOCUMENTO = [
    "Certificado Médico",
    "Epicrisis / Historia Clínica",
    "FURIPS",
    "Registro Civil / Nacido Vivo",
    "Comprobante Radicación",
    "Soporte Subsanación",
]


def soportes_obligatorios_rn02(tipo_contingencia: str, dias_totales: int) -> List[str]:
    """RN-02: Retorna la lista de soportes obligatorios según el tipo de contingencia y duración."""
    obligatorios = ["Certificado Médico"]
    if dias_totales > 2 and tipo_contingencia in (
        "Enfermedad General",
        "Accidente de Trabajo/ARL",
        "Accidente de Tránsito",
    ):
        obligatorios.append("Epicrisis / Historia Clínica")
    if tipo_contingencia == "Accidente de Tránsito":
        obligatorios.append("FURIPS")
    if tipo_contingencia in ("Maternidad", "Paternidad"):
        obligatorios.append("Registro Civil / Nacido Vivo")
    return obligatorios


@dataclass
class SoporteDocumental:
    id_soporte: Optional[int]
    id_incapacidad: int
    tipo_documento: str
    nombre_original: str
    ruta_cifrada: str
    estado_documento: str = EstadoDocumento.RECIBIDO_DIGITALMENTE.value
    fecha_limite_subsanacion: Optional[str] = None

    @property
    def es_historia_clinica(self) -> bool:
        return "epicrisis" in self.tipo_documento.lower() or "historia" in self.tipo_documento.lower()
