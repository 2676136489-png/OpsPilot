/**
 * HTTP API client for OpsPilot backend.
 *
 * Uses the browser's built-in fetch API — no extra npm dependencies.
 */

import type {
  AgentEvent,
  AgentRun,
  AgentStats,
  Deployment,
  ExecutionCreatePayload,
  FailureAnalysis,
  Incident,
  IncidentTimeline,
  ListResponse,
  RegressionComparison,
  RegressionSuite,
  RequirementAnalysis,
  RunTimeline,
  RunTrace,
  Scenario,
  Service,
  ServiceTopology,
  TestCase,
  TestCasePatch,
  TestCasePayload,
  TestExecution,
  TestPlan,
  TestProject,
  TestProjectPayload,
  TestReport,
  TestResult,
  TestTask,
  TestTaskPayload,
  TestTemplate,
} from '../types'

export const API_BASE = import.meta.env.VITE_API_BASE ?? '/api/v1'

/**
 * Chinese reasons for the statuses this API actually produces.
 *
 * `Response.statusText` is English and not something a browser guarantees
 * anyway (HTTP/2 has no reason phrase at all), so it is not a fallback worth
 * propagating. Only statuses we can be seen to return are listed; anything else
 * falls back to a bare "请求失败" plus the code, which is honest about being
 * unclassified rather than inventing a reason.
 */
const HTTP_STATUS_ZH: Record<number, string> = {
  400: '请求不合法',
  401: '未认证',
  403: '没有权限',
  404: '资源不存在',
  409: '状态冲突',
  422: '参数校验未通过',
  429: '请求过于频繁',
  500: '服务端内部错误',
  502: '网关错误',
  503: '服务暂时不可用',
  504: '网关超时',
}

/**
 * Error carrying the HTTP status and parsed response body.
 *
 * Callers can branch on `status` (404 vs 500 vs network failure) instead of
 * parsing a formatted string.
 */
export class ApiError extends Error {
  readonly status: number
  readonly payload: unknown
  readonly url: string

  constructor(
    message: string,
    status: number,
    payload: unknown,
    url: string,
    options?: { cause?: unknown },
  ) {
    super(message, options)
    this.name = 'ApiError'
    this.status = status
    this.payload = payload
    this.url = url
  }

  /** Human-readable detail, preferring the backend's `detail` field. */
  get detail(): string {
    const p = this.payload as { detail?: unknown; message?: unknown } | null
    if (p && typeof p === 'object') {
      if ('detail' in p) {
        const d = p.detail
        if (typeof d === 'string') return d
        if (Array.isArray(d)) {
          // FastAPI validation errors: [{loc, msg, type}, ...]
          return d
            .map((item) =>
              typeof item === 'object' && item !== null && 'msg' in item
                ? String((item as { msg: unknown }).msg)
                : JSON.stringify(item),
            )
            .join('; ')
        }
      }
      // AppError envelope: {code, message, details}. Without this branch a 404
      // fell through to `this.message` — and that is `API 404 Not Found`, the
      // HTTP status line, which is both English and less specific than what the
      // server actually said.
      if (typeof p.message === 'string' && p.message) return p.message
    }
    return this.fallbackDetail(p)
  }

  /**
   * Last resort, for a body with neither `detail` nor `message`.
   *
   * That means the response did not come from our exception handlers at all —
   * a reverse proxy's error page, a plain-text 500, a truncated stream. The only
   * thing left is `this.message`, which `apiFetch` built as
   * `API ${status} ${statusText}` out of the HTTP status line: English, and the
   * last English on this path. So restate it in Chinese and keep the numeric
   * status, which is the part someone can actually act on. A short, non-HTML
   * body is appended because a proxy that says *why* is worth more than a code.
   */
  private fallbackDetail(p: unknown): string {
    // Status 0 is `apiFetch`'s own "could not reach the backend", and that
    // message is already Chinese — do not wrap it in a second sentence.
    if (this.status === 0) return this.message
    const reason = HTTP_STATUS_ZH[this.status]
    const head = `请求失败（HTTP ${this.status}${reason ? ` ${reason}` : ''}）`
    const body = typeof p === 'string' ? p.trim() : ''
    const usable = body && body.length <= 200 && !body.includes('<')
    return usable ? `${head}：${body}` : head
  }
}

