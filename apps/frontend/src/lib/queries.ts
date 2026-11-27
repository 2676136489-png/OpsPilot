import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'

/**
 * Query hooks — one place that defines every server read, its cache key and
 * its refresh cadence. Pages consume hooks, never `api.*` directly, so
 * refetch intervals stay consistent across the product.
 *
 * Cadence reflects how fast each resource can actually change. A run's
 * progress arrives over SSE, so `useAgentRun` polls only as a safety net; the
 * step timeline only ever grows, so it polls while the run is live and stops
 * once it is terminal.
 */

export const queryKeys = {
  health: ['health'] as const,
  incidents: (params?: Record<string, unknown>) => ['incidents', params ?? {}] as const,
  incident: (id: string) => ['incident', id] as const,
  incidentTimeline: (id: string) => ['incident', id, 'timeline'] as const,
  services: ['services'] as const,
  topology: ['services', 'topology'] as const,
  service: (id: string) => ['service', id] as const,
  agentStats: ['agent', 'stats'] as const,
  agentRuns: ['agent', 'runs'] as const,
  agentRun: (id: string) => ['agent', 'run', id] as const,
  /** The run belonging to an incident — the detail page's entry point. */
  incidentRun: (incidentId: string) => ['agent', 'incident-run', incidentId] as const,
  runTimeline: (runId: string) => ['agent', 'run', runId, 'timeline'] as const,
  runEvents: (runId: string) => ['agent', 'run', runId, 'events'] as const,
  runTrace: (runId: string) => ['agent', 'run', runId, 'trace'] as const,
  metrics: ['metrics'] as const,
  scenarios: ['simulator', 'scenarios'] as const,
  testProjects: (params?: Record<string, unknown>) =>
    ['testing', 'projects', params ?? {}] as const,
  testProject: (id: string) => ['testing', 'project', id] as const,
  testTasks: (params?: Record<string, unknown>) =>
    ['testing', 'tasks', params ?? {}] as const,
  testTask: (id: string) => ['testing', 'task', id] as const,
  testCases: (params?: Record<string, unknown>) =>
    ['testing', 'cases', params ?? {}] as const,
  testCase: (id: string) => ['testing', 'case', id] as const,
  taskAnalysis: (taskId: string) => ['testing', 'analysis', taskId] as const,
  plans: (taskId: string) => ['testing', 'plans', taskId] as const,
  executions: (taskId: string) => ['testing', 'executions', taskId] as const,
  execution: (id: string) => ['testing', 'execution', id] as const,
  executionResults: (id: string) => ['testing', 'execution', id, 'results'] as const,
  executionAnalysis: (id: string) => ['testing', 'execution', id, 'analysis'] as const,
  reports: (taskId: string) => ['testing', 'reports', taskId] as const,
  regressionSuites: (params?: Record<string, unknown>) =>
    ['testing', 'regression-suites', params ?? {}] as const,
  comparisons: (suiteId?: string) =>
    ['testing', 'comparisons', suiteId ?? 'all'] as const,
  templates: (projectType?: string) =>
    ['testing', 'templates', projectType ?? 'all'] as const,
}

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: () => api.health.check(),
    refetchInterval: 20_000,
    retry: false,
  })
}

// --- 测试管理 -------------------------------------------------------------
// 测试数据由人主动维护，变化频率低，不做轮询；写操作后由页面主动失效缓存。

export function useTestProjects(params?: { status?: string; project_type?: string }) {
  return useQuery({
    queryKey: queryKeys.testProjects(params),
    queryFn: () => api.testing.listProjects(params),
  })
}

export function useTestProject(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.testProject(id ?? ''),
    queryFn: () => api.testing.getProject(id as string),
    enabled: Boolean(id),
  })
}

export function useTestTasks(params?: { project_id?: string; status?: string }) {
  return useQuery({
    queryKey: queryKeys.testTasks(params),
    queryFn: () => api.testing.listTasks(params),
  })
}

export function useTestTask(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.testTask(id ?? ''),
    queryFn: () => api.testing.getTask(id as string),
    enabled: Boolean(id),
  })
}

export function useTestCases(params?: {
  project_id?: string
  task_id?: string
  status?: string
}) {
  return useQuery({
    queryKey: queryKeys.testCases(params),
    queryFn: () => api.testing.listCases(params),
  })
}

// --- 阶段 2-5 -------------------------------------------------------------

export function useTaskAnalysis(taskId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.taskAnalysis(taskId ?? ''),
    queryFn: () => api.testing.getAnalysis(taskId as string),
    enabled: Boolean(taskId),
    retry: false,
  })
}

export function useTestPlans(taskId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.plans(taskId ?? ''),
    queryFn: () => api.testing.listPlans(taskId as string),
    enabled: Boolean(taskId),
  })
}

export function useTestExecutions(taskId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.executions(taskId ?? ''),
    queryFn: () => api.testing.listExecutions(taskId as string),
    enabled: Boolean(taskId),
    refetchInterval: 4_000,
  })
}

export function useTestExecutionResults(executionId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.executionResults(executionId ?? ''),
    queryFn: () => api.testing.getExecutionResults(executionId as string),
    enabled: Boolean(executionId),
  })
}

export function useExecutionAnalysis(executionId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.executionAnalysis(executionId ?? ''),
    queryFn: () => api.testing.getExecutionAnalysis(executionId as string),
    enabled: Boolean(executionId),
    retry: false,
  })
}

export function useTestReports(taskId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.reports(taskId ?? ''),
    queryFn: () => api.testing.listReports(taskId as string),
    enabled: Boolean(taskId),
  })
}

