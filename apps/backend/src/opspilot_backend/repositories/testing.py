"""测试管理域仓储层。

仓储只负责查询与持久化，不判断状态是否合法；状态机与业务规则放在
``services/testing.py``。这样 API、Agent 工具和测试共享同一套业务规则。
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.models.testing import TestCase, TestPlan, TestProject, TestTask
from opspilot_backend.repositories.base import apply_filters


class TestProjectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, project_id: uuid.UUID) -> TestProject | None:
        return await self.session.get(TestProject, project_id)

    async def get_by_name(self, name: str) -> TestProject | None:
        stmt = select(TestProject).where(TestProject.name == name)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        status: str | None = None,
        project_type: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestProject], int]:
        stmt = select(TestProject)
        stmt = apply_filters(
            stmt,
            TestProject,
            {"status": status, "project_type": project_type},
        )
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            await self.session.execute(
                stmt.order_by(TestProject.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
        ).scalars().all()
        return list(rows), total

    async def create(self, **fields: Any) -> TestProject:
        project = TestProject(**fields)
        self.session.add(project)
        await self.session.flush()
        return project


class TestTaskRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, task_id: uuid.UUID) -> TestTask | None:
        return await self.session.get(TestTask, task_id)

    async def list(
        self,
        *,
        project_id: uuid.UUID | None = None,
        status: str | None = None,
        priority: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestTask], int]:
        stmt = select(TestTask)
        stmt = apply_filters(
            stmt,
            TestTask,
            {"project_id": project_id, "status": status, "priority": priority},
        )
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            await self.session.execute(
                stmt.order_by(TestTask.created_at.desc()).offset(offset).limit(limit)
            )
        ).scalars().all()
        return list(rows), total

    async def create(self, **fields: Any) -> TestTask:
        task = TestTask(**fields)
        self.session.add(task)
        await self.session.flush()
        return task


class TestPlanRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, plan_id: uuid.UUID) -> TestPlan | None:
        return await self.session.get(TestPlan, plan_id)

    async def list(
        self,
        *,
        task_id: uuid.UUID | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[TestPlan], int]:
        stmt = select(TestPlan)
        stmt = apply_filters(stmt, TestPlan, {"task_id": task_id, "status": status})
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            await self.session.execute(
                stmt.order_by(TestPlan.created_at.desc()).offset(offset).limit(limit)
            )
        ).scalars().all()
        return list(rows), total

    async def create(self, **fields: Any) -> TestPlan:
        plan = TestPlan(**fields)
        self.session.add(plan)
        await self.session.flush()
        return plan


class TestCaseRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
    async def get(self, case_id: uuid.UUID) -> TestCase | None:
        return await self.session.get(TestCase, case_id)

    async def list(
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
        stmt = select(TestCase)
        stmt = apply_filters(
            stmt,
            TestCase,
            {
                "project_id": project_id,
                "task_id": task_id,
                "plan_id": plan_id,
                "status": status,
                "case_type": case_type,
            },
        )
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            await self.session.execute(
                stmt.order_by(TestCase.created_at.desc()).offset(offset).limit(limit)
            )
        ).scalars().all()
        return list(rows), total

    async def next_case_no(self, project_id: uuid.UUID) -> str:
        """生成项目内递增编号，例如 ``TC-0001``。

        取当前最大编号而不是 count()+1：删除用例后 count 会回退，导致编号
        重复。单进程 SQLite 下按最大值递增足够安全；真并发写入由
        ``uq_test_case_no_per_project`` 兜底。
        """
        stmt = (
            select(TestCase.case_no)
            .where(TestCase.project_id == project_id)
            .order_by(TestCase.case_no.desc())
            .limit(1)
        )
        latest = await self.session.scalar(stmt)
        number = 1
        if latest:
            try:
                number = int(latest.split("-")[-1]) + 1
            except ValueError:
                number = 1
        return f"TC-{number:04d}"

    async def create(self, **fields: Any) -> TestCase:
        case = TestCase(**fields)
        self.session.add(case)
        await self.session.flush()
        return case
