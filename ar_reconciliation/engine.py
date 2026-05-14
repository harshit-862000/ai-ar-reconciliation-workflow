from __future__ import annotations

import asyncio
import hashlib
import json
import random
from collections.abc import Callable
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ar_reconciliation.config import settings
from ar_reconciliation.models import Workflow
from ar_reconciliation.repository import dumps, loads, workflow_to_dict
from ar_reconciliation.stages import STAGES, decision_routing, ingestion, matching, validation


class StageExecutionError(RuntimeError):
    pass


def make_idempotency_key(record: dict[str, Any]) -> str:
    stable = {
        "invoice_id": record.get("invoice_id") or record.get("invoice_number") or record.get("invoice_no"),
        "customer_id": record.get("customer_id") or record.get("customer") or record.get("customer_code"),
        "amount": record.get("amount") or record.get("invoice_amount") or record.get("total_amount"),
        "payment_reference": record.get("payment_reference") or record.get("payment_id") or record.get("receipt_id"),
        "raw": record,
    }
    payload = json.dumps(stable, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class WorkflowEngine:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        failure_probability: float | None = None,
        max_stage_retries: int | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.failure_probability = settings.stage_failure_probability if failure_probability is None else failure_probability
        self.max_stage_retries = settings.max_stage_retries if max_stage_retries is None else max_stage_retries
        seed = settings.workflow_random_seed
        self.rng = rng or random.Random(seed)

    async def submit(
        self,
        record: dict[str, Any],
        *,
        idempotency_key: str | None = None,
        process_now: bool = True,
    ) -> dict[str, Any]:
        key = idempotency_key or make_idempotency_key(record)
        workflow_id = self._get_or_create(record, key)
        if process_now:
            return await self.run_workflow(workflow_id)
        return self.get_workflow(workflow_id)

    async def submit_batch(self, records: list[dict[str, Any]], *, process_now: bool = True) -> list[dict[str, Any]]:
        tasks = [self.submit(record, process_now=process_now) for record in records]
        return await asyncio.gather(*tasks)

    async def run_workflow(self, workflow_id: int) -> dict[str, Any]:
        while True:
            with self.session_factory() as session:
                workflow = session.get(Workflow, workflow_id)
                if workflow is None:
                    raise KeyError(f"workflow {workflow_id} not found")
                if workflow.status == "completed":
                    return workflow_to_dict(workflow)
                if workflow.current_stage not in STAGES:
                    workflow.status = "completed"
                    workflow.error = None
                    session.commit()
                    return workflow_to_dict(workflow)

                workflow.status = "running"
                workflow.error = None
                session.commit()
                stage = workflow.current_stage

            try:
                await asyncio.sleep(0)
                self._maybe_fail(stage)
                with self.session_factory() as session:
                    workflow = session.get(Workflow, workflow_id)
                    assert workflow is not None
                    self._execute_stage(workflow, stage)
                    self._mark_stage_success(workflow, stage)
                    session.commit()
            except Exception as exc:
                done = self._mark_stage_failure(workflow_id, stage, exc)
                if done:
                    return self.get_workflow(workflow_id)

    async def retry(self, workflow_id: int) -> dict[str, Any]:
        with self.session_factory() as session:
            workflow = session.get(Workflow, workflow_id)
            if workflow is None:
                raise KeyError(f"workflow {workflow_id} not found")
            workflow.status = "pending"
            workflow.error = None
            session.commit()
        return await self.run_workflow(workflow_id)

    def get_workflow(self, workflow_id: int) -> dict[str, Any]:
        with self.session_factory() as session:
            workflow = session.get(Workflow, workflow_id)
            if workflow is None:
                raise KeyError(f"workflow {workflow_id} not found")
            return workflow_to_dict(workflow)

    def list_workflows(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            workflows = session.query(Workflow).order_by(Workflow.id.desc()).limit(limit).all()
            return [workflow_to_dict(workflow) for workflow in workflows]

    def summary(self) -> dict[str, Any]:
        rows = self.list_workflows(limit=10_000)
        by_status: dict[str, int] = {}
        by_decision: dict[str, int] = {}
        for row in rows:
            by_status[row["status"]] = by_status.get(row["status"], 0) + 1
            decision = row["decision"] or "none"
            by_decision[decision] = by_decision.get(decision, 0) + 1
        return {"total": len(rows), "by_status": by_status, "by_decision": by_decision}

    def _get_or_create(self, record: dict[str, Any], key: str) -> int:
        with self.session_factory() as session:
            existing = session.query(Workflow).filter_by(idempotency_key=key).one_or_none()
            if existing:
                return existing.id

            workflow = Workflow(
                idempotency_key=key,
                input_record=dumps(record),
                completed_stages=dumps([]),
                retry_counts=dumps({}),
                stage_results=dumps({}),
            )
            session.add(workflow)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                existing = session.query(Workflow).filter_by(idempotency_key=key).one()
                return existing.id
            return workflow.id

    def _maybe_fail(self, stage: str) -> None:
        if self.failure_probability > 0 and self.rng.random() < self.failure_probability:
            raise StageExecutionError(f"simulated transient failure in {stage}")

    def _execute_stage(self, workflow: Workflow, stage: str) -> None:
        stage_results = loads(workflow.stage_results, {})
        record = loads(workflow.normalized_record, None) or loads(workflow.input_record, {})

        handlers: dict[str, Callable[[], dict[str, Any]]] = {
            "ingestion": lambda: ingestion(loads(workflow.input_record, {})),
            "matching": lambda: matching(record),
            "validation": lambda: validation(record, stage_results.get("matching", {})),
            "decision_routing": lambda: decision_routing(
                stage_results.get("matching", {}),
                stage_results.get("validation", {}),
            ),
        }
        result = handlers[stage]()
        stage_results[stage] = result
        workflow.stage_results = dumps(stage_results)

        if stage == "ingestion":
            workflow.normalized_record = dumps(result)
        if stage == "decision_routing":
            workflow.decision = result["decision"]

    def _mark_stage_success(self, workflow: Workflow, stage: str) -> None:
        completed = loads(workflow.completed_stages, [])
        if stage not in completed:
            completed.append(stage)
        workflow.completed_stages = dumps(completed)
        next_index = STAGES.index(stage) + 1
        if next_index >= len(STAGES):
            workflow.status = "completed"
            workflow.current_stage = "complete"
        else:
            workflow.status = "pending"
            workflow.current_stage = STAGES[next_index]
        workflow.error = None

    def _mark_stage_failure(self, workflow_id: int, stage: str, exc: Exception) -> bool:
        with self.session_factory() as session:
            workflow = session.get(Workflow, workflow_id)
            if workflow is None:
                raise KeyError(f"workflow {workflow_id} not found")
            retry_counts = loads(workflow.retry_counts, {})
            retry_counts[stage] = int(retry_counts.get(stage, 0)) + 1
            workflow.retry_counts = dumps(retry_counts)
            workflow.current_stage = stage
            workflow.error = str(exc)
            if retry_counts[stage] > self.max_stage_retries:
                workflow.status = "failed"
                session.commit()
                return True
            workflow.status = "retrying"
            session.commit()
            return False

