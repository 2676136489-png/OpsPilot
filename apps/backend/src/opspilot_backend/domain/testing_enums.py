"""测试管理域的状态与枚举定义。

这里只放测试项目、测试任务、测试计划和测试用例相关的词汇。事故响应域的
枚举保留在 ``domain/enums.py``，两边不共享状态机，避免一个领域的合法状态
被另一个领域误用。

状态机原则：
- 只有服务层可以修改状态，API 与前端只能提交“目标状态”请求。
- 每次流转都必须显式列在 ``*_TRANSITIONS`` 中，未列出的跳转一律拒绝。
- 已批准用例只读，修改必须复制成新的草稿。
"""

from __future__ import annotations

from enum import Enum


class StrEnum(str, Enum):  # noqa: UP042 - 与 domain/enums.py 保持一致，兼容 Python 3.11
    """与 ``domain/enums.py`` 保持一致的字符串枚举基类。"""

    def __str__(self) -> str:  # pragma: no cover - 仅为可读性
        return str(self.value)


# ---------------------------------------------------------------------------
# 项目
# ---------------------------------------------------------------------------


class ProjectType(StrEnum):
    """测试项目类型。"""

    GENERAL = "general"  # 通用软件
    GAME = "game"  # 游戏功能
    LLM = "llm"  # 大模型应用


class ProjectStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------


class TaskType(StrEnum):
    FUNCTIONAL = "functional"
    REGRESSION = "regression"
    PERFORMANCE = "performance"
    COMPATIBILITY = "compatibility"
    SECURITY = "security"
    GAME = "game"
    LLM = "llm"


class Priority(StrEnum):
    """测试任务与用例共用的优先级。"""

    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


class TaskStatus(StrEnum):
    DRAFT = "draft"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ARCHIVED = "archived"


# ---------------------------------------------------------------------------
# 计划与用例
# ---------------------------------------------------------------------------


class PlanStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class CaseType(StrEnum):
    FUNCTIONAL = "functional"
    BOUNDARY = "boundary"
    EXCEPTION = "exception"
    COMPATIBILITY = "compatibility"
    PERFORMANCE = "performance"
    NETWORK = "network"
    GAMEPLAY = "gameplay"
    LLM_PROMPT = "llm_prompt"
    LLM_RAG = "llm_rag"
    LLM_TOOL = "llm_tool"


class CaseStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class CaseSource(StrEnum):
    MANUAL = "manual"
    AGENT = "agent"


# ---------------------------------------------------------------------------
# 执行与报告（阶段 1 只建表，不开放接口）
# ---------------------------------------------------------------------------


class ExecutionMode(StrEnum):
    MANUAL = "manual"
    PYTEST = "pytest"
    #: 静态代码检测：语法检查与危险调用扫描，作为执行前的质量门禁。
    STATIC_ANALYSIS = "static_analysis"
    #: 回归执行：复用 pytest 执行器跑历史用例集。
    REGRESSION = "regression"


class ExecutionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    CANCELLED = "cancelled"


class ResultStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"
    BLOCKED = "blocked"
    NOT_RUN = "not_run"


class ReportStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"
    ARCHIVED = "archived"


# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------

#: 任务状态只能沿这些边前进；``draft → completed`` 这类跳转不合法。
TASK_TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.DRAFT: frozenset({TaskStatus.READY, TaskStatus.ARCHIVED}),
    TaskStatus.READY: frozenset(
        {TaskStatus.IN_PROGRESS, TaskStatus.DRAFT, TaskStatus.ARCHIVED}
    ),
    TaskStatus.IN_PROGRESS: frozenset(
        {TaskStatus.COMPLETED, TaskStatus.READY, TaskStatus.ARCHIVED}
    ),
    TaskStatus.COMPLETED: frozenset({TaskStatus.ARCHIVED}),
    TaskStatus.ARCHIVED: frozenset(),
}

#: 用例审核状态机。批准后只能归档，不能直接回到草稿。
CASE_TRANSITIONS: dict[CaseStatus, frozenset[CaseStatus]] = {
    CaseStatus.DRAFT: frozenset({CaseStatus.PENDING_REVIEW, CaseStatus.ARCHIVED}),
    CaseStatus.PENDING_REVIEW: frozenset(
        {CaseStatus.APPROVED, CaseStatus.REJECTED}
    ),
    CaseStatus.REJECTED: frozenset({CaseStatus.DRAFT, CaseStatus.ARCHIVED}),
    CaseStatus.APPROVED: frozenset({CaseStatus.ARCHIVED}),
    CaseStatus.ARCHIVED: frozenset(),
}

#: 测试计划与用例共用同一套审核语义。
PLAN_TRANSITIONS: dict[PlanStatus, frozenset[PlanStatus]] = {
    PlanStatus.DRAFT: frozenset(
        {PlanStatus.PENDING_REVIEW, PlanStatus.ARCHIVED}
    ),
    PlanStatus.PENDING_REVIEW: frozenset(
        {PlanStatus.APPROVED, PlanStatus.REJECTED}
    ),
    PlanStatus.REJECTED: frozenset({PlanStatus.DRAFT, PlanStatus.ARCHIVED}),
    PlanStatus.APPROVED: frozenset({PlanStatus.ARCHIVED}),
    PlanStatus.ARCHIVED: frozenset(),
}

#: 用例可编辑的状态。``pending_review`` 和 ``approved`` 都不可改写：
#: 前者正在被审核，后者已经作为执行依据，改了就会让审核结论失真。
EDITABLE_CASE_STATUSES = frozenset({CaseStatus.DRAFT, CaseStatus.REJECTED})

#: 任务可编辑的状态。进入执行后只允许流转，不允许改需求内容。
EDITABLE_TASK_STATUSES = frozenset({TaskStatus.DRAFT, TaskStatus.READY})

__all__ = [
    "ProjectType",
    "ProjectStatus",
    "TaskType",
    "Priority",
    "TaskStatus",
    "PlanStatus",
    "CaseType",
    "CaseStatus",
    "CaseSource",
    "ExecutionMode",
    "ExecutionStatus",
    "ResultStatus",
    "ReportStatus",
    "TASK_TRANSITIONS",
    "CASE_TRANSITIONS",
    "PLAN_TRANSITIONS",
    "EDITABLE_CASE_STATUSES",
    "EDITABLE_TASK_STATUSES",
]
