"""测试管理域业务服务。

这一层拥有状态机与跨对象校验：
- API 和 Agent 工具都不能直接改状态，只能调用这里的动作方法。
- 每次状态流转写一条 AuditLog，保证审核过程可追溯。
- 用例编号、任务归属、项目归档等规则集中在这里，避免前端重复实现。
"""

from __future__ import annotations

import uuid
from enum import Enum
from typing import Any, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.domain.errors import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    TestingStateTransitionError,
)
from opspilot_backend.domain.testing_enums import (
    CASE_TRANSITIONS,
    EDITABLE_CASE_STATUSES,
    EDITABLE_TASK_STATUSES,
    PLAN_TRANSITIONS,
    TASK_TRANSITIONS,
    CaseStatus,
    PlanStatus,
    TaskStatus,
)
from opspilot_backend.models import AuditLog, TestCase, TestPlan, TestProject, TestTask
from opspilot_backend.repositories.testing import (
    TestCaseRepository,
    TestPlanRepository,
    TestProjectRepository,
    TestTaskRepository,
)
from opspilot_backend.schemas.testing import (
    TestCaseCreate,
    TestCaseReview,
    TestCaseUpdate,
    TestPlanUpdate,
    TestProjectCreate,
    TestProjectUpdate,
    TestTaskCreate,
    TestTaskTransition,
    TestTaskUpdate,
)

E = TypeVar("E", bound=Enum)


def _enum(enum_cls: type[E], value: Any) -> E:  # noqa: UP047 - 保持 Python 3.11 兼容
    """把数据库里的字符串/枚举统一成枚举成员。

    SQLAlchemy 的 Enum 列在 SQLite 上返回字符串，在别处可能返回枚举；
    两种形态都要能进入状态机。
    """
    if isinstance(value, enum_cls):
        return value
    return enum_cls(value)


