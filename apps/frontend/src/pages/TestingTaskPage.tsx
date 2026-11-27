import { useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PageHeader, Panel } from '../ui/Panel'
import { Button } from '../ui/Button'
import { Badge } from '../ui/Badge'
import { Alert, EmptyState, LoadingBlock } from '../ui/Feedback'
import { Icon } from '../ui/Icon'
import { useToast } from '../ui/Toast'
import { useTestCases, useTestProject, useTestTask } from '../lib/queries'
import { AgentPlanPanel } from '../components/testing/AgentPlanPanel'
import { ExecutionPanel } from '../components/testing/ExecutionPanel'
import { RegressionPanel } from '../components/testing/RegressionPanel'
import { ReportPanel } from '../components/testing/ReportPanel'
import { api } from '../api/client'
import { timeAgo } from '../lib/format'
import {
  caseStatusTone,
  caseStatusZh,
  caseTypeZh,
  priorityTone,
  priorityZh,
  taskStatusTone,
  taskStatusZh,
  taskTypeZh,
} from '../lib/testing'
import type {
  CaseType,
  Priority,
  TestCase,
  TestCaseStep,
} from '../types'

const EMPTY_STEP = (index: number): TestCaseStep => ({
  step_number: index,
  action: '',
  expected_result: '',
})

