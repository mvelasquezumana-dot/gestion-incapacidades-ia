"""
Entrena el modelo predictivo de probabilidad de rechazo documental por EPS/ARL
y genera los artefactos de analítica especificados en la arquitectura:
  - ml_models/historico_radicaciones_eps.csv
  - ml_models/modelo_rechazo_eps.pkl

Implementa Regresión Logística entrenada con descenso de gradiente en Python puro
(cero dependencias C frágiles, 100% reproducible en Python 3.14+).
"""
import csv
import math
import pickle
import random
from pathlib import Path


ML_DIR = Path(__file__).resolve().parent
CSV_PATH = ML_DIR / "historico_radicaciones_eps.csv"
PKL_PATH = ML_DIR / "modelo_rechazo_eps.pkl"

ENTIDADES = [
    ("EPS SURA", 12.5),
    ("Nueva EPS", 28.0),
    ("EPS Sanitas", 18.5),
    ("Salud Total EPS", 22.0),
    ("SOS EPS", 24.5),
    ("Asmet Salud EPS", 34.0),
    ("ARL SURA", 9.0),
    ("ARL Positiva", 14.0),
]

CONTINGENCIAS = [
    "Enfermedad General",
    "Accidente de Trabajo/ARL",
    "Accidente de Tránsito",
    "Maternidad",
    "Paternidad",
]


def sigmoid(z: float) -> float:
    z = max(-20.0, min(20.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def generar_dataset(n: int = 400) -> list[dict]:
    rng = random.Random(2026)
    rows = []
    for i in range(1, n + 1):
        entidad, tasa_glosa = rng.choice(ENTIDADES)
        cont = rng.choices(CONTINGENCIAS, weights=[60, 15, 10, 10, 5])[0]
        dias = rng.choice([2, 3, 5, 8, 12, 15, 20, 30, 45, 60])
        faltantes = rng.choices([0, 1, 2], weights=[68, 22, 10])[0]
        dias_restantes = rng.choice([-5, 3, 8, 15, 40, 90, 150, 170])
        extemp = 1 if rng.random() < 0.22 else 0

        # Probabilidad real subyacente de rechazo/glosa
        logit = (
            -2.4
            + 2.1 * (1 if faltantes > 0 else 0)
            + 1.3 * (faltantes / 3.0)
            + 1.4 * (1 if dias_restantes <= 10 else 0)
            + 2.8 * (1 if dias_restantes < 0 else 0)
            + 1.9 * (tasa_glosa / 60.0)
            + 0.7 * extemp
            + 0.5 * (dias / 90.0)
            + 0.6 * (1 if cont == "Accidente de Tránsito" else 0)
        )
        prob_real = sigmoid(logit)
        rechazada = 1 if rng.random() < prob_real else 0

        rows.append({
            "id_radicacion": i,
            "entidad": entidad,
            "tipo_contingencia": cont,
            "dias_totales": dias,
            "soportes_faltantes": faltantes,
            "dias_restantes_vigencia": dias_restantes,
            "tasa_glosa_eps": tasa_glosa,
            "reporte_extemporaneo": extemp,
            "rechazada": rechazada,
        })
    return rows


def guardar_csv(rows: list[dict]) -> None:
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def entrenar_regresion_logistica(rows: list[dict], lr: float = 0.25, epochs: int = 800) -> dict:
    X = []
    y = []
    for r in rows:
        X.append([
            1.0 if r["soportes_faltantes"] > 0 else 0.0,
            min(r["soportes_faltantes"], 3) / 3.0,
            1.0 if r["dias_restantes_vigencia"] <= 10 else 0.0,
            1.0 if r["dias_restantes_vigencia"] < 0 else 0.0,
            r["tasa_glosa_eps"] / 60.0,
            float(r["reporte_extemporaneo"]),
            min(r["dias_totales"], 90) / 90.0,
            1.0 if r["tipo_contingencia"] == "Accidente de Tránsito" else 0.0,
        ])
        y.append(float(r["rechazada"]))

    n = len(X)
    d = len(X[0])
    weights = [0.0] * d
    bias = 0.0

    for _ in range(epochs):
        dw = [0.0] * d
        db = 0.0
        for xi, yi in zip(X, y):
            pred = sigmoid(bias + sum(w * x for w, x in zip(weights, xi)))
            err = pred - yi
            db += err
            for j in range(d):
                dw[j] += err * xi[j]
        bias -= lr * (db / n)
        for j in range(d):
            weights[j] -= lr * (dw[j] / n)

    correct = 0
    for xi, yi in zip(X, y):
        pred = 1.0 if sigmoid(bias + sum(w * x for w, x in zip(weights, xi))) >= 0.5 else 0.0
        if pred == yi:
            correct += 1
    accuracy = round((correct / n) * 100.0, 2)

    return {
        "model_type": "LogisticRegression",
        "features": [
            "tiene_faltantes",
            "ratio_faltantes",
            "vigencia_critica_10d",
            "fuera_de_vigencia",
            "tasa_glosa_eps_norm",
            "reporte_extemporaneo",
            "dias_totales_norm",
            "es_accidente_transito",
        ],
        "weights": weights,
        "bias": bias,
        "train_samples": n,
        "train_accuracy_pct": accuracy,
    }


def main() -> None:
    ML_DIR.mkdir(parents=True, exist_ok=True)
    rows = generar_dataset(400)
    guardar_csv(rows)
    modelo = entrenar_regresion_logistica(rows)
    with open(PKL_PATH, "wb") as f:
        pickle.dump(modelo, f)
    print(f"Dataset guardado en {CSV_PATH.name} ({len(rows)} registros)")
    print(f"Modelo guardado en {PKL_PATH.name} | Exactitud entrenamiento: {modelo['train_accuracy_pct']}%")


if __name__ == "__main__":
    main()