class _AuditedService:
    """写状态流转审计的公共方法。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _audit(
        self,
        action: str,
        resource_type: str,
        resource_id: uuid.UUID,
        *,
        parameters: dict[str, Any] | None = None,
        detail: str | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                actor="system",
                actor_type="system",
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id),
                parameters=parameters or {},
                outcome="success",
                detail=detail,
            )
        )


class TestProjectService(_AuditedService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.repo = TestProjectRepository(session)

    async def get_project(self, project_id: uuid.UUID) -> TestProject:
        project = await self.repo.get(project_id)
        if project is None:
            raise NotFoundError("TestProject", project_id)
        return project

    async def create_project(self, payload: TestProjectCreate) -> TestProject:
        existing = await self.repo.get_by_name(payload.name)
        if existing is not None:
            raise BadRequestError(f"测试项目 '{payload.name}' 已存在。")
        project = await self.repo.create(
            name=payload.name,
            description=payload.description,
            project_type=payload.project_type.value,
            status="active",
        )
        self._audit(
            "test_project.created",
            "test_project",
            project.id,
            parameters={"name": project.name, "project_type": project.project_type},
        )
        return project

    async def list_projects(
        self,
        *,
        status: str | None = None,
        project_type: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestProject], int]:
        return await self.repo.list(
            status=status,
            project_type=project_type,
            offset=offset,
            limit=limit,
        )

    async def update_project(
        self, project_id: uuid.UUID, payload: TestProjectUpdate
    ) -> TestProject:
        project = await self.get_project(project_id)
        if project.status == "archived":
            raise ConflictError("已归档的测试项目不能再修改。")

        fields = payload.model_dump(exclude_unset=True)
        # 名称与标题是非空列，显式传 null 不能把它们清空。
        if fields.get("name") is None:
            fields.pop("name", None)
        name = fields.get("name")
        if name is not None and name != project.name:
            existing = await self.repo.get_by_name(name)
            if existing is not None:
                raise BadRequestError(f"测试项目 '{name}' 已存在。")
        if "project_type" in fields and fields["project_type"] is not None:
            fields["project_type"] = fields["project_type"].value
        for key, value in fields.items():
            setattr(project, key, value)
        await self.session.flush()
        return project

    async def archive_project(self, project_id: uuid.UUID) -> TestProject:
        project = await self.get_project(project_id)
        if project.status == "archived":
            raise ConflictError("测试项目已经归档。")
        project.status = "archived"
        self._audit(
            "test_project.archived",
            "test_project",
            project.id,
            parameters={"name": project.name},
        )
        await self.session.flush()
        return project


class TestTaskService(_AuditedService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.repo = TestTaskRepository(session)
        self.project_repo = TestProjectRepository(session)

    async def get_task(self, task_id: uuid.UUID) -> TestTask:
        task = await self.repo.get(task_id)
        if task is None:
            raise NotFoundError("TestTask", task_id)
        return task

    async def _require_active_project(self, project_id: uuid.UUID) -> TestProject:
        project = await self.project_repo.get(project_id)
        if project is None:
            raise BadRequestError(f"测试项目 {project_id} 不存在。")
        if project.status == "archived":
            raise BadRequestError("已归档的测试项目不能新增任务。")
        return project

    async def create_task(self, payload: TestTaskCreate) -> TestTask:
        await self._require_active_project(payload.project_id)
        task = await self.repo.create(
            project_id=payload.project_id,
            title=payload.title,
            requirement_text=payload.requirement_text,
            task_type=payload.task_type.value,
            priority=payload.priority.value,
            scope=payload.scope,
            owner=payload.owner,
            status="draft",
        )
        self._audit(
            "test_task.created",
            "test_task",
            task.id,
            parameters={"project_id": str(task.project_id), "title": task.title},
        )
        return task

    async def list_tasks(
        self,
        *,
        project_id: uuid.UUID | None = None,
        status: str | None = None,
        priority: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestTask], int]:
        return await self.repo.list(
            project_id=project_id,
            status=status,
            priority=priority,
            offset=offset,
            limit=limit,
        )

    async def update_task(
        self, task_id: uuid.UUID, payload: TestTaskUpdate
    ) -> TestTask:
        task = await self.get_task(task_id)
        status = _enum(TaskStatus, task.status)
        if status not in EDITABLE_TASK_STATUSES:
            raise ConflictError(
                f"任务处于 {status.value} 状态，只有草稿或待开始的任务可以编辑。"
            )

        fields = payload.model_dump(exclude_unset=True)
        if fields.get("title") is None:
            fields.pop("title", None)
        for key in ("task_type", "priority"):
            if key in fields and fields[key] is not None:
                fields[key] = fields[key].value
        for key, value in fields.items():
            setattr(task, key, value)
        await self.session.flush()
        return task

    async def transition_task(
        self, task_id: uuid.UUID, payload: TestTaskTransition
    ) -> TestTask:
        task = await self.get_task(task_id)
        current = _enum(TaskStatus, task.status)
        target = payload.target_status
        allowed = TASK_TRANSITIONS.get(current, frozenset())
        if target not in allowed:
            raise TestingStateTransitionError(
                "测试任务",
                current.value,
                target.value,
                sorted(status.value for status in allowed),
            )

        task.status = target.value
        self._audit(
            "test_task.transitioned",
            "test_task",
            task.id,
            parameters={
                "from": current.value,
                "to": target.value,
                "note": payload.note,
            },
            detail=payload.note,
        )
        await self.session.flush()
        return task


class TestPlanService(_AuditedService):
    """测试计划的草稿、审核与归档。"""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.repo = TestPlanRepository(session)

    async def get_plan(self, plan_id: uuid.UUID) -> TestPlan:
        plan = await self.repo.get(plan_id)
        if plan is None:
            raise NotFoundError("TestPlan", plan_id)
        return plan

    async def list_plans(
        self,
        *,
        task_id: uuid.UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestPlan], int]:
        return await self.repo.list(
            task_id=task_id, status=status, offset=offset, limit=limit
        )

    async def update_plan(
        self, plan_id: uuid.UUID, payload: TestPlanUpdate
    ) -> TestPlan:
        plan = await self.get_plan(plan_id)
        current = _enum(PlanStatus, plan.status)
        if current not in (PlanStatus.DRAFT, PlanStatus.REJECTED):
            raise ConflictError(
                f"测试计划处于 {current.value} 状态，只有草稿或已驳回的计划可以编辑。"
            )

        fields = payload.model_dump(exclude_unset=True)
        if fields.get("title") is None:
            fields.pop("title", None)
        for key, value in fields.items():
            setattr(plan, key, value)
        if current == PlanStatus.REJECTED:
            plan.status = PlanStatus.DRAFT.value
            plan.reviewer = None
            plan.review_comment = None
        await self.session.flush()
        return plan

    async def submit_review(self, plan_id: uuid.UUID) -> TestPlan:
        plan = await self.get_plan(plan_id)
        current = _enum(PlanStatus, plan.status)
        if current not in (PlanStatus.DRAFT, PlanStatus.REJECTED):
            raise TestingStateTransitionError(
                "测试计划",
                current.value,
                PlanStatus.PENDING_REVIEW.value,
                sorted(
                    status.value
                    for status in PLAN_TRANSITIONS.get(current, frozenset())
                ),
            )
        if not plan.objective and not plan.scope:
            raise BadRequestError("测试计划至少需要填写目标或范围才能提交审核。")

        plan.status = PlanStatus.PENDING_REVIEW.value
        plan.reviewer = None
        plan.review_comment = None
        self._audit(
            "test_plan.submitted",
            "test_plan",
            plan.id,
            parameters={"from": current.value, "to": plan.status},
        )
        await self.session.flush()
        return plan

    async def approve_plan(
        self, plan_id: uuid.UUID, payload: TestCaseReview
    ) -> TestPlan:
        plan = await self.get_plan(plan_id)
        current = _enum(PlanStatus, plan.status)
        if current != PlanStatus.PENDING_REVIEW:
            raise TestingStateTransitionError(
                "测试计划",
                current.value,
                PlanStatus.APPROVED.value,
                sorted(
                    status.value
                    for status in PLAN_TRANSITIONS.get(current, frozenset())
                ),
            )
        plan.status = PlanStatus.APPROVED.value
        plan.reviewer = (payload.reviewer or "").strip() or "未指定"
        plan.review_comment = payload.comment
        self._audit(
            "test_plan.approved",
            "test_plan",
            plan.id,
            parameters={"from": current.value, "to": plan.status},
            detail=payload.comment,
        )
        await self.session.flush()
        return plan

    async def reject_plan(
        self, plan_id: uuid.UUID, payload: TestCaseReview
    ) -> TestPlan:
        comment = (payload.comment or "").strip()
        if not comment:
            raise BadRequestError("驳回测试计划时必须填写审核意见。")
        plan = await self.get_plan(plan_id)
        current = _enum(PlanStatus, plan.status)
        if current != PlanStatus.PENDING_REVIEW:
            raise TestingStateTransitionError(
                "测试计划",
                current.value,
                PlanStatus.REJECTED.value,
                sorted(
                    status.value
                    for status in PLAN_TRANSITIONS.get(current, frozenset())
                ),
            )
        plan.status = PlanStatus.REJECTED.value
        plan.reviewer = (payload.reviewer or "").strip() or "未指定"
        plan.review_comment = comment
        self._audit(
            "test_plan.rejected",
            "test_plan",
            plan.id,
            parameters={"from": current.value, "to": plan.status},
            detail=comment,
        )
        await self.session.flush()
        return plan

    async def archive_plan(self, plan_id: uuid.UUID) -> TestPlan:
        plan = await self.get_plan(plan_id)
        current = _enum(PlanStatus, plan.status)
        if PlanStatus.ARCHIVED not in PLAN_TRANSITIONS.get(current, frozenset()):
            raise TestingStateTransitionError(
                "测试计划",
                current.value,
                PlanStatus.ARCHIVED.value,
                sorted(
                    status.value
                    for status in PLAN_TRANSITIONS.get(current, frozenset())
                ),
            )
        plan.status = PlanStatus.ARCHIVED.value
        self._audit(
            "test_plan.archived",
            "test_plan",
            plan.id,
            parameters={"from": current.value},
        )
        await self.session.flush()
        return plan


class TestCaseService(_AuditedService):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.repo = TestCaseRepository(session)
        self.task_repo = TestTaskRepository(session)
        self.project_repo = TestProjectRepository(session)

    async def get_case(self, case_id: uuid.UUID) -> TestCase:
        case = await self.repo.get(case_id)
        if case is None:
            raise NotFoundError("TestCase", case_id)
        return case

    async def create_case(self, payload: TestCaseCreate) -> TestCase:
        project = await self.project_repo.get(payload.project_id)
        if project is None:
            raise BadRequestError(f"测试项目 {payload.project_id} 不存在。")
        if project.status == "archived":
            raise BadRequestError("已归档的测试项目不能新增用例。")

        task = await self.task_repo.get(payload.task_id)
        if task is None:
            raise BadRequestError(f"测试任务 {payload.task_id} 不存在。")
        if task.project_id != payload.project_id:
            raise BadRequestError("测试任务不属于该测试项目。")
        if task.status == "archived":
            raise BadRequestError("已归档的测试任务不能新增用例。")

        if payload.plan_id is not None:
            plan = await self.session.get(TestPlan, payload.plan_id)
            if plan is None or plan.task_id != payload.task_id:
                raise BadRequestError("测试计划不存在或不属于该任务。")

        case_no = await self.repo.next_case_no(payload.project_id)
        case = await self.repo.create(
            project_id=payload.project_id,
            task_id=payload.task_id,
            plan_id=payload.plan_id,
            case_no=case_no,
            title=payload.title,
            case_type=payload.case_type.value,
            priority=payload.priority.value,
            preconditions=payload.preconditions,
            test_data=payload.test_data,
            steps=[step.model_dump() for step in payload.steps],
            tags=payload.tags,
            source="manual",
            status="draft",
        )
        self._audit(
            "test_case.created",
            "test_case",
            case.id,
            parameters={
                "project_id": str(case.project_id),
                "task_id": str(case.task_id),
                "case_no": case.case_no,
            },
        )
        return case

    async def list_cases(
        self,
        *,
        project_id: uuid.UUID | None = None,
        task_id: uuid.UUID | None = None,
        plan_id: uuid.UUID | None = None,
        status: str | None = None,
        case_type: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestCase], int]:
        return await self.repo.list(
            project_id=project_id,
            task_id=task_id,
            plan_id=plan_id,
            status=status,
            case_type=case_type,
            offset=offset,
            limit=limit,
        )

    async def update_case(
        self, case_id: uuid.UUID, payload: TestCaseUpdate
    ) -> TestCase:
        case = await self.get_case(case_id)
        status = _enum(CaseStatus, case.status)
        fields = payload.model_dump(exclude_unset=True)

        # 已批准用例的测试内容不可改，但“绑定自动化节点”不改变用例语义，
        # 允许单独更新；否则执行阶段永远无法把用例与 pytest 节点关联起来。
        if status == CaseStatus.APPROVED and set(fields) == {"automation_ref"}:
            ref = fields["automation_ref"]
            if ref and (
                not ref.startswith("executable_tests/") or "::" not in ref
            ):
                raise BadRequestError(
                    "automation_ref 必须指向 executable_tests/ 下的测试节点。"
                )
            case.automation_ref = ref
            await self.session.flush()
            return case

        if status not in EDITABLE_CASE_STATUSES:
            raise ConflictError(
                f"用例处于 {status.value} 状态，待审核或已批准的用例不能直接修改。"
            )

        if fields.get("title") is None:
            fields.pop("title", None)
        if "steps" in fields:
            steps = fields["steps"] or []
            if not steps:
                raise BadRequestError("测试用例至少需要一个执行步骤。")
            fields["steps"] = [
                step.model_dump() if hasattr(step, "model_dump") else step
                for step in steps
            ]
        for key in ("case_type", "priority"):
            if key in fields and fields[key] is not None:
                fields[key] = fields[key].value
        if "tags" in fields and fields["tags"] is not None:
            fields["tags"] = [tag.strip() for tag in fields["tags"] if tag.strip()][:20]
        automation_ref = fields.get("automation_ref")
        if automation_ref and (
            not automation_ref.startswith("executable_tests/") or "::" not in automation_ref
        ):
            raise BadRequestError(
                "automation_ref 必须指向 executable_tests/ 下的测试节点，例如 "
                "executable_tests/test_login.py::test_login_with_valid_password_returns_home。"
            )
        for key, value in fields.items():
            setattr(case, key, value)

        # 被驳回的用例允许修改；修改后回到草稿，审核人需要重新审核。
        if status == CaseStatus.REJECTED:
            case.status = CaseStatus.DRAFT.value
            case.reviewer = None
            case.review_comment = None
        await self.session.flush()
        return case

    async def submit_review(self, case_id: uuid.UUID) -> TestCase:
        case = await self.get_case(case_id)
        current = _enum(CaseStatus, case.status)
        if current not in (CaseStatus.DRAFT, CaseStatus.REJECTED):
            raise TestingStateTransitionError(
                "测试用例",
                current.value,
                CaseStatus.PENDING_REVIEW.value,
                sorted(
                    status.value
                    for status in CASE_TRANSITIONS.get(current, frozenset())
                ),
            )
        if not case.steps:
            raise BadRequestError("测试用例至少需要一个执行步骤才能提交审核。")

        case.status = CaseStatus.PENDING_REVIEW.value
        case.reviewer = None
        case.review_comment = None
        self._audit(
            "test_case.submitted",
            "test_case",
            case.id,
            parameters={"from": current.value, "to": case.status},
        )
        await self.session.flush()
        return case

    async def approve_case(
        self, case_id: uuid.UUID, payload: TestCaseReview
    ) -> TestCase:
        case = await self.get_case(case_id)
        current = _enum(CaseStatus, case.status)
        if current != CaseStatus.PENDING_REVIEW:
            raise TestingStateTransitionError(
                "测试用例",
                current.value,
                CaseStatus.APPROVED.value,
                sorted(
                    status.value
                    for status in CASE_TRANSITIONS.get(current, frozenset())
                ),
            )

        case.status = CaseStatus.APPROVED.value
        case.reviewer = (payload.reviewer or "").strip() or "未指定"
        case.review_comment = payload.comment
        self._audit(
            "test_case.approved",
            "test_case",
            case.id,
            parameters={"from": current.value, "to": case.status},
            detail=payload.comment,
        )
        await self.session.flush()
        return case

    async def reject_case(
        self, case_id: uuid.UUID, payload: TestCaseReview
    ) -> TestCase:
        comment = (payload.comment or "").strip()
        if not comment:
            raise BadRequestError("驳回测试用例时必须填写审核意见。")

        case = await self.get_case(case_id)
        current = _enum(CaseStatus, case.status)
        if current != CaseStatus.PENDING_REVIEW:
            raise TestingStateTransitionError(
                "测试用例",
                current.value,
                CaseStatus.REJECTED.value,
                sorted(
                    status.value
                    for status in CASE_TRANSITIONS.get(current, frozenset())
                ),
            )

        case.status = CaseStatus.REJECTED.value
        case.reviewer = (payload.reviewer or "").strip() or "未指定"
        case.review_comment = comment
        self._audit(
            "test_case.rejected",
            "test_case",
            case.id,
            parameters={"from": current.value, "to": case.status},
            detail=comment,
        )
        await self.session.flush()
        return case

    async def archive_case(self, case_id: uuid.UUID) -> TestCase:
        case = await self.get_case(case_id)
        current = _enum(CaseStatus, case.status)
        if CaseStatus.ARCHIVED not in CASE_TRANSITIONS.get(current, frozenset()):
            raise TestingStateTransitionError(
                "测试用例",
                current.value,
                CaseStatus.ARCHIVED.value,
                sorted(
                    status.value
                    for status in CASE_TRANSITIONS.get(current, frozenset())
                ),
            )
        case.status = CaseStatus.ARCHIVED.value
        self._audit(
            "test_case.archived",
            "test_case",
            case.id,
            parameters={"from": current.value},
        )
        await self.session.flush()
        return case

    async def duplicate_case(self, case_id: uuid.UUID) -> TestCase:
        source = await self.get_case(case_id)
        case_no = await self.repo.next_case_no(source.project_id)
        copy = await self.repo.create(
            project_id=source.project_id,
            task_id=source.task_id,
            plan_id=source.plan_id,
            case_no=case_no,
            title=f"{source.title}（副本）"[:300],
            case_type=source.case_type,
            priority=source.priority,
            preconditions=source.preconditions,
            test_data=source.test_data,
            steps=source.steps,
            tags=source.tags,
            source=source.source,
            status=CaseStatus.DRAFT.value,
            # 自动化绑定不复制：两个用例指向同一个测试节点会让执行结果归属不清。
            automation_ref=None,
        )
        self._audit(
            "test_case.duplicated",
            "test_case",
            copy.id,
            parameters={"source_case_id": str(source.id), "case_no": copy.case_no},
        )
        return copy
