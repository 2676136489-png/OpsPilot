# ruff: noqa: I001 - 领域类以 Test 开头，必须用别名导入，避免 pytest 误收集
"""阶段 4 测试：失败分析、报告统计与审核导出。"""

from __future__ import annotations

import json

from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.agent.llm import Completion
from opspilot_backend.schemas.testing import (
    ExecutionCreate as RunCreate,
    ManualResultInput as ManualResult,
    TestCaseCreate as CaseCreate,
    TestCaseReview as CaseReview,
    TestProjectCreate as ProjectCreate,
    TestReportGenerate as ReportGenerate,
    TestTaskCreate as TaskCreate,
)
from opspilot_backend.services.testing import (
    TestCaseService as CaseService,
    TestProjectService as ProjectService,
    TestTaskService as TaskService,
)
from opspilot_backend.services.testing_reports import TestReportService as ReportService
from opspilot_backend.services.testing_runs import TestExecutionService as RunService


class FakeLLM:
    name = "fake"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)

    async def complete(self, system: str, user: str) -> Completion:
        return Completion(text=self.replies.pop(0), model="fake-model")


ANALYSIS_JSON = json.dumps(
    {
        "summary": "登录失败由断言期望值不一致导致",
        "causes": ["测试断言期望首页，实际返回登录页"],
        "evidence": ["TC-0002 的断言失败输出"],
        "recommendations": ["检查登录接口是否返回有效会话"],
        "confidence": 0.8,
    },
    ensure_ascii=False,
)

NARRATIVE_JSON = json.dumps(
    {
        "summary": "本次共执行 2 条用例，1 条通过，1 条失败。",
        "conclusion": "登录主流程未通过，不建议发布。",
        "risks": ["登录失败会阻断核心流程"],
        "recommendations": ["修复后执行回归测试"],
    },
    ensure_ascii=False,
)


async def _seed_execution(db_session: AsyncSession):
    project = await ProjectService(db_session).create_project(ProjectCreate(name="报告测试项目"))
    task = await TaskService(db_session).create_task(
        TaskCreate(project_id=project.id, title="登录回归")
    )
    cases_service = CaseService(db_session)
    passed = await cases_service.create_case(
        CaseCreate(
            project_id=project.id,
            task_id=task.id,
            title="登录成功",
            steps=[{"step_number": 1, "action": "登录", "expected_result": "进入首页"}],
        )
    )
    failed = await cases_service.create_case(
        CaseCreate(
            project_id=project.id,
            task_id=task.id,
            title="错误密码被拒绝",
            steps=[{"step_number": 1, "action": "错误密码登录", "expected_result": "提示错误"}],
        )
    )
    for case in (passed, failed):
        await cases_service.submit_review(case.id)
        await cases_service.approve_case(case.id, CaseReview(reviewer="审核人"))

    execution = await RunService(db_session).create_execution(
        task.id,
        RunCreate(
            mode="manual",
            manual_results=[
                ManualResult(case_id=passed.id, status="passed", actual_result="进入首页"),
                ManualResult(
                    case_id=failed.id,
                    status="failed",
                    actual_result="返回登录页",
                    notes="断言失败：期望首页，实际登录页",
                ),
            ],
        ),
    )
    return task, passed, failed, execution


async def test_failure_analysis_uses_real_results(db_session: AsyncSession) -> None:
    _task, _passed, failed, execution = await _seed_execution(db_session)
    service = ReportService(db_session, llm=FakeLLM(ANALYSIS_JSON))

    analysis = await service.analyze_execution(execution.id)

    assert analysis.confidence == 0.8
    assert analysis.model == "fake-model"
    assert "TC-0002" not in (analysis.summary or "")
    assert failed.case_no in analysis.evidence[0] or "TC-0002" in analysis.evidence[0]


async def test_report_stats_come_from_results_and_export_markdown(
    db_session: AsyncSession,
) -> None:
    task, passed, failed, execution = await _seed_execution(db_session)
    service = ReportService(db_session, llm=FakeLLM(ANALYSIS_JSON, NARRATIVE_JSON))

    await service.analyze_execution(execution.id)
    report = await service.generate_report(
        task.id, ReportGenerate(execution_id=execution.id, title="登录回归报告")
    )

    assert report.stats["total"] == 2
    assert report.stats["passed"] == 1
    assert report.stats["failed"] == 1
    assert report.stats["pass_rate"] == 0.5
    assert passed.case_no in (report.content_md or "")
    assert failed.case_no in (report.content_md or "")
    assert "登录主流程未通过" in (report.content_md or "")

    approved = await service.approve_report(
        report.id, CaseReview(reviewer="测试负责人", comment="数据核对无误")
    )
    assert approved.status == "approved"
    assert approved.reviewer == "测试负责人"


async def test_report_still_generates_without_model(db_session: AsyncSession) -> None:
    task, _passed, _failed, execution = await _seed_execution(db_session)

    class NoModel:
        name = "deterministic"

        async def complete(self, system: str, user: str) -> Completion:
            return Completion(model="deterministic")

    service = ReportService(db_session, llm=NoModel())
    report = await service.generate_report(task.id, ReportGenerate(execution_id=execution.id))

    assert report.stats["failed"] == 1
    assert "未生成模型" in (report.content_md or "")
    assert "TC-0002" in (report.content_md or "")
