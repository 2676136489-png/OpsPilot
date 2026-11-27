"""测试管理域的持久化模型。

阶段 1 一次性建好 7 张表，但只开放“项目 / 任务 / 用例”的接口。这样做是为了
避开一个现实问题：项目使用 SQLite + ``Base.metadata.create_all``，没有迁移
工具，后续再给已有表加列不会自动生效。先把执行与报告表建好，阶段 3/4 只需
补业务代码，不必重建数据库。

所有实体都用 UUID 主键与 ``created_at / updated_at``，与事故域保持一致。
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from opspilot_backend.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from opspilot_backend.models.types import (
    TEST_CASE_SOURCE,
    TEST_CASE_STATUS,
    TEST_CASE_TYPE,
    TEST_EXECUTION_MODE,
    TEST_EXECUTION_STATUS,
    TEST_PLAN_STATUS,
    TEST_PRIORITY,
    TEST_PROJECT_STATUS,
    TEST_PROJECT_TYPE,
    TEST_REPORT_STATUS,
    TEST_RESULT_STATUS,
    TEST_TASK_STATUS,
    TEST_TASK_TYPE,
)


class TestProject(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """测试项目：一个项目下可以有多个任务与用例。"""

    __tablename__ = "test_projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    project_type: Mapped[str] = mapped_column(TEST_PROJECT_TYPE, nullable=False, default="general")
    status: Mapped[str] = mapped_column(
        TEST_PROJECT_STATUS, nullable=False, default="active", index=True
    )


class TestTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """测试任务：承载一段需求或一个功能范围。"""

    __tablename__ = "test_tasks"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    requirement_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    task_type: Mapped[str] = mapped_column(TEST_TASK_TYPE, nullable=False, default="functional")
    priority: Mapped[str] = mapped_column(TEST_PRIORITY, nullable=False, default="P2", index=True)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(
        TEST_TASK_STATUS, nullable=False, default="draft", index=True
    )


class TestPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """测试计划：阶段 2 开放接口，阶段 1 只建表。"""

    __tablename__ = "test_plans"

    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    strategy: Mapped[str | None] = mapped_column(Text, nullable=True)
    environment: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    test_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    risks: Mapped[list | None] = mapped_column(JSON, nullable=True)
    exit_criteria: Mapped[list | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        TEST_PLAN_STATUS, nullable=False, default="draft", index=True
    )
    reviewer: Mapped[str | None] = mapped_column(String(128), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class TestCase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """测试用例：结构化步骤是执行与审核的最小依据。"""

    __tablename__ = "test_cases"
    __table_args__ = (
        UniqueConstraint("project_id", "case_no", name="uq_test_case_no_per_project"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # 阶段 1 可以为空；阶段 2 生成计划后再绑定。
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_plans.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    case_no: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    case_type: Mapped[str] = mapped_column(TEST_CASE_TYPE, nullable=False, default="functional")
    priority: Mapped[str] = mapped_column(TEST_PRIORITY, nullable=False, default="P2", index=True)
    preconditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    test_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    #: ``[{"step_number": 1, "action": "...", "expected_result": "..."}]``
    steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source: Mapped[str] = mapped_column(TEST_CASE_SOURCE, nullable=False, default="manual")
    status: Mapped[str] = mapped_column(
        TEST_CASE_STATUS, nullable=False, default="draft", index=True
    )
    reviewer: Mapped[str | None] = mapped_column(String(128), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: 阶段 3 绑定 pytest 节点，例如 ``tests/executable/test_login.py::test_ok``。
    automation_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)


class TestExecution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """一次测试执行。阶段 3 才会写入，历史记录只追加不覆盖。"""

    __tablename__ = "test_executions"

    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_plans.id", ondelete="SET NULL"),
        nullable=True,
    )
    mode: Mapped[str] = mapped_column(TEST_EXECUTION_MODE, nullable=False, default="manual")
    status: Mapped[str] = mapped_column(
        TEST_EXECUTION_STATUS, nullable=False, default="pending", index=True
    )
    environment: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    log_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    triggered_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TestResult(UUIDPrimaryKeyMixin, Base):
    """单条用例结果。失败与执行器异常必须分开记录。"""

    __tablename__ = "test_results"

    execution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_executions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_cases.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        TEST_RESULT_STATUS, nullable=False, default="not_run", index=True
    )
    actual_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    stack_trace: Mapped[str | None] = mapped_column(Text, nullable=True)
    log_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachments: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, server_default=func.now()
    )


class TestReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """测试报告。统计由程序计算，阶段 4 才开放接口。"""

    __tablename__ = "test_reports"

    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    execution_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_executions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content_md: Mapped[str | None] = mapped_column(Text, nullable=True)
    stats: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        TEST_REPORT_STATUS, nullable=False, default="draft", index=True
    )
    reviewer: Mapped[str | None] = mapped_column(String(128), nullable=True)
    review_comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class TestAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """需求分析结果：Agent 的第一份结构化产出。"""

    __tablename__ = "test_analyses"

    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    functional_points: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    scope: Mapped[str | None] = mapped_column(Text, nullable=True)
    preconditions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    dependencies: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    risks: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    boundary_conditions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    open_questions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    raw: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)


class TestFailureAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """失败分析：只引用真实结果与日志，不生成通过/失败结论。"""

    __tablename__ = "test_failure_analyses"

    execution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_executions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    causes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    recommendations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)


class TestRegressionSuite(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """回归测试集：一组历史已批准用例。"""

    __tablename__ = "test_regression_suites"

    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    case_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


class TestRegressionComparison(UUIDPrimaryKeyMixin, Base):
    """两次执行的结果对比，仅依据真实结果计算。"""

    __tablename__ = "test_regression_comparisons"

    suite_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_regression_suites.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    base_execution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_executions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    target_execution_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_executions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    changes: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utcnow, server_default=func.now()
    )


__all__ = [
    "TestProject",
    "TestTask",
    "TestPlan",
    "TestCase",
    "TestExecution",
    "TestResult",
    "TestReport",
    "TestAnalysis",
    "TestFailureAnalysis",
    "TestRegressionSuite",
    "TestRegressionComparison",
]
