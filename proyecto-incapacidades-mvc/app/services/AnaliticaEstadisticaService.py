"""
Servicio de Analítica Estadística Avanzada y Apoyo a la Toma de Decisiones.
Calcula estadística descriptiva (media, mediana, desviación estándar, P90),
indicadores financieros de cartera, desempeño por EPS/ARL, distribución por área
y recomendaciones estratégicas automáticas a partir de los datos reales.
"""
import math
import statistics
from collections import defaultdict
from typing import Any


CIE10_CATALOGO = {
    "T23.2": "Quemadura 2° grado mano/muñeca (Cocina)",
    "S61.0": "Herida cortante de dedo (Preparación)",
    "M54.5": "Lumbago no especificado (Carga/Montaje)",
    "M51.1": "Trastorno de disco lumbar",
    "M75.1": "Síndrome de manguito rotador (Bandejas)",
    "S93.4": "Esguince de tobillo (Piso húmedo)",
    "J06.9": "Infección respiratoria aguda (Cuarto frío)",
    "A09": "Gastroenteritis (Manipulación alimentos)",
    "K29.7": "Gastritis aguda",
    "S82.2": "Fractura de tibia (Tránsito)",
    "O80": "Parto único espontáneo (Maternidad)",
    "Z76.3": "Licencia de paternidad",
    "Z63.4": "Licencia por luto",
}


