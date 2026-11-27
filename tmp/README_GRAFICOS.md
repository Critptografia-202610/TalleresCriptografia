# Requisito Gráfico: PDR, Latencia y RSSI

Este directorio contiene scripts que automatizan la generación de gráficos de desempeño para transmisiones LoRa.

## Scripts disponibles

### 1. `generar_tablas_comunicaciones.py`
Limpia los datos crudos de `datos*.csv` y genera tablas tabulares (CSV, Excel, Markdown).

**Uso:**
```bash
python3 generar_tablas_comunicaciones.py [--input-dir .] [--output-dir salidas]
```

**Salida:**
- `salidas/tablas_detalladas.csv` – Un registro por mensaje recibido
- `salidas/tablas_por_ciclo.csv` – Bloques de 3 mensajes
- `salidas/resumen_por_archivo.csv` – Métricas resumidas por archivo
- `salidas/tablas_comunicaciones.xlsx` – Libro Excel con 3 hojas
- `salidas/reporte_tablas.md` – Reporte en Markdown

---

### 2. `graficar_comunicaciones.py`
Genera gráficos **sin tablas** de PDR (%), Latencia (ms) y RSSI (dBm) vs. tiempo.

**Uso básico:**
```bash
python3 graficar_comunicaciones.py [--input-dir .] [--output-dir salidas]
```

**Uso con anotaciones (como requiere el enunciado):**
```bash
python3 graficar_comunicaciones.py \
  --input-dir . \
  --output-dir salidas \
  --distance-m 25 \
  --conditions "Patio libre de interferencias"
```

**Parámetros:**
- `--distance-m`: Distancia en metros entre transmisor y receptor
- `--conditions`: Descripción de las condiciones ambientales y electromagnéticas

**Salida:**
- `grafico_datos1.png` – Gráfico para `datos1.csv`
- `grafico_datos2.png` – Gráfico para `datos2.csv`
- `grafico_datos3.png` – Gráfico para `datos3.csv`
- `grafico_datos4.png` – Gráfico para `datos4.csv`
- `grafico_combinado.png` – Resumen combinado de todos los archivos

Cada gráfico contiene **3 subgráficos**:
1. **PDR (%)** – Línea verde con marcadores circulares
2. **Latencia (ms)** – Línea naranja con marcadores cuadrados
3. **RSSI (dBm)** – Línea azul con marcadores triangulares

**Las métricas se calculan en ventanas de 10 segundos.**

---

## Flujo típico de trabajo

### Paso 1: Recolectar datos (en los microcontroladores)
Ejecuta el código de Python del enunciado en el Arduino para guardar los datos en un CSV.
El archivo debe llamarse `datos.csv` y transferirlo a este directorio como `datos1.csv`.

### Paso 2: Generar tablas limpias
```bash
python3 generar_tablas_comunicaciones.py
```

Esto produce `salidas/` con CSVs, Excel y Markdown.

### Paso 3: Generar gráficos con anotaciones
Para cumplir con el requisito del enunciado:

```bash
python3 graficar_comunicaciones.py \
  --distance-m <DISTANCIA_EN_METROS> \
  --conditions "<DESCRIPCIÓN_LUGAR_Y_CONDICIONES>"
```

**Ejemplo:**
```bash
python3 graficar_comunicaciones.py \
  --distance-m 50 \
  --conditions "Espacio abierto frente a la universidad, sin edificios ni montañas cercanas"
```

Esto genera gráficos en `salidas/` con el título anotado con distancia y condiciones.

---

## Requisitos

Instala las dependencias:
```bash
pip install -r ../requirements.txt
```

O manualmente:
```bash
pip install numpy openpyxl matplotlib
```

---

## Ejemplo de salida esperada

El gráfico combinado muestra:
- Eje X: Tiempo (formato HH:MM:SS)
- Eje Y izquierda (PDR): 0–100%
- Eje Y central (Latencia): en milisegundos
- Eje Y derecha (RSSI): en dBm

Cada gráfico incluye en el título:
- Nombre del archivo (ej. "datos1")
- **Distancia entre transmisor y receptor (en metros)**
- **Condiciones de transmisión (ambientales, electromagnéticas)**

---

## Notas

- Los gráficos **evitan el uso de tablas**, como requiere el enunciado.
- Se actualizan automáticamente si recolectas nuevos datos.
- Puedes generar gráficos para diferentes distancias y lugares ejecutando el script múltiples veces con distintos parámetros.
- Los archivos PNG incluyen toda la información necesaria para documentar el experimento.