export function TestingTaskPage() {
  const { projectId, taskId } = useParams<{ projectId: string; taskId: string }>()
  const toast = useToast()
  const queryClient = useQueryClient()

  const projectQuery = useTestProject(projectId)
  const taskQuery = useTestTask(taskId)
  const casesQuery = useTestCases(taskId ? { task_id: taskId } : undefined)

  const task = taskQuery.data
  const cases = casesQuery.data?.items ?? []

  const [creating, setCreating] = useState(false)
  const [title, setTitle] = useState('')
  const [caseType, setCaseType] = useState<CaseType>('functional')
  const [priority, setPriority] = useState<Priority>('P2')
  const [preconditions, setPreconditions] = useState('')
  const [tags, setTags] = useState('')
  const [steps, setSteps] = useState<TestCaseStep[]>([EMPTY_STEP(1)])
  const [selected, setSelected] = useState<TestCase | null>(null)

  const [reviewing, setReviewing] = useState<{
    case: TestCase
    action: 'approve' | 'reject'
  } | null>(null)
  const [reviewer, setReviewer] = useState('')
  const [comment, setComment] = useState('')

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['testing'] })

  const transitionTask = useMutation({
    mutationFn: (target: string) => api.testing.transitionTask(taskId as string, target),
    onSuccess: (updated) => {
      toast.success('任务状态已更新', `当前：${taskStatusZh[updated.status]}`)
      invalidate()
    },
    onError: (error) =>
      toast.error('状态更新失败', error instanceof Error ? error.message : String(error)),
  })

  const createCase = useMutation({
    mutationFn: () =>
      api.testing.createCase({
        project_id: projectId as string,
        task_id: taskId as string,
        title: title.trim(),
        case_type: caseType,
        priority,
        preconditions: preconditions.trim() || null,
        steps: steps.map((step, index) => ({
          ...step,
          step_number: index + 1,
          action: step.action.trim(),
          expected_result: step.expected_result.trim(),
        })),
        tags: tags
          .split(/[,，]/)
          .map((tag) => tag.trim())
          .filter(Boolean),
      }),
    onSuccess: (created) => {
      toast.success('用例已创建', created.case_no)
      setTitle('')
      setPreconditions('')
      setTags('')
      setSteps([EMPTY_STEP(1)])
      setCreating(false)
      invalidate()
    },
    onError: (error) =>
      toast.error('创建失败', error instanceof Error ? error.message : String(error)),
  })

  const submitReview = useMutation({
    mutationFn: (caseId: string) => api.testing.submitCaseReview(caseId),
    onSuccess: () => {
      toast.success('已提交审核')
      invalidate()
    },
    onError: (error) =>
      toast.error('提交失败', error instanceof Error ? error.message : String(error)),
  })

  const decide = useMutation({
    mutationFn: () => {
      if (!reviewing) throw new Error('没有待审核用例')
      if (reviewing.action === 'approve') {
        return api.testing.approveCase(
          reviewing.case.id,
          reviewer.trim() || undefined,
          comment.trim() || undefined,
        )
      }
      return api.testing.rejectCase(
        reviewing.case.id,
        comment.trim(),
        reviewer.trim() || undefined,
      )
    },
    onSuccess: (updated) => {
      toast.success(updated.status === 'approved' ? '用例已批准' : '用例已驳回', updated.case_no)
      setReviewing(null)
      setReviewer('')
      setComment('')
      invalidate()
    },
    onError: (error) =>
      toast.error('审核失败', error instanceof Error ? error.message : String(error)),
  })

  const duplicate = useMutation({
    mutationFn: (caseId: string) => api.testing.duplicateCase(caseId),
    onSuccess: (copy) => {
      toast.success('已复制为新草稿', copy.case_no)
      invalidate()
    },
    onError: (error) =>
      toast.error('复制失败', error instanceof Error ? error.message : String(error)),
  })

  const archive = useMutation({
    mutationFn: (caseId: string) => api.testing.archiveCase(caseId),
    onSuccess: () => {
      toast.success('用例已归档')
      invalidate()
    },
    onError: (error) =>
      toast.error('归档失败', error instanceof Error ? error.message : String(error)),
  })

  const nextTaskStatus = useMemo(() => {
    if (!task) return null
    if (task.status === 'draft') return { target: 'ready', label: '标记待开始' }
    if (task.status === 'ready') return { target: 'in_progress', label: '开始执行' }
    if (task.status === 'in_progress') return { target: 'completed', label: '完成任务' }
    return null
  }, [task])

  if (taskQuery.isLoading) return <LoadingBlock label="加载任务…" />
  if (taskQuery.error || !task) {
    return (
      <Alert
        tone="critical"
        title="任务不存在或加载失败"
        action={
          <Button size="sm" onClick={() => taskQuery.refetch()}>
            重试
          </Button>
        }
      >
        {taskQuery.error instanceof Error ? taskQuery.error.message : '请返回项目列表'}
      </Alert>
    )
  }

  const stepsInvalid = steps.some(
    (step) => !step.action.trim() || !step.expected_result.trim(),
  )

  return (
    <>
      <div className="testing-breadcrumb">
        <Link to="/testing/projects">测试项目</Link>
        <span>/</span>
        <Link to={`/testing/projects/${projectId}`}>
          {projectQuery.data?.name ?? '项目'}
        </Link>
        <span>/</span>
        <span>{task.title}</span>
      </div>

      <PageHeader
        title={task.title}
        description={task.requirement_text || '该任务尚未填写需求描述。'}
        actions={
          <>
            <Badge tone="info">{taskTypeZh[task.task_type]}</Badge>
            <Badge tone={priorityTone(task.priority)}>{priorityZh[task.priority]}</Badge>
            <Badge tone={taskStatusTone(task.status)}>{taskStatusZh[task.status]}</Badge>
            {nextTaskStatus ? (
              <Button
                variant="primary"
                loading={transitionTask.isPending}
                onClick={() => transitionTask.mutate(nextTaskStatus.target)}
              >
                {nextTaskStatus.label}
              </Button>
            ) : null}
            <Button
              variant={creating ? 'default' : 'primary'}
              icon={<Icon name={creating ? 'x' : 'plus'} size={14} />}
              onClick={() => setCreating((value) => !value)}
            >
              {creating ? '取消' : '新建用例'}
            </Button>
          </>
        }
      />

      {creating ? (
        <Panel title="新建测试用例">
          <form
            className="testing-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (!title.trim()) {
                toast.error('请填写用例标题')
                return
              }
              if (stepsInvalid) {
                toast.error('每个步骤都必须填写操作与预期结果')
                return
              }
              createCase.mutate()
            }}
          >
            <div className="form-grid form-grid-3">
              <label className="field field-span-2">
                <span className="field-label">用例标题</span>
                <input
                  className="field-input"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder="例如：正确账号密码可以登录成功"
                  maxLength={300}
                  autoFocus
                />
              </label>
              <label className="field">
                <span className="field-label">用例类型</span>
                <select
                  className="field-select"
                  value={caseType}
                  onChange={(event) => setCaseType(event.target.value as CaseType)}
                >
                  <option value="functional">功能</option>
                  <option value="boundary">边界</option>
                  <option value="exception">异常</option>
                  <option value="compatibility">兼容性</option>
                  <option value="performance">性能</option>
                  <option value="network">网络</option>
                  <option value="gameplay">玩法</option>
                  <option value="llm_prompt">提示词</option>
                  <option value="llm_rag">RAG 检索</option>
                  <option value="llm_tool">工具调用</option>
                </select>
              </label>
              <label className="field">
                <span className="field-label">优先级</span>
                <select
                  className="field-select"
                  value={priority}
                  onChange={(event) => setPriority(event.target.value as Priority)}
                >
                  <option value="P0">P0</option>
                  <option value="P1">P1</option>
                  <option value="P2">P2</option>
                  <option value="P3">P3</option>
                </select>
              </label>
              <label className="field field-span-2">
                <span className="field-label">标签（逗号分隔）</span>
                <input
                  className="field-input"
                  value={tags}
                  onChange={(event) => setTags(event.target.value)}
                  placeholder="登录, 冒烟"
                />
              </label>
            </div>

            <label className="field">
              <span className="field-label">前置条件</span>
              <textarea
                className="field-textarea"
                value={preconditions}
                onChange={(event) => setPreconditions(event.target.value)}
                placeholder="执行前需要准备的环境、数据或账号"
                rows={2}
                maxLength={8000}
              />
            </label>

            <div className="step-editor">
              <div className="step-editor-header">
                <span className="field-label">执行步骤</span>
                <Button
                  size="sm"
                  icon={<Icon name="plus" size={12} />}
                  onClick={() => setSteps((prev) => [...prev, EMPTY_STEP(prev.length + 1)])}
                >
                  添加步骤
                </Button>
              </div>
              {steps.map((step, index) => (
                <div className="step-row" key={index}>
                  <span className="step-index">{index + 1}</span>
                  <input
                    className="field-input"
                    value={step.action}
                    onChange={(event) =>
                      setSteps((prev) =>
                        prev.map((item, i) =>
                          i === index ? { ...item, action: event.target.value } : item,
                        ),
                      )
                    }
                    placeholder="操作"
                  />
                  <input
                    className="field-input"
                    value={step.expected_result}
                    onChange={(event) =>
                      setSteps((prev) =>
                        prev.map((item, i) =>
                          i === index
                            ? { ...item, expected_result: event.target.value }
                            : item,
                        ),
                      )
                    }
                    placeholder="预期结果"
                  />
                  <button
                    type="button"
                    className="step-remove"
                    aria-label="删除步骤"
                    disabled={steps.length === 1}
                    onClick={() =>
                      setSteps((prev) =>
                        prev
                          .filter((_, i) => i !== index)
                          .map((item, i) => ({ ...item, step_number: i + 1 })),
                      )
                    }
                  >
                    <Icon name="x" size={13} />
                  </button>
                </div>
              ))}
            </div>

            <div className="form-actions">
              <Button type="submit" variant="primary" loading={createCase.isPending}>
                创建用例
              </Button>
              <Button onClick={() => setCreating(false)}>取消</Button>
            </div>
          </form>
        </Panel>
      ) : null}

      {reviewing ? (
        <Panel
          title={reviewing.action === 'approve' ? '批准用例' : '驳回用例'}
          subtitle={`${reviewing.case.case_no} · ${reviewing.case.title}`}
          actions={
            <Button size="sm" onClick={() => setReviewing(null)}>
              取消
            </Button>
          }
        >
          <form
            className="testing-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (reviewing.action === 'reject' && !comment.trim()) {
                toast.error('驳回时必须填写审核意见')
                return
              }
              decide.mutate()
            }}
          >
            <div className="form-grid">
              <label className="field">
                <span className="field-label">审核人（可选）</span>
                <input
                  className="field-input"
                  value={reviewer}
                  onChange={(event) => setReviewer(event.target.value)}
                  placeholder="姓名或账号"
                  maxLength={128}
                />
              </label>
            </div>
            <label className="field">
              <span className="field-label">
                审核意见{reviewing.action === 'reject' ? '（必填）' : '（可选）'}
              </span>
              <textarea
                className="field-textarea"
                value={comment}
                onChange={(event) => setComment(event.target.value)}
                rows={3}
                maxLength={2000}
                placeholder={
                  reviewing.action === 'approve'
                    ? '例如：步骤完整，预期结果明确'
                    : '说明需要修改的地方'
                }
              />
            </label>
            <div className="form-actions">
              <Button
                type="submit"
                variant={reviewing.action === 'approve' ? 'success' : 'danger'}
                loading={decide.isPending}
              >
                {reviewing.action === 'approve' ? '确认批准' : '确认驳回'}
              </Button>
            </div>
          </form>
        </Panel>
      ) : null}

      {selected ? (
        <Panel
          title={`${selected.case_no} · ${selected.title}`}
          subtitle={`${caseTypeZh[selected.case_type]} · ${priorityZh[selected.priority]}`}
          actions={
            <Button size="sm" onClick={() => setSelected(null)}>
              关闭
            </Button>
          }
        >
          <div className="case-detail">
            <div className="case-detail-meta">
              <Badge tone={caseStatusTone(selected.status)} size="sm">
                {caseStatusZh[selected.status]}
              </Badge>
              {selected.reviewer ? <span>审核人：{selected.reviewer}</span> : null}
              {selected.tags.map((tag) => (
                <Badge key={tag} tone="neutral" size="sm">
                  {tag}
                </Badge>
              ))}
            </div>
            {selected.preconditions ? (
              <div className="case-detail-block">
                <div className="case-detail-label">前置条件</div>
                <p>{selected.preconditions}</p>
              </div>
            ) : null}
            <div className="case-detail-block">
              <div className="case-detail-label">执行步骤</div>
              <ol className="case-steps">
                {selected.steps.map((step) => (
                  <li key={step.step_number}>
                    <div className="case-step-action">{step.action}</div>
                    <div className="case-step-expected">预期：{step.expected_result}</div>
                  </li>
                ))}
              </ol>
            </div>
            {selected.review_comment ? (
              <div className="case-detail-block">
                <div className="case-detail-label">审核意见</div>
                <p>{selected.review_comment}</p>
              </div>
            ) : null}
          </div>
        </Panel>
      ) : null}

      <Panel flush title="测试用例" subtitle={`${cases.length} 条`}>
        {casesQuery.isLoading ? (
          <LoadingBlock label="加载用例…" />
        ) : casesQuery.error ? (
          <div className="testing-pad">
            <Alert tone="critical" title="加载失败">
              {casesQuery.error instanceof Error ? casesQuery.error.message : '请重试'}
            </Alert>
          </div>
        ) : cases.length === 0 ? (
          <EmptyState
            icon={<Icon name="check" size={20} />}
            title="还没有测试用例"
            hint="用例至少包含一个结构化步骤，提交审核后才能执行。"
            action={
              <Button size="sm" variant="primary" onClick={() => setCreating(true)}>
                新建用例
              </Button>
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 90 }}>编号</th>
                  <th>用例</th>
                  <th style={{ width: 90 }}>类型</th>
                  <th style={{ width: 64 }}>优先级</th>
                  <th style={{ width: 96 }}>状态</th>
                  <th style={{ width: 110 }}>更新时间</th>
                  <th style={{ width: 230 }}>操作</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((item) => (
                  <tr key={item.id} className="row-clickable" onClick={() => setSelected(item)}>
                    <td className="col-mono">{item.case_no}</td>
                    <td>
                      <div className="testing-cell-title">{item.title}</div>
                      {item.source === 'agent' ? (
                        <div className="testing-cell-sub">由 Agent 生成</div>
                      ) : null}
                    </td>
                    <td>{caseTypeZh[item.case_type]}</td>
                    <td className="col-mono">{priorityZh[item.priority]}</td>
                    <td>
                      <Badge tone={caseStatusTone(item.status)} size="sm">
                        {caseStatusZh[item.status]}
                      </Badge>
                    </td>
                    <td className="col-mono" style={{ color: 'var(--muted)' }}>
                      {timeAgo(item.updated_at)}
                    </td>
                    <td className="col-actions" onClick={(event) => event.stopPropagation()}>
                      <div className="testing-actions">
                        {item.status === 'draft' || item.status === 'rejected' ? (
                          <Button
                            size="sm"
                            onClick={() => submitReview.mutate(item.id)}
                            loading={submitReview.isPending}
                          >
                            提交审核
                          </Button>
                        ) : null}
                        {item.status === 'pending_review' ? (
                          <>
                            <Button
                              size="sm"
                              variant="success"
                              onClick={() => {
                                setReviewing({ case: item, action: 'approve' })
                                setComment('')
                                setReviewer('')
                              }}
                            >
                              批准
                            </Button>
                            <Button
                              size="sm"
                              variant="danger-ghost"
                              onClick={() => {
                                setReviewing({ case: item, action: 'reject' })
                                setComment('')
                                setReviewer('')
                              }}
                            >
                              驳回
                            </Button>
                          </>
                        ) : null}
                        {item.status === 'approved' ? (
                          <Button
                            size="sm"
                            onClick={() => duplicate.mutate(item.id)}
                            loading={duplicate.isPending}
                          >
                            复制
                          </Button>
                        ) : null}
                        {item.status !== 'archived' ? (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => archive.mutate(item.id)}
                            loading={archive.isPending}
                          >
                            归档
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <AgentPlanPanel taskId={taskId as string} onCasesChanged={invalidate} />
      <ExecutionPanel taskId={taskId as string} cases={cases} onChanged={invalidate} />
      <ReportPanel taskId={taskId as string} />
      <RegressionPanel taskId={taskId as string} cases={cases} />
    </>
  )
}
