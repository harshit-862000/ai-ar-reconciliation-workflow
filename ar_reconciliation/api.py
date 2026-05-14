from __future__ import annotations

from fastapi import BackgroundTasks, FastAPI, HTTPException

from ar_reconciliation.database import SessionLocal, init_db
from ar_reconciliation.engine import WorkflowEngine
from ar_reconciliation.schemas import BatchSubmitRequest, SubmitRequest, SummaryResponse, WorkflowResponse

app = FastAPI(title="AI AR Reconciliation Workflow Engine", version="0.1.0")
engine = WorkflowEngine(SessionLocal)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/workflows/submit", response_model=WorkflowResponse)
async def submit_workflow(payload: SubmitRequest, background_tasks: BackgroundTasks):
    result = await engine.submit(
        payload.record,
        idempotency_key=payload.idempotency_key,
        process_now=payload.process_now,
    )
    if not payload.process_now:
        background_tasks.add_task(engine.run_workflow, result["id"])
    return result


@app.post("/workflows/batch", response_model=list[WorkflowResponse])
async def submit_batch(payload: BatchSubmitRequest, background_tasks: BackgroundTasks):
    result = await engine.submit_batch(payload.records, process_now=payload.process_now)
    if not payload.process_now:
        for workflow in result:
            background_tasks.add_task(engine.run_workflow, workflow["id"])
    return result


@app.get("/workflows", response_model=list[WorkflowResponse])
def list_workflows(limit: int = 100):
    return engine.list_workflows(limit=limit)


@app.get("/workflows/summary", response_model=SummaryResponse)
def summary():
    return engine.summary()


@app.get("/workflows/{workflow_id}", response_model=WorkflowResponse)
def get_workflow(workflow_id: int):
    try:
        return engine.get_workflow(workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/workflows/{workflow_id}/retry", response_model=WorkflowResponse)
async def retry_workflow(workflow_id: int):
    try:
        return await engine.retry(workflow_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

