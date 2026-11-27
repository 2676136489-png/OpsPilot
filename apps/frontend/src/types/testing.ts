/** 测试管理域的前端类型，与后端 schemas/testing.py 一一对应。 */

export type ProjectType = 'general' | 'game' | 'llm'
export type ProjectStatus = 'active' | 'archived'
export type TaskType =
  | 'functional'
  | 'regression'
  | 'performance'
  | 'compatibility'
  | 'security'
  | 'game'
  | 'llm'
export type TaskStatus = 'draft' | 'ready' | 'in_progress' | 'completed' | 'archived'
export type Priority = 'P0' | 'P1' | 'P2' | 'P3'
export type CaseType =
  | 'functional'
  | 'boundary'
  | 'exception'
  | 'compatibility'
  | 'performance'
  | 'network'
  | 'gameplay'
  | 'llm_prompt'
  | 'llm_rag'
  | 'llm_tool'
export type CaseStatus = 'draft' | 'pending_review' | 'approved' | 'rejected' | 'archived'
export type CaseSource = 'manual' | 'agent'
export type PlanStatus = 'draft' | 'pending_review' | 'approved' | 'rejected' | 'archived'
export type ExecutionMode = 'manual' | 'pytest' | 'static_analysis' | 'regression'
export type ExecutionStatus = 'pending' | 'running' | 'passed' | 'failed' | 'error' | 'cancelled'
export type ResultStatus = 'passed' | 'failed' | 'error' | 'skipped' | 'blocked' | 'not_run'
export type ReportStatus = 'draft' | 'approved' | 'rejected' | 'archived'

export interface TestProject {
  id: string
  name: string
  description: string | null
  project_type: ProjectType
  status: ProjectStatus
  created_at: string
  updated_at: string
}

export interface TestTask {
  id: string
  project_id: string
  title: string
  requirement_text: string | null
  task_type: TaskType
  priority: Priority
  scope: string | null
  owner: string | null
  status: TaskStatus
  created_at: string
  updated_at: string
}

export interface TestCaseStep {
  step_number: number
  action: string
  expected_result: string
  test_data?: string | null
  notes?: string | null
}

export interface TestCase {
  id: string
  project_id: string
  task_id: string
  plan_id: string | null
  case_no: string
  title: string
  case_type: CaseType
  priority: Priority
  preconditions: string | null
  test_data: Record<string, unknown> | null
  steps: TestCaseStep[]
  tags: string[]
  source: CaseSource
  status: CaseStatus
  reviewer: string | null
  review_comment: string | null
  automation_ref: string | null
  created_at: string
  updated_at: string
}

export interface TestProjectPayload {
  name: string
  description?: string | null
  project_type: ProjectType
}

export interface TestTaskPayload {
  project_id: string
  title: string
  requirement_text?: string | null
  task_type: TaskType
  priority: Priority
  scope?: string | null
  owner?: string | null
}

export interface TestCasePayload {
  project_id: string
  task_id: string
  title: string
  case_type: CaseType
  priority: Priority
  preconditions?: string | null
  test_data?: Record<string, unknown> | null
  steps: TestCaseStep[]
  tags: string[]
}

export interface TestCasePatch {
  title?: string
  case_type?: CaseType
  priority?: Priority
  preconditions?: string | null
  test_data?: Record<string, unknown> | null
  steps?: TestCaseStep[]
  tags?: string[]
  automation_ref?: string | null
}

// --- 阶段 2 ---------------------------------------------------------------

export interface RequirementAnalysis {
  id: string
  task_id: string
  functional_points: string[]
  scope: string | null
  preconditions: string[]
  dependencies: string[]
  risks: string[]
  boundary_conditions: string[]
  open_questions: string[]
  model: string | null
  created_at: string
}

export interface TestPlan {
  id: string
  task_id: string
  title: string
  objective: string | null
  scope: string | null
  strategy: string | null
  environment: Record<string, unknown> | null
  test_data: Record<string, unknown> | null
  risks: string[]
  exit_criteria: string[]
  status: PlanStatus
  reviewer: string | null
  review_comment: string | null
  created_at: string
  updated_at: string
}

// --- 阶段 3 ---------------------------------------------------------------

export interface ManualResultInput {
  case_id: string
  status: ResultStatus
  actual_result?: string | null
  notes?: string | null
}

export interface ExecutionCreatePayload {
  mode: ExecutionMode
  plan_id?: string | null
  case_ids?: string[]
  environment?: Record<string, unknown> | null
  manual_results?: ManualResultInput[]
}

export interface TestExecution {
  id: string
  task_id: string
  plan_id: string | null
  mode: ExecutionMode
  status: ExecutionStatus
  environment: Record<string, unknown> | null
  log_path: string | null
  summary: {
    total: number
    passed: number
    failed: number
    error: number
    skipped: number
    blocked: number
    not_run: number
    pass_rate: number
  } | null
  triggered_by: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
  updated_at: string
}

export interface TestResult {
  id: string
  execution_id: string
  case_id: string | null
  status: ResultStatus
  actual_result: string | null
  duration_ms: number | null
  error_message: string | null
  stack_trace: string | null
  log_excerpt: string | null
  attachments: unknown[] | null
  created_at: string
}

// --- 阶段 4 ---------------------------------------------------------------

export interface FailureAnalysis {
  id: string
  execution_id: string
  summary: string | null
  causes: string[]
  evidence: string[]
  recommendations: string[]
  confidence: number | null
  model: string | null
  created_at: string
}

export interface TestReport {
  id: string
  task_id: string
  execution_id: string | null
  title: string
  content_md: string | null
  stats: TestExecution['summary'] | null
  status: ReportStatus
  reviewer: string | null
  review_comment: string | null
  created_at: string
  updated_at: string
}

// --- 阶段 5 ---------------------------------------------------------------

export interface RegressionSuite {
  id: string
  project_id: string
  task_id: string
  name: string
  description: string | null
  case_ids: string[]
  created_at: string
  updated_at: string
}

export interface RegressionChange {
  case_id: string | null
  case_no: string
  title: string
  base_status: string | null
  target_status: string | null
  change: 'regressed' | 'fixed' | 'changed' | 'unchanged' | 'new_case' | 'missing'
}

export interface RegressionComparison {
  id: string
  suite_id: string | null
  base_execution_id: string
  target_execution_id: string
  changes: RegressionChange[]
  summary: Record<string, number> | null
  created_at: string
}

export interface TestTemplate {
  key: string
  name: string
  description: string
  project_type: ProjectType
  task_type: TaskType
  requirement_text: string
  cases: Array<{
    title: string
    case_type: CaseType
    priority: Priority
    preconditions?: string | null
    steps: TestCaseStep[]
    tags: string[]
  }>
}
