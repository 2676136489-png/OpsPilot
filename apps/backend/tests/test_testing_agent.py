# ruff: noqa: I001 - 领域类以 Test 开头，必须用别名导入，避免 pytest 误收集
"""阶段 2 生成服务测试：结构化输出、重试、未配置模型与草稿状态。"""

from __future__ import annotations

import json

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.agent.llm import Completion
from opspilot_backend.domain.errors import (
    DependencyUnavailableError,
    ValidationError,
)
from opspilot_backend.schemas.testing import (
    TestCaseReview as CaseReview,
    TestProjectCreate as ProjectCreate,
    TestTaskCreate as TaskCreate,
)
from opspilot_backend.services.testing import (
    TestPlanService as PlanService,
    TestProjectService as ProjectService,
    TestTaskService as TaskService,
)
from opspilot_backend.services.testing_agent import (
    TestGenerationService as GenerationService,
)


class FakeLLM:
    name = "fake"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.prompts: list[str] = []

    async def complete(self, system: str, user: str) -> Completion:
        self.prompts.append(user)
        return Completion(text=self.replies.pop(0), model="fake-model")


ANALYSIS_JSON = json.dumps(
    {
        "functional_points": ["账号密码登录", "错误提示", "失败锁定"],
        "scope": "登录主流程与异常场景",
        "preconditions": ["存在可用测试账号"],
        "dependencies": ["用户服务", "Redis"],
        "risks": ["锁定策略可能影响正常用户"],
        "boundary_conditions": ["空密码", "连续失败 5 次"],
        "open_questions": ["锁定时长是否固定 10 分钟"],
    },
    ensure_ascii=False,
)

PLAN_JSON = json.dumps(
    {
        "title": "登录功能测试计划",
        "objective": "验证登录主流程与失败限制",
        "scope": "登录页与账号服务",
        "strategy": "功能测试 + 边界测试",
        "environment": {"browser": "Chrome", "backend": "test"},
        "test_data": {"account": "qa-user"},
        "risks": ["测试账号被锁定"],
        "exit_criteria": ["P0 用例全部通过"],
    },
    ensure_ascii=False,
)

CASES_JSON = json.dumps(
    {
        "cases": [
            {
                "title": "正确密码登录成功",
                "case_type": "functional",
                "priority": "P0",
                "preconditions": "账号可用",
                "steps": [
                    {
                        "action": "输入正确账号密码并提交",
                        "expected_result": "进入首页",
                    }
                ],
                "tags": ["登录", "冒烟"],
            },
            {
                "title": "连续 5 次错误密码后锁定",
                "case_type": "boundary",
                "priority": "P1",
                "steps": [
                    {
                        "action": "连续提交错误密码 5 次",
                        "expected_result": "提示账号锁定",
                    }
                ],
                "tags": ["登录", "安全"],
            },
        ]
    },
    ensure_ascii=False,
)


async def _task(db_session: AsyncSession):
    project = await ProjectService(db_session).create_project(
        ProjectCreate(name="Agent 生成测试项目")
    )
    task = await TaskService(db_session).create_task(
        TaskCreate(
            project_id=project.id,
            title="登录需求验证",
            requirement_text="用户可使用账号密码登录；连续失败 5 次锁定 10 分钟。",
        )
    )
    return project, task


async def test_analysis_plan_and_cases_are_structured_drafts(db_session: AsyncSession) -> None:
    _project, task = await _task(db_session)
    llm = FakeLLM(ANALYSIS_JSON, PLAN_JSON, CASES_JSON)
    service = GenerationService(db_session, llm=llm)

    analysis = await service.analyze(task.id)
    assert analysis.functional_points[0] == "账号密码登录"
    assert analysis.open_questions == ["锁定时长是否固定 10 分钟"]
    assert analysis.model == "fake-model"

    latest = await service.latest_analysis(task.id)
    assert latest is not None and latest.id == analysis.id

    plan = await service.generate_plan(task.id)
    assert plan.status == "draft"
    assert plan.title == "登录功能测试计划"
    assert plan.exit_criteria == ["P0 用例全部通过"]

    plans = PlanService(db_session)
    await plans.submit_review(plan.id)
    await plans.approve_plan(plan.id, CaseReview(reviewer="审核人"))

    cases = await service.generate_cases(plan.id, count=2)
    assert len(cases) == 2
    assert cases[0].case_no == "TC-0001"
    assert cases[0].source == "agent"
    assert cases[0].status == "draft"
    assert cases[1].case_type == "boundary"


async def test_invalid_json_is_retried_once(db_session: AsyncSession) -> None:
    _project, task = await _task(db_session)
    llm = FakeLLM("这不是 JSON", ANALYSIS_JSON)
    analysis = await GenerationService(db_session, llm=llm).analyze(task.id)

    assert analysis.functional_points
    assert len(llm.prompts) == 2
    assert "不符合结构要求" in llm.prompts[1]


async def test_invalid_output_fails_instead_of_persisting(db_session: AsyncSession) -> None:
    _project, task = await _task(db_session)
    llm = FakeLLM("{}", "{}")
    with pytest.raises(ValidationError):
        await GenerationService(db_session, llm=llm).analyze(task.id)


async def test_deterministic_provider_is_reported_not_faked(db_session: AsyncSession) -> None:
    class NoModel:
        name = "deterministic"

        async def complete(self, system: str, user: str) -> Completion:
            return Completion(model="deterministic")

    _project, task = await _task(db_session)
    with pytest.raises(DependencyUnavailableError):
        await GenerationService(db_session, llm=NoModel()).analyze(task.id)


async def test_plan_review_flow(db_session: AsyncSession) -> None:
    _project, task = await _task(db_session)
    llm = FakeLLM(ANALYSIS_JSON, PLAN_JSON)
    service = GenerationService(db_session, llm=llm)
    await service.analyze(task.id)
    plan = await service.generate_plan(task.id)

    plans = PlanService(db_session)
    pending = await plans.submit_review(plan.id)
    assert pending.status == "pending_review"

    approved = await plans.approve_plan(
        plan.id, CaseReview(reviewer="测试负责人", comment="范围清楚")
    )
    assert approved.status == "approved"
    assert approved.reviewer == "测试负责人"

    archived = await plans.archive_plan(plan.id)
    assert archived.status == "archived"
