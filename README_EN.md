# Cross System Timeline Explorer - Cross-System Event Timeline Alignment

## Project Introduction

Cross System Timeline Explorer - reads multi-source data from HIS orders, billing records, nursing notes, lab results, and more, aligns them based on configurable time windows, generates a unified timeline view, automatically flags suspicious breakpoints (time contradictions, data gaps), and outputs discrepancy reports. Provides both CLI and Web visualization interfaces.

## Features

- **Multi-Source Data Loading**: Supports data from various hospital business systems including HIS orders, billing records, nursing notes, and lab results
- **Intelligent Time Alignment**: Multi-source event alignment algorithm based on configurable time windows
- **Anomaly Detection**: Automatically identifies three types of anomalies - GAP (data gap), CONTRADICTION (time conflict), DELAY
- **Interactive Timeline Visualization**: Plotly interactive timeline charts, grouped by patient, different systems color-coded
- **Discrepancy Report Export**: Supports multiple output formats including Text, JSON, CSV, and HTML
- **Web Visualization Interface**: Dash-based interactive web application with data upload, filtering, and export capabilities

## Tech Stack

- Python 3.10+
- pandas - Data processing
- plotly - Timeline visualization
- dash - Web application framework
- pyarrow - High-performance data format
- python-dateutil - Date/time handling
- pytest - Unit testing

## Directory Structure

```
cross-system-timeline/
├── src/
│   ├── config.py          # Configuration management
│   ├── models/             # Data models
│   │   └── event.py       # Unified event model
│   ├── loaders/            # Data loaders
│   │   ├── his_orders.py  # HIS orders loader
│   │   ├── billing.py     # Billing records loader
│   │   ├── nursing.py     # Nursing records loader
│   │   ├── lab.py         # Lab results loader
│   │   └── registry.py    # Loader registry
│   └── engine/             # Core engine
│       ├── aligner.py      # Time alignment engine
│       ├── anomaly.py      # Anomaly detection
│       └── report.py       # Report generation
├── cli/
│   └── main.py             # CLI entry point
├── web/
│   └── app.py              # Web visualization app
├── data/                   # Sample data
├── tests/                  # Test cases
├── config.example.yaml     # Configuration example
├── requirements.txt
└── README.md
```

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### CLI Mode

```bash
# Basic usage
python -m cli.main --data-dir ./data --output ./report.html --format html

# Specify configuration file
python -m cli.main --data-dir ./data --config ./config.yaml --format json

# Verbose output
python -m cli.main --data-dir ./data --verbose
```

### Web Mode

```bash
python -m web.app
# Visit http://127.0.0.1:8050
```

## Data Format

### HIS Orders (his_orders.csv)

| Field | Description |
|-------|-------------|
| patient_id | Patient ID |
| order_id | Order ID |
| order_type | Order Type |
| item_name | Medication/Exam Item Name |
| dept | Ordering Department |
| open_time | Order Open Time |
| exec_time | Execution Time |
| status | Status |

### Billing Records (billing.csv)

| Field | Description |
|-------|-------------|
| patient_id | Patient ID |
| billing_id | Billing Item ID |
| item_code | Item Code |
| item_name | Item Name |
| billing_time | Billing Time |
| quantity | Quantity |
| amount | Amount |
| order_id | Related Order ID |

### Nursing Records (nursing_records.csv)

| Field | Description |
|-------|-------------|
| patient_id | Patient ID |
| record_id | Record ID |
| record_type | Record Type |
| assessment_time | Assessment Time |
| measure | Nursing Intervention |
| vital_signs | Vital Signs |
| nurse_id | Nurse ID |

### Lab Results (lab_results.csv)

| Field | Description |
|-------|-------------|
| patient_id | Patient ID |
| test_id | Test ID |
| test_item | Test Item |
| specimen_type | Specimen Type |
| collect_time | Collection Time |
| report_time | Report Time |
| result_value | Result Value |
| ref_range | Reference Range |
| abnormal_flag | Abnormal Flag |

## Example Output

### CLI Text Output

```
$ python -m cli.main --data-dir ./data --format text --verbose

Cross System Timeline Alignment Explorer v0.1.0
==================================================
Loading data sources: his_orders.csv, billing.csv, nursing_records.csv, lab_results.csv
Data loading complete: 236 events, 22 patients

Starting alignment analysis...
Alignment complete: 195 matched pairs, 41 unmatched events

Anomaly detection results:
  - GAP (data gap): 14
  - CONTRADICTION (time conflict): 22
  - DELAY (delay): 0

Total: 36 anomalies (high severity: 22)
```

### CLI HTML Report

HTML report includes:
- Statistics overview cards (total events, patient count, matched pairs, anomaly count)
- Anomaly type distribution chart (GAP/CONTRADICTION/DELAY)
- Anomaly details table (filterable by type, severity, patient)
- Color coding: severity 1-3 (green), 4-6 (yellow), 7-10 (red)

### Web Interface Preview

Web interface (Dash + Plotly) includes:
- **Overview Tab**: Data source statistics, time range, patient count, anomaly ratio
- **Details Tab**: Interactive timeline, anomaly filter table, export functionality

Timeline visualization features:
- Grouped by patient ID
- Different systems color-coded: HIS (blue), Billing (green), Nursing (orange), Lab (purple)
- Anomaly events marked with red X
- Supports zoom, hover for details, filter by patient/time range

## Configuration

Edit `config.yaml` or override via CLI parameters:

| Parameter | Description | Default |
|-----------|-------------|---------|
| billing_tolerance_minutes | Billing time window tolerance | 30 minutes |
| nursing_tolerance_minutes | Nursing records time window tolerance | 60 minutes |
| lab_tolerance_minutes | Lab results time window tolerance | 240 minutes |

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
