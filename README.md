# AI AR Reconciliation Workflow Engine

Python backend assignment for an asynchronous Accounts Receivable reconciliation workflow engine. The focus is orchestration, persistence, retries, resumability, parallel execution, and duplicate-safe submissions rather than ML accuracy.

## What It Does

- Processes AR records through modular stages: `ingestion`, `matching`, `validation`, and `decision_routing`.
- Persists workflow state in SQLite with SQLAlchemy.
- Retries randomly failing stages and resumes from the last successful stage.
- Handles duplicate submissions through deterministic idempotency keys.
- Runs records sequentially through each workflow, and runs batch workflows concurrently with `asyncio`.
- Exposes both a FastAPI backend and a CLI.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If activation is blocked by PowerShell policy, run commands with the environment Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run The API

```powershell
uvicorn ar_reconciliation.api:app --reload
```

Open:

- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

Submit one record:

```powershell
curl -X POST http://127.0.0.1:8000/workflows/submit `
  -H "Content-Type: application/json" `
  -d "{\"record\":{\"invoice_id\":\"INV-1001\",\"customer_id\":\"CUST-001\",\"amount\":1250.00,\"payment_amount\":1250.00,\"payment_reference\":\"PAY-9001\"}}"
```

## CLI Usage

Initialize the database:

```powershell
python -m ar_reconciliation.cli init-db
```

Run bundled sample records:

```powershell
python -m ar_reconciliation.cli run-sample
```

Show decision summary:

```powershell
python -m ar_reconciliation.cli summary
```

Import any CSV:

```powershell
python -m ar_reconciliation.cli import-csv data/sample_ar_records.csv
```

## Kaggle Dataset

The assignment dataset is:

```text
asiryi/ai-powered-erp-ar-reconciliation
```

Install and configure Kaggle credentials:

```powershell
pip install kaggle
mkdir $env:USERPROFILE\.kaggle
```

Place `kaggle.json` from your Kaggle account at:

```text
C:\Users\<you>\.kaggle\kaggle.json
```

Download the dataset:

```powershell
python -m ar_reconciliation.cli download-kaggle --dataset asiryi/ai-powered-erp-ar-reconciliation --output data/raw
```

Then import the relevant CSV:

```powershell
python -m ar_reconciliation.cli import-csv data/raw/<dataset-file>.csv
```

If Kaggle credentials are unavailable, the included `data/sample_ar_records.csv` demonstrates the full workflow and is used by tests.

## Workflow Design

Each workflow row stores:

- `status`: `pending`, `running`, `retrying`, `completed`, or `failed`
- `current_stage`: the next stage to run
- `completed_stages`: successful stages already completed
- `retry_counts`: retries per stage
- `stage_results`: stage-level output and diagnostics
- `decision`: final routing result
- `idempotency_key`: stable key that prevents duplicate conflicting workflows

On retry or resume, the engine starts at `current_stage`; it never repeats completed stages unless a new idempotency key creates a new workflow.

## Testing

```powershell
python -m pytest
```

The tests cover idempotency, stage retry/resume behavior, decision routing, and concurrent batch processing.

## GitHub Submission

Expected publish flow:

```powershell
git init
git add .
git commit -m "Build AR reconciliation workflow engine"
gh auth login
gh repo create ai-ar-reconciliation-workflow --public --source . --remote origin --push
```

