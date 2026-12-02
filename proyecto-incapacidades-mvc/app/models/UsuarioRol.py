from enum import Enum
import hashlib
import hmac
import os


class RolSistema(str, Enum):
    """7 roles internos del sistema (Entidad EPS/ARL es actor externo en EntidadSalud)."""
    ADMINISTRADOR = "Administrador"
    COLABORADOR = "Colaborador"
    RECEPCIONISTA = "Recepcionista"
    AUXILIAR_GH = "Auxiliar Admin. de Personal"
    CONTABILIDAD = "Contabilidad / Tesorería"
    SGSST = "SG-SST"
    CARTERA_JURIDICA = "Cartera / Jurídica"


ROLES_PERMITIDOS = [r.value for r in RolSistema]


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Hash seguro con PBKDF2-HMAC-SHA256 (sin dependencias nativas frágiles)."""
    if salt is None:
        salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, dk_hex = stored_hash.split("$", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False