export function useRegressionSuites(params?: { task_id?: string; project_id?: string }) {
  return useQuery({
    queryKey: queryKeys.regressionSuites(params),
    queryFn: () => api.testing.listRegressionSuites(params),
    enabled: Boolean(params?.task_id || params?.project_id),
  })
}

export function useRegressionComparisons(suiteId?: string) {
  return useQuery({
    queryKey: queryKeys.comparisons(suiteId),
    queryFn: () => api.testing.listComparisons(suiteId),
  })
}

export function useTestTemplates(projectType?: string) {
  return useQuery({
    queryKey: queryKeys.templates(projectType),
    queryFn: () => api.testing.listTemplates(projectType),
  })
}

export function useIncidents(params?: { status?: string; severity?: string; limit?: number }) {
  return useQuery({
    queryKey: queryKeys.incidents(params),
    queryFn: () => api.incidents.list(params),
    refetchInterval: 15_000,
  })
}

export function useIncident(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.incident(id ?? ''),
    queryFn: () => api.incidents.get(id!),
    enabled: Boolean(id),
  })
}

/** The incident's business timeline — every recorded transition, in order. */
export function useIncidentTimeline(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.incidentTimeline(id ?? ''),
    queryFn: () => api.incidents.timeline(id!),
    enabled: Boolean(id),
    refetchInterval: 15_000,
  })
}

export function useServices() {
  return useQuery({
    queryKey: queryKeys.services,
    queryFn: () => api.services.list(),
    refetchInterval: 15_000,
  })
}

/** The dependency graph with live telemetry — one call, one snapshot. */
export function useTopology() {
  return useQuery({
    queryKey: queryKeys.topology,
    queryFn: () => api.services.topology(),
    refetchInterval: 15_000,
  })
}

export function useAgentStats() {
  return useQuery({
    queryKey: queryKeys.agentStats,
    queryFn: () => api.agent.stats(),
    refetchInterval: 10_000,
  })
}

export function useAgentRuns() {
  return useQuery({
    queryKey: queryKeys.agentRuns,
    queryFn: () => api.agent.listRuns(),
    refetchInterval: 5_000,
  })
}

/**
 * The run for an incident: the live one if it has one, else the most recent,
 * else `null`.
 *
 * This is what replaces "POST on mount". `null` means the incident has never
 * been investigated, which is a real state the UI acts on (offer to start)
 * rather than a loading placeholder to paper over.
 */
export function useIncidentRun(incidentId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.incidentRun(incidentId ?? ''),
    queryFn: () => api.agent.runForIncident(incidentId!),
    enabled: Boolean(incidentId),
    refetchInterval: (query) => {
      const run = query.state.data
      if (!run) return 10_000
      return run.status === 'completed' || run.status === 'failed' ? false : 3_000
    },
  })
}

/** Single run by id — used when polling one run directly. */
export function useAgentRun(runId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.agentRun(runId ?? ''),
    queryFn: () => api.agent.getRun(runId!),
    enabled: Boolean(runId),
    refetchInterval: 3_000,
  })
}

/**
 * The persisted step timeline for a run.
 *
 * While the run is live this is polled (the SSE stream carries events, not
 * steps); once it is terminal the timeline can never change again, so polling
 * stops instead of hammering the API forever.
 */
export function useRunTimeline(runId: string | undefined, live: boolean) {
  return useQuery({
    queryKey: queryKeys.runTimeline(runId ?? ''),
    queryFn: () => api.agent.timeline(runId!),
    enabled: Boolean(runId),
    refetchInterval: live ? 3_000 : false,
  })
}

/**
 * The persisted event log for one run.
 *
 * Separate from `useRunTimeline` because the two answer different questions:
 * the timeline endpoint returns node executions and tool calls, the events
 * endpoint returns the SSE payloads — and the hypothesis lifecycle
 * (`hypothesis.created` / `updated` / `rejected`) only exists in the latter.
 * Polled on the same schedule as the timeline, and for the same reason: a
 * terminal run's log is immutable, so polling it forever buys nothing.
 */
export function useRunEvents(runId: string | undefined, live: boolean) {
  return useQuery({
    queryKey: queryKeys.runEvents(runId ?? ''),
    queryFn: () => api.agent.events(runId!),
    enabled: Boolean(runId),
    refetchInterval: live ? 3_000 : false,
  })
}

export function useRunTrace(runId: string | undefined, live: boolean) {
  return useQuery({
    queryKey: queryKeys.runTrace(runId ?? ''),
    queryFn: () => api.agent.trace(runId!),
    enabled: Boolean(runId),
    refetchInterval: live ? 5_000 : false,
  })
}

export function useScenarios() {
  return useQuery({
    queryKey: queryKeys.scenarios,
    queryFn: () => api.simulator.listScenarios(),
    staleTime: Infinity,
  })
}

/**
 * Run statuses that are over — nothing will move them again.
 *
 * Kept as one list because it has to match the server's own
 * `_TERMINAL_RUN_STATUSES` exactly. It did not: `cancelled` was missing, so a
 * cancelled run read as live here while the server treated it as finished,
 * which closed its stream on connect. The page then polled a run that would
 * never change and sat on a stream that would never stay open.
 */
const TERMINAL_RUN_STATUSES: ReadonlySet<string> = new Set([
  'completed',
  'failed',
  'cancelled',
])

/** True while the run can still make progress — i.e. it is worth polling. */
export function isRunLive(status: string | undefined): boolean {
  // Unknown means "the run has not loaded yet", which is the first render on
  // the detail page. Staying optimistic there is what subscribes the page
  // immediately instead of waiting a round trip.
  return !status || !TERMINAL_RUN_STATUSES.has(status)
}
