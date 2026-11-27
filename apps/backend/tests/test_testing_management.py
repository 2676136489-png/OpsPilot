# ruff: noqa: I001 - 领域类以 Test 开头，必须用别名导入，避免 pytest 误收集
"""测试管理域的服务与 API 测试。

覆盖阶段 1 的核心保证：
- 数据真实写入数据库；
- 状态机拒绝非法跳转；
- 已批准用例只读；
- 审核意见与审计记录落库；
- API 状态码与错误结构符合约定。
"""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from opspilot_backend.api.v1.endpoints import testing as testing_api
from opspilot_backend.db.session import async_session
from opspilot_backend.domain.errors import (
    AppError,
    BadRequestError,
    ConflictError,
    TestingStateTransitionError as StateTransitionError,
)
from opspilot_backend.models import AuditLog
from opspilot_backend.schemas.testing import (
    TestCaseCreate as CaseCreate,
    TestCaseReview as CaseReview,
    TestCaseUpdate as CaseUpdate,
    TestProjectCreate as ProjectCreate,
    TestTaskCreate as TaskCreate,
    TestTaskTransition as TaskTransition,
    TestTaskUpdate as TaskUpdate,
)
from opspilot_backend.services.testing import (
    TestCaseService as CaseService,
    TestProjectService as ProjectService,
    TestTaskService as TaskService,
)

STEPS = [
    {
        "step_number": 1,
        "action": "打开登录页",
        "expected_result": "页面加载完成并显示账号输入框",
    }
]


@pytest.fixture
async def client(
    session_factory: async_sessionmaker,
) -> httpx.AsyncClient:
    """只挂测试路由的最小应用，避免全量 lifespan 重建磁盘数据库。"""
    app = FastAPI()
    app.include_router(testing_api.router, prefix="/api/v1")

    async def _session():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[async_session] = _session

    @app.exception_handler(AppError)
    async def _app_error(_request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http:
        yield http


async def _project(db_session, name: str = "登录功能测试"):
    return await ProjectService(db_session).create_project(
        ProjectCreate(name=name, description="阶段 1 测试项目")
    )


async def _task(db_session, project_id: uuid.UUID):
    return await TaskService(db_session).create_task(
        TaskCreate(project_id=project_id, title="登录需求验证")
    )


async def _case(db_session, project_id: uuid.UUID, task_id: uuid.UUID, title="登录成功"):
    return await CaseService(db_session).create_case(
        CaseCreate(
            project_id=project_id,
            task_id=task_id,
            title=title,
            steps=STEPS,
            tags=["登录", "冒烟"],
        )
    )


async def test_project_task_case_are_persisted(db_session) -> None:
    project = await _project(db_session)
    task = await _task(db_session, project.id)
    case = await _case(db_session, project.id, task.id)

    assert project.status == "active"
    assert task.status == "draft"
    assert case.case_no == "TC-0001"
    assert case.status == "draft"
    assert case.steps[0]["action"] == "打开登录页"

    # 同一个数据库会话重新查询，证明不是内存对象假象。
    assert await ProjectService(db_session).get_project(project.id)
    assert await CaseService(db_session).get_case(case.id)


async def test_duplicate_project_name_is_rejected(db_session) -> None:
    await _project(db_session, "重复项目")
    with pytest.raises(BadRequestError):
        await _project(db_session, "重复项目")


async def test_task_state_machine_rejects_skipping_states(db_session) -> None:
    project = await _project(db_session)
    task = await _task(db_session, project.id)
    service = TaskService(db_session)

    with pytest.raises(StateTransitionError):
        await service.transition_task(
            task.id, TaskTransition(target_status="in_progress")
        )

    ready = await service.transition_task(
        task.id, TaskTransition(target_status="ready", note="需求已确认")
    )
    assert ready.status == "ready"

    # 进入执行后需求内容冻结。
    await service.transition_task(task.id, TaskTransition(target_status="in_progress"))
    with pytest.raises(ConflictError):
        await service.update_task(task.id, TaskUpdate(title="执行中修改"))


async def test_case_review_flow_and_read_only_approved(db_session) -> None:
    project = await _project(db_session)
    task = await _task(db_session, project.id)
    case = await _case(db_session, project.id, task.id)
    service = CaseService(db_session)

    pending = await service.submit_review(case.id)
    assert pending.status == "pending_review"

    approved = await service.approve_case(
        case.id, CaseReview(reviewer="测试负责人", comment="步骤完整")
    )
    assert approved.status == "approved"
    assert approved.reviewer == "测试负责人"

    with pytest.raises(ConflictError):
        await service.update_case(case.id, CaseUpdate(title="批准后改写"))

    archived = await service.archive_case(case.id)
    assert archived.status == "archived"


async def test_rejection_requires_comment_and_resets_editability(db_session) -> None:
    project = await _project(db_session)
    task = await _task(db_session, project.id)
    case = await _case(db_session, project.id, task.id)
    service = CaseService(db_session)

    await service.submit_review(case.id)
    with pytest.raises(BadRequestError):
        await service.reject_case(case.id, CaseReview(comment="  "))

    rejected = await service.reject_case(
        case.id, CaseReview(reviewer="审核人", comment="缺少异常步骤")
    )
    assert rejected.status == "rejected"
    assert rejected.review_comment == "缺少异常步骤"

    updated = await service.update_case(
        case.id, CaseUpdate(title="补充异常步骤", steps=STEPS)
    )
    assert updated.status == "draft"
    assert updated.reviewer is None


async def test_duplicate_case_gets_new_number_and_no_automation_ref(db_session) -> None:
    project = await _project(db_session)
    task = await _task(db_session, project.id)
    case = await _case(db_session, project.id, task.id)
    copy = await CaseService(db_session).duplicate_case(case.id)

    assert copy.id != case.id
    assert copy.case_no == "TC-0002"
    assert copy.status == "draft"
    assert copy.automation_ref is None


async def test_transitions_are_audited(db_session) -> None:
    project = await _project(db_session)
    task = await _task(db_session, project.id)
    case = await _case(db_session, project.id, task.id)
    service = CaseService(db_session)
    await service.submit_review(case.id)
    await service.approve_case(case.id, CaseReview(reviewer="审核人"))

    count = await db_session.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.resource_type == "test_case")
    )
    assert count >= 3


async def test_api_end_to_end(client: httpx.AsyncClient) -> None:
    project_resp = await client.post(
        "/api/v1/test-projects",
        json={"name": "API 项目", "project_type": "general"},
    )
    assert project_resp.status_code == 201
    project = project_resp.json()

    task_resp = await client.post(
        "/api/v1/test-tasks",
        json={"project_id": project["id"], "title": "API 任务"},
    )
    assert task_resp.status_code == 201
    task = task_resp.json()

    case_resp = await client.post(
        "/api/v1/test-cases",
        json={
            "project_id": project["id"],
            "task_id": task["id"],
            "title": "API 用例",
            "steps": STEPS,
        },
    )
    assert case_resp.status_code == 201
    case = case_resp.json()
    assert case["case_no"] == "TC-0001"

    listing = await client.get(f"/api/v1/test-cases?task_id={task['id']}")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    invalid = await client.post(
        f"/api/v1/test-tasks/{task['id']}/transition",
        json={"target_status": "completed"},
    )
    assert invalid.status_code == 409
    assert invalid.json()["code"] == "INVALID_STATE_TRANSITION"

    review = await client.post(f"/api/v1/test-cases/{case['id']}/submit-review")
    assert review.status_code == 200
    approved = await client.post(
        f"/api/v1/test-cases/{case['id']}/approve",
        json={"reviewer": "API 审核人"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
