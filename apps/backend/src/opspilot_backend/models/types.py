"""Shared SQLAlchemy Enum instances.

Postgres refuses to create the same named type twice, so every model must
reuse the *same* ``SAEnum`` object instead of constructing a new one per
column. All of these store the enum's **value** (lower/upper case as declared)
so SQLite and Postgres agree on the wire.
"""

from __future__ import annotations

from sqlalchemy import Enum as SAEnum

from opspilot_backend.domain.enums import (
    ActorType,
    AgentRunStatus,
    AgentStage,
    ApprovalStatus,
    DiagnosisOutcome,
    EscalationReason,
    EvidenceRelevance,
    EvidenceType,
    HypothesisStatus,
    IncidentSeverity,
    IncidentStatus,
    RecoveryActionStatus,
    RecoveryPlanStatus,
    RiskLevel,
    ServiceHealth,
    StepStatus,
    ToolCallStatus,
    VerificationStatus,
)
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


def _e(enum_cls: type, name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda e: [m.value for m in e],
        native_enum=True,
        create_constraint=False,
    )


INCIDENT_STATUS = _e(IncidentStatus, "incident_status")
INCIDENT_SEVERITY = _e(IncidentSeverity, "incident_severity")
AGENT_STAGE = _e(AgentStage, "agent_stage")
AGENT_RUN_STATUS = _e(AgentRunStatus, "agent_run_status")
STEP_STATUS = _e(StepStatus, "step_status")
TOOL_CALL_STATUS = _e(ToolCallStatus, "tool_call_status")
SERVICE_HEALTH = _e(ServiceHealth, "service_health")
EVIDENCE_TYPE = _e(EvidenceType, "evidence_type")
HYPOTHESIS_STATUS = _e(HypothesisStatus, "hypothesis_status")
RISK_LEVEL = _e(RiskLevel, "risk_level")
RECOVERY_PLAN_STATUS = _e(RecoveryPlanStatus, "recovery_plan_status")
RECOVERY_ACTION_STATUS = _e(RecoveryActionStatus, "recovery_action_status")
APPROVAL_STATUS = _e(ApprovalStatus, "approval_status")
VERIFICATION_STATUS = _e(VerificationStatus, "verification_status")
ACTOR_TYPE = _e(ActorType, "actor_type")
DIAGNOSIS_OUTCOME = _e(DiagnosisOutcome, "diagnosis_outcome")
EVIDENCE_RELEVANCE = _e(EvidenceRelevance, "evidence_relevance")
ESCALATION_REASON = _e(EscalationReason, "escalation_reason")

# --- 测试管理域 -----------------------------------------------------------
TEST_PROJECT_TYPE = _e(ProjectType, "test_project_type")
TEST_PROJECT_STATUS = _e(ProjectStatus, "test_project_status")
TEST_TASK_TYPE = _e(TaskType, "test_task_type")
TEST_TASK_STATUS = _e(TaskStatus, "test_task_status")
TEST_PRIORITY = _e(Priority, "test_priority")
TEST_PLAN_STATUS = _e(PlanStatus, "test_plan_status")
TEST_CASE_TYPE = _e(CaseType, "test_case_type")
TEST_CASE_STATUS = _e(CaseStatus, "test_case_status")
TEST_CASE_SOURCE = _e(CaseSource, "test_case_source")
TEST_EXECUTION_MODE = _e(ExecutionMode, "test_execution_mode")
TEST_EXECUTION_STATUS = _e(ExecutionStatus, "test_execution_status")
TEST_RESULT_STATUS = _e(ResultStatus, "test_result_status")
TEST_REPORT_STATUS = _e(ReportStatus, "test_report_status")

__all__ = [
    "INCIDENT_STATUS",
    "INCIDENT_SEVERITY",
    "AGENT_STAGE",
    "AGENT_RUN_STATUS",
    "STEP_STATUS",
    "TOOL_CALL_STATUS",
    "SERVICE_HEALTH",
    "EVIDENCE_TYPE",
    "HYPOTHESIS_STATUS",
    "RISK_LEVEL",
    "RECOVERY_PLAN_STATUS",
    "RECOVERY_ACTION_STATUS",
    "APPROVAL_STATUS",
    "VERIFICATION_STATUS",
    "ACTOR_TYPE",
    "DIAGNOSIS_OUTCOME",
    "EVIDENCE_RELEVANCE",
    "ESCALATION_REASON",
    "TEST_PROJECT_TYPE",
    "TEST_PROJECT_STATUS",
    "TEST_TASK_TYPE",
    "TEST_TASK_STATUS",
    "TEST_PRIORITY",
    "TEST_PLAN_STATUS",
    "TEST_CASE_TYPE",
    "TEST_CASE_STATUS",
    "TEST_CASE_SOURCE",
    "TEST_EXECUTION_MODE",
    "TEST_EXECUTION_STATUS",
    "TEST_RESULT_STATUS",
    "TEST_REPORT_STATUS",
]
