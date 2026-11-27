# ruff: noqa: I001 - 领域类以 Test 开头，必须用别名导入，避免 pytest 误收集
"""阶段 3 测试：静态检查、受控 pytest 与执行结果。"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.schemas.testing import (
    ExecutionCreate as RunCreate,
    ManualResultInput as ManualResult,
    TestCaseCreate as CaseCreate,
    TestCaseReview as CaseReview,
    TestCaseUpdate as CaseUpdate,
    TestProjectCreate as ProjectCreate,
    TestTaskCreate as TaskCreate,
)
from opspilot_backend.services.testing import (
    TestCaseService as CaseService,
    TestProjectService as ProjectService,
    TestTaskService as TaskService,
)
from opspilot_backend.services.testing_execution import (
    PytestRunner,
    StaticAnalyzer,
)
from opspilot_backend.services.testing_runs import TestExecutionService as RunService


async def _approved_case(db_session: AsyncSession, ref: str | None = None):
    project = await ProjectService(db_session).create_project(ProjectCreate(name="执行测试项目"))
    task = await TaskService(db_session).create_task(
        TaskCreate(project_id=project.id, title="执行任务")
    )
    cases = CaseService(db_session)
    case = await cases.create_case(
        CaseCreate(
            project_id=project.id,
            task_id=task.id,
            title="登录成功",
            steps=[{"step_number": 1, "action": "登录", "expected_result": "进入首页"}],
        )
    )
    await cases.submit_review(case.id)
    await cases.approve_case(case.id, CaseReview(reviewer="审核人"))
    if ref:
        case = await cases.update_case(case.id, CaseUpdate(automation_ref=ref))
    return project, task, case


def test_static_analyzer_flags_syntax_and_dangerous_calls(tmp_path: Path) -> None:
    (tmp_path / "clean.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    (tmp_path / "bad.py").write_text("eval('1+1')\n", encoding="utf-8")
    (tmp_path / "broken.py").write_text("def oops(:\n", encoding="utf-8")

    report = StaticAnalyzer(tmp_path).analyze()

    assert report.files == 3
    assert not report.passed
    kinds = {issue.kind for issue in report.issues}
    assert "critical.dangerous_call" in kinds
    assert "critical.syntax" in kinds


def test_pytest_runner_rejects_paths_outside_controlled_directory() -> None:
    runner = PytestRunner()
    with pytest.raises(ValueError):
        runner.validate_ref("../etc/passwd::test_x")
    with pytest.raises(ValueError):
        runner.validate_ref("tests/test_foo.py::test_x")
    with pytest.raises(ValueError):
        runner.validate_ref("executable_tests/test_login.py")


async def test_manual_execution_records_real_results(db_session: AsyncSession) -> None:
    _project, task, case = await _approved_case(db_session)
    execution = await RunService(db_session).create_execution(
        task.id,
        RunCreate(
            mode="manual",
            manual_results=[
                ManualResult(
                    case_id=case.id,
                    status="passed",
                    actual_result="进入首页，显示用户名",
                )
            ],
        ),
    )

    assert execution.status == "passed"
    assert execution.summary["total"] == 1
    assert execution.summary["pass_rate"] == 1.0


async def test_pytest_execution_runs_bound_case(db_session: AsyncSession) -> None:
    _project, task, case = await _approved_case(
        db_session,
        ref="executable_tests/test_login.py::test_login_with_valid_password_returns_home",
    )
    execution = await RunService(db_session).create_execution(
        task.id, RunCreate(mode="pytest", case_ids=[case.id])
    )

    assert execution.status == "passed"
    results = await RunService(db_session).results(execution.id)
    assert len(results) == 1
    assert results[0].status == "passed"


async def test_pytest_failure_is_recorded_as_failed_not_error(db_session: AsyncSession) -> None:
    _project, task, case = await _approved_case(
        db_session,
        ref="executable_tests/test_login.py::test_login_with_wrong_password_is_rejected",
    )
    execution = await RunService(db_session).create_execution(
        task.id, RunCreate(mode="pytest", case_ids=[case.id])
    )

    assert execution.status == "failed"
    results = await RunService(db_session).results(execution.id)
    assert results[0].status == "failed"
    assert "断言" in (results[0].error_message or "")
