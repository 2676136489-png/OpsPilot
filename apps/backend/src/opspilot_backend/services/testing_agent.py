"""测试生成 Agent：需求分析、测试计划与结构化用例。

设计取舍：
- 现有事故 Agent 的决策由证据驱动，模型只负责措辞；测试生成正好相反，
  结构和内容都来自模型，因此这里必须做严格的 JSON Schema 校验与有限重试。
- 模型没有配置时直接报错，不返回空壳或假用例。测试平台最不能接受的就是
  “看起来生成了，实际上没调用模型”。
- 生成结果一律保存为草稿：Agent 可以提议，人必须审核。
"""

from __future__ import annotations

import json
import uuid
from typing import Any, TypeVar

from pydantic import BaseModel, Field
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.agent.llm import Completion, LLMProvider, get_llm
from opspilot_backend.domain.errors import (
    BadRequestError,
    DependencyUnavailableError,
    NotFoundError,
    ValidationError,
)
from opspilot_backend.domain.testing_enums import CaseType, Priority
from opspilot_backend.models import TestAnalysis, TestCase, TestPlan, TestTask
from opspilot_backend.repositories.testing import (
    TestCaseRepository,
    TestPlanRepository,
    TestTaskRepository,
)

M = TypeVar("M", bound=BaseModel)

_SYSTEM_PROMPT = """你是一名资深测试工程师。你的任务是把需求拆解为可执行的测试资产。
规则：
1. 只输出 JSON，不要输出 Markdown 代码块、解释或前后缀文字。
2. 只能基于用户提供的需求，不得虚构产品行为；信息不足时写入 open_questions。
3. 测试用例必须包含结构化步骤，每一步都要有 action 与 expected_result。
4. 覆盖正常、边界与异常场景，优先级使用 P0/P1/P2/P3。
5. 如果需求已经包含明确限制，不得自行放宽或加码。"""


# ---------------------------------------------------------------------------
# 模型输出结构
# ---------------------------------------------------------------------------


class AnalysisOutput(BaseModel):
    functional_points: list[str] = Field(..., min_length=1)
    scope: str = ""
    preconditions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    boundary_conditions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class PlanOutput(BaseModel):
    title: str = Field(..., min_length=1)
    objective: str = ""
    scope: str = ""
    strategy: str = ""
    environment: dict = Field(default_factory=dict)
    test_data: dict = Field(default_factory=dict)
    risks: list[str] = Field(default_factory=list)
    exit_criteria: list[str] = Field(default_factory=list)


class GeneratedStep(BaseModel):
    action: str = Field(..., min_length=1)
    expected_result: str = Field(..., min_length=1)


class GeneratedCase(BaseModel):
    title: str = Field(..., min_length=1)
    case_type: CaseType = CaseType.FUNCTIONAL
    priority: Priority = Priority.P2
    preconditions: str | None = None
    test_data: dict | None = None
    steps: list[GeneratedStep] = Field(..., min_length=1)
    tags: list[str] = Field(default_factory=list)


class CasesOutput(BaseModel):
    cases: list[GeneratedCase] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# JSON 解析与校验
# ---------------------------------------------------------------------------


def _strip_fences(text: str) -> str:
    value = text.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        value = "\n".join(lines).strip()
    return value


def _extract_json(text: str) -> Any:
    value = _strip_fences(text)
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        # 模型偶尔会在 JSON 前后带上解释。从第一个 { 或 [ 开始做一次原始解码，
        # 而不是用正则截取，避免把字符串里的括号当成边界。
        starts = [i for i in (value.find("{"), value.find("[")) if i >= 0]
        if not starts:
            raise
        return json.JSONDecoder().raw_decode(value[min(starts) :])[0]


async def _generate_json(  # noqa: UP047 - 保持 Python 3.11 兼容
    llm: LLMProvider,
    *,
    system: str,
    user: str,
    model_cls: type[M],
) -> tuple[M, str]:
    """调用模型并校验 JSON，最多重试一次。

    返回值里的 model 名称来自真实响应，便于报告标注“由哪个模型生成”。
    """
    if llm.name == "deterministic":
        raise DependencyUnavailableError(
            "模型未配置。请设置 OPENAI_API_KEY 后重试；系统不会用假数据代替生成结果。"
        )

    last_error = ""
    prompt = user
    for _ in range(2):
        reply: Completion = await llm.complete(system, prompt)
        if not reply.text:
            raise DependencyUnavailableError("模型未返回内容，请检查模型服务后重试。")
        try:
            payload = _extract_json(reply.text)
            return model_cls.model_validate(payload), (reply.model or llm.name)
        except (json.JSONDecodeError, PydanticValidationError) as exc:
            last_error = str(exc)[:1200]
            prompt = (
                f"{user}\n\n上一次输出不符合结构要求：{last_error}\n"
                "请只输出修正后的 JSON，不要解释。"
            )
    raise ValidationError(f"模型输出不符合结构要求：{last_error}")


# ---------------------------------------------------------------------------
# 业务服务
# ---------------------------------------------------------------------------


