import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PageHeader, Panel } from '../ui/Panel'
import { Button } from '../ui/Button'
import { Badge } from '../ui/Badge'
import { Alert, EmptyState, LoadingBlock } from '../ui/Feedback'
import { Icon } from '../ui/Icon'
import { useToast } from '../ui/Toast'
import { useTestProject, useTestTasks, useTestTemplates } from '../lib/queries'
import { api } from '../api/client'
import { timeAgo } from '../lib/format'
import {
  priorityZh,
  projectStatusZh,
  projectTypeZh,
  taskStatusTone,
  taskStatusZh,
  taskTypeZh,
} from '../lib/testing'
import type { Priority, TaskType } from '../types'

export function TestingProjectPage() {
  const { projectId } = useParams<{ projectId: string }>()
  const navigate = useNavigate()
  const toast = useToast()
  const queryClient = useQueryClient()

  const projectQuery = useTestProject(projectId)
  const tasksQuery = useTestTasks(projectId ? { project_id: projectId } : undefined)
  const templatesQuery = useTestTemplates(
    projectQuery.data?.project_type === 'game' ? 'game' : undefined,
  )

  const [creating, setCreating] = useState(false)
  const [title, setTitle] = useState('')
  const [requirement, setRequirement] = useState('')
  const [taskType, setTaskType] = useState<TaskType>('functional')
  const [priority, setPriority] = useState<Priority>('P2')
  const [owner, setOwner] = useState('')

  const createTask = useMutation({
    mutationFn: () =>
      api.testing.createTask({
        project_id: projectId as string,
        title: title.trim(),
        requirement_text: requirement.trim() || null,
        task_type: taskType,
        priority,
        owner: owner.trim() || null,
      }),
    onSuccess: (task) => {
      toast.success('测试任务已创建', task.title)
      setTitle('')
      setRequirement('')
      setTaskType('functional')
      setPriority('P2')
      setOwner('')
      setCreating(false)
      queryClient.invalidateQueries({ queryKey: ['testing'] })
    },
    onError: (error) => {
      toast.error('创建失败', error instanceof Error ? error.message : String(error))
    },
  })

  const project = projectQuery.data
  const tasks = tasksQuery.data?.items ?? []

  const applyTemplate = useMutation({
    mutationFn: (templateKey: string) =>
      api.testing.applyTemplate(projectId as string, templateKey),
    onSuccess: (result) => {
      toast.success('模板已应用', `任务「${result.task.title}」与 ${result.case_count} 条草稿用例`)
      queryClient.invalidateQueries({ queryKey: ['testing'] })
    },
    onError: (error) =>
      toast.error('应用模板失败', error instanceof Error ? error.message : String(error)),
  })

  if (projectQuery.isLoading) return <LoadingBlock label="加载项目…" />
  if (projectQuery.error || !project) {
    return (
      <Alert
        tone="critical"
        title="项目不存在或加载失败"
        action={
          <Button size="sm" onClick={() => projectQuery.refetch()}>
            重试
          </Button>
        }
      >
        {projectQuery.error instanceof Error ? projectQuery.error.message : '请返回项目列表'}
      </Alert>
    )
  }

  return (
    <>
      <div className="testing-breadcrumb">
        <Link to="/testing/projects">测试项目</Link>
        <span>/</span>
        <span>{project.name}</span>
      </div>

      <PageHeader
        title={project.name}
        description={project.description || '该项目下暂无说明。'}
        actions={
          <>
            <Badge tone={project.status === 'active' ? 'success' : 'neutral'}>
              {projectStatusZh[project.status]}
            </Badge>
            <Badge tone="info">{projectTypeZh[project.project_type]}</Badge>
            <Button
              variant={creating ? 'default' : 'primary'}
              icon={<Icon name={creating ? 'x' : 'plus'} size={14} />}
              onClick={() => setCreating((value) => !value)}
            >
              {creating ? '取消' : '新建任务'}
            </Button>
          </>
        }
      />

      {creating ? (
        <Panel title="新建测试任务">
          <form
            className="testing-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (!title.trim()) return
              createTask.mutate()
            }}
          >
            <div className="form-grid form-grid-3">
              <label className="field field-span-2">
                <span className="field-label">任务标题</span>
                <input
                  className="field-input"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder="例如：登录功能需求验证"
                  maxLength={300}
                  autoFocus
                />
              </label>
              <label className="field">
                <span className="field-label">任务类型</span>
                <select
                  className="field-select"
                  value={taskType}
                  onChange={(event) => setTaskType(event.target.value as TaskType)}
                >
                  <option value="functional">功能测试</option>
                  <option value="regression">回归测试</option>
                  <option value="performance">性能测试</option>
                  <option value="compatibility">兼容性</option>
                  <option value="security">安全测试</option>
                  <option value="game">游戏功能</option>
                  <option value="llm">大模型应用</option>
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
              <label className="field">
                <span className="field-label">负责人（可选）</span>
                <input
                  className="field-input"
                  value={owner}
                  onChange={(event) => setOwner(event.target.value)}
                  placeholder="姓名或账号"
                  maxLength={128}
                />
              </label>
            </div>
            <label className="field">
              <span className="field-label">需求 / 功能描述</span>
              <textarea
                className="field-textarea"
                value={requirement}
                onChange={(event) => setRequirement(event.target.value)}
                placeholder="粘贴需求、玩法说明或缺陷描述。阶段 2 的 Agent 会基于这段内容生成分析与用例。"
                rows={5}
                maxLength={20000}
              />
            </label>
            <div className="form-actions">
              <Button type="submit" variant="primary" loading={createTask.isPending}>
                创建任务
              </Button>
              <Button onClick={() => setCreating(false)}>取消</Button>
            </div>
          </form>
        </Panel>
      ) : null}

      <Panel flush title="任务列表" subtitle={`${tasks.length} 个任务`}>
        {tasksQuery.isLoading ? (
          <LoadingBlock label="加载任务…" />
        ) : tasksQuery.error ? (
          <div className="testing-pad">
            <Alert tone="critical" title="加载失败">
              {tasksQuery.error instanceof Error ? tasksQuery.error.message : '请重试'}
            </Alert>
          </div>
        ) : tasks.length === 0 ? (
          <EmptyState
            icon={<Icon name="flask" size={20} />}
            title="还没有测试任务"
            hint="创建任务后，在任务下编写并审核测试用例。"
            action={
              <Button size="sm" variant="primary" onClick={() => setCreating(true)}>
                新建任务
              </Button>
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>任务</th>
                  <th style={{ width: 110 }}>类型</th>
                  <th style={{ width: 70 }}>优先级</th>
                  <th style={{ width: 100 }}>状态</th>
                  <th style={{ width: 110 }}>创建时间</th>
                  <th style={{ width: 60 }} />
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => (
                  <tr
                    key={task.id}
                    className="row-clickable"
                    onClick={() =>
                      navigate(`/testing/projects/${project.id}/tasks/${task.id}`)
                    }
                  >
                    <td>
                      <div className="testing-cell-title">{task.title}</div>
                      {task.owner ? (
                        <div className="testing-cell-sub">负责人：{task.owner}</div>
                      ) : null}
                    </td>
                    <td>{taskTypeZh[task.task_type]}</td>
                    <td className="col-mono">{priorityZh[task.priority]}</td>
                    <td>
                      <Badge tone={taskStatusTone(task.status)} size="sm">
                        {taskStatusZh[task.status]}
                      </Badge>
                    </td>
                    <td className="col-mono" style={{ color: 'var(--muted)' }}>
                      {timeAgo(task.created_at)}
                    </td>
                    <td className="col-actions">
                      <Icon name="chevron-right" size={14} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {project.project_type === 'game' && (templatesQuery.data?.length ?? 0) > 0 ? (
        <Panel
          title="游戏测试模板"
          subtitle="应用后生成一个任务与若干草稿用例，仍需审核"
        >
          <div className="template-grid">
            {(templatesQuery.data ?? []).map((template) => (
              <div className="template-card" key={template.key}>
                <div className="testing-inline-actions">
                  <span className="testing-cell-title">{template.name}</span>
                  <Badge tone="neutral" size="sm">
                    {template.cases.length} 条
                  </Badge>
                </div>
                <p className="testing-hint">{template.description}</p>
                <Button
                  size="sm"
                  loading={applyTemplate.isPending}
                  onClick={() => applyTemplate.mutate(template.key)}
                >
                  应用模板
                </Button>
              </div>
            ))}
          </div>
        </Panel>
      ) : null}
    </>
  )
}
