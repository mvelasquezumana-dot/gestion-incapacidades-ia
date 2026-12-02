from enum import Enum
from dataclasses import dataclass
from typing import Optional


class EstadoIncapacidad(str, Enum):
    """4 estados oficiales del ciclo de vida financiero de la incapacidad."""
    TRANSCRITA = "Transcrita"
    COBRADA = "Cobrada"
    RECHAZADA = "Rechazada"
    PAGADA = "Pagada"


CONTINGENCIAS = [
    "Enfermedad General",
    "Accidente de Trabajo/ARL",
    "Accidente de Tránsito",
    "Maternidad",
    "Paternidad",
    "Luto",
]

# Transiciones válidas de la máquina de estados (Diagrama 3. Estados - Incapacidad)
TRANSICIONES_VALIDAS = {
    EstadoIncapacidad.TRANSCRITA: {EstadoIncapacidad.TRANSCRITA, EstadoIncapacidad.COBRADA},
    EstadoIncapacidad.COBRADA: {EstadoIncapacidad.PAGADA, EstadoIncapacidad.RECHAZADA},
    EstadoIncapacidad.RECHAZADA: {EstadoIncapacidad.COBRADA, EstadoIncapacidad.RECHAZADA, EstadoIncapacidad.PAGADA},
    EstadoIncapacidad.PAGADA: set(),
}


@dataclass
class Incapacidad:
    id_incapacidad: Optional[int]
    numero_caso: str
    cedula_colaborador: str
    nit_entidad: str
    tipo_contingencia: str
    codigo_cie10: str
    fecha_expedicion: str
    fecha_inicio: str
    fecha_fin: str
    dias_totales: int
    dias_acumulados: int
    ibc_base: float
    valor_liquidado: float = 0.0
    estado_actual: str = EstadoIncapacidad.TRANSCRITA.value

    @staticmethod
    def puede_transicionar(estado_origen: str, estado_destino: str) -> bool:
        try:
            origen = EstadoIncapacidad(estado_origen)
            destino = EstadoIncapacidad(estado_destino)
            return destino in TRANSICIONES_VALIDAS[origen]
        except ValueError:
            return False
