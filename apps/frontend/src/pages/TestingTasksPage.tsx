import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PageHeader, Panel } from '../ui/Panel'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'
import { Alert, EmptyState, LoadingBlock } from '../ui/Feedback'
import { Icon } from '../ui/Icon'
import { useTestProjects, useTestTasks } from '../lib/queries'
import { timeAgo } from '../lib/format'
import {
  priorityZh,
  taskStatusTone,
  taskStatusZh,
  taskTypeZh,
} from '../lib/testing'
import type { TaskStatus } from '../types'

const FILTERS: Array<TaskStatus | 'all'> = [
  'all',
  'draft',
  'ready',
  'in_progress',
  'completed',
  'archived',
]

export function TestingTasksPage() {
  const navigate = useNavigate()
  const [status, setStatus] = useState<TaskStatus | 'all'>('all')
  const tasksQuery = useTestTasks()
  const projectsQuery = useTestProjects()

  const projectNames = useMemo(() => {
    const map = new Map<string, string>()
    for (const project of projectsQuery.data?.items ?? []) {
      map.set(project.id, project.name)
    }
    return map
  }, [projectsQuery.data])

  const tasks = useMemo(() => {
    const items = tasksQuery.data?.items ?? []
    return status === 'all' ? items : items.filter((task) => task.status === status)
  }, [tasksQuery.data, status])

  return (
    <>
      <PageHeader
        title="测试任务"
        description="全部测试任务。新建任务需要先进入所属项目。"
        actions={
          <Button
            icon={<Icon name="arrow-right" size={14} />}
            onClick={() => navigate('/testing/projects')}
          >
            前往项目
          </Button>
        }
      />

      <Panel
        flush
        title="任务列表"
        subtitle={`${tasks.length} 个任务`}
        actions={
          <div className="filter-row">
            <div className="filter-group">
              <span className="filter-group-label">状态</span>
              {FILTERS.map((item) => (
                <button
                  key={item}
                  className={`filter-chip${status === item ? ' active' : ''}`}
                  onClick={() => setStatus(item)}
                >
                  {item === 'all' ? '全部' : taskStatusZh[item]}
                </button>
              ))}
            </div>
          </div>
        }
      >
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
            title="没有匹配的测试任务"
            hint="进入测试项目后可以创建任务。"
            action={
              <Button
                size="sm"
                variant="primary"
                onClick={() => navigate('/testing/projects')}
              >
                前往项目
              </Button>
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>任务</th>
                  <th style={{ width: 160 }}>项目</th>
                  <th style={{ width: 100 }}>类型</th>
                  <th style={{ width: 70 }}>优先级</th>
                  <th style={{ width: 100 }}>状态</th>
                  <th style={{ width: 110 }}>创建时间</th>
                  <th style={{ width: 50 }} />
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => (
                  <tr
                    key={task.id}
                    className="row-clickable"
                    onClick={() =>
                      navigate(`/testing/projects/${task.project_id}/tasks/${task.id}`)
                    }
                  >
                    <td>
                      <div className="testing-cell-title">{task.title}</div>
                      {task.owner ? (
                        <div className="testing-cell-sub">负责人：{task.owner}</div>
                      ) : null}
                    </td>
                    <td>{projectNames.get(task.project_id) ?? '—'}</td>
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
    </>
  )
}
