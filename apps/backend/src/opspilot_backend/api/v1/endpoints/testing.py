"""测试管理 API — 项目、任务与用例。"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.db.session import async_session
from opspilot_backend.domain.errors import NotFoundError
from opspilot_backend.domain.testing_enums import (
    CaseStatus,
    CaseType,
    PlanStatus,
    Priority,
    ProjectStatus,
    ProjectType,
    TaskStatus,
)
from opspilot_backend.schemas.testing import (
    ExecutionCreate,
    FailureAnalysisRead,
    GenerateCasesRequest,
    ListResponse,
    RegressionCompareRequest,
    RegressionComparisonRead,
    RegressionSuiteCreate,
    RegressionSuiteRead,
    RequirementAnalysisRead,
    TemplateApplyRead,
    TemplateApplyRequest,
    TestCaseCreate,
    TestCaseRead,
    TestCaseReview,
    TestCaseUpdate,
    TestExecutionRead,
    TestPlanRead,
    TestPlanUpdate,
    TestProjectCreate,
    TestProjectRead,
    TestProjectUpdate,
    TestReportGenerate,
    TestReportRead,
    TestResultRead,
    TestTaskCreate,
    TestTaskRead,
    TestTaskTransition,
    TestTaskUpdate,
    TestTemplateRead,
)
from opspilot_backend.services.testing import (
    TestCaseService,
    TestPlanService,
    TestProjectService,
    TestTaskService,
)
from opspilot_backend.services.testing_agent import TestGenerationService
from opspilot_backend.services.testing_regression import RegressionService
from opspilot_backend.services.testing_reports import TestReportService
from opspilot_backend.services.testing_runs import TestExecutionService
from opspilot_backend.services.testing_templates import TestTemplateService

router = APIRouter(tags=["testing"])


# ---------------------------------------------------------------------------
# 项目
# ---------------------------------------------------------------------------


@router.post(
    "/test-projects",
    response_model=TestProjectRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_test_project(
    payload: TestProjectCreate,
    session: AsyncSession = Depends(async_session),
) -> TestProjectRead:
    project = await TestProjectService(session).create_project(payload)
    return TestProjectRead.model_validate(project)


@router.get("/test-projects", response_model=ListResponse[TestProjectRead])
async def list_test_projects(
    status_filter: ProjectStatus | None = Query(default=None, alias="status"),
    project_type: ProjectType | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(async_session),
) -> ListResponse[TestProjectRead]:
    items, total = await TestProjectService(session).list_projects(
        status=status_filter.value if status_filter else None,
        project_type=project_type.value if project_type else None,
        offset=offset,
        limit=limit,
    )
    return ListResponse(
        items=[TestProjectRead.model_validate(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/test-projects/{project_id}", response_model=TestProjectRead)
async def get_test_project(
    project_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestProjectRead:
    project = await TestProjectService(session).get_project(project_id)
    return TestProjectRead.model_validate(project)


@router.patch("/test-projects/{project_id}", response_model=TestProjectRead)
async def update_test_project(
    project_id: uuid.UUID,
    payload: TestProjectUpdate,
    session: AsyncSession = Depends(async_session),
) -> TestProjectRead:
    project = await TestProjectService(session).update_project(project_id, payload)
    return TestProjectRead.model_validate(project)


@router.post("/test-projects/{project_id}/archive", response_model=TestProjectRead)
async def archive_test_project(
    project_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestProjectRead:
    project = await TestProjectService(session).archive_project(project_id)
    return TestProjectRead.model_validate(project)


# ---------------------------------------------------------------------------
# 任务
# ---------------------------------------------------------------------------


@router.post(
    "/test-tasks",
    response_model=TestTaskRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_test_task(
    payload: TestTaskCreate,
    session: AsyncSession = Depends(async_session),
) -> TestTaskRead:
    task = await TestTaskService(session).create_task(payload)
    return TestTaskRead.model_validate(task)


@router.get("/test-tasks", response_model=ListResponse[TestTaskRead])
async def list_test_tasks(
    project_id: uuid.UUID | None = Query(default=None),
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: Priority | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(async_session),
) -> ListResponse[TestTaskRead]:
    items, total = await TestTaskService(session).list_tasks(
        project_id=project_id,
        status=status_filter.value if status_filter else None,
        priority=priority.value if priority else None,
        offset=offset,
        limit=limit,
    )
    return ListResponse(
        items=[TestTaskRead.model_validate(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/test-tasks/{task_id}", response_model=TestTaskRead)
async def get_test_task(
    task_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestTaskRead:
    task = await TestTaskService(session).get_task(task_id)
    return TestTaskRead.model_validate(task)


@router.patch("/test-tasks/{task_id}", response_model=TestTaskRead)
async def update_test_task(
    task_id: uuid.UUID,
    payload: TestTaskUpdate,
    session: AsyncSession = Depends(async_session),
) -> TestTaskRead:
    task = await TestTaskService(session).update_task(task_id, payload)
    return TestTaskRead.model_validate(task)


@router.post("/test-tasks/{task_id}/transition", response_model=TestTaskRead)
async def transition_test_task(
    task_id: uuid.UUID,
    payload: TestTaskTransition,
    session: AsyncSession = Depends(async_session),
) -> TestTaskRead:
    task = await TestTaskService(session).transition_task(task_id, payload)
    return TestTaskRead.model_validate(task)


# ---------------------------------------------------------------------------
# 阶段 2：需求分析、计划与 Agent 生成
# ---------------------------------------------------------------------------


@router.post(
    "/test-tasks/{task_id}/analyze",
    response_model=RequirementAnalysisRead,
    status_code=status.HTTP_201_CREATED,
)
async def analyze_test_task(
    task_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> RequirementAnalysisRead:
    analysis = await TestGenerationService(session).analyze(task_id)
    return RequirementAnalysisRead.model_validate(analysis)


@router.get(
    "/test-tasks/{task_id}/analysis",
    response_model=RequirementAnalysisRead,
)
async def get_test_task_analysis(
    task_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> RequirementAnalysisRead:
    analysis = await TestGenerationService(session).latest_analysis(task_id)
    if analysis is None:
        raise NotFoundError("TestAnalysis", task_id)
    return RequirementAnalysisRead.model_validate(analysis)


@router.post(
    "/test-tasks/{task_id}/plans",
    response_model=TestPlanRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_test_plan(
    task_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestPlanRead:
    plan = await TestGenerationService(session).generate_plan(task_id)
    return TestPlanRead.model_validate(plan)


@router.get(
    "/test-tasks/{task_id}/plans",
    response_model=ListResponse[TestPlanRead],
)
async def list_test_plans(
    task_id: uuid.UUID,
    status_filter: PlanStatus | None = Query(default=None, alias="status"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(async_session),
) -> ListResponse[TestPlanRead]:
    items, total = await TestPlanService(session).list_plans(
        task_id=task_id,
        status=status_filter.value if status_filter else None,
        offset=offset,
        limit=limit,
    )
    return ListResponse(
        items=[TestPlanRead.model_validate(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/test-plans/{plan_id}", response_model=TestPlanRead)
async def get_test_plan(
    plan_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestPlanRead:
    plan = await TestPlanService(session).get_plan(plan_id)
    return TestPlanRead.model_validate(plan)


@router.patch("/test-plans/{plan_id}", response_model=TestPlanRead)
async def update_test_plan(
    plan_id: uuid.UUID,
    payload: TestPlanUpdate,
    session: AsyncSession = Depends(async_session),
) -> TestPlanRead:
    plan = await TestPlanService(session).update_plan(plan_id, payload)
    return TestPlanRead.model_validate(plan)


@router.post("/test-plans/{plan_id}/submit-review", response_model=TestPlanRead)
async def submit_test_plan_review(
    plan_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestPlanRead:
    plan = await TestPlanService(session).submit_review(plan_id)
    return TestPlanRead.model_validate(plan)


@router.post("/test-plans/{plan_id}/approve", response_model=TestPlanRead)
async def approve_test_plan(
    plan_id: uuid.UUID,
    payload: TestCaseReview,
    session: AsyncSession = Depends(async_session),
) -> TestPlanRead:
    plan = await TestPlanService(session).approve_plan(plan_id, payload)
    return TestPlanRead.model_validate(plan)


@router.post("/test-plans/{plan_id}/reject", response_model=TestPlanRead)
async def reject_test_plan(
    plan_id: uuid.UUID,
    payload: TestCaseReview,
    session: AsyncSession = Depends(async_session),
) -> TestPlanRead:
    plan = await TestPlanService(session).reject_plan(plan_id, payload)
    return TestPlanRead.model_validate(plan)


@router.post("/test-plans/{plan_id}/archive", response_model=TestPlanRead)
async def archive_test_plan(
    plan_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestPlanRead:
    plan = await TestPlanService(session).archive_plan(plan_id)
    return TestPlanRead.model_validate(plan)


@router.post(
    "/test-plans/{plan_id}/generate-cases",
    response_model=list[TestCaseRead],
    status_code=status.HTTP_201_CREATED,
)
async def generate_test_cases(
    plan_id: uuid.UUID,
    payload: GenerateCasesRequest,
    session: AsyncSession = Depends(async_session),
) -> list[TestCaseRead]:
    cases = await TestGenerationService(session).generate_cases(plan_id, payload.count)
    return [TestCaseRead.model_validate(case) for case in cases]


# ---------------------------------------------------------------------------
# 用例
# ---------------------------------------------------------------------------


@router.post(
    "/test-cases",
    response_model=TestCaseRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_test_case(
    payload: TestCaseCreate,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).create_case(payload)
    return TestCaseRead.model_validate(case)


@router.get("/test-cases", response_model=ListResponse[TestCaseRead])
async def list_test_cases(
    project_id: uuid.UUID | None = Query(default=None),
    task_id: uuid.UUID | None = Query(default=None),
    plan_id: uuid.UUID | None = Query(default=None),
    status_filter: CaseStatus | None = Query(default=None, alias="status"),
    case_type: CaseType | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(async_session),
) -> ListResponse[TestCaseRead]:
    items, total = await TestCaseService(session).list_cases(
        project_id=project_id,
        task_id=task_id,
        plan_id=plan_id,
        status=status_filter.value if status_filter else None,
        case_type=case_type.value if case_type else None,
        offset=offset,
        limit=limit,
    )
    return ListResponse(
        items=[TestCaseRead.model_validate(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/test-cases/{case_id}", response_model=TestCaseRead)
async def get_test_case(
    case_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).get_case(case_id)
    return TestCaseRead.model_validate(case)


@router.patch("/test-cases/{case_id}", response_model=TestCaseRead)
async def update_test_case(
    case_id: uuid.UUID,
    payload: TestCaseUpdate,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).update_case(case_id, payload)
    return TestCaseRead.model_validate(case)


@router.post("/test-cases/{case_id}/submit-review", response_model=TestCaseRead)
async def submit_test_case_review(
    case_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).submit_review(case_id)
    return TestCaseRead.model_validate(case)


@router.post("/test-cases/{case_id}/approve", response_model=TestCaseRead)
async def approve_test_case(
    case_id: uuid.UUID,
    payload: TestCaseReview,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).approve_case(case_id, payload)
    return TestCaseRead.model_validate(case)


@router.post("/test-cases/{case_id}/reject", response_model=TestCaseRead)
async def reject_test_case(
    case_id: uuid.UUID,
    payload: TestCaseReview,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).reject_case(case_id, payload)
    return TestCaseRead.model_validate(case)


@router.post("/test-cases/{case_id}/archive", response_model=TestCaseRead)
async def archive_test_case(
    case_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).archive_case(case_id)
    return TestCaseRead.model_validate(case)


@router.post("/test-cases/{case_id}/duplicate", response_model=TestCaseRead)
async def duplicate_test_case(
    case_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestCaseRead:
    case = await TestCaseService(session).duplicate_case(case_id)
    return TestCaseRead.model_validate(case)


# ---------------------------------------------------------------------------
# 阶段 3：执行与结果
# ---------------------------------------------------------------------------


@router.post(
    "/test-tasks/{task_id}/executions",
    response_model=TestExecutionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_test_execution(
    task_id: uuid.UUID,
    payload: ExecutionCreate,
    session: AsyncSession = Depends(async_session),
) -> TestExecutionRead:
    execution = await TestExecutionService(session).create_execution(task_id, payload)
    return TestExecutionRead.model_validate(execution)


@router.get(
    "/test-tasks/{task_id}/executions",
    response_model=ListResponse[TestExecutionRead],
)
async def list_test_executions(
    task_id: uuid.UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(async_session),
) -> ListResponse[TestExecutionRead]:
    items, total = await TestExecutionService(session).list_executions(
        task_id=task_id, offset=offset, limit=limit
    )
    return ListResponse(
        items=[TestExecutionRead.model_validate(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/test-executions/{execution_id}", response_model=TestExecutionRead)
async def get_test_execution(
    execution_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestExecutionRead:
    execution = await TestExecutionService(session).get_execution(execution_id)
    return TestExecutionRead.model_validate(execution)


@router.get(
    "/test-executions/{execution_id}/results",
    response_model=list[TestResultRead],
)
async def get_test_execution_results(
    execution_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> list[TestResultRead]:
    results = await TestExecutionService(session).results(execution_id)
    return [TestResultRead.model_validate(item) for item in results]


# ---------------------------------------------------------------------------
# 阶段 4：失败分析与报告
# ---------------------------------------------------------------------------


@router.post(
    "/test-executions/{execution_id}/analyze",
    response_model=FailureAnalysisRead,
    status_code=status.HTTP_201_CREATED,
)
async def analyze_test_execution(
    execution_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> FailureAnalysisRead:
    analysis = await TestReportService(session).analyze_execution(execution_id)
    return FailureAnalysisRead.model_validate(analysis)


@router.get(
    "/test-executions/{execution_id}/analysis",
    response_model=FailureAnalysisRead,
)
async def get_test_execution_analysis(
    execution_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> FailureAnalysisRead:
    analysis = await TestReportService(session).latest_analysis(execution_id)
    if analysis is None:
        raise NotFoundError("TestFailureAnalysis", execution_id)
    return FailureAnalysisRead.model_validate(analysis)


@router.post(
    "/test-tasks/{task_id}/reports",
    response_model=TestReportRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_test_report(
    task_id: uuid.UUID,
    payload: TestReportGenerate,
    session: AsyncSession = Depends(async_session),
) -> TestReportRead:
    report = await TestReportService(session).generate_report(task_id, payload)
    return TestReportRead.model_validate(report)


@router.get(
    "/test-tasks/{task_id}/reports",
    response_model=ListResponse[TestReportRead],
)
async def list_test_reports(
    task_id: uuid.UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(async_session),
) -> ListResponse[TestReportRead]:
    items, total = await TestReportService(session).list_reports(
        task_id=task_id, offset=offset, limit=limit
    )
    return ListResponse(
        items=[TestReportRead.model_validate(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/test-reports/{report_id}", response_model=TestReportRead)
async def get_test_report(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestReportRead:
    report = await TestReportService(session).get_report(report_id)
    return TestReportRead.model_validate(report)


@router.post("/test-reports/{report_id}/approve", response_model=TestReportRead)
async def approve_test_report(
    report_id: uuid.UUID,
    payload: TestCaseReview,
    session: AsyncSession = Depends(async_session),
) -> TestReportRead:
    report = await TestReportService(session).approve_report(report_id, payload)
    return TestReportRead.model_validate(report)


@router.post("/test-reports/{report_id}/reject", response_model=TestReportRead)
async def reject_test_report(
    report_id: uuid.UUID,
    payload: TestCaseReview,
    session: AsyncSession = Depends(async_session),
) -> TestReportRead:
    report = await TestReportService(session).reject_report(report_id, payload)
    return TestReportRead.model_validate(report)


@router.post("/test-reports/{report_id}/archive", response_model=TestReportRead)
async def archive_test_report(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestReportRead:
    report = await TestReportService(session).archive_report(report_id)
    return TestReportRead.model_validate(report)


@router.get("/test-reports/{report_id}/export.md")
async def export_test_report(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> Response:
    report = await TestReportService(session).get_report(report_id)
    filename = f"test-report-{report.id}.md"
    return Response(
        content=report.content_md or "",
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# 阶段 5：回归测试与游戏模板
# ---------------------------------------------------------------------------


@router.post(
    "/test-regression-suites",
    response_model=RegressionSuiteRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_regression_suite(
    payload: RegressionSuiteCreate,
    session: AsyncSession = Depends(async_session),
) -> RegressionSuiteRead:
    suite = await RegressionService(session).create_suite(payload)
    return RegressionSuiteRead.model_validate(suite)


@router.get(
    "/test-regression-suites",
    response_model=ListResponse[RegressionSuiteRead],
)
async def list_regression_suites(
    task_id: uuid.UUID | None = Query(default=None),
    project_id: uuid.UUID | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(async_session),
) -> ListResponse[RegressionSuiteRead]:
    items, total = await RegressionService(session).list_suites(
        task_id=task_id, project_id=project_id, offset=offset, limit=limit
    )
    return ListResponse(
        items=[RegressionSuiteRead.model_validate(item) for item in items],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/test-regression-suites/{suite_id}",
    response_model=RegressionSuiteRead,
)
async def get_regression_suite(
    suite_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> RegressionSuiteRead:
    suite = await RegressionService(session).get_suite(suite_id)
    return RegressionSuiteRead.model_validate(suite)


@router.post(
    "/test-regression-suites/{suite_id}/run",
    response_model=TestExecutionRead,
    status_code=status.HTTP_201_CREATED,
)
async def run_regression_suite(
    suite_id: uuid.UUID,
    session: AsyncSession = Depends(async_session),
) -> TestExecutionRead:
    execution = await RegressionService(session).run_suite(suite_id)
    return TestExecutionRead.model_validate(execution)


@router.post(
    "/test-regression-comparisons",
    response_model=RegressionComparisonRead,
    status_code=status.HTTP_201_CREATED,
)
async def compare_regression_results(
    payload: RegressionCompareRequest,
    session: AsyncSession = Depends(async_session),
) -> RegressionComparisonRead:
    comparison = await RegressionService(session).compare(
        suite_id=payload.suite_id,
        base_execution_id=payload.base_execution_id,
        target_execution_id=payload.target_execution_id,
    )
    return RegressionComparisonRead.model_validate(comparison)


@router.get(
    "/test-regression-comparisons",
    response_model=list[RegressionComparisonRead],
)
async def list_regression_comparisons(
    suite_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(async_session),
) -> list[RegressionComparisonRead]:
    items = await RegressionService(session).list_comparisons(suite_id=suite_id, limit=limit)
    return [RegressionComparisonRead.model_validate(item) for item in items]


@router.get("/test-templates", response_model=list[TestTemplateRead])
async def list_test_templates(
    project_type: ProjectType | None = Query(default=None),
    session: AsyncSession = Depends(async_session),
) -> list[TestTemplateRead]:
    items = TestTemplateService(session).list_templates(
        project_type.value if project_type else None
    )
    return [TestTemplateRead.model_validate(item) for item in items]


@router.post(
    "/test-tasks/from-template",
    response_model=TemplateApplyRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_task_from_template(
    payload: TemplateApplyRequest,
    session: AsyncSession = Depends(async_session),
) -> TemplateApplyRead:
    return await TestTemplateService(session).apply(payload.project_id, payload.template_key)
