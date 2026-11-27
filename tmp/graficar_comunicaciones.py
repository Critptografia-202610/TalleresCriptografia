#!/usr/bin/env python3
"""Genera gráficos de PDR, latencia y RSSI a partir de los datos de Comunicaciones.

El script procesa los archivos `datos*.csv`, calcula métricas por ventanas de tiempo
y genera gráficos sin usar tablas, como se requiere en el enunciado.

Uso típico:

    python3 graficar_comunicaciones.py

Opcionalmente:

    python3 graficar_comunicaciones.py --input-dir . --output-dir salidas --distance-m 10 --conditions "Lugar libre de interferencias"
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.gridspec import GridSpec

try:
    import numpy as np
except ImportError:
    np = None


class MessageEvent(NamedTuple):
    timestamp: datetime
    kind: str
    rssi: int | None
    payload: str


def parse_timestamp(ts_str: str) -> datetime | None:
    """Intenta parsear timestamp en formato YYYY-MM-DD HH:MM:SS."""
    try:
        return datetime.strptime(ts_str.strip(), "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def read_events(csv_path: Path) -> list[MessageEvent]:
    """Lee eventos de un CSV y los convierte a objetos MessageEvent."""
    events: list[MessageEvent] = []
    rows = list(csv.DictReader(csv_path.read_text(errors="replace").splitlines()))

    for row in rows:
        ts_str = (row.get("Timestamp") or "").strip()
        data = (row.get("Data") or "").strip()

        if not ts_str or not data:
            continue

        ts = parse_timestamp(ts_str)
        if not ts:
            continue

        # Identifica el tipo de mensaje
        kind = "unknown"
        rssi = None
        payload = ""

        if "Mensaje recibido:" in data:
            kind = "message"
            payload = data.split("Mensaje recibido:", 1)[1].strip()
            if payload.startswith("b'") and payload.endswith("'"):
                payload = payload[2:-1]
        elif "RSSI:" in data:
            kind = "rssi"
            try:
                rssi = int(data.split("RSSI:", 1)[1].strip())
            except Exception:
                pass
        else:
            continue

        events.append(MessageEvent(timestamp=ts, kind=kind, rssi=rssi, payload=payload))

    return events


def enrich_events(events: list[MessageEvent]) -> list[MessageEvent]:
    """Asocia valores RSSI a los mensajes anteriores para calcular latencia y PDR."""
    enriched: list[MessageEvent] = []

    for i, event in enumerate(events):
        if event.kind == "message":
            # Busca el RSSI más cercano después de este mensaje
            rssi_val = None
            for j in range(i + 1, min(i + 5, len(events))):
                if events[j].kind == "rssi" and events[j].rssi is not None:
                    rssi_val = events[j].rssi
                    break
            enriched.append(
                MessageEvent(
                    timestamp=event.timestamp,
                    kind=event.kind,
                    rssi=rssi_val,
                    payload=event.payload,
                )
            )
        elif event.kind == "rssi":
            continue
        else:
            enriched.append(event)

    return enriched


def classify_message(payload: str) -> str:
    """Clasifica un mensaje en 'counter', 'control' u 'otros'."""
    payload = payload.strip()
    if payload in {"1111", "0000"}:
        return "control"
    if "QUE SE DICE" in payload or "DICE" in payload:
        return "counter"
    return "other"


def calculate_metrics(
    events: list[MessageEvent], window_seconds: int = 10
) -> tuple[list[datetime], list[float], list[float], list[float]]:
    """Calcula PDR, latencia promedio y RSSI promedio por ventanas de tiempo."""

    if not events:
        return [], [], [], []

    start_time = events[0].timestamp
    end_time = events[-1].timestamp
    total_seconds = int((end_time - start_time).total_seconds())

    windows: list[datetime] = []
    pdr_values: list[float] = []
    latency_values: list[float] = []
    rssi_values: list[float] = []

    for window_start_offset in range(0, total_seconds + window_seconds, window_seconds):
        window_start = start_time.timestamp() + window_start_offset
        window_end = window_start + window_seconds

        # Filtra eventos en esta ventana
        window_events = [
            e for e in events
            if window_start <= e.timestamp.timestamp() < window_end
        ]

        if not window_events:
            continue

        windows.append(datetime.fromtimestamp(window_start))

        # PDR: paquetes con RSSI / total de mensajes
        messages_with_rssi = sum(1 for e in window_events if e.kind == "message" and e.rssi is not None)
        total_messages = sum(1 for e in window_events if e.kind == "message")
        pdr = (messages_with_rssi / total_messages * 100) if total_messages > 0 else 0
        pdr_values.append(pdr)

        # Latencia aproximada: varianza de timestamps (en ms)
        if len(window_events) > 1:
            timestamps = [e.timestamp.timestamp() for e in window_events]
            latency = (max(timestamps) - min(timestamps)) * 1000
            latency_values.append(max(0, latency))
        else:
            latency_values.append(0)

        # RSSI promedio
        rssi_vals = [e.rssi for e in window_events if e.rssi is not None]
        if rssi_vals:
            rssi_avg = sum(rssi_vals) / len(rssi_vals)
            rssi_values.append(rssi_avg)
        else:
            rssi_values.append(0)

    return windows, pdr_values, latency_values, rssi_values


def plot_metrics(
    csv_files: list[Path],
    output_dir: Path,
    distance_m: int | None = None,
    conditions: str | None = None,
) -> None:
    """Genera gráficos de PDR, latencia y RSSI para cada archivo y combinado."""

    output_dir.mkdir(parents=True, exist_ok=True)

    all_windows: list[datetime] = []
    all_pdr: list[float] = []
    all_latency: list[float] = []
    all_rssi: list[float] = []

    file_metrics: dict[str, tuple[list[datetime], list[float], list[float], list[float]]] = {}

    for csv_file in csv_files:
        events = read_events(csv_file)
        events = enrich_events(events)

        windows, pdr, latency, rssi = calculate_metrics(events, window_seconds=10)
        file_metrics[csv_file.stem] = (windows, pdr, latency, rssi)

        # Acumula para el gráfico combinado
        all_windows.extend(windows)
        all_pdr.extend(pdr)
        all_latency.extend(latency)
        all_rssi.extend(rssi)

    # Gráficos por archivo
    for filename, (windows, pdr, latency, rssi) in file_metrics.items():
        if not windows:
            continue

        fig = plt.figure(figsize=(14, 10))
        gs = GridSpec(3, 1, figure=fig, hspace=0.3)

        # PDR
        ax_pdr = fig.add_subplot(gs[0])
        ax_pdr.plot(windows, pdr, marker="o", color="green", linewidth=2, markersize=6, label="PDR")
        ax_pdr.set_ylabel("PDR (%)", fontsize=11, fontweight="bold")
        ax_pdr.set_ylim([0, 105])
        ax_pdr.grid(True, alpha=0.3)
        ax_pdr.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
        ax_pdr.legend(loc="best")

        # Latencia
        ax_latency = fig.add_subplot(gs[1])
        ax_latency.plot(windows, latency, marker="s", color="orange", linewidth=2, markersize=6, label="Latencia")
        ax_latency.set_ylabel("Latencia (ms)", fontsize=11, fontweight="bold")
        ax_latency.grid(True, alpha=0.3)
        ax_latency.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
        ax_latency.legend(loc="best")

        # RSSI
        ax_rssi = fig.add_subplot(gs[2])
        ax_rssi.plot(windows, rssi, marker="^", color="blue", linewidth=2, markersize=6, label="RSSI")
        ax_rssi.set_ylabel("RSSI (dBm)", fontsize=11, fontweight="bold")
        ax_rssi.set_xlabel("Tiempo", fontsize=11, fontweight="bold")
        ax_rssi.grid(True, alpha=0.3)
        ax_rssi.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))
        ax_rssi.legend(loc="best")

        plt.xticks(rotation=45)

        title_parts = [f"Archivo: {filename}"]
        if distance_m is not None:
            title_parts.append(f"Distancia: {distance_m} m")
        if conditions:
            title_parts.append(f"Condiciones: {conditions}")
        fig.suptitle(" | ".join(title_parts), fontsize=13, fontweight="bold")

        plt.tight_layout()
        plt.savefig(output_dir / f"grafico_{filename}.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"Guardado: {output_dir}/grafico_{filename}.png")

    # Gráfico combinado si hay múltiples archivos
    if len(file_metrics) > 1 and all_windows:
        fig = plt.figure(figsize=(14, 10))
        gs = GridSpec(3, 1, figure=fig, hspace=0.3)

        ax_pdr = fig.add_subplot(gs[0])
        ax_pdr.plot(all_windows, all_pdr, marker="o", color="green", linewidth=2, markersize=5, alpha=0.7)
        ax_pdr.set_ylabel("PDR (%)", fontsize=11, fontweight="bold")
        ax_pdr.set_ylim([0, 105])
        ax_pdr.grid(True, alpha=0.3)
        ax_pdr.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))

        ax_latency = fig.add_subplot(gs[1])
        ax_latency.plot(all_windows, all_latency, marker="s", color="orange", linewidth=2, markersize=5, alpha=0.7)
        ax_latency.set_ylabel("Latencia (ms)", fontsize=11, fontweight="bold")
        ax_latency.grid(True, alpha=0.3)
        ax_latency.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))

        ax_rssi = fig.add_subplot(gs[2])
        ax_rssi.plot(all_windows, all_rssi, marker="^", color="blue", linewidth=2, markersize=5, alpha=0.7)
        ax_rssi.set_ylabel("RSSI (dBm)", fontsize=11, fontweight="bold")
        ax_rssi.set_xlabel("Tiempo", fontsize=11, fontweight="bold")
        ax_rssi.grid(True, alpha=0.3)
        ax_rssi.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S"))

        plt.xticks(rotation=45)

        title_parts = ["Resumen combinado: PDR, Latencia y RSSI"]
        if distance_m is not None:
            title_parts.append(f"Distancia: {distance_m} m")
        if conditions:
            title_parts.append(f"Condiciones: {conditions}")
        fig.suptitle(" | ".join(title_parts), fontsize=13, fontweight="bold")

        plt.tight_layout()
        plt.savefig(output_dir / "grafico_combinado.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"Guardado: {output_dir}/grafico_combinado.png")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Genera gráficos de PDR, latencia y RSSI a partir de datos de Comunicaciones."
    )
    parser.add_argument("--input-dir", default=".", help="Directorio con los archivos datos*.csv")
    parser.add_argument("--output-dir", default="salidas", help="Directorio de salida para gráficos")
    parser.add_argument("--distance-m", type=int, default=None, help="Distancia en metros entre transmisor y receptor")
    parser.add_argument("--conditions", default=None, help="Descripción de las condiciones de la transmisión")
    args = parser.parse_args()

    input_dir = Path(args.input_dir).resolve()
    output_dir = Path(args.output_dir).resolve()

    csv_files = sorted(input_dir.glob("datos*.csv"))
    if not csv_files:
        raise SystemExit(f"No se encontraron archivos datos*.csv en {input_dir}")

    plot_metrics(csv_files, output_dir, distance_m=args.distance_m, conditions=args.conditions)

    print(f"\nGráficos guardados en: {output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

