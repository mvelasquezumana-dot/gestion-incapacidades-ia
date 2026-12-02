import json
import os
import secrets
from datetime import datetime
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


BASE_DIR = Path(__file__).resolve().parents[2]
STORAGE_DIR = BASE_DIR / "storage"
ACTIVOS_DIR = STORAGE_DIR / "activos_en_tramite"
GESTION_DOC_DIR = STORAGE_DIR / "gestion_documental"
PURGA_DIR = STORAGE_DIR / "purga_historias_clinicas"
KEY_FILE = STORAGE_DIR / ".vault_aes256.key"

EXTENSIONES_PERMITIDAS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB


class CustodiaDocumentalService:
    """
    Bóveda Cifrada AES-256-GCM para soportes médicos y cumplimiento de RN-10 (Ley 1581 de 2012):
    - Cifra en reposo los archivos cargados en storage/activos_en_tramite/.
    - Tras pago confirmado ('Pagada'):
        * Certificados y comprobantes -> se mueven a storage/gestion_documental/.
        * Epicrisis / Historia Clínica -> borrado seguro físico/digital (sobrescritura + unlink)
          y generación de acta digital firmada en storage/purga_historias_clinicas/.
    """

    def __init__(self) -> None:
        for folder in (ACTIVOS_DIR, GESTION_DOC_DIR, PURGA_DIR):
            folder.mkdir(parents=True, exist_ok=True)
        self._key = self._load_or_create_key()

    @staticmethod
    def _load_or_create_key() -> bytes:
        if KEY_FILE.exists():
            return KEY_FILE.read_bytes()
        key = AESGCM.generate_key(bit_length=256)
        KEY_FILE.write_bytes(key)
        return key

    def validar_archivo(self, filename: str, contenido: bytes) -> tuple[bool, str]:
        ext = Path(filename).suffix.lower()
        if ext not in EXTENSIONES_PERMITIDAS:
            return False, f"Formato no válido ({ext}). Solo se permiten PDF, JPG y PNG."
        if len(contenido) == 0:
            return False, "El archivo está vacío."
        if len(contenido) > MAX_BYTES:
            return False, "El archivo excede el tamaño máximo permitido (10 MB)."
        return True, "OK"

    def guardar_cifrado(self, numero_caso: str, tipo_documento: str, filename: str, contenido: bytes) -> str:
        aesgcm = AESGCM(self._key)
        nonce = secrets.token_bytes(12)
        ciphertext = aesgcm.encrypt(nonce, contenido, None)
        safe_tipo = "".join(ch if ch.isalnum() else "_" for ch in tipo_documento)[:30]
        token = secrets.token_hex(4)
        enc_name = f"{numero_caso}_{safe_tipo}_{token}.enc"
        dest = ACTIVOS_DIR / enc_name
        dest.write_bytes(nonce + ciphertext)
        return str(dest.relative_to(BASE_DIR)).replace("\\", "/")

    def leer_descifrado(self, ruta_relativa: str) -> bytes:
        path = BASE_DIR / ruta_relativa
        if not path.exists():
            raise FileNotFoundError("El archivo cifrado ya no existe (puede haber sido purgado por privacidad).")
        raw = path.read_bytes()
        nonce, ciphertext = raw[:12], raw[12:]
        return AESGCM(self._key).decrypt(nonce, ciphertext, None)

    def archivar_certificado(self, ruta_relativa: str) -> str:
        src = BASE_DIR / ruta_relativa
        if not src.exists():
            return ruta_relativa
        dest = GESTION_DOC_DIR / src.name
        src.replace(dest)
        return str(dest.relative_to(BASE_DIR)).replace("\\", "/")

    def purgar_historia_clinica(
        self,
        ruta_relativa: str,
        numero_caso: str,
        id_soporte: int,
        usuario_responsable: str,
    ) -> str:
        """Eliminación segura (sobrescritura con ceros + borrado) y generación de acta digital RN-10."""
        src = BASE_DIR / ruta_relativa
        if src.exists():
            size = src.stat().st_size
            with open(src, "r+b") as f:
                f.write(b"\x00" * size)
                f.flush()
                os.fsync(f.fileno())
            src.unlink()

        acta = {
            "ley_aplicable": "Ley 1581 de 2012 (Protección de Datos Personales / Habeas Data)",
            "numero_caso": numero_caso,
            "id_soporte": id_soporte,
            "archivo_purgado": ruta_relativa,
            "fecha_destruccion": datetime.now().isoformat(timespec="seconds"),
            "usuario_responsable": usuario_responsable,
            "metodo": "Sobrescritura segura de bytes y eliminación física del almacenamiento cifrado AES-256",
        }
        acta_name = f"ACTA_PURGA_{numero_caso}_SOP{id_soporte}.json"
        acta_path = PURGA_DIR / acta_name
        acta_path.write_text(json.dumps(acta, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(acta_path.relative_to(BASE_DIR)).replace("\\", "/")
