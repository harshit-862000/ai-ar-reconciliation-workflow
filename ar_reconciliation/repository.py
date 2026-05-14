from __future__ import annotations

import json
from typing import Any

from ar_reconciliation.models import Workflow


def dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=str)


def loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


def workflow_to_dict(workflow: Workflow) -> dict[str, Any]:
    return {
        "id": workflow.id,
        "idempotency_key": workflow.idempotency_key,
        "status": workflow.status,
        "current_stage": workflow.current_stage,
        "completed_stages": loads(workflow.completed_stages, []),
        "retry_counts": loads(workflow.retry_counts, {}),
        "input_record": loads(workflow.input_record, {}),
        "normalized_record": loads(workflow.normalized_record, None),
        "stage_results": loads(workflow.stage_results, {}),
        "decision": workflow.decision,
        "error": workflow.error,
        "created_at": workflow.created_at,
        "updated_at": workflow.updated_at,
    }

