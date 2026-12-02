from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.services.AnalizadorIA import AnalizadorIA
from app.services.CustodiaDocumentalService import CustodiaDocumentalService
from app.services.LiquidadorIBCService import LiquidadorIBCService, SMLMV_VIGENTE
from app.services.NotificacionService import NotificacionService
from database.db import DB_PATH, init_db
from ia_api import app as ia_app
from main import app


def test_liquidador_ibc_tramos_y_piso_smlmv():
    # Enfermedad general 10 días con IBC alto ($3.000.000 -> $100.000/día)
    res = LiquidadorIBCService.calcular(3_000_000, "Enfermedad General", 10, 0)
    assert res.valor_empleador == 200_000.0  # 2 días al 100%
    assert abs(res.valor_entidad - (8 * 100_000 * (2 / 3))) < 1.0  # 8 días al 66,67%
    assert res.ajuste_smlmv_aplicado is False

    # IBC igual a 1 SMLMV: el 66,67% no puede bajar del piso de 1 SMLMV diario
    res_min = LiquidadorIBCService.calcular(SMLMV_VIGENTE, "Enfermedad General", 5, 0)
    assert res_min.ajuste_smlmv_aplicado is True
    assert abs(res_min.valor_total - ((SMLMV_VIGENTE / 30.0) * 5)) < 1.0

    # Origen laboral ARL: 100% desde el día 1 a cargo de la entidad
    res_arl = LiquidadorIBCService.calcular(3_000_000, "Accidente de Trabajo/ARL", 5, 0)
    assert res_arl.valor_empleador == 0.0
    assert res_arl.valor_entidad == 500_000.0


def test_custodia_aes256_y_purga_epicrisis():
    custodia = CustodiaDocumentalService()
    contenido = b"%PDF-1.4 Historia Clinica Confidencial de Prueba"
    ruta = custodia.guardar_cifrado("CCP-TEST-9999", "Epicrisis / Historia Clínica", "epi.pdf", contenido)

    # Descifrado debe coincidir exactamente con el original
    assert custodia.leer_descifrado(ruta) == contenido

    # Purga RN-10 debe eliminar el archivo físico y generar acta JSON
    acta = custodia.purgar_historia_clinica(ruta, "CCP-TEST-9999", 999, "contabilidad@clubcampestrepereira.com")
    base = Path(__file__).resolve().parents[1]
    assert not (base / ruta).exists()
    assert (base / acta).exists()
    # Limpiar acta de prueba
    (base / acta).unlink(missing_ok=True)


def test_analizador_ia_y_microservicio_rest():
    ia = AnalizadorIA()
    res_alto = ia.calcular_probabilidad_rechazo("Accidente de Tránsito", 15, 2, 3, 34.0, True, 2_500_000)
    res_bajo = ia.calcular_probabilidad_rechazo("Enfermedad General", 3, 0, 175, 10.0, False, 500_000)
    assert res_alto.puntaje_riesgo > res_bajo.puntaje_riesgo
    assert res_alto.nivel_riesgo == "Alto"

    # Fallback para entidad nueva sin historial (tasa_glosa_eps=None)
    res_fb = ia.calcular_probabilidad_rechazo("Enfermedad General", 5, 1, 120, None, False, 800_000)
    assert res_fb.origen_evaluacion == "Basado en Reglas Base"

    # Probar API REST independiente (ia_api.py)
    client_ia = TestClient(ia_app)
    r_health = client_ia.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["model_loaded"] is True

    r_pred = client_ia.post("/api/v1/analizar", json={
        "tipo_contingencia": "Enfermedad General",
        "dias_totales": 10,
        "soportes_faltantes": 1,
        "dias_restantes_vigencia": 100,
        "tasa_glosa_eps": 25.0,
        "reporte_extemporaneo": False,
        "valor_liquidado": 1_200_000,
    })
    assert r_pred.status_code == 200
    assert 0 <= r_pred.json()["puntaje_riesgo"] <= 100


def test_umbrales_rn08():
    assert NotificacionService.evaluar_umbral_rn08(30)[0] is None
    assert NotificacionService.evaluar_umbral_rn08(95)[0] == "UMBRAL_90"
    assert NotificacionService.evaluar_umbral_rn08(125)[0] == "UMBRAL_120"
    assert NotificacionService.evaluar_umbral_rn08(155)[0] == "UMBRAL_150"
    assert NotificacionService.evaluar_umbral_rn08(185)[0] == "UMBRAL_180"