def _percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    k = (len(ordenados) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(float(ordenados[int(k)]), 1)
    return round(float(ordenados[f] * (c - k) + ordenados[c] * (k - f)), 1)


class AnaliticaEstadisticaService:
    @staticmethod
    def construir_tablero(
        conn,
        filtro_entidad: str = "",
        filtro_area: str = "",
        filtro_contingencia: str = "",
        filtro_estado: str = "",
    ) -> dict[str, Any]:
        query = """
            SELECT i.*, u.nombre_completo, u.area, u.cargo,
                   e.nombre_eps_arl, e.tipo_entidad, e.tasa_glosa_historica
            FROM incapacidades i
            JOIN usuarios_roles u ON u.cedula = i.cedula_colaborador
            JOIN entidades_salud e ON e.nit_entidad = i.nit_entidad
            WHERE 1=1
        """
        params: list[Any] = []
        if filtro_entidad.strip():
            query += " AND i.nit_entidad = ?"
            params.append(filtro_entidad.strip())
        if filtro_area.strip():
            query += " AND u.area = ?"
            params.append(filtro_area.strip())
        if filtro_contingencia.strip():
            query += " AND i.tipo_contingencia = ?"
            params.append(filtro_contingencia.strip())
        if filtro_estado.strip():
            query += " AND i.estado_actual = ?"
            params.append(filtro_estado.strip())

        query += " ORDER BY i.fecha_inicio ASC"
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]

        # Opciones para filtros
        entidades_opt = [dict(r) for r in conn.execute("SELECT nit_entidad, nombre_eps_arl FROM entidades_salud ORDER BY nombre_eps_arl").fetchall()]
        areas_opt = [r[0] for r in conn.execute("SELECT DISTINCT area FROM usuarios_roles ORDER BY area").fetchall()]
        contingencias_opt = [r[0] for r in conn.execute("SELECT DISTINCT tipo_contingencia FROM incapacidades ORDER BY tipo_contingencia").fetchall()]

        total_casos = len(rows)
        if total_casos == 0:
            return {
                "vacio": True,
                "kpis": {},
                "descriptiva": {},
                "graficas": {},
                "por_entidad": [],
                "por_area": [],
                "por_cie10": [],
                "recomendaciones": [],
                "filtros_opciones": {
                    "entidades": entidades_opt,
                    "areas": areas_opt,
                    "contingencias": contingencias_opt,
                },
            }

        # 1. Estadística descriptiva de duración (días)
        dias_lista = [float(r["dias_totales"]) for r in rows]
        total_dias = int(sum(dias_lista))
        media_dias = round(statistics.mean(dias_lista), 1)
        mediana_dias = round(statistics.median(dias_lista), 1)
        desv_dias = round(statistics.stdev(dias_lista), 1) if len(dias_lista) > 1 else 0.0
        min_dias = int(min(dias_lista))
        max_dias = int(max(dias_lista))
        p90_dias = _percentil(dias_lista, 90)
        p75_dias = _percentil(dias_lista, 75)

        # 2. Indicadores financieros
        valor_total = sum(float(r["valor_liquidado"] or 0) for r in rows)
        valor_empleador = sum(float(r["valor_empleador"] or 0) for r in rows)
        valor_entidad = sum(float(r["valor_entidad"] or 0) for r in rows)
        valor_pagado = sum(float(r["valor_entidad"] or 0) for r in rows if r["estado_actual"] == "Pagada")
        valor_cobrado = sum(float(r["valor_entidad"] or 0) for r in rows if r["estado_actual"] == "Cobrada")
        valor_rechazado = sum(float(r["valor_entidad"] or 0) for r in rows if r["estado_actual"] == "Rechazada")
        valor_transcrito = sum(float(r["valor_entidad"] or 0) for r in rows if r["estado_actual"] == "Transcrita")

        base_radicada = valor_pagado + valor_cobrado + valor_rechazado
        tasa_recuperacion = round((valor_pagado / base_radicada) * 100.0, 1) if base_radicada > 0 else 0.0

        # 3. Indicadores operativos y de riesgo
        casos_extemp = sum(1 for r in rows if r["reporte_extemporaneo"])
        tasa_oportunidad = round(((total_casos - casos_extemp) / total_casos) * 100.0, 1)
        casos_rechazados = sum(1 for r in rows if r["estado_actual"] == "Rechazada")
        casos_radicados = sum(1 for r in rows if r["estado_actual"] in ("Cobrada", "Rechazada", "Pagada"))
        tasa_rechazo_real = round((casos_rechazados / casos_radicados) * 100.0, 1) if casos_radicados > 0 else 0.0
        casos_prorroga = sum(1 for r in rows if r["es_prorroga"])
        tasa_prorroga = round((casos_prorroga / total_casos) * 100.0, 1)
        casos_prolongados = sum(1 for r in rows if int(r["dias_acumulados"] or 0) >= 90)
        riesgos_ia = [float(r["puntaje_riesgo_ia"]) for r in rows if r["puntaje_riesgo_ia"] is not None]
        riesgo_ia_prom = round(statistics.mean(riesgos_ia), 1) if riesgos_ia else 0.0
        costo_promedio_caso = round(valor_total / total_casos, 0)

        # 4. Series mensuales (YYYY-MM)
        meses_map: dict[str, dict[str, float]] = defaultdict(lambda: {"casos": 0, "dias": 0, "valor": 0.0, "pagado": 0.0})
        for r in rows:
            ym = str(r["fecha_inicio"])[:7]
            meses_map[ym]["casos"] += 1
            meses_map[ym]["dias"] += int(r["dias_totales"])
            meses_map[ym]["valor"] += float(r["valor_entidad"] or 0)
            if r["estado_actual"] == "Pagada":
                meses_map[ym]["pagado"] += float(r["valor_entidad"] or 0)
        meses_ord = sorted(meses_map.keys())

        # 5. Por Entidad EPS / ARL
        ent_map: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "entidad": "",
                "casos": 0,
                "dias": 0,
                "pagado": 0.0,
                "pendiente": 0.0,
                "rechazado": 0.0,
                "casos_rechazados": 0,
                "riesgos": [],
            }
        )
        for r in rows:
            k = r["nombre_eps_arl"]
            ent_map[k]["entidad"] = k
            ent_map[k]["casos"] += 1
            ent_map[k]["dias"] += int(r["dias_totales"])
            val_e = float(r["valor_entidad"] or 0)
            if r["estado_actual"] == "Pagada":
                ent_map[k]["pagado"] += val_e
            elif r["estado_actual"] == "Rechazada":
                ent_map[k]["rechazado"] += val_e
                ent_map[k]["casos_rechazados"] += 1
            else:
                ent_map[k]["pendiente"] += val_e
            if r["puntaje_riesgo_ia"] is not None:
                ent_map[k]["riesgos"].append(float(r["puntaje_riesgo_ia"]))

        por_entidad = []
        for v in ent_map.values():
            v["tasa_rechazo"] = round((v["casos_rechazados"] / v["casos"]) * 100.0, 1)
            v["riesgo_prom"] = round(statistics.mean(v["riesgos"]), 1) if v["riesgos"] else 0.0
            v["total_cartera"] = v["pagado"] + v["pendiente"] + v["rechazado"]
            por_entidad.append(v)
        por_entidad.sort(key=lambda x: x["total_cartera"], reverse=True)

        # 6. Por Área Organizacional
        area_map: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"area": "", "casos": 0, "dias": 0, "costo_total": 0.0, "costo_empleador": 0.0}
        )
        for r in rows:
            a = r["area"]
            area_map[a]["area"] = a
            area_map[a]["casos"] += 1
            area_map[a]["dias"] += int(r["dias_totales"])
            area_map[a]["costo_total"] += float(r["valor_liquidado"] or 0)
            area_map[a]["costo_empleador"] += float(r["valor_empleador"] or 0)
        por_area = sorted(area_map.values(), key=lambda x: x["dias"], reverse=True)
        for a in por_area:
            a["promedio_dias"] = round(a["dias"] / a["casos"], 1)
            a["participacion_dias"] = round((a["dias"] / total_dias) * 100.0, 1) if total_dias else 0.0

        # 7. Por Tipo de Contingencia
        cont_map: dict[str, dict[str, Any]] = defaultdict(lambda: {"contingencia": "", "casos": 0, "dias": 0, "valor": 0.0})
        for r in rows:
            c = r["tipo_contingencia"]
            cont_map[c]["contingencia"] = c
            cont_map[c]["casos"] += 1
            cont_map[c]["dias"] += int(r["dias_totales"])
            cont_map[c]["valor"] += float(r["valor_liquidado"] or 0)
        por_contingencia = sorted(cont_map.values(), key=lambda x: x["dias"], reverse=True)

        # 8. Top diagnósticos CIE-10
        cie_map: dict[str, dict[str, Any]] = defaultdict(lambda: {"cie10": "", "descripcion": "", "casos": 0, "dias": 0, "valor": 0.0})
        for r in rows:
            code = r["codigo_cie10"]
            cie_map[code]["cie10"] = code
            cie_map[code]["descripcion"] = CIE10_CATALOGO.get(code, "Diagnóstico clínico registrado")
            cie_map[code]["casos"] += 1
            cie_map[code]["dias"] += int(r["dias_totales"])
            cie_map[code]["valor"] += float(r["valor_liquidado"] or 0)
        por_cie10 = sorted(cie_map.values(), key=lambda x: x["dias"], reverse=True)[:8]

        # 9. Distribución por Nivel de Riesgo IA
        riesgo_counts = {"Bajo": 0, "Medio": 0, "Alto": 0}
        riesgo_valores = {"Bajo": 0.0, "Medio": 0.0, "Alto": 0.0}
        for r in rows:
            nv = r["nivel_riesgo_ia"] or "Bajo"
            if nv not in riesgo_counts:
                nv = "Bajo"
            riesgo_counts[nv] += 1
            riesgo_valores[nv] += float(r["valor_entidad"] or 0)

        # 10. Motor de Recomendaciones Estratégicas Automáticas
        recomendaciones: list[dict[str, str]] = []

        if por_area:
            top_area = por_area[0]
            recomendaciones.append({
                "categoria": "Prevención SG-SST",
                "prioridad": "Alta" if top_area["participacion_dias"] >= 30 else "Media",
                "titulo": f"Focalizar intervención ergonómica y preventiva en {top_area['area']}",
                "detalle": (
                    f"El área de {top_area['area']} concentra el {top_area['participacion_dias']}% de todos los días perdidos "
                    f"({top_area['dias']} días en {top_area['casos']} casos, promedio {top_area['promedio_dias']} días/caso). "
                    f"Priorizar pausas activas y vigilancia epidemiológica en esta área."
                ),
            })

        ent_riesgo = [e for e in por_entidad if (e["rechazado"] > 0 or e["pendiente"] > 0)]
        if ent_riesgo:
            peor_ent = max(ent_riesgo, key=lambda e: e["rechazado"] * 2 + e["pendiente"])
            recomendaciones.append({
                "categoria": "Gestión de Cartera",
                "prioridad": "Alta" if peor_ent["rechazado"] > 0 else "Media",
                "titulo": f"Intensificar seguimiento de cobro ante {peor_ent['entidad']}",
                "detalle": (
                    f"Registra ${peor_ent['rechazado']:,.0f} en cartera rechazada y ${peor_ent['pendiente']:,.0f} pendiente "
                    f"({peor_ent['tasa_rechazo']}% de rechazo real). Aplicar cobros persuasivos oportunos y revisar soportes con el Tablero IA antes de radicar."
                ).replace(",", "."),
            })

        if tasa_oportunidad < 85.0:
            recomendaciones.append({
                "categoria": "Cumplimiento Operativo",
                "prioridad": "Alta",
                "titulo": f"Mejorar oportunidad de reporte inicial ({tasa_oportunidad}% dentro de 2 días hábiles)",
                "detalle": (
                    f"{casos_extemp} de {total_casos} reportes ingresaron de forma extemporánea. "
                    f"Se recomienda habilitar recordatorios a jefes inmediatos y reforzar el uso del portal de autogestión."
                ),
            })
        else:
            recomendaciones.append({
                "categoria": "Cumplimiento Operativo",
                "prioridad": "Óptimo",
                "titulo": f"Alta disciplina en reporte oportuno ({tasa_oportunidad}%)",
                "detalle": (
                    f"La organización mantiene una tasa de reporte dentro de los primeros 2 días hábiles superior al 85%, "
                    f"reduciendo significativamente el riesgo de pérdida de vigencia ante EPS/ARL."
                ),
            })

        if casos_prolongados > 0 or p90_dias >= 30:
            recomendaciones.append({
                "categoria": "Riesgo Médico-Laboral",
                "prioridad": "Alta" if casos_prolongados > 0 else "Media",
                "titulo": f"Seguimiento prioritario a casos atípicos (Percentil 90 = {p90_dias} días)",
                "detalle": (
                    f"El 10% de las incapacidades más extensas supera los {p90_dias} días (máximo {max_dias} días) y existen "
                    f"{casos_prolongados} caso(s) con ≥90 días acumulados. Verificar Conceptos de Rehabilitación (día 120) y traslados a AFP (>180 días)."
                ),
            })

        if por_cie10:
            # Priorizar el diagnóstico clínico/laboral de mayor impacto excluyendo maternidad (O80) si existen otros
            clinicos = [c for c in por_cie10 if c["cie10"] not in ("O80", "Z76.3", "Z63.4")]
            top_cie = clinicos[0] if clinicos else por_cie10[0]
            recomendaciones.append({
                "categoria": "Vigilancia Epidemiológica A y B",
                "prioridad": "Media",
                "titulo": f"Diagnóstico clínico predominante: {top_cie['cie10']} — {top_cie['descripcion']}",
                "detalle": (
                    f"El diagnóstico {top_cie['cie10']} ({top_cie['descripcion']}) acumula {top_cie['casos']} episodio(s) y {top_cie['dias']} días de ausentismo. "
                    f"Reforzar protocolos de seguridad ocupacional en Alimentos y Bebidas (EPP térmico/anticorte, pausas ergonómicas y control de temperatura)."
                ),
            })

        graficas = {
            "meses_labels": meses_ord,
            "meses_dias": [meses_map[m]["dias"] for m in meses_ord],
            "meses_casos": [meses_map[m]["casos"] for m in meses_ord],
            "meses_valor": [round(meses_map[m]["valor"], 0) for m in meses_ord],
            "meses_pagado": [round(meses_map[m]["pagado"], 0) for m in meses_ord],
            "estados_labels": ["Pagada", "Cobrada", "Rechazada", "Transcrita"],
            "estados_valores": [round(valor_pagado, 0), round(valor_cobrado, 0), round(valor_rechazado, 0), round(valor_transcrito, 0)],
            "areas_labels": [a["area"] for a in por_area],
            "areas_dias": [a["dias"] for a in por_area],
            "entidades_labels": [e["entidad"] for e in por_entidad],
            "entidades_pagado": [round(e["pagado"], 0) for e in por_entidad],
            "entidades_pendiente": [round(e["pendiente"], 0) for e in por_entidad],
            "entidades_rechazado": [round(e["rechazado"], 0) for e in por_entidad],
            "cont_labels": [c["contingencia"] for c in por_contingencia],
            "cont_dias": [c["dias"] for c in por_contingencia],
            "riesgo_labels": ["Bajo", "Medio", "Alto"],
            "riesgo_counts": [riesgo_counts["Bajo"], riesgo_counts["Medio"], riesgo_counts["Alto"]],
            "riesgo_valores": [round(riesgo_valores["Bajo"], 0), round(riesgo_valores["Medio"], 0), round(riesgo_valores["Alto"], 0)],
        }

        return {
            "vacio": False,
            "kpis": {
                "total_casos": total_casos,
                "total_dias": total_dias,
                "valor_total": valor_total,
                "valor_empleador": valor_empleador,
                "valor_entidad": valor_entidad,
                "valor_pagado": valor_pagado,
                "valor_cobrado": valor_cobrado,
                "valor_rechazado": valor_rechazado,
                "tasa_recuperacion": tasa_recuperacion,
                "tasa_oportunidad": tasa_oportunidad,
                "tasa_rechazo_real": tasa_rechazo_real,
                "tasa_prorroga": tasa_prorroga,
                "casos_prolongados": casos_prolongados,
                "riesgo_ia_prom": riesgo_ia_prom,
                "costo_promedio_caso": costo_promedio_caso,
            },
            "descriptiva": {
                "media": media_dias,
                "mediana": mediana_dias,
                "desviacion": desv_dias,
                "minimo": min_dias,
                "maximo": max_dias,
                "p75": p75_dias,
                "p90": p90_dias,
            },
            "graficas": graficas,
            "por_entidad": por_entidad,
            "por_area": por_area,
            "por_contingencia": por_contingencia,
            "por_cie10": por_cie10,
            "recomendaciones": recomendaciones,
            "filtros_opciones": {
                "entidades": entidades_opt,
                "areas": areas_opt,
                "contingencias": contingencias_opt,
            },
        }