class TestGenerationService:
    def __init__(self, session: AsyncSession, llm: LLMProvider | None = None) -> None:
        self.session = session
        self.llm = llm or get_llm()
        self.task_repo = TestTaskRepository(session)
        self.plan_repo = TestPlanRepository(session)
        self.case_repo = TestCaseRepository(session)

    async def _task(self, task_id: uuid.UUID) -> TestTask:
        task = await self.task_repo.get(task_id)
        if task is None:
            raise NotFoundError("TestTask", task_id)
        if not (task.requirement_text or "").strip():
            raise BadRequestError("任务没有需求描述，无法进行分析或生成。")
        return task

    async def latest_analysis(self, task_id: uuid.UUID) -> TestAnalysis | None:
        stmt = (
            select(TestAnalysis)
            .where(TestAnalysis.task_id == task_id)
            .order_by(TestAnalysis.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def analyze(self, task_id: uuid.UUID) -> TestAnalysis:
        task = await self._task(task_id)
        user = (
            f"任务标题：{task.title}\n"
            f"任务类型：{task.task_type}\n"
            f"需求原文：\n{task.requirement_text}\n\n"
            "请输出需求分析 JSON，字段：functional_points（功能点数组）、scope（范围）、"
            "preconditions（前置条件数组）、dependencies（依赖数组）、risks（风险数组）、"
            "boundary_conditions（边界条件数组）、open_questions（待澄清问题数组）。"
        )
        output, model = await _generate_json(
            self.llm, system=_SYSTEM_PROMPT, user=user, model_cls=AnalysisOutput
        )
        analysis = TestAnalysis(
            task_id=task.id,
            functional_points=output.functional_points,
            scope=output.scope or None,
            preconditions=output.preconditions,
            dependencies=output.dependencies,
            risks=output.risks,
            boundary_conditions=output.boundary_conditions,
            open_questions=output.open_questions,
            raw=output.model_dump(),
            model=model,
        )
        self.session.add(analysis)
        await self.session.flush()
        return analysis

    async def generate_plan(self, task_id: uuid.UUID) -> TestPlan:
        task = await self._task(task_id)
        analysis = await self.latest_analysis(task_id)
        analysis_text = (
            json.dumps(
                {
                    "functional_points": analysis.functional_points,
                    "risks": analysis.risks,
                    "boundary_conditions": analysis.boundary_conditions,
                    "open_questions": analysis.open_questions,
                },
                ensure_ascii=False,
            )
            if analysis
            else "（尚无需求分析，请先基于需求原文制定计划）"
        )
        user = (
            f"任务标题：{task.title}\n"
            f"需求原文：\n{task.requirement_text}\n\n"
            f"需求分析：\n{analysis_text}\n\n"
            "请输出测试计划 JSON，字段：title、objective、scope、strategy、environment（对象）、"
            "test_data（对象）、risks（数组）、exit_criteria（数组）。"
        )
        output, _model = await _generate_json(
            self.llm, system=_SYSTEM_PROMPT, user=user, model_cls=PlanOutput
        )
        plan = await self.plan_repo.create(
            task_id=task.id,
            title=output.title[:300],
            objective=output.objective or None,
            scope=output.scope or None,
            strategy=output.strategy or None,
            environment=output.environment,
            test_data=output.test_data,
            risks=output.risks,
            exit_criteria=output.exit_criteria,
            status="draft",
        )
        return plan

    async def generate_cases(self, plan_id: uuid.UUID, count: int = 8) -> list[TestCase]:
        plan = await self.plan_repo.get(plan_id)
        if plan is None:
            raise NotFoundError("TestPlan", plan_id)
        if plan.status != "approved":
            raise BadRequestError("测试计划批准后才能生成用例，避免绕过计划审核。")
        task = await self._task(plan.task_id)
        analysis = await self.latest_analysis(task.id)
        analysis_text = (
            json.dumps(
                {
                    "functional_points": analysis.functional_points,
                    "risks": analysis.risks,
                    "boundary_conditions": analysis.boundary_conditions,
                },
                ensure_ascii=False,
            )
            if analysis
            else "（无）"
        )
        user = (
            f"任务标题：{task.title}\n"
            f"需求原文：\n{task.requirement_text}\n\n"
            f"测试计划：\n{plan.objective or ''}\n{plan.scope or ''}\n{plan.strategy or ''}\n\n"
            f"需求分析：\n{analysis_text}\n\n"
            f"请生成不超过 {count} 条测试用例，输出 JSON："
            '{"cases":[{"title":"","case_type":"functional|boundary|exception|compatibility|'
            'performance|network|gameplay|llm_prompt|llm_rag|llm_tool","priority":"P0|P1|P2|P3",'
            '"preconditions":"","test_data":{},"steps":[{"action":"","expected_result":""}],'
            '"tags":[""]}]}'
        )
        output, _model = await _generate_json(
            self.llm, system=_SYSTEM_PROMPT, user=user, model_cls=CasesOutput
        )

        created: list[TestCase] = []
        for item in output.cases[:count]:
            case_no = await self.case_repo.next_case_no(task.project_id)
            case = await self.case_repo.create(
                project_id=task.project_id,
                task_id=task.id,
                plan_id=plan.id,
                case_no=case_no,
                title=item.title[:300],
                case_type=item.case_type.value,
                priority=item.priority.value,
                preconditions=item.preconditions,
                test_data=item.test_data,
                steps=[
                    {
                        "step_number": index + 1,
                        "action": step.action,
                        "expected_result": step.expected_result,
                    }
                    for index, step in enumerate(item.steps)
                ],
                tags=item.tags[:20],
                source="agent",
                status="draft",
            )
            created.append(case)
        return created
