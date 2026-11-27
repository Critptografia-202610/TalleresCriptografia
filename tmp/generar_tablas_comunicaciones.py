#!/usr/bin/env python3
"""Genera tablas limpias a partir de los CSV de Comunicaciones.

El script procesa los archivos `datos*.csv` ubicados en el directorio de entrada,
limpia las cadenas que vienen como `b'...'`, corrige mensajes corruptos cuando es
posible y genera:

- `tablas_detalladas.csv`: una fila por mensaje recibido.
- `tablas_por_ciclo.csv`: una fila por ciclo de transmisión (contador, 1111, 0000).
- `resumen_por_archivo.csv`: métricas básicas por archivo.
- `reporte_tablas.md`: un pequeño informe en Markdown con las tablas resumen.

Uso típico desde `tmp`:

    python3 generar_tablas_comunicaciones.py

Opcionalmente:

    python3 generar_tablas_comunicaciones.py --input-dir . --output-dir salidas
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from openpyxl import Workbook  # type: ignore[import-not-found]
from openpyxl.styles import Font  # type: ignore[import-not-found]


MESSAGE_PREFIX = "Mensaje recibido:"
RSSI_PREFIX = "RSSI:"
EXPECTED_SEQUENCE = ("counter", "on", "off")


@dataclass
class RawRecord:
    source_file: str
    row_index: int
    timestamp: str
    raw_data: str
    message_payload: str
    rssi: int | None
    payload_kind: str
    payload_number: int | None
    cleaned_message: str
    clean_status: str


@dataclass
class EnrichedRecord:
    source_file: str
    cycle_index: int
    slot_index: int
    timestamp: str
    original_message: str
    cleaned_message: str
    expected_kind: str
    detected_kind: str
    clean_status: str
    rssi: int | None
    raw_data: str


COUNTER_RE = re.compile(r"(?:QUE\s+SE\s+DICE|UE\s+SE\s+DICE|SE\s+DICE)\s*(\d+)", re.IGNORECASE)
ONLY_DIGITS_RE = re.compile(r"^\d+$")
CONTROL_RE = re.compile(r"^(1111|0000)$")
PRINTABLE_RE = re.compile(r"[\x20-\x7EÁÉÍÓÚÜÑáéíóúüñ¿¡]+")


def decode_cell(cell: str) -> str:
    cell = (cell or "").strip()
    if not cell:
        return ""

    if (cell.startswith("b'") and cell.endswith("'")) or (cell.startswith('b"') and cell.endswith('"')):
        try:
            value = ast.literal_eval(cell)
            if isinstance(value, bytes):
                text = value.decode("utf-8", errors="ignore")
            else:
                text = str(value)
        except Exception:
            text = cell[2:-1]
    else:
        text = cell

    # Elimina controles y normaliza espacios.
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_message_payload(cell: str) -> str:
    text = decode_cell(cell)
    if not text.startswith(MESSAGE_PREFIX):
        return ""
    return text.split(MESSAGE_PREFIX, 1)[1].strip()


def extract_rssi(cell: str) -> int | None:
    text = decode_cell(cell)
    if not text.startswith(RSSI_PREFIX):
        return None
    match = re.search(r"-?\d+", text)
    return int(match.group(0)) if match else None


def sanitize_message_payload(payload: str) -> tuple[str, str, int | None]:
    """Limpia un payload y clasifica su contenido.

    Retorna (mensaje_limpio, tipo_detectado, numero_extraido).
    """
    cleaned = decode_cell(payload)

    if not cleaned:
        return "", "unknown", None

    control_match = CONTROL_RE.fullmatch(cleaned)
    if control_match:
        return control_match.group(1), "control", None

    counter_match = COUNTER_RE.search(cleaned)
    if counter_match:
        number = int(counter_match.group(1))
        return f"QUE SE DICE {number}", "counter", number

    digits_match = ONLY_DIGITS_RE.fullmatch(cleaned)
    if digits_match:
        return cleaned, "numeric", int(cleaned)

    # Conserva una versión legible para los casos parcialmente corruptos.
    readable = re.sub(r"\s+", " ", cleaned).strip()
    if readable.startswith("UE SE DICE "):
        maybe_number = re.search(r"(\d+)", readable)
        if maybe_number:
            number = int(maybe_number.group(1))
            return f"QUE SE DICE {number}", "counter", number

    if "SE DICE" in readable:
        maybe_number = re.search(r"(\d+)", readable)
        if maybe_number:
            number = int(maybe_number.group(1))
            return f"QUE SE DICE {number}", "counter", number

    # Si no se puede reconstruir, se deja una cadena depurada pero marcada como dudosa.
    printable_parts = PRINTABLE_RE.findall(readable)
    fallback = " ".join(part.strip() for part in printable_parts).strip()
    fallback = re.sub(r"\s+", " ", fallback)
    return fallback or "[CORRUPTO]", "unknown", None


def guess_message_kind(cleaned_message: str) -> str:
    """Clasifica el mensaje limpio sin asumir alineación por índice."""
    if CONTROL_RE.fullmatch(cleaned_message):
        return "control"
    if COUNTER_RE.search(cleaned_message):
        return "counter"
    return "unknown"


def read_raw_records(csv_path: Path) -> list[RawRecord]:
    rows = list(csv.DictReader(csv_path.read_text(errors="replace").splitlines()))
    records: list[RawRecord] = []

    for idx, row in enumerate(rows):
        timestamp = (row.get("Timestamp") or "").strip()
        raw_data = (row.get("Data") or "").strip()
        decoded = decode_cell(raw_data)

        if not decoded:
            continue

        if decoded.startswith(MESSAGE_PREFIX):
            payload = extract_message_payload(raw_data)
            cleaned, kind, number = sanitize_message_payload(payload)
            records.append(
                RawRecord(
                    source_file=csv_path.name,
                    row_index=idx + 2,
                    timestamp=timestamp,
                    raw_data=raw_data,
                    message_payload=payload,
                    rssi=None,
                    payload_kind=kind,
                    payload_number=number,
                    cleaned_message=cleaned,
                    clean_status="ok" if cleaned == payload else "normalized",
                )
            )
            continue

        if decoded.startswith(RSSI_PREFIX):
            rssi = extract_rssi(raw_data)
            if records and records[-1].rssi is None and records[-1].source_file == csv_path.name:
                # Asociamos el RSSI al mensaje anterior si todavía no tiene uno.
                prev = records[-1]
                records[-1] = RawRecord(
                    source_file=prev.source_file,
                    row_index=prev.row_index,
                    timestamp=prev.timestamp or timestamp,
                    raw_data=prev.raw_data,
                    message_payload=prev.message_payload,
                    rssi=rssi,
                    payload_kind=prev.payload_kind,
                    payload_number=prev.payload_number,
                    cleaned_message=prev.cleaned_message,
                    clean_status=prev.clean_status,
                )
            else:
                # RSSI huérfano: se conserva para no perder datos, pero sin mensaje asociado.
                records.append(
                    RawRecord(
                        source_file=csv_path.name,
                        row_index=idx + 2,
                        timestamp=timestamp,
                        raw_data=raw_data,
                        message_payload="",
                        rssi=rssi,
                        payload_kind="orphan_rssi",
                        payload_number=None,
                        cleaned_message="[SIN MENSAJE PREVIO]",
                        clean_status="orphan",
                    )
                )
            continue

        # Cualquier otra línea se registra como ruido para no ignorarla por completo.
        records.append(
            RawRecord(
                source_file=csv_path.name,
                row_index=idx + 2,
                timestamp=timestamp,
                raw_data=raw_data,
                message_payload=decoded,
                rssi=None,
                payload_kind="noise",
                payload_number=None,
                cleaned_message=decoded,
                clean_status="noise",
            )
        )

    return records


def build_cycles(records: Iterable[RawRecord]) -> list[list[RawRecord]]:
    """Agrupa los mensajes en ciclos a partir de mensajes no control.

    Cada ciclo esperado contiene un mensaje contador seguido por 1111 y 0000.
    Los mensajes corruptos del contador se tratan como inicio de nuevo ciclo.
    """
    cycles: list[list[RawRecord]] = []
    current: list[RawRecord] = []

    for record in records:
        if record.payload_kind in {"orphan_rssi", "noise"}:
            continue

        kind = guess_message_kind(record.cleaned_message)

        if kind == "control":
            if not current:
                current = [record]
                continue

            current.append(record)
            if len(current) == 3:
                cycles.append(current)
                current = []
            continue

        # Todo mensaje no control se interpreta como inicio de ciclo.
        if current:
            cycles.append(current)
        current = [record]

    if current:
        cycles.append(current)

    return cycles


def infer_counter_base(cycles: Iterable[list[RawRecord]]) -> int | None:
    offsets: Counter[int] = Counter()
    for idx, cycle in enumerate(cycles):
        if not cycle:
            continue

        first = cycle[0]
        if first.payload_kind != "counter" or first.payload_number is None:
            continue

        offsets[first.payload_number - idx] += 1

    if not offsets:
        return None
    return offsets.most_common(1)[0][0]


def enrich_cycles(cycles: list[list[RawRecord]], counter_base: int | None) -> list[EnrichedRecord]:
    enriched: list[EnrichedRecord] = []

    for cycle_index, cycle in enumerate(cycles):
        for slot_index, record in enumerate(cycle):
            expected_kind = EXPECTED_SEQUENCE[slot_index] if slot_index < len(EXPECTED_SEQUENCE) else "extra"
            cleaned_message = record.cleaned_message
            detected_kind = guess_message_kind(record.cleaned_message)
            clean_status = record.clean_status

            if expected_kind == "counter":
                if record.payload_kind == "counter" and record.payload_number is not None:
                    cleaned_message = f"QUE SE DICE {record.payload_number}"
                    detected_kind = "counter"
                elif counter_base is not None:
                    cleaned_message = f"QUE SE DICE {counter_base + cycle_index}"
                    detected_kind = "counter"
                    clean_status = "repaired"
            elif expected_kind == "on":
                if cleaned_message != "1111":
                    clean_status = "repaired" if cleaned_message not in {"", "[CORRUPTO]"} else clean_status
                cleaned_message = "1111"
                detected_kind = "control"
            elif expected_kind == "off":
                if cleaned_message != "0000":
                    clean_status = "repaired" if cleaned_message not in {"", "[CORRUPTO]"} else clean_status
                cleaned_message = "0000"
                detected_kind = "control"

            enriched.append(
                EnrichedRecord(
                    source_file=record.source_file,
                    cycle_index=cycle_index,
                    slot_index=slot_index,
                    timestamp=record.timestamp,
                    original_message=record.message_payload,
                    cleaned_message=cleaned_message,
                    expected_kind=expected_kind,
                    detected_kind=detected_kind,
                    clean_status=clean_status,
                    rssi=record.rssi,
                    raw_data=record.raw_data,
                )
            )

    return enriched


def write_csv(path: Path, rows: list[dict[str, object]], headers: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=headers)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_xlsx(path: Path, sheets: list[tuple[str, list[str], list[dict[str, object]]]]) -> None:
    """Escribe un libro Excel con una hoja por tabla."""
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    default_sheet = wb.active
    wb.remove(default_sheet)

    header_font = Font(bold=True)

    for sheet_name, headers, rows in sheets:
        ws = wb.create_sheet(title=sheet_name)
        ws.append(headers)
        for cell in ws[1]:
            cell.font = header_font

        for row in rows:
            ws.append([row.get(header, "") for header in headers])

        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

        for col_cells in ws.columns:
            values = ["" if cell.value is None else str(cell.value) for cell in col_cells]
            width = min(max((len(v) for v in values), default=0) + 2, 40)
            ws.column_dimensions[col_cells[0].column_letter].width = width

    wb.save(path)


def write_markdown_table(headers: list[str], rows: list[dict[str, object]]) -> str:
    def cell(value: object) -> str:
        text = "" if value is None else str(value)
        text = text.replace("|", r"\|")
        text = text.replace("\n", " ")
        return text

    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(cell(row.get(h, "")) for h in headers) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera tablas limpias a partir de los CSV de Comunicaciones.")
    parser.add_argument("--input-dir", default=".", help="Directorio con los archivos datos*.csv")
    parser.add_argument("--output-dir", default="salidas", help="Directorio de salida")
    args = parser.parse_args()

    input_dir = Path(args.input_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_files = sorted(input_dir.glob("datos*.csv"))
    if not csv_files:
        raise SystemExit(f"No se encontraron archivos datos*.csv en {input_dir}")

    detailed_rows: list[dict[str, object]] = []
    cycle_rows: list[dict[str, object]] = []
    summary_rows: list[dict[str, object]] = []
    md_sections: list[str] = []

    for csv_file in csv_files:
        raw_records = read_raw_records(csv_file)
        records = [record for record in raw_records if record.payload_kind not in {"orphan_rssi", "noise"}]

        # Fila por mensaje.
        for record in records:
            detailed_rows.append(
                {
                    "archivo": record.source_file,
                    "mensaje_nro": len(detailed_rows) + 1,
                    "timestamp": record.timestamp,
                    "mensaje_original": record.message_payload,
                    "mensaje_limpio": record.cleaned_message,
                    "tipo_detectado": record.payload_kind,
                    "estado_limpieza": record.clean_status,
                    "rssi": record.rssi if record.rssi is not None else "",
                }
            )

        # Fila por bloque consecutivo de tres mensajes en el flujo bruto.
        for block_index in range(0, len(records), 3):
            group = records[block_index:block_index + 3]
            padded = group + [None] * (3 - len(group))
            cycle_rows.append(
                {
                    "archivo": csv_file.name,
                    "bloque": block_index // 3,
                    "timestamp": group[0].timestamp if group else "",
                    "mensaje_1": padded[0].cleaned_message if padded[0] else "",
                    "tipo_1": padded[0].payload_kind if padded[0] else "",
                    "rssi_1": padded[0].rssi if padded[0] and padded[0].rssi is not None else "",
                    "mensaje_2": padded[1].cleaned_message if padded[1] else "",
                    "tipo_2": padded[1].payload_kind if padded[1] else "",
                    "rssi_2": padded[1].rssi if padded[1] and padded[1].rssi is not None else "",
                    "mensaje_3": padded[2].cleaned_message if padded[2] else "",
                    "tipo_3": padded[2].payload_kind if padded[2] else "",
                    "rssi_3": padded[2].rssi if padded[2] and padded[2].rssi is not None else "",
                }
            )

        total_messages = len(records)
        repaired_messages = sum(1 for item in records if item.clean_status != "ok")
        corrupt_messages = sum(1 for item in records if item.payload_kind == "unknown")
        empty_rssi = sum(1 for item in records if item.rssi is None)
        counter_messages = sum(1 for item in records if item.payload_kind == "counter")
        control_messages = sum(1 for item in records if item.payload_kind == "control")
        rssi_values = [item.rssi for item in records if item.rssi is not None]

        summary_rows.append(
            {
                "archivo": csv_file.name,
                "mensajes_totales": total_messages,
                "mensajes_contador": counter_messages,
                "mensajes_control": control_messages,
                "mensajes_corregidos": repaired_messages,
                "mensajes_corruptos": corrupt_messages,
                "rssi_faltantes": empty_rssi,
                "rssi_promedio": round(sum(rssi_values) / len(rssi_values), 2) if rssi_values else "",
                "rssi_min": min(rssi_values) if rssi_values else "",
                "rssi_max": max(rssi_values) if rssi_values else "",
                "bloques": (len(records) + 2) // 3,
            }
        )

        md_sections.append(
            f"## {csv_file.name}\n\n"
            + write_markdown_table(
                ["bloque", "timestamp", "mensaje_1", "tipo_1", "rssi_1", "mensaje_2", "tipo_2", "rssi_2", "mensaje_3", "tipo_3", "rssi_3"],
                cycle_rows[-((len(records) + 2) // 3):],
            )
        )

    detailed_headers = [
        "archivo",
        "mensaje_nro",
        "timestamp",
        "mensaje_original",
        "mensaje_limpio",
        "tipo_detectado",
        "estado_limpieza",
        "rssi",
    ]
    cycle_headers = [
        "archivo",
        "bloque",
        "timestamp",
        "mensaje_1",
        "tipo_1",
        "rssi_1",
        "mensaje_2",
        "tipo_2",
        "rssi_2",
        "mensaje_3",
        "tipo_3",
        "rssi_3",
    ]
    summary_headers = [
        "archivo",
        "mensajes_totales",
        "mensajes_contador",
        "mensajes_control",
        "mensajes_corregidos",
        "mensajes_corruptos",
        "rssi_faltantes",
        "rssi_promedio",
        "rssi_min",
        "rssi_max",
        "bloques",
    ]

    write_csv(output_dir / "tablas_detalladas.csv", detailed_rows, detailed_headers)
    write_csv(output_dir / "tablas_por_ciclo.csv", cycle_rows, cycle_headers)
    write_csv(output_dir / "resumen_por_archivo.csv", summary_rows, summary_headers)
    write_xlsx(
        output_dir / "tablas_comunicaciones.xlsx",
        [
            ("detalle", detailed_headers, detailed_rows),
            ("bloques", cycle_headers, cycle_rows),
            ("resumen", summary_headers, summary_rows),
        ],
    )

    md_report = [
        "# Tablas de Comunicaciones",
        "",
        "Este reporte se generó a partir de los archivos `datos*.csv` del directorio de entrada.",
        "",
        "## Resumen por archivo",
        "",
        write_markdown_table(summary_headers, summary_rows),
        "",
        "## Tablas por ciclo",
        "",
    ]
    md_report.extend(md_sections)
    (output_dir / "reporte_tablas.md").write_text("\n".join(md_report) + "\n", encoding="utf-8")

    print(f"Archivos generados en: {output_dir}")
    print("- tablas_detalladas.csv")
    print("- tablas_por_ciclo.csv")
    print("- resumen_por_archivo.csv")
    print("- tablas_comunicaciones.xlsx")
    print("- reporte_tablas.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())




