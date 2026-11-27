import type { BadgeTone } from '../ui/Badge'
import type {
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
} from '../types'

export const projectTypeZh: Record<ProjectType, string> = {
  general: '通用软件',
  game: '游戏功能',
  llm: '大模型应用',
}

export const projectStatusZh: Record<ProjectStatus, string> = {
  active: '进行中',
  archived: '已归档',
}

export const taskTypeZh: Record<TaskType, string> = {
  functional: '功能测试',
  regression: '回归测试',
  performance: '性能测试',
  compatibility: '兼容性',
  security: '安全测试',
  game: '游戏功能',
  llm: '大模型应用',
}

export const taskStatusZh: Record<TaskStatus, string> = {
  draft: '草稿',
  ready: '待开始',
  in_progress: '执行中',
  completed: '已完成',
  archived: '已归档',
}

export const caseStatusZh: Record<CaseStatus, string> = {
  draft: '草稿',
  pending_review: '待审核',
  approved: '已批准',
  rejected: '已驳回',
  archived: '已归档',
}

export const priorityZh: Record<Priority, string> = {
  P0: 'P0',
  P1: 'P1',
  P2: 'P2',
  P3: 'P3',
}

export const caseTypeZh: Record<CaseType, string> = {
  functional: '功能',
  boundary: '边界',
  exception: '异常',
  compatibility: '兼容性',
  performance: '性能',
  network: '网络',
  gameplay: '玩法',
  llm_prompt: '提示词',
  llm_rag: 'RAG 检索',
  llm_tool: '工具调用',
}

export const planStatusZh: Record<PlanStatus, string> = {
  draft: '草稿',
  pending_review: '待审核',
  approved: '已批准',
  rejected: '已驳回',
  archived: '已归档',
}

export const executionStatusZh: Record<ExecutionStatus, string> = {
  pending: '等待中',
  running: '执行中',
  passed: '通过',
  failed: '未通过',
  error: '执行异常',
  cancelled: '已取消',
}

export const executionModeZh: Record<ExecutionMode, string> = {
  manual: '手动执行',
  pytest: 'pytest',
  static_analysis: '代码检测',
  regression: '回归',
}

export const resultStatusZh: Record<ResultStatus, string> = {
  passed: '通过',
  failed: '失败',
  error: '错误',
  skipped: '跳过',
  blocked: '阻塞',
  not_run: '未执行',
}

export const reportStatusZh: Record<ReportStatus, string> = {
  draft: '草稿',
  approved: '已批准',
  rejected: '已驳回',
  archived: '已归档',
}

export function taskStatusTone(status: TaskStatus): BadgeTone {
  switch (status) {
    case 'completed':
      return 'success'
    case 'in_progress':
      return 'info'
    case 'ready':
      return 'warning'
    case 'archived':
      return 'neutral'
    default:
      return 'neutral'
  }
}

export function caseStatusTone(status: CaseStatus): BadgeTone {
  switch (status) {
    case 'approved':
      return 'success'
    case 'pending_review':
      return 'warning'
    case 'rejected':
      return 'critical'
    case 'archived':
      return 'neutral'
    default:
      return 'neutral'
  }
}

export function priorityTone(priority: Priority): BadgeTone {
  switch (priority) {
    case 'P0':
      return 'critical'
    case 'P1':
      return 'warning'
    case 'P2':
      return 'info'
    default:
      return 'neutral'
  }
}

export function planStatusTone(status: PlanStatus): BadgeTone {
  switch (status) {
    case 'approved':
      return 'success'
    case 'pending_review':
      return 'warning'
    case 'rejected':
      return 'critical'
    default:
      return 'neutral'
  }
}

export function executionStatusTone(status: ExecutionStatus): BadgeTone {
  switch (status) {
    case 'passed':
      return 'success'
    case 'failed':
      return 'critical'
    case 'error':
      return 'warning'
    case 'running':
      return 'info'
    default:
      return 'neutral'
  }
}

export function resultStatusTone(status: ResultStatus): BadgeTone {
  switch (status) {
    case 'passed':
      return 'success'
    case 'failed':
      return 'critical'
    case 'error':
      return 'warning'
    case 'skipped':
    case 'blocked':
      return 'neutral'
    default:
      return 'neutral'
  }
}

export function reportStatusTone(status: ReportStatus): BadgeTone {
  switch (status) {
    case 'approved':
      return 'success'
    case 'rejected':
      return 'critical'
    default:
      return 'neutral'
  }
}
