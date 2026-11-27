"""测试管理域的请求/响应模型。

约定：
- 状态字段只出现在响应里；创建和更新请求不能直接写状态，必须走动作接口。
- 步骤、标签、测试数据使用结构化字段，禁止把整段自然语言塞进一个字符串。
- 与事故域一样使用 snake_case，前端类型定义直接对应。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator

from opspilot_backend.domain.testing_enums import (
    CaseSource,
    CaseStatus,
    CaseType,
    ExecutionMode,
    ExecutionStatus,
    PlanStatus,
    Priority,
    ProjectStatus,
    ProjectType,
    ReportStatus,
    ResultStatus,
    TaskStatus,
    TaskType,
)

T = TypeVar("T")


class ListResponse(BaseModel, Generic[T]):  # noqa: UP046 - 保持 Python 3.11 兼容
    """与事故域一致的分页信封。"""

    items: list[T]
    total: int
    offset: int
    limit: int


# ---------------------------------------------------------------------------
# 项目
# ---------------------------------------------------------------------------


class TestProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    project_type: ProjectType = ProjectType.GENERAL

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("项目名称不能为空")
        return value


class TestProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    project_type: ProjectType | None = None


class TestProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    project_type: ProjectType
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------


class TestTaskCreate(BaseModel):
    project_id: uuid.UUID
    title: str = Field(..., min_length=1, max_length=300)
    requirement_text: str | None = Field(default=None, max_length=20000)
    task_type: TaskType = TaskType.FUNCTIONAL
    priority: Priority = Priority.P2
    scope: str | None = Field(default=None, max_length=8000)
    owner: str | None = Field(default=None, max_length=128)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("任务标题不能为空")
        return value


class TestTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    requirement_text: str | None = Field(default=None, max_length=20000)
    task_type: TaskType | None = None
    priority: Priority | None = None
    scope: str | None = Field(default=None, max_length=8000)
    owner: str | None = Field(default=None, max_length=128)


class TestTaskTransition(BaseModel):
    target_status: TaskStatus
    note: str | None = Field(default=None, max_length=2000)


class TestTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    requirement_text: str | None = None
    task_type: TaskType
    priority: Priority
    scope: str | None = None
    owner: str | None = None
    status: TaskStatus
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# 用例
# ---------------------------------------------------------------------------


class TestCaseStep(BaseModel):
    """一步操作与它的预期结果。"""

    step_number: int = Field(..., ge=1)
    action: str = Field(..., min_length=1, max_length=2000)
    expected_result: str = Field(..., min_length=1, max_length=2000)
    test_data: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("action", "expected_result")
    @classmethod
    def _strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("步骤中的操作与预期结果不能为空")
        return value


class TestCaseCreate(BaseModel):
    project_id: uuid.UUID
    task_id: uuid.UUID
    plan_id: uuid.UUID | None = None
    title: str = Field(..., min_length=1, max_length=300)
    case_type: CaseType = CaseType.FUNCTIONAL
    priority: Priority = Priority.P2
    preconditions: str | None = Field(default=None, max_length=8000)
    test_data: dict | None = None
    steps: list[TestCaseStep] = Field(..., min_length=1)
    tags: list[str] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("用例标题不能为空")
        return value

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        return [tag.strip() for tag in value if tag.strip()][:20]


class TestCaseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    case_type: CaseType | None = None
    priority: Priority | None = None
    preconditions: str | None = Field(default=None, max_length=8000)
    test_data: dict | None = None
    steps: list[TestCaseStep] | None = Field(default=None, min_length=1)
    tags: list[str] | None = None
    #: 阶段 3 绑定受控 pytest 节点：executable_tests/xxx.py::test_name
    automation_ref: str | None = Field(default=None, max_length=300)


class TestCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    task_id: uuid.UUID
    plan_id: uuid.UUID | None = None
    case_no: str
    title: str
    case_type: CaseType
    priority: Priority
    preconditions: str | None = None
    test_data: dict | None = None
    steps: list[TestCaseStep]
    tags: list[str]
    source: CaseSource
    status: CaseStatus
    reviewer: str | None = None
    review_comment: str | None = None
    automation_ref: str | None = None
    created_at: datetime
    updated_at: datetime


class TestCaseReview(BaseModel):
    """批准或驳回时记录审核人；没有用户体系时允许为空。"""

    reviewer: str | None = Field(default=None, max_length=128)
    comment: str | None = Field(default=None, max_length=2000)


# ---------------------------------------------------------------------------
# 阶段 2：需求分析、测试计划与 Agent 生成
# ---------------------------------------------------------------------------


class RequirementAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    functional_points: list[str]
    scope: str | None = None
    preconditions: list[str]
    dependencies: list[str]
    risks: list[str]
    boundary_conditions: list[str]
    open_questions: list[str]
    model: str | None = None
    created_at: datetime


class TestPlanUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    objective: str | None = Field(default=None, max_length=8000)
    scope: str | None = Field(default=None, max_length=8000)
    strategy: str | None = Field(default=None, max_length=8000)
    environment: dict | None = None
    test_data: dict | None = None
    risks: list[str] | None = None
    exit_criteria: list[str] | None = None


class TestPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    title: str
    objective: str | None = None
    scope: str | None = None
    strategy: str | None = None
    environment: dict | None = None
    test_data: dict | None = None
    risks: list[str]
    exit_criteria: list[str]
    status: PlanStatus
    reviewer: str | None = None
    review_comment: str | None = None
    created_at: datetime
    updated_at: datetime


class GenerateCasesRequest(BaseModel):
    """每次生成数量上限 20，避免一次写入过多待审用例。"""

    count: int = Field(default=8, ge=1, le=20)


# ---------------------------------------------------------------------------
# 阶段 3：执行与结果
# ---------------------------------------------------------------------------


class ManualResultInput(BaseModel):
    case_id: uuid.UUID
    status: ResultStatus
    actual_result: str | None = Field(default=None, max_length=8000)
    notes: str | None = Field(default=None, max_length=4000)


class ExecutionCreate(BaseModel):
    mode: ExecutionMode = ExecutionMode.MANUAL
    plan_id: uuid.UUID | None = None
    case_ids: list[uuid.UUID] = Field(default_factory=list)
    environment: dict | None = None
    manual_results: list[ManualResultInput] = Field(default_factory=list)


class TestResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    execution_id: uuid.UUID
    case_id: uuid.UUID | None = None
    status: ResultStatus
    actual_result: str | None = None
    duration_ms: int | None = None
    error_message: str | None = None
    stack_trace: str | None = None
    log_excerpt: str | None = None
    attachments: list | None = None
    created_at: datetime


class TestExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    plan_id: uuid.UUID | None = None
    mode: ExecutionMode
    status: ExecutionStatus
    environment: dict | None = None
    log_path: str | None = None
    summary: dict | None = None
    triggered_by: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# 阶段 4：失败分析与测试报告
# ---------------------------------------------------------------------------


class FailureAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    execution_id: uuid.UUID
    summary: str | None = None
    causes: list[str]
    evidence: list[str]
    recommendations: list[str]
    confidence: float | None = None
    model: str | None = None
    created_at: datetime


class TestReportGenerate(BaseModel):
    execution_id: uuid.UUID
    title: str | None = Field(default=None, max_length=300)


class TestReportRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    execution_id: uuid.UUID | None = None
    title: str
    content_md: str | None = None
    stats: dict | None = None
    status: ReportStatus
    reviewer: str | None = None
    review_comment: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# 阶段 5：回归测试与游戏测试模板
# ---------------------------------------------------------------------------


class RegressionSuiteCreate(BaseModel):
    task_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    case_ids: list[uuid.UUID] = Field(..., min_length=1)


class RegressionSuiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    task_id: uuid.UUID
    name: str
    description: str | None = None
    case_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime


class RegressionCompareRequest(BaseModel):
    suite_id: uuid.UUID | None = None
    base_execution_id: uuid.UUID
    target_execution_id: uuid.UUID


class RegressionChange(BaseModel):
    case_id: uuid.UUID | None = None
    case_no: str
    title: str
    base_status: str | None = None
    target_status: str | None = None
    #: regressed / fixed / changed / unchanged / new_case / missing
    change: str


class RegressionComparisonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    suite_id: uuid.UUID | None = None
    base_execution_id: uuid.UUID
    target_execution_id: uuid.UUID
    changes: list[RegressionChange]
    summary: dict | None = None
    created_at: datetime


class TemplateCaseRead(BaseModel):
    title: str
    case_type: CaseType
    priority: Priority
    preconditions: str | None = None
    steps: list[TestCaseStep]
    tags: list[str] = Field(default_factory=list)


class TestTemplateRead(BaseModel):
    key: str
    name: str
    description: str
    project_type: ProjectType
    task_type: TaskType
    requirement_text: str
    cases: list[TemplateCaseRead]


class TemplateApplyRequest(BaseModel):
    project_id: uuid.UUID
    template_key: str = Field(..., min_length=1, max_length=64)


class TemplateApplyRead(BaseModel):
    task: TestTaskRead
    case_count: int
