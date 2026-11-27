"""测试执行服务：手动执行、受控 pytest 与静态代码检测。

执行记录只追加不覆盖：每次执行生成新的 ``TestExecution``，结果挂在它下面。
统计由结果行计算，模型不参与。
"""

from __future__ import annotations

import uuid
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.db.base import utcnow
from opspilot_backend.domain.errors import BadRequestError, NotFoundError
from opspilot_backend.domain.testing_enums import ResultStatus
from opspilot_backend.models import (
    TestCase,
    TestExecution,
    TestResult,
    TestTask,
)
from opspilot_backend.repositories.testing import TestTaskRepository
from opspilot_backend.schemas.testing import ExecutionCreate
from opspilot_backend.services.testing_execution import PytestRunner, StaticAnalyzer


class TestExecutionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _task(self, task_id: uuid.UUID) -> TestTask:
        task = await TestTaskRepository(self.session).get(task_id)
        if task is None:
            raise NotFoundError("TestTask", task_id)
        return task

    async def _cases(
        self, task_id: uuid.UUID, case_ids: list[uuid.UUID] | None = None
    ) -> list[TestCase]:
        stmt = select(TestCase).where(TestCase.task_id == task_id, TestCase.status == "approved")
        if case_ids:
            stmt = stmt.where(TestCase.id.in_(case_ids))
        return list((await self.session.execute(stmt.order_by(TestCase.case_no))).scalars())

    async def get_execution(self, execution_id: uuid.UUID) -> TestExecution:
        execution = await self.session.get(TestExecution, execution_id)
        if execution is None:
            raise NotFoundError("TestExecution", execution_id)
        return execution

    async def list_executions(
        self, *, task_id: uuid.UUID | None = None, offset: int = 0, limit: int = 50
    ) -> tuple[list[TestExecution], int]:
        from sqlalchemy import func

        stmt = select(TestExecution)
        if task_id is not None:
            stmt = stmt.where(TestExecution.task_id == task_id)
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            (
                await self.session.execute(
                    stmt.order_by(TestExecution.created_at.desc()).offset(offset).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return list(rows), total

    async def results(self, execution_id: uuid.UUID) -> list[TestResult]:
        await self.get_execution(execution_id)
        stmt = (
            select(TestResult)
            .where(TestResult.execution_id == execution_id)
            .order_by(TestResult.created_at)
        )
        return list((await self.session.execute(stmt)).scalars())

    async def create_execution(self, task_id: uuid.UUID, payload: ExecutionCreate) -> TestExecution:
        task = await self._task(task_id)
        if payload.mode.value == "manual":
            return await self._manual(task, payload)
        if payload.mode.value == "pytest":
            return await self._pytest(task, payload)
        if payload.mode.value == "static_analysis":
            return await self._static(task, payload)
        raise BadRequestError(f"不支持的执行方式：{payload.mode.value}")

    # -- 手动执行 ---------------------------------------------------------

    async def _manual(self, task: TestTask, payload: ExecutionCreate) -> TestExecution:
        if not payload.manual_results:
            raise BadRequestError("手动执行必须提交每条用例的实际结果。")
        case_ids = [item.case_id for item in payload.manual_results]
        if len(case_ids) != len(set(case_ids)):
            raise BadRequestError("同一条用例不能重复提交结果。")

        cases = await self._cases(task.id, case_ids)
        found = {case.id for case in cases}
        missing = [str(case_id) for case_id in case_ids if case_id not in found]
        if missing:
            raise BadRequestError("存在未批准或不属于该任务的用例：" + "、".join(missing))

        execution = TestExecution(
            task_id=task.id,
            plan_id=payload.plan_id,
            mode="manual",
            status="running",
            environment=payload.environment,
            started_at=utcnow(),
            triggered_by="manual",
        )
        self.session.add(execution)
        await self.session.flush()

        for item in payload.manual_results:
            self.session.add(
                TestResult(
                    execution_id=execution.id,
                    case_id=item.case_id,
                    status=item.status.value,
                    actual_result=item.actual_result,
                    log_excerpt=item.notes,
                )
            )
        execution.status = self._final_status(
            [item.status.value for item in payload.manual_results]
        )
        execution.finished_at = utcnow()
        execution.summary = await self._summary(execution.id)
        await self.session.flush()
        return execution

    # -- pytest -----------------------------------------------------------

    async def _pytest(self, task: TestTask, payload: ExecutionCreate) -> TestExecution:
        cases = await self._cases(task.id, payload.case_ids or None)
        cases = [case for case in cases if case.automation_ref]
        if not cases:
            raise BadRequestError(
                "没有可执行的用例。请先为已批准用例绑定 automation_ref"
                "（executable_tests/…::test_name）。"
            )

        execution = TestExecution(
            task_id=task.id,
            plan_id=payload.plan_id,
            mode="pytest",
            status="running",
            environment=payload.environment,
            started_at=utcnow(),
            triggered_by="automation",
        )
        self.session.add(execution)
        await self.session.flush()

        runner = PytestRunner()
        statuses: list[str] = []
        for case in cases:
            try:
                outcome = await runner.run(case.automation_ref or "")
                status = outcome.status
                error = outcome.error
                output = outcome.output
                duration = outcome.duration_ms
            except ValueError as exc:
                status = "error"
                error = str(exc)
                output = ""
                duration = 0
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

        execution.status = self._final_status(statuses)
        execution.finished_at = utcnow()
        execution.summary = await self._summary(execution.id)
        await self.session.flush()
        return execution

    # -- 静态检查 ---------------------------------------------------------

    async def _static(self, task: TestTask, payload: ExecutionCreate) -> TestExecution:
        execution = TestExecution(
            task_id=task.id,
            plan_id=payload.plan_id,
            mode="static_analysis",
            status="running",
            environment=payload.environment,
            started_at=utcnow(),
            triggered_by="automation",
        )
        self.session.add(execution)
        await self.session.flush()

        report = StaticAnalyzer().analyze()
        critical = report.critical
        status = "passed" if report.passed else "failed"
        message = (
            "、".join(f"{issue.path}:{issue.line} {issue.message}" for issue in critical[:10])
            or None
        )
        self.session.add(
            TestResult(
                execution_id=execution.id,
                case_id=None,
                status=status,
                actual_result=f"静态检查 {report.files} 个 Python 文件",
                error_message=message,
                log_excerpt="\n".join(
                    f"[{issue.kind}] {issue.path}:{issue.line} {issue.message}"
                    for issue in report.issues[:50]
                )
                or None,
            )
        )
        execution.status = status
        execution.finished_at = utcnow()
        execution.summary = await self._summary(execution.id)
        await self.session.flush()
        return execution

    # -- 统计 -------------------------------------------------------------

    @staticmethod
    def _final_status(statuses: list[str]) -> str:
        failed = {"failed", "error"}
        return "failed" if any(status in failed for status in statuses) else "passed"

    async def _summary(self, execution_id: uuid.UUID) -> dict:
        stmt = select(TestResult.status).where(TestResult.execution_id == execution_id)
        statuses = list((await self.session.execute(stmt)).scalars())
        counts = Counter(statuses)
        total = sum(counts.values())
        passed = counts.get(ResultStatus.PASSED.value, 0)
        return {
            "total": total,
            "passed": passed,
            "failed": counts.get(ResultStatus.FAILED.value, 0),
            "error": counts.get(ResultStatus.ERROR.value, 0),
            "skipped": counts.get(ResultStatus.SKIPPED.value, 0),
            "blocked": counts.get(ResultStatus.BLOCKED.value, 0),
            "not_run": counts.get(ResultStatus.NOT_RUN.value, 0),
            "pass_rate": round(passed / total, 4) if total else 0.0,
        }
