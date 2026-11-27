"""失败分析与测试报告。

可信性边界：
- 统计数字只由 ``TestResult`` 计算，模型不参与。
- 失败分析必须引用真实用例编号、错误信息或日志片段；模型只能解释，不能
  发明结果。
- 模型不可用时仍然生成只含真实统计与失败详情的报告草稿，而不是拒绝出报告
  或编造一段分析。
"""

from __future__ import annotations

import json
import uuid
from collections import Counter
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.agent.llm import LLMProvider, get_llm
from opspilot_backend.db.base import utcnow
from opspilot_backend.domain.errors import (
    BadRequestError,
    ConflictError,
    DependencyUnavailableError,
    NotFoundError,
    ValidationError,
)
from opspilot_backend.domain.testing_enums import ResultStatus
from opspilot_backend.models import (
    TestCase,
    TestExecution,
    TestFailureAnalysis,
    TestReport,
    TestResult,
    TestTask,
)
from opspilot_backend.schemas.testing import TestCaseReview, TestReportGenerate
from opspilot_backend.services.testing_agent import _generate_json
from opspilot_backend.services.testing_runs import TestExecutionService

_FAILED_STATUSES = {
    ResultStatus.FAILED.value,
    ResultStatus.ERROR.value,
}

_SYSTEM_PROMPT = """你是一名测试负责人。你只能基于给定的真实执行结果写分析。
规则：
1. 只输出 JSON，不要 Markdown。
2. 不得编造测试结果、日志或未提供的代码事实。
3. 证据必须引用用例编号或原始错误信息。
4. 不确定时明确写“可能原因”，并给出下一步验证建议。"""


class FailureAnalysisOutput(BaseModel):
    summary: str
    causes: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0, le=1)


