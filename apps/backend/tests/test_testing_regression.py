# ruff: noqa: I001 - 领域类以 Test 开头，必须用别名导入，避免 pytest 误收集
"""阶段 5 测试：回归集、结果对比与游戏模板。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.schemas.testing import (
    ExecutionCreate as RunCreate,
    ManualResultInput as ManualResult,
    RegressionSuiteCreate as SuiteCreate,
    TestCaseCreate as CaseCreate,
    TestCaseReview as CaseReview,
    TestCaseUpdate as CaseUpdate,
    TestProjectCreate as ProjectCreate,
    TestTaskCreate as TaskCreate,
    TestTemplateRead as TemplateRead,
)
from opspilot_backend.services.testing import (
    TestCaseService as CaseService,
    TestProjectService as ProjectService,
    TestTaskService as TaskService,
)
from opspilot_backend.services.testing_regression import RegressionService as SuiteService
from opspilot_backend.services.testing_runs import TestExecutionService as RunService
from opspilot_backend.services.testing_templates import TestTemplateService as TemplateService


async def _seed(db_session: AsyncSession, with_ref: bool = False):
    project = await ProjectService(db_session).create_project(ProjectCreate(name="回归测试项目"))
    task = await TaskService(db_session).create_task(
        TaskCreate(project_id=project.id, title="登录回归任务")
    )
    cases = CaseService(db_session)
    passed = await cases.create_case(
        CaseCreate(
            project_id=project.id,
            task_id=task.id,
            title="登录成功",
            steps=[{"step_number": 1, "action": "登录", "expected_result": "进入首页"}],
        )
    )
    failed = await cases.create_case(
        CaseCreate(
            project_id=project.id,
            task_id=task.id,
            title="错误密码被拒绝",
            steps=[{"step_number": 1, "action": "错误密码", "expected_result": "提示错误"}],
        )
    )
    for case in (passed, failed):
        await cases.submit_review(case.id)
        await cases.approve_case(case.id, CaseReview(reviewer="审核人"))
    if with_ref:
        passed = await cases.update_case(
            passed.id,
            CaseUpdate(
                automation_ref="executable_tests/test_login.py::test_login_with_valid_password_returns_home"
            ),
        )
    return project, task, passed, failed


async def test_game_template_creates_draft_task_and_cases(db_session: AsyncSession) -> None:
    project = await ProjectService(db_session).create_project(
        ProjectCreate(name="游戏项目", project_type="game")
    )
    templates = TemplateService(db_session).list_templates("game")
    assert len(templates) >= 5
    assert TemplateRead.model_validate(templates[0]).cases[0].steps[0].step_number == 1

    applied = await TemplateService(db_session).apply(project.id, "game_battle_settlement")
    assert applied.task.title == "战斗结算"
    assert applied.case_count == 3

    cases, _total = await CaseService(db_session).list_cases(task_id=applied.task.id)
    assert len(cases) == 3
    assert all(case.status == "draft" for case in cases)


async def test_regression_suite_requires_approved_cases(db_session: AsyncSession) -> None:
    _project, task, passed, failed = await _seed(db_session)
    suite = await SuiteService(db_session).create_suite(
        SuiteCreate(task_id=task.id, name="登录回归", case_ids=[passed.id, failed.id])
    )
    assert len(suite.case_ids) == 2


async def test_regression_run_marks_unbound_cases_blocked(db_session: AsyncSession) -> None:
    _project, task, passed, failed = await _seed(db_session, with_ref=True)
    suite = await SuiteService(db_session).create_suite(
        SuiteCreate(task_id=task.id, name="登录回归", case_ids=[passed.id, failed.id])
    )
    execution = await SuiteService(db_session).run_suite(suite.id)

    assert execution.status == "passed"
    results = await RunService(db_session).results(execution.id)
    by_case = {item.case_id: item.status for item in results}
    assert by_case[passed.id] == "passed"
    assert by_case[failed.id] == "blocked"


async def test_compare_real_executions_reports_regressions_and_fixes(
    db_session: AsyncSession,
) -> None:
    _project, task, passed, failed = await _seed(db_session)
    runs = RunService(db_session)
    base = await runs.create_execution(
        task.id,
        RunCreate(
            mode="manual",
            manual_results=[
                ManualResult(case_id=passed.id, status="passed"),
                ManualResult(case_id=failed.id, status="failed"),
            ],
        ),
    )
    target = await runs.create_execution(
        task.id,
        RunCreate(
            mode="manual",
            manual_results=[
                ManualResult(case_id=passed.id, status="failed"),
                ManualResult(case_id=failed.id, status="passed"),
            ],
        ),
    )
    comparison = await SuiteService(db_session).compare(
        suite_id=None, base_execution_id=base.id, target_execution_id=target.id
    )

    changes = {item["case_no"]: item["change"] for item in comparison.changes}
    assert changes[passed.case_no] == "regressed"
    assert changes[failed.case_no] == "fixed"
    assert comparison.summary["regressed"] == 1
    assert comparison.summary["fixed"] == 1
