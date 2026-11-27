"""回归测试：用例集、执行与真实结果对比。"""

from __future__ import annotations

import uuid
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.db.base import utcnow
from opspilot_backend.domain.errors import BadRequestError, NotFoundError
from opspilot_backend.models import (
    TestCase,
    TestExecution,
    TestRegressionComparison,
    TestRegressionSuite,
    TestResult,
)
from opspilot_backend.repositories.testing import TestTaskRepository
from opspilot_backend.schemas.testing import RegressionSuiteCreate
from opspilot_backend.services.testing_execution import PytestRunner


class RegressionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_suite(self, payload: RegressionSuiteCreate) -> TestRegressionSuite:
        task = await TestTaskRepository(self.session).get(payload.task_id)
        if task is None:
            raise BadRequestError(f"测试任务 {payload.task_id} 不存在。")

        case_ids = list(dict.fromkeys(payload.case_ids))
        cases = (
            (await self.session.execute(select(TestCase).where(TestCase.id.in_(case_ids))))
            .scalars()
            .all()
        )
        if len(cases) != len(case_ids):
            raise BadRequestError("回归测试集中存在不存在的用例。")
        for case in cases:
            if case.task_id != task.id:
                raise BadRequestError("回归测试集只能包含同一任务下的用例。")
            if case.status != "approved":
                raise BadRequestError(f"用例 {case.case_no} 尚未批准，不能加入回归测试集。")

        suite = TestRegressionSuite(
            project_id=task.project_id,
            task_id=task.id,
            name=payload.name,
            description=payload.description,
            case_ids=[str(case.id) for case in cases],
        )
        self.session.add(suite)
        await self.session.flush()
        return suite

    async def list_suites(
        self,
        *,
        task_id: uuid.UUID | None = None,
        project_id: uuid.UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestRegressionSuite], int]:
        from sqlalchemy import func

        stmt = select(TestRegressionSuite)
        if task_id is not None:
            stmt = stmt.where(TestRegressionSuite.task_id == task_id)
        if project_id is not None:
            stmt = stmt.where(TestRegressionSuite.project_id == project_id)
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            (
                await self.session.execute(
                    stmt.order_by(TestRegressionSuite.created_at.desc()).offset(offset).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return list(rows), total

    async def get_suite(self, suite_id: uuid.UUID) -> TestRegressionSuite:
        suite = await self.session.get(TestRegressionSuite, suite_id)
        if suite is None:
            raise NotFoundError("TestRegressionSuite", suite_id)
        return suite

    async def run_suite(self, suite_id: uuid.UUID) -> TestExecution:
        suite = await self.get_suite(suite_id)
        case_ids = [uuid.UUID(value) for value in suite.case_ids]
        cases = (
            (
                await self.session.execute(
                    select(TestCase).where(TestCase.id.in_(case_ids)).order_by(TestCase.case_no)
                )
            )
            .scalars()
            .all()
        )
        if not cases:
            raise BadRequestError("回归测试集没有可执行用例。")

        execution = TestExecution(
            task_id=suite.task_id,
            mode="regression",
            status="running",
            environment={"suite_id": str(suite.id), "suite_name": suite.name},
            started_at=utcnow(),
            triggered_by="regression",
        )
        self.session.add(execution)
        await self.session.flush()

        runner = PytestRunner()
        statuses: list[str] = []
        for case in cases:
            if not case.automation_ref:
                status = "blocked"
                error = "未绑定自动化节点，回归执行跳过"
                output = None
                duration = None
            else:
                try:
                    outcome = await runner.run(case.automation_ref)
                    status = outcome.status
                    error = outcome.error
                    output = outcome.output
                    duration = outcome.duration_ms
                except ValueError as exc:
                    status = "error"
                    error = str(exc)
                    output = None
                    duration = None
            statuses.append(status)
            self.session.add(
                TestResult(
                    execution_id=execution.id,
                    case_id=case.id,
                    status=status,
                    duration_ms=duration,
                    error_message=error,
                    log_excerpt=output,
                )
            )

        execution.status = (
            "failed" if any(item in {"failed", "error"} for item in statuses) else "passed"
        )
        execution.finished_at = utcnow()
        execution.summary = _summary(statuses)
        await self.session.flush()
        return execution

    async def compare(
        self,
        *,
        suite_id: uuid.UUID | None,
        base_execution_id: uuid.UUID,
        target_execution_id: uuid.UUID,
    ) -> TestRegressionComparison:
        base = await self.session.get(TestExecution, base_execution_id)
        target = await self.session.get(TestExecution, target_execution_id)
        if base is None or target is None:
            raise BadRequestError("对比的执行记录不存在。")
        if base.task_id != target.task_id:
            raise BadRequestError("只能对比同一任务下的两次执行。")

        base_results = await self._results_by_case(base.id)
        target_results = await self._results_by_case(target.id)
        case_ids = set(base_results) | set(target_results)
        cases = (
            (await self.session.execute(select(TestCase).where(TestCase.id.in_(case_ids))))
            .scalars()
            .all()
        )
        case_map = {case.id: case for case in cases}

        changes: list[dict] = []
        for case_id in case_ids:
            case = case_map.get(case_id)
            base_status = base_results.get(case_id)
            target_status = target_results.get(case_id)
            change = _classify(base_status, target_status)
            changes.append(
                {
                    "case_id": str(case_id) if case_id else None,
                    "case_no": case.case_no if case else "—",
                    "title": case.title if case else "—",
                    "base_status": base_status,
                    "target_status": target_status,
                    "change": change,
                }
            )
        changes.sort(key=lambda item: item["case_no"])

        summary = dict(Counter(item["change"] for item in changes))
        comparison = TestRegressionComparison(
            suite_id=suite_id,
            base_execution_id=base.id,
            target_execution_id=target.id,
            changes=changes,
            summary=summary,
        )
        self.session.add(comparison)
        await self.session.flush()
        return comparison

    async def list_comparisons(
        self, *, suite_id: uuid.UUID | None = None, limit: int = 20
    ) -> list[TestRegressionComparison]:
        stmt = select(TestRegressionComparison)
        if suite_id is not None:
            stmt = stmt.where(TestRegressionComparison.suite_id == suite_id)
        stmt = stmt.order_by(TestRegressionComparison.created_at.desc()).limit(limit)
        return list((await self.session.execute(stmt)).scalars())

    async def _results_by_case(self, execution_id: uuid.UUID) -> dict:
        rows = (
            (
                await self.session.execute(
                    select(TestResult).where(TestResult.execution_id == execution_id)
                )
            )
            .scalars()
            .all()
        )
        return {row.case_id: row.status for row in rows if row.case_id is not None}


def _classify(base: str | None, target: str | None) -> str:
    if base is None:
        return "new_case"
    if target is None:
        return "missing"
    failed = {"failed", "error"}
    if base in failed and target == "passed":
        return "fixed"
    if base == "passed" and target in failed:
        return "regressed"
    if base != target:
        return "changed"
    return "unchanged"


def _summary(statuses: list[str]) -> dict:
    counts = Counter(statuses)
    total = sum(counts.values())
    passed = counts.get("passed", 0)
    return {
        "total": total,
        "passed": passed,
        "failed": counts.get("failed", 0),
        "error": counts.get("error", 0),
        "skipped": counts.get("skipped", 0),
        "blocked": counts.get("blocked", 0),
        "not_run": counts.get("not_run", 0),
        "pass_rate": round(passed / total, 4) if total else 0.0,
    }