class ReportNarrativeOutput(BaseModel):
    summary: str = ""
    conclusion: str = ""
    risks: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class TestReportService:
    def __init__(self, session: AsyncSession, llm: LLMProvider | None = None) -> None:
        self.session = session
        self.llm = llm or get_llm()

    # -- 失败分析 ---------------------------------------------------------

    async def latest_analysis(self, execution_id: uuid.UUID) -> TestFailureAnalysis | None:
        stmt = (
            select(TestFailureAnalysis)
            .where(TestFailureAnalysis.execution_id == execution_id)
            .order_by(TestFailureAnalysis.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def analyze_execution(self, execution_id: uuid.UUID) -> TestFailureAnalysis:
        execution = await self.session.get(TestExecution, execution_id)
        if execution is None:
            raise NotFoundError("TestExecution", execution_id)
        results = await TestExecutionService(self.session).results(execution_id)
        failed = [item for item in results if item.status in _FAILED_STATUSES]
        if not failed:
            raise BadRequestError("本次执行没有失败或错误结果，无需失败分析。")

        cases = await self._case_map([item.case_id for item in failed if item.case_id])
        lines: list[str] = []
        for item in failed:
            case = cases.get(item.case_id)
            lines.append(
                json.dumps(
                    {
                        "case_no": case.case_no if case else "(未绑定用例)",
                        "case_title": case.title if case else "",
                        "status": item.status,
                        "actual_result": item.actual_result,
                        "error_message": item.error_message,
                        "log_excerpt": (item.log_excerpt or "")[:1500],
                    },
                    ensure_ascii=False,
                )
            )
        user = (
            "以下是一次测试执行的真实失败结果，请分析可能原因、证据与排查建议：\n"
            + "\n".join(lines)
            + "\n\n输出 JSON：summary、causes（数组）、evidence（数组）、"
            "recommendations（数组）、confidence（0-1）。"
        )
        output, model = await _generate_json(
            self.llm, system=_SYSTEM_PROMPT, user=user, model_cls=FailureAnalysisOutput
        )
        analysis = TestFailureAnalysis(
            execution_id=execution_id,
            summary=output.summary,
            causes=output.causes,
            evidence=output.evidence,
            recommendations=output.recommendations,
            confidence=output.confidence,
            model=model,
        )
        self.session.add(analysis)
        await self.session.flush()
        return analysis

    # -- 报告 -------------------------------------------------------------

    async def generate_report(self, task_id: uuid.UUID, payload: TestReportGenerate) -> TestReport:
        task = await self.session.get(TestTask, task_id)
        if task is None:
            raise NotFoundError("TestTask", task_id)
        execution = await self.session.get(TestExecution, payload.execution_id)
        if execution is None or execution.task_id != task_id:
            raise BadRequestError("执行记录不存在或不属于该任务。")

        results = await TestExecutionService(self.session).results(execution.id)
        stats = _stats(results)
        cases = await self._case_map([item.case_id for item in results if item.case_id])
        analysis = await self.latest_analysis(execution.id)

        narrative: ReportNarrativeOutput | None = None
        narrative_error: str | None = None
        try:
            narrative, _model = await _generate_json(
                self.llm,
                system=_SYSTEM_PROMPT,
                user=_report_prompt(task, execution, stats, results, cases, analysis),
                model_cls=ReportNarrativeOutput,
            )
        except (DependencyUnavailableError, ValidationError) as exc:
            narrative_error = str(exc)

        content = _build_markdown(
            task=task,
            execution=execution,
            stats=stats,
            results=results,
            cases=cases,
            analysis=analysis,
            narrative=narrative,
            narrative_error=narrative_error,
        )
        report = TestReport(
            task_id=task_id,
            execution_id=execution.id,
            title=(payload.title or f"{task.title} 测试报告")[:300],
            content_md=content,
            stats=stats,
            status="draft",
        )
        self.session.add(report)
        await self.session.flush()
        return report

    async def list_reports(
        self, *, task_id: uuid.UUID | None = None, offset: int = 0, limit: int = 50
    ) -> tuple[list[TestReport], int]:
        from sqlalchemy import func

        stmt = select(TestReport)
        if task_id is not None:
            stmt = stmt.where(TestReport.task_id == task_id)
        total = int(
            await self.session.scalar(
                select(func.count()).select_from(stmt.order_by(None).subquery())
            )
            or 0
        )
        rows = (
            (
                await self.session.execute(
                    stmt.order_by(TestReport.created_at.desc()).offset(offset).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return list(rows), total

    async def get_report(self, report_id: uuid.UUID) -> TestReport:
        report = await self.session.get(TestReport, report_id)
        if report is None:
            raise NotFoundError("TestReport", report_id)
        return report

    async def approve_report(self, report_id: uuid.UUID, payload: TestCaseReview) -> TestReport:
        report = await self.get_report(report_id)
        if report.status != "draft":
            raise ConflictError("只有草稿状态的报告可以批准。")
        report.status = "approved"
        report.reviewer = (payload.reviewer or "").strip() or "未指定"
        report.review_comment = payload.comment
        await self.session.flush()
        return report

    async def reject_report(self, report_id: uuid.UUID, payload: TestCaseReview) -> TestReport:
        comment = (payload.comment or "").strip()
        if not comment:
            raise BadRequestError("驳回报告时必须填写审核意见。")
        report = await self.get_report(report_id)
        if report.status != "draft":
            raise ConflictError("只有草稿状态的报告可以驳回。")
        report.status = "rejected"
        report.reviewer = (payload.reviewer or "").strip() or "未指定"
        report.review_comment = comment
        await self.session.flush()
        return report

    async def archive_report(self, report_id: uuid.UUID) -> TestReport:
        report = await self.get_report(report_id)
        if report.status == "archived":
            raise ConflictError("报告已经归档。")
        report.status = "archived"
        await self.session.flush()
        return report

    async def _case_map(self, case_ids: list[uuid.UUID]) -> dict[uuid.UUID, TestCase]:
        ids = [case_id for case_id in case_ids if case_id]
        if not ids:
            return {}
        rows = (
            (await self.session.execute(select(TestCase).where(TestCase.id.in_(ids))))
            .scalars()
            .all()
        )
        return {row.id: row for row in rows}


def _stats(results: list[TestResult]) -> dict[str, Any]:
    counts = Counter(item.status for item in results)
    total = sum(counts.values())
    passed = counts.get("passed", 0)
    return {
        "total": total,
        "passed": passed,
        "failed": counts.get("failed", 0),
        "error": counts.get("error", 0),
        "skipped": counts.get("skipped", 0),
        "blocked": counts.get("blocked", 0),
        "not_run": counts.get("not_run", 0),
        "pass_rate": round(passed / total, 4) if total else 0.0,
    }


def _report_prompt(
    task: TestTask,
    execution: TestExecution,
    stats: dict[str, Any],
    results: list[TestResult],
    cases: dict[uuid.UUID, TestCase],
    analysis: TestFailureAnalysis | None,
) -> str:
    failed = [
        {
            "case_no": cases[item.case_id].case_no if item.case_id in cases else "(未绑定)",
            "status": item.status,
            "error": item.error_message,
        }
        for item in results
        if item.status in _FAILED_STATUSES
    ]
    return (
        f"任务：{task.title}\n需求：{task.requirement_text or ''}\n"
        f"执行方式：{execution.mode}\n统计：{json.dumps(stats, ensure_ascii=False)}\n"
        f"失败结果：{json.dumps(failed, ensure_ascii=False)}\n"
        f"已有失败分析：{analysis.summary if analysis else '无'}\n\n"
        "请输出报告叙述 JSON：summary、conclusion、risks（数组）、recommendations（数组）。"
        "统计数字不得修改。"
    )


def _build_markdown(
    *,
    task: TestTask,
    execution: TestExecution,
    stats: dict[str, Any],
    results: list[TestResult],
    cases: dict[uuid.UUID, TestCase],
    analysis: TestFailureAnalysis | None,
    narrative: ReportNarrativeOutput | None,
    narrative_error: str | None,
) -> str:
    lines = [
        f"# {task.title} 测试报告",
        "",
        "## 1. 测试概况",
        "",
        f"- 任务：{task.title}",
        f"- 执行编号：`{execution.id}`",
        f"- 执行方式：{execution.mode}",
        f"- 执行状态：{execution.status}",
        f"- 开始时间：{_fmt(execution.started_at)}",
        f"- 结束时间：{_fmt(execution.finished_at)}",
        f"- 执行环境：`{json.dumps(execution.environment or {}, ensure_ascii=False)}`",
        "",
        "## 2. 统计结果",
        "",
        "| 总数 | 通过 | 失败 | 错误 | 跳过 | 阻塞 | 未执行 | 通过率 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        f"| {stats['total']} | {stats['passed']} | {stats['failed']} | {stats['error']} "
        f"| {stats['skipped']} | {stats['blocked']} | {stats['not_run']} "
        f"| {stats['pass_rate'] * 100:.1f}% |",
        "",
        "## 3. 用例结果",
        "",
        "| 用例编号 | 用例标题 | 状态 | 耗时 |",
        "| --- | --- | --- | --- |",
    ]
    for item in results:
        case = cases.get(item.case_id) if item.case_id else None
        lines.append(
            f"| {case.case_no if case else '—'} | {case.title if case else '静态检查'} "
            f"| {item.status} | {item.duration_ms if item.duration_ms is not None else '—'}ms |"
        )

    lines.extend(["", "## 4. 失败详情", ""])
    failed = [item for item in results if item.status in _FAILED_STATUSES]
    if not failed:
        lines.append("本次执行没有失败或错误结果。")
    for item in failed:
        case = cases.get(item.case_id) if item.case_id else None
        case_label = case.case_no if case else "未绑定用例"
        case_title = case.title if case else "静态检查"
        lines.extend(
            [
                f"### {case_label} · {case_title}",
                "",
                f"- 状态：{item.status}",
                f"- 实际结果：{item.actual_result or '—'}",
                f"- 错误信息：{item.error_message or '—'}",
                "",
                "```text",
                (item.log_excerpt or "(无日志)")[:2000],
                "```",
                "",
            ]
        )

    lines.extend(["## 5. 失败分析（草稿）", ""])
    if analysis:
        lines.extend(
            [
                f"- 摘要：{analysis.summary}",
                f"- 置信度：{analysis.confidence if analysis.confidence is not None else '未提供'}",
                f"- 模型：{analysis.model or '未提供'}",
                "",
                "**可能原因**",
                *[f"- {item}" for item in analysis.causes],
                "",
                "**证据**",
                *[f"- {item}" for item in analysis.evidence],
                "",
                "**排查建议**",
                *[f"- {item}" for item in analysis.recommendations],
                "",
            ]
        )
    elif narrative_error:
        lines.append(
            "未生成模型分析：" + narrative_error + "。报告中的统计与失败详情仍来自真实执行结果。"
        )
    else:
        lines.append("未生成失败分析。")

    lines.extend(["", "## 6. 结论与建议", ""])
    if narrative:
        lines.extend(
            [
                narrative.summary,
                "",
                f"**结论**：{narrative.conclusion}",
                "",
                "**风险**",
                *([f"- {item}" for item in narrative.risks] or ["- 无"]),
                "",
                "**后续建议**",
                *([f"- {item}" for item in narrative.recommendations] or ["- 无"]),
            ]
        )
    else:
        lines.append("未生成模型叙述。请根据统计与失败详情人工补充结论。")
    lines.extend(["", "---", "", f"报告生成时间：{_fmt(utcnow())}", ""])
    return "\n".join(lines)


def _fmt(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else "—"
