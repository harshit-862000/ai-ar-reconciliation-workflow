from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any


STAGES = ["ingestion", "matching", "validation", "decision_routing"]


def _first(record: dict[str, Any], *keys: str) -> Any:
    lowered = {str(key).strip().lower(): value for key, value in record.items()}
    for key in keys:
        if key in record and record[key] not in ("", None):
            return record[key]
        lowered_key = key.lower()
        if lowered_key in lowered and lowered[lowered_key] not in ("", None):
            return lowered[lowered_key]
    return None


def _decimal(value: Any) -> float | None:
    if value in ("", None):
        return None
    try:
        return float(Decimal(str(value).replace(",", "").strip()))
    except (InvalidOperation, ValueError):
        return None


def _date(value: Any) -> str | None:
    if value in ("", None):
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text[:10], fmt).date().isoformat()
        except ValueError:
            continue
    return text


def ingestion(record: dict[str, Any]) -> dict[str, Any]:
    amount = _decimal(_first(record, "amount", "invoice_amount", "total_amount", "debit", "open_amount"))
    payment_amount = _decimal(_first(record, "payment_amount", "paid_amount", "credit", "receipt_amount"))
    invoice_id = _first(record, "invoice_id", "invoice_number", "invoice_no", "document_number", "doc_no")
    customer_id = _first(record, "customer_id", "account_id", "customer_code", "customer")
    customer_name = _first(record, "customer_name", "name", "account_name")

    return {
        "invoice_id": str(invoice_id).strip() if invoice_id is not None else None,
        "customer_id": str(customer_id).strip() if customer_id is not None else None,
        "customer_name": str(customer_name).strip() if customer_name is not None else None,
        "amount": amount,
        "payment_amount": payment_amount,
        "payment_reference": _first(record, "payment_reference", "receipt_id", "payment_id", "reference"),
        "invoice_date": _date(_first(record, "invoice_date", "document_date", "due_date")),
        "payment_date": _date(_first(record, "payment_date", "receipt_date", "clearing_date")),
        "raw": record,
    }


def matching(record: dict[str, Any]) -> dict[str, Any]:
    score = 0.0
    reasons: list[str] = []

    if record.get("invoice_id"):
        score += 0.35
        reasons.append("invoice identifier present")
    if record.get("customer_id") or record.get("customer_name"):
        score += 0.20
        reasons.append("customer identifier present")

    amount = record.get("amount")
    payment_amount = record.get("payment_amount")
    amount_delta = None
    if amount is not None and payment_amount is not None:
        amount_delta = abs(float(amount) - float(payment_amount))
        tolerance = max(abs(float(amount)) * 0.01, 5.0)
        if amount_delta <= tolerance:
            score += 0.35
            reasons.append("amounts within tolerance")
        elif amount_delta <= max(abs(float(amount)) * 0.10, 25.0):
            score += 0.15
            reasons.append("amounts partially aligned")

    if record.get("payment_reference"):
        score += 0.10
        reasons.append("payment reference present")

    return {
        "candidate_match_id": record.get("invoice_id") or record.get("payment_reference"),
        "confidence": round(min(score, 1.0), 2),
        "amount_delta": amount_delta,
        "reasons": reasons,
    }


def validation(record: dict[str, Any], match_result: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not (record.get("invoice_id") or record.get("payment_reference")):
        errors.append("missing invoice or payment reference")
    if not (record.get("customer_id") or record.get("customer_name")):
        errors.append("missing customer identity")
    if record.get("amount") is None:
        errors.append("missing amount")
    elif float(record["amount"]) <= 0:
        errors.append("amount must be positive")
    if record.get("payment_amount") is None:
        warnings.append("payment amount missing")
    if match_result.get("confidence", 0) < 0.5:
        warnings.append("low match confidence")

    return {
        "is_valid": not errors,
        "errors": errors,
        "warnings": warnings,
    }


def decision_routing(match_result: dict[str, Any], validation_result: dict[str, Any]) -> dict[str, Any]:
    if not validation_result["is_valid"]:
        decision = "rejected"
        reason = "validation failed"
    elif match_result["confidence"] >= 0.85:
        decision = "auto_matched"
        reason = "high confidence deterministic match"
    elif match_result["confidence"] >= 0.50:
        decision = "needs_review"
        reason = "valid record with moderate confidence"
    else:
        decision = "rejected"
        reason = "insufficient match confidence"

    return {"decision": decision, "reason": reason}