async function apiFetch<T = unknown>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  const url = `${API_BASE}${path}`
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    ...(options?.headers as Record<string, string> | undefined),
  }

  let res: Response
  try {
    res = await fetch(url, { ...options, headers })
  } catch (cause) {
    // Network-level failure (backend down, DNS, CORS preflight rejected).
    // The cause is attached rather than stringified: the banner shows a stable
    // message while devtools still gets the underlying error.
    throw new ApiError(`无法连接后端（${url}）`, 0, null, url, { cause })
  }

  if (!res.ok) {
    const raw = await res.text().catch(() => '')
    let payload: unknown = raw
    try {
      payload = raw ? JSON.parse(raw) : null
    } catch {
      /* keep raw text */
    }
    throw new ApiError(
      `API ${res.status} ${res.statusText}`,
      res.status,
      payload,
      url,
    )
  }

  // 204 No Content
  if (res.status === 204) return undefined as T

  // Some endpoints (health) may return plain text
  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    return (await res.json()) as T
  }
  return (await res.text()) as unknown as T
}

// --- Incidents ---
const incidents = {
  list: (params?: {
    status?: string
    severity?: string
    offset?: number
    limit?: number
  }) => {
    const qs = new URLSearchParams()
    if (params?.status) qs.set('status', params.status)
    if (params?.severity) qs.set('severity', params.severity)
    if (params?.offset !== undefined) qs.set('offset', String(params.offset))
    if (params?.limit !== undefined) qs.set('limit', String(params.limit))
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return apiFetch<ListResponse<Incident>>(`/incidents${suffix}`)
  },
  get: (id: string) => apiFetch<Incident>(`/incidents/${id}`),
  timeline: (id: string) =>
    apiFetch<IncidentTimeline>(`/incidents/${encodeURIComponent(id)}/events`),
  create: (payload: Partial<Incident>) =>
    apiFetch<Incident>('/incidents', { method: 'POST', body: JSON.stringify(payload) }),
  update: (id: string, payload: Partial<Incident>) =>
    apiFetch<Incident>(`/incidents/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  delete: (id: string) =>
    apiFetch<void>(`/incidents/${id}`, { method: 'DELETE' }),
}

// --- Services ---
const services = {
  list: async (): Promise<Service[]> => {
    // Backend returns ListResponse<Service> with {items, total, ...} —
    // unwrap .items so callers can treat this as a plain Service[].
    const resp = await apiFetch<ListResponse<Service>>('/services')
    return resp.items
  },
  // `service_id` is a UUID on the wire; the old signature took a *name* and
  // would have 422'd for every caller.
  get: (serviceId: string) =>
    apiFetch<Service>(`/services/${encodeURIComponent(serviceId)}`),
  // The real dependency graph, as the simulator propagates faults along it.
  topology: () => apiFetch<ServiceTopology>('/services/topology'),
}

// --- Deployments ---
const deployments = {
  list: async (serviceId?: string): Promise<Deployment[]> => {
    const qs = serviceId ? `?service_id=${encodeURIComponent(serviceId)}` : ''
    // ListResponse, not a bare array — this used to be asserted as the latter
    // and would have handed callers `{items: …}` masquerading as a list.
    const resp = await apiFetch<ListResponse<Deployment>>(`/deployments${qs}`)
    return resp.items
  },
  latest: (serviceId: string) =>
    apiFetch<Deployment | null>(
      `/deployments/latest?service_id=${encodeURIComponent(serviceId)}`,
    ),
}

// --- Simulator (mock incident injection) ---
const simulator = {
  listScenarios: () => apiFetch<Scenario[]>('/simulator/scenarios'),
  services: () => apiFetch<Service[]>('/simulator/services'),
  logs: (service: string) =>
    apiFetch<any[]>(`/simulator/logs?service=${encodeURIComponent(service)}`),
  injectScenario: (name: string) =>
    apiFetch<any>(`/simulator/incidents/${encodeURIComponent(name)}/inject`, {
      method: 'POST',
    }),
  resetScenario: (name: string) =>
    apiFetch<any>(`/simulator/incidents/${encodeURIComponent(name)}/reset`, {
      method: 'POST',
    }),
}

// --- Agent ---
const agent = {
  startInvestigation: (incidentId: string, scenario?: string) => {
    const body: Record<string, unknown> = { incident_id: incidentId }
    if (scenario) body.scenario = scenario
    return apiFetch<AgentRun>(`/agent/incidents/${encodeURIComponent(incidentId)}/start`, {
      method: 'POST',
      body: JSON.stringify(body),
    })
  },
  /** The incident's run, or `null` if it has never been investigated. */
  runForIncident: (incidentId: string) =>
    apiFetch<AgentRun | null>(
      `/agent/incidents/${encodeURIComponent(incidentId)}/run`,
    ),
  getRun: (runId: string) =>
    apiFetch<AgentRun>(`/agent/runs/${encodeURIComponent(runId)}`),
  /** The real node-by-node timeline, with each node's tool calls nested. */
  timeline: (runId: string) =>
    apiFetch<RunTimeline>(`/agent/runs/${encodeURIComponent(runId)}/steps`),
  /** Persisted events, replayable from a cursor. */
  events: (runId: string, afterSeq = 0) =>
    apiFetch<{
      run_id: string
      after_seq: number
      count: number
      last_seq: number
      events: AgentEvent[]
    }>(`/agent/runs/${encodeURIComponent(runId)}/events?after_seq=${afterSeq}`),
  trace: (runId: string) =>
    apiFetch<RunTrace>(`/agent/runs/${encodeURIComponent(runId)}/trace`),
  listRuns: () => apiFetch<AgentRun[]>('/agent/runs'),
  stats: () => apiFetch<AgentStats>('/agent/stats'),
  approveRecovery: (approvalId: string) =>
    apiFetch<AgentRun>(`/agent/approvals/${encodeURIComponent(approvalId)}/approve`, {
      method: 'POST',
    }),
  rejectRecovery: (approvalId: string, reason: string) =>
    apiFetch<AgentRun>(`/agent/approvals/${encodeURIComponent(approvalId)}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
}

// --- 测试管理 ---
const testing = {
  listProjects: (params?: { status?: string; project_type?: string; limit?: number }) => {
    const qs = new URLSearchParams()
    if (params?.status) qs.set('status', params.status)
    if (params?.project_type) qs.set('project_type', params.project_type)
    qs.set('limit', String(params?.limit ?? 100))
    return apiFetch<ListResponse<TestProject>>(`/test-projects?${qs.toString()}`)
  },
  getProject: (id: string) => apiFetch<TestProject>(`/test-projects/${id}`),
  createProject: (payload: TestProjectPayload) =>
    apiFetch<TestProject>('/test-projects', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateProject: (id: string, payload: Partial<TestProjectPayload>) =>
    apiFetch<TestProject>(`/test-projects/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  archiveProject: (id: string) =>
    apiFetch<TestProject>(`/test-projects/${id}/archive`, { method: 'POST' }),

  listTasks: (params?: { project_id?: string; status?: string; priority?: string; limit?: number }) => {
    const qs = new URLSearchParams()
    if (params?.project_id) qs.set('project_id', params.project_id)
    if (params?.status) qs.set('status', params.status)
    if (params?.priority) qs.set('priority', params.priority)
    qs.set('limit', String(params?.limit ?? 100))
    return apiFetch<ListResponse<TestTask>>(`/test-tasks?${qs.toString()}`)
  },
  getTask: (id: string) => apiFetch<TestTask>(`/test-tasks/${id}`),
  createTask: (payload: TestTaskPayload) =>
    apiFetch<TestTask>('/test-tasks', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateTask: (id: string, payload: Partial<TestTaskPayload>) =>
    apiFetch<TestTask>(`/test-tasks/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  transitionTask: (id: string, targetStatus: string, note?: string) =>
    apiFetch<TestTask>(`/test-tasks/${id}/transition`, {
      method: 'POST',
      body: JSON.stringify({ target_status: targetStatus, note }),
    }),

  listCases: (params?: {
    project_id?: string
    task_id?: string
    status?: string
    case_type?: string
    limit?: number
  }) => {
    const qs = new URLSearchParams()
    if (params?.project_id) qs.set('project_id', params.project_id)
    if (params?.task_id) qs.set('task_id', params.task_id)
    if (params?.status) qs.set('status', params.status)
    if (params?.case_type) qs.set('case_type', params.case_type)
    qs.set('limit', String(params?.limit ?? 100))
    return apiFetch<ListResponse<TestCase>>(`/test-cases?${qs.toString()}`)
  },
  getCase: (id: string) => apiFetch<TestCase>(`/test-cases/${id}`),
  createCase: (payload: TestCasePayload) =>
    apiFetch<TestCase>('/test-cases', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateCase: (id: string, payload: TestCasePatch) =>
    apiFetch<TestCase>(`/test-cases/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  submitCaseReview: (id: string) =>
    apiFetch<TestCase>(`/test-cases/${id}/submit-review`, { method: 'POST' }),
  approveCase: (id: string, reviewer?: string, comment?: string) =>
    apiFetch<TestCase>(`/test-cases/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reviewer, comment }),
    }),
  rejectCase: (id: string, comment: string, reviewer?: string) =>
    apiFetch<TestCase>(`/test-cases/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reviewer, comment }),
    }),
  archiveCase: (id: string) =>
    apiFetch<TestCase>(`/test-cases/${id}/archive`, { method: 'POST' }),
  duplicateCase: (id: string) =>
    apiFetch<TestCase>(`/test-cases/${id}/duplicate`, { method: 'POST' }),

  // --- 阶段 2：Agent 生成 ---
  analyzeTask: (taskId: string) =>
    apiFetch<RequirementAnalysis>(`/test-tasks/${taskId}/analyze`, { method: 'POST' }),
  getAnalysis: (taskId: string) =>
    apiFetch<RequirementAnalysis>(`/test-tasks/${taskId}/analysis`),
  generatePlan: (taskId: string) =>
    apiFetch<TestPlan>(`/test-tasks/${taskId}/plans`, { method: 'POST' }),
  listPlans: (taskId: string) =>
    apiFetch<ListResponse<TestPlan>>(`/test-tasks/${taskId}/plans?limit=50`),
  getPlan: (planId: string) => apiFetch<TestPlan>(`/test-plans/${planId}`),
  submitPlanReview: (planId: string) =>
    apiFetch<TestPlan>(`/test-plans/${planId}/submit-review`, { method: 'POST' }),
  approvePlan: (planId: string, reviewer?: string, comment?: string) =>
    apiFetch<TestPlan>(`/test-plans/${planId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reviewer, comment }),
    }),
  rejectPlan: (planId: string, comment: string, reviewer?: string) =>
    apiFetch<TestPlan>(`/test-plans/${planId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reviewer, comment }),
    }),
  archivePlan: (planId: string) =>
    apiFetch<TestPlan>(`/test-plans/${planId}/archive`, { method: 'POST' }),
  generateCases: (planId: string, count: number) =>
    apiFetch<TestCase[]>(`/test-plans/${planId}/generate-cases`, {
      method: 'POST',
      body: JSON.stringify({ count }),
    }),

  // --- 阶段 3：执行 ---
  createExecution: (taskId: string, payload: ExecutionCreatePayload) =>
    apiFetch<TestExecution>(`/test-tasks/${taskId}/executions`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listExecutions: (taskId: string) =>
    apiFetch<ListResponse<TestExecution>>(`/test-tasks/${taskId}/executions?limit=50`),
  getExecution: (executionId: string) =>
    apiFetch<TestExecution>(`/test-executions/${executionId}`),
  getExecutionResults: (executionId: string) =>
    apiFetch<TestResult[]>(`/test-executions/${executionId}/results`),

  // --- 阶段 4：失败分析与报告 ---
  analyzeExecution: (executionId: string) =>
    apiFetch<FailureAnalysis>(`/test-executions/${executionId}/analyze`, {
      method: 'POST',
    }),
  getExecutionAnalysis: (executionId: string) =>
    apiFetch<FailureAnalysis>(`/test-executions/${executionId}/analysis`),
  generateReport: (taskId: string, executionId: string, title?: string) =>
    apiFetch<TestReport>(`/test-tasks/${taskId}/reports`, {
      method: 'POST',
      body: JSON.stringify({ execution_id: executionId, title }),
    }),
  listReports: (taskId: string) =>
    apiFetch<ListResponse<TestReport>>(`/test-tasks/${taskId}/reports?limit=50`),
  getReport: (reportId: string) => apiFetch<TestReport>(`/test-reports/${reportId}`),
  approveReport: (reportId: string, reviewer?: string, comment?: string) =>
    apiFetch<TestReport>(`/test-reports/${reportId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reviewer, comment }),
    }),
  rejectReport: (reportId: string, comment: string, reviewer?: string) =>
    apiFetch<TestReport>(`/test-reports/${reportId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reviewer, comment }),
    }),
  archiveReport: (reportId: string) =>
    apiFetch<TestReport>(`/test-reports/${reportId}/archive`, { method: 'POST' }),
  reportExportUrl: (reportId: string) =>
    `${API_BASE}/test-reports/${reportId}/export.md`,

  // --- 阶段 5：回归与模板 ---
  createRegressionSuite: (payload: {
    task_id: string
    name: string
    description?: string | null
    case_ids: string[]
  }) =>
    apiFetch<RegressionSuite>('/test-regression-suites', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listRegressionSuites: (params?: { task_id?: string; project_id?: string }) => {
    const qs = new URLSearchParams()
    if (params?.task_id) qs.set('task_id', params.task_id)
    if (params?.project_id) qs.set('project_id', params.project_id)
    return apiFetch<ListResponse<RegressionSuite>>(
      `/test-regression-suites?${qs.toString()}`,
    )
  },
  runRegressionSuite: (suiteId: string) =>
    apiFetch<TestExecution>(`/test-regression-suites/${suiteId}/run`, {
      method: 'POST',
    }),
  compareExecutions: (payload: {
    suite_id?: string | null
    base_execution_id: string
    target_execution_id: string
  }) =>
    apiFetch<RegressionComparison>('/test-regression-comparisons', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listComparisons: (suiteId?: string) =>
    apiFetch<RegressionComparison[]>(
      `/test-regression-comparisons${suiteId ? `?suite_id=${suiteId}` : ''}`,
    ),
  listTemplates: (projectType?: string) =>
    apiFetch<TestTemplate[]>(
      `/test-templates${projectType ? `?project_type=${projectType}` : ''}`,
    ),
  applyTemplate: (projectId: string, templateKey: string) =>
    apiFetch<{ task: TestTask; case_count: number }>('/test-tasks/from-template', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, template_key: templateKey }),
    }),
}

// --- Health ---
const health = {
  check: () => apiFetch<{ status: string; version?: string }>('/health'),
}

export const api = {
  incidents,
  services,
  deployments,
  simulator,
  agent,
  testing,
  health,
}

