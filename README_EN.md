# DRG/DIP Stay Overrun Alert System

> DRG/DIP Hospital Length of Stay Overrun Early Warning Tool

Subtitle: Automatically alerts which in-hospital events (orders, exams, surgery waits) are driving overruns when patient length of stay approaches DRG/DIP benchmarks, outputting risk lists and adjustment recommendations to help departments act before overrun occurs and reduce hospital DRG losses.

## Core Features

- **DRG Benchmark Day Analysis**: Built-in benchmark days for major DRG types, supports custom extensions
- **Patient Hospital Event Timeline Modeling**: Complete tracking of admission, orders, exams, surgery, consultations and other full-process events
- **Overrun Risk Scoring**: Intelligent calculation of overrun risk levels (High/Medium/Low)
- **LLM Narrative Report Generation**: Automatically generates overrun cause attribution and remediation recommendations (requires OpenAI API configuration)
- **Console-Friendly CLI**: Supports dry-run and sample data, experience full functionality without preparing real data

## Tech Stack

- **Python**: Data processing, rule engine, LLM report generation
- **TypeScript/Node.js**: CLI command-line interface

## Quick Start

### Install Dependencies

```bash
# Python dependencies
pip install -r requirements.txt

# Node.js dependencies
npm install
```

### Experience Full Functionality (dry-run)

```bash
# Demo using built-in sample data
npx ts-node src/cli.ts scan --dry-run

# Batch alert list
npx ts-node src/cli.ts list --dry-run

# View interactive dashboard
npx ts-node src/cli.ts dashboard --open
```

## Usage Examples

```bash
# Scan single patient alert details
npx ts-node src/cli.ts scan --patient-id P001 --date 2026-03-29

# Batch alert list (sorted by risk)
npx ts-node src/cli.ts list --date 2026-03-29 --sort risk

# Filter by department
npx ts-node src/cli.ts list --filter dept:内科 --sort risk

# Export alert report
npx ts-node src/cli.ts export --format csv --date 2026-03-29

# Generate department daily report
npx ts-node src/cli.ts report --dept 内科 --date 2026-03-29 --format markdown
```

## Output Format Description

### Console Color Output

| Color | Meaning |
|-------|---------|
| Red | High-risk alert (overrun ≥5 days or risk score ≥80) |
| Yellow | Medium-risk alert (overrun 2-4 days or risk score 50-79) |
| Green | Low-risk/Normal (overrun 0-1 days) |

### JSON Output Mode

All commands support `--json` option, outputting structured JSON for programmatic invocation:

```bash
npx ts-node src/cli.ts scan --patient-id P001 --json
```

## Configuration

Configuration file is located at `~/.drg-alert-config.yaml`, default configuration is created automatically on first use.

```yaml
drg_data_path: ./data/drg_benchmark_days.csv  # DRG benchmark data path
patient_data_path: ./data/patient_events.csv  # Patient events data path
alert_threshold_days: 3  # Alert threshold (days before overrun to start alerting)
current_date: "2026-03-29"  # Simulated current date (for testing)
```

Modify configuration:

```bash
# View current configuration
npx ts-node src/cli.ts config --show

# Modify configuration item
npx ts-node src/cli.ts config --set alert_threshold_days=5
```

## DRG Benchmark Data Format

`data/drg_benchmark_days.csv`:

```csv
drg_code,drg_name,benchmark_days,avg_cost,weight,dept_category
FB29,心脏起搏器更换,12,45000,1.5,心血管内科
GC13,腹腔镜胆囊切除,8,28000,1.2,普通外科
...
```

## Patient Events Data Format

`data/patient_events.csv`:

```csv
event_id,patient_id,event_type,event_time,drg_code,dept_name,description,cost,is_milestone
E001,P001,ADMISSION,2026-03-15 09:00,GC13,普通外科,入院,0,true
E002,P001,ORDER,2026-03-15 10:30,GC13,普通外科,长期医嘱：禁食,0,false
...
```

Event Type Enumerations:
- `ADMISSION`: Admission
- `ORDER`: Medical order
- `EXAM`: Examination
- `SURGERY`: Surgery
- `CONSULTATION`: Consultation
- `MEDICATION`: Medication
- `TRANSFER`: Transfer
- `DISCHARGE`: Discharge

## dry-run and --demo Explanation

- `--dry-run`: Run full alert workflow using built-in sample data, suitable for experiencing features
- `--demo`: Directly display example data running results without preparing any data files

```bash
# Equivalent effect
npx ts-node src/cli.ts scan --dry-run
npx ts-node src/cli.ts scan --demo
```

## Data Simulator

Built-in patient data simulator, generates simulated data conforming to real distributions:

```python
from src.patient_simulator import PatientSimulator

simulator = PatientSimulator()
patients = simulator.generate_population(30, drg_distribution={
    "GC13": 0.3,  # 30% cholecystectomy
    "FB29": 0.2,  # 20% pacemaker
    # ...
})
simulator.save_to_csv(patients, "data/patient_events.csv")
```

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
