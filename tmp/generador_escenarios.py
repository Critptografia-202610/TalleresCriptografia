#!/usr/bin/env python3
"""Helper interactivo para generar gráficos de múltiples escenarios experimentales.

Facilita el cumplimiento de los ejercicios 1.4, 1.5 y 1.6 del enunciado:
- Ejercicio 1.4: Registrar gráficamente PDR, latencia y RSSI durante 5 minutos
- Ejercicio 1.5: Repetir con 4 niveles de potencia diferentes
- Ejercicio 1.6: Repetir en 3 ubicaciones distintas
"""

from __future__ import annotations

import subprocess
from pathlib import Path


SCENARIOS = [
    {
        "name": "Ejercicio 1.4",
        "description": "Transmisión inicial con LED titilando",
        "distance_m": None,
        "conditions": "Lugar libre de interferencias físicas y electromagnéticas",
        "output_suffix": "ej14",
    },
    {
        "name": "Ejercicio 1.5 – Potencia -2 dBm",
        "distance_m": None,
        "conditions": "Potencia de transmisión: -2 dBm",
        "output_suffix": "ej15_p1",
    },
    {
        "name": "Ejercicio 1.5 – Potencia -8 dBm",
        "distance_m": None,
        "conditions": "Potencia de transmisión: -8 dBm",
        "output_suffix": "ej15_p2",
    },
    {
        "name": "Ejercicio 1.5 – Potencia -14 dBm",
        "distance_m": None,
        "conditions": "Potencia de transmisión: -14 dBm",
        "output_suffix": "ej15_p3",
    },
    {
        "name": "Ejercicio 1.5 – Potencia -20 dBm",
        "distance_m": None,
        "conditions": "Potencia de transmisión: -20 dBm",
        "output_suffix": "ej15_p4",
    },
    {
        "name": "Ejercicio 1.6 – Ubicación 1",
        "distance_m": None,
        "conditions": "Ubicación 1: Patio frontal de la universidad",
        "output_suffix": "ej16_loc1",
    },
    {
        "name": "Ejercicio 1.6 – Ubicación 2",
        "distance_m": None,
        "conditions": "Ubicación 2: Pasillo interno sin interferencias electromagnéticas",
        "output_suffix": "ej16_loc2",
    },
    {
        "name": "Ejercicio 1.6 – Ubicación 3",
        "distance_m": None,
        "conditions": "Ubicación 3: Área exterior despejada",
        "output_suffix": "ej16_loc3",
    },
]


def list_scenarios() -> None:
    """Muestra la lista de escenarios disponibles."""
    print("\n" + "=" * 70)
    print("ESCENARIOS EXPERIMENTALES DISPONIBLES")
    print("=" * 70)
    for i, scenario in enumerate(SCENARIOS, 1):
        print(f"\n{i}. {scenario['name']}")
        print(f"   Condiciones: {scenario['conditions']}")
        if scenario['distance_m']:
            print(f"   Distancia: {scenario['distance_m']} m")
        print(f"   Sufijo: {scenario['output_suffix']}")


def create_custom_scenario() -> dict[str, object] | None:
    """Permite crear un escenario personalizado."""
    print("\n" + "=" * 70)
    print("CREAR ESCENARIO PERSONALIZADO")
    print("=" * 70)
    name = input("Nombre del escenario: ").strip()
    if not name:
        print("Cancelado.")
        return None

    conditions = input("Descripción de condiciones: ").strip()
    distance_str = input("Distancia en metros (opcional, dejar en blanco): ").strip()
    distance_m = int(distance_str) if distance_str else None

    output_suffix = input("Sufijo para archivo de salida (ej. 'custom1'): ").strip()
    if not output_suffix:
        output_suffix = "custom"

    return {
        "name": name,
        "conditions": conditions,
        "distance_m": distance_m,
        "output_suffix": output_suffix,
    }


def run_scenario(scenario: dict[str, object], input_dir: str = ".", dry_run: bool = False) -> bool:
    """Ejecuta un escenario y genera gráficos."""
    output_dir = f"salidas_{scenario['output_suffix']}"
    print(f"\n{'[SIMULAR]' if dry_run else '[EJECUTAR]'} Generando gráficos en: {output_dir}")
    print(f"  Escenario: {scenario['name']}")
    print(f"  Condiciones: {scenario['conditions']}")
    if scenario['distance_m']:
        print(f"  Distancia: {scenario['distance_m']} m")

    cmd = [
        "python3",
        "graficar_comunicaciones.py",
        "--input-dir",
        input_dir,
        "--output-dir",
        output_dir,
    ]

    if scenario['distance_m']:
        cmd.extend(["--distance-m", str(scenario['distance_m'])])

    if scenario['conditions']:
        cmd.extend(["--conditions", scenario['conditions']])

    if dry_run:
        print(f"  Comando: {' '.join(cmd)}")
        return True

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode == 0:
            print(f"  ✓ Gráficos generados exitosamente en '{output_dir}'")
            return True
        else:
            print(f"  ✗ Error: {result.stderr}")
            return False
    except Exception as e:
        print(f"  ✗ Excepción: {e}")
        return False


def main() -> int:
    print("\n" + "=" * 70)
    print("GENERADOR DE GRÁFICOS PARA EXPERIMENTOS DE COMUNICACIONES")
    print("=" * 70)
    print("\nEstos scripts cumplen con los requisitos gráficos del enunciado:")
    print("  - Ejercicio 1.4: Transmisión inicial (5 minutos, un lugar)")
    print("  - Ejercicio 1.5: Cuatro niveles de potencia diferentes")
    print("  - Ejercicio 1.6: Tres ubicaciones distintas")

    while True:
        print("\n" + "-" * 70)
        print("Opciones:")
        print("  1. Listar escenarios disponibles")
        print("  2. Generar gráficos para un escenario")
        print("  3. Generar gráficos para múltiples escenarios")
        print("  4. Crear y ejecutar escenario personalizado")
        print("  5. Salir")
        print("-" * 70)

        choice = input("Selecciona una opción (1–5): ").strip()

        if choice == "1":
            list_scenarios()

        elif choice == "2":
            list_scenarios()
            try:
                idx = int(input("\nSelecciona número de escenario: ").strip()) - 1
                if 0 <= idx < len(SCENARIOS):
                    scenario = SCENARIOS[idx]
                    confirm = input(f"¿Generar gráficos para '{scenario['name']}'? (s/n): ").strip().lower()
                    if confirm == "s":
                        run_scenario(scenario)
                else:
                    print("Índice inválido.")
            except ValueError:
                print("Entrada inválida.")

        elif choice == "3":
            print("\nGenerando gráficos para TODOS los escenarios...")
            input("Presiona Enter para continuar (esto puede tomar un tiempo)...")
            success_count = 0
            for scenario in SCENARIOS:
                if run_scenario(scenario):
                    success_count += 1
            print(f"\n✓ {success_count} de {len(SCENARIOS)} escenarios completados.")

        elif choice == "4":
            custom = create_custom_scenario()
            if custom:
                run_scenario(custom)

        elif choice == "5":
            print("\n¡Hasta luego!")
            return 0

        else:
            print("Opción no válida.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

