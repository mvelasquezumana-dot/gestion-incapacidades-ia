from dataclasses import dataclass
from typing import Optional


@dataclass
class ConciliacionPago:
    id_conciliacion: Optional[int]
    id_incapacidad: Optional[int]
    cedula_colaborador: str
    dias_consignados: int
    valor_consignado: float
    fecha_pago: str
    entidad_pagadora: str
    estado_cartera: str = "Conciliado"
    tipo_actuacion_juridica: Optional[str] = None
    numero_proceso_juridico: Optional[str] = None
    observaciones: Optional[str] = None
