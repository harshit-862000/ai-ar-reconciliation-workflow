from __future__ import annotations

import asyncio
import random
import tempfile
import unittest
from pathlib import Path

from sqlalchemy.orm import sessionmaker

from ar_reconciliation.database import Base, make_engine
from ar_reconciliation.engine import WorkflowEngine


class WorkflowEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        db_path = Path(self.tempdir.name) / "test.db"
        self.engine = make_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False, future=True)

    def tearDown(self) -> None:
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()
        self.tempdir.cleanup()

    def run_async(self, coro):
        return asyncio.run(coro)

    def test_auto_matched_record_completes(self) -> None:
        engine = WorkflowEngine(self.Session, failure_probability=0.0)
        result = self.run_async(
            engine.submit(
                {
                    "invoice_id": "INV-1",
                    "customer_id": "CUST-1",
                    "amount": "100.00",
                    "payment_amount": "100.00",
                    "payment_reference": "PAY-1",
                }
            )
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["decision"], "auto_matched")
        self.assertEqual(result["completed_stages"], ["ingestion", "matching", "validation", "decision_routing"])

    def test_duplicate_submission_returns_same_workflow(self) -> None:
        engine = WorkflowEngine(self.Session, failure_probability=0.0)
        record = {"invoice_id": "INV-2", "customer_id": "CUST-2", "amount": 10, "payment_amount": 10}

        first = self.run_async(engine.submit(record))
        second = self.run_async(engine.submit(record))

        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["status"], "completed")

    def test_invalid_record_is_rejected(self) -> None:
        engine = WorkflowEngine(self.Session, failure_probability=0.0)
        result = self.run_async(engine.submit({"invoice_id": "INV-3", "amount": -1, "payment_amount": 1}))

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["decision"], "rejected")
        self.assertIn("amount must be positive", result["stage_results"]["validation"]["errors"])

    def test_resume_from_failed_stage(self) -> None:
        always_fail = WorkflowEngine(self.Session, failure_probability=1.0, max_stage_retries=1, rng=random.Random(1))
        failed = self.run_async(always_fail.submit({"invoice_id": "INV-4", "customer_id": "CUST-4", "amount": 20}))

        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["current_stage"], "ingestion")
        self.assertEqual(failed["completed_stages"], [])

        no_fail = WorkflowEngine(self.Session, failure_probability=0.0)
        resumed = self.run_async(no_fail.retry(failed["id"]))

        self.assertEqual(resumed["status"], "completed")
        self.assertEqual(resumed["completed_stages"][0], "ingestion")

    def test_parallel_batch_processing(self) -> None:
        engine = WorkflowEngine(self.Session, failure_probability=0.0)
        records = [
            {"invoice_id": f"INV-{idx}", "customer_id": f"CUST-{idx}", "amount": idx + 1, "payment_amount": idx + 1}
            for idx in range(10)
        ]

        results = self.run_async(engine.submit_batch(records))

        self.assertEqual(len(results), 10)
        self.assertTrue(all(row["status"] == "completed" for row in results))
        self.assertEqual(engine.summary()["total"], 10)


if __name__ == "__main__":
    unittest.main()