def test_flujo_web_completo_end_to_end():
    init_db(seed=True)
    with TestClient(app) as client:
        # 1. Login como Colaborador (Chef de Partida A y B)
        r = client.post("/login", data={"correo": "colaborador@clubcampestrepereira.com", "password": "Demo2026*"}, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/mis-incapacidades"

        # 2. Reportar incapacidad con certificado y epicrisis
        hoy = date.today().isoformat()
        r_rep = client.post(
            "/reportar",
            data={
                "cedula_colaborador": "1000000002",
                "nit_entidad": "800130907-4",
                "tipo_contingencia": "Enfermedad General",
                "codigo_cie10": "J06.9",
                "fecha_expedicion": hoy,
                "fecha_inicio": hoy,
                "dias_totales": "4",
                "es_prorroga": "0",
                "observaciones": "Prueba automatizada E2E Club Campestre",
            },
            files={
                "certificado": ("cert.pdf", b"%PDF-1.4 cert test", "application/pdf"),
                "epicrisis": ("epi.pdf", b"%PDF-1.4 epicrisis test", "application/pdf"),
            },
            follow_redirects=True,
        )
        assert r_rep.status_code == 200
        assert "Transcrita" in r_rep.text

        # 3. Login como Auxiliar Admin. de Personal y consultar verificación + tablero IA + monitoreo
        client.post("/login", data={"correo": "auxiliar@clubcampestrepereira.com", "password": "Demo2026*"})
        assert client.get("/gestion/verificacion").status_code == 200
        assert client.get("/gestion/radicacion").status_code == 200
        assert client.get("/gestion/tablero-ia").status_code == 200
        assert client.get("/gestion/monitoreo-largas").status_code == 200

        # 4. Login como Contabilidad y verificar panel + SG-SST CSV
        client.post("/login", data={"correo": "contabilidad@clubcampestrepereira.com", "password": "Demo2026*"})
        assert client.get("/contabilidad/conciliacion").status_code == 200
        r_csv = client.get("/sgsst/reporte/exportar-csv")
        assert r_csv.status_code == 200
        assert "NumeroCaso,Cedula" in r_csv.text

        # 5. Login como Cartera / Jurídica y descargar paquete probatorio ZIP
        client.post("/login", data={"correo": "juridica@clubcampestrepereira.com", "password": "Demo2026*"})
        assert client.get("/juridica/cartera").status_code == 200
        r_zip = client.get("/juridica/cartera/3/paquete-zip")
        assert r_zip.status_code == 200
        assert r_zip.headers["content-type"] == "application/zip"

        # 6. Verificar que Administrador SOLO accede a gestión de usuarios y NO a módulos clínicos ni analítica
        client.post("/login", data={"correo": "admin@clubcampestrepereira.com", "password": "Demo2026*"})
        r_adm = client.get("/admin/usuarios")
        assert r_adm.status_code == 200
        assert "CU-" not in r_adm.text and "RN-" not in r_adm.text
        r_den = client.get("/gestion/verificacion", follow_redirects=False)
        assert r_den.status_code == 303
        assert r_den.headers["location"] == "/admin/usuarios"
        r_den2 = client.get("/mis-incapacidades", follow_redirects=False)
        assert r_den2.status_code == 303
        assert r_den2.headers["location"] == "/admin/usuarios"
        r_den3 = client.get("/analitica", follow_redirects=False)
        assert r_den3.status_code == 303
        assert r_den3.headers["location"] == "/admin/usuarios"

        # 7. Verificar tablero de Analítica Estadística Avanzada (como SG-SST)
        client.post("/login", data={"correo": "sgsst@clubcampestrepereira.com", "password": "Demo2026*"})
        r_ana = client.get("/analitica")
        assert r_ana.status_code == 200
        assert "Club Campestre de Pereira" in r_ana.text
        assert "Estadística Descriptiva" in r_ana.text
        assert "Recomendaciones Estratégicas" in r_ana.text
        assert "CU-" not in r_ana.text and "RN-" not in r_ana.text
        r_acsv = client.get("/analitica/exportar-csv")
        assert r_acsv.status_code == 200
        assert "Caso,FechaInicio" in r_acsv.text
