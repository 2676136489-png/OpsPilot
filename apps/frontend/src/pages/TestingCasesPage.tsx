import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PageHeader, Panel } from '../ui/Panel'
import { Badge } from '../ui/Badge'
import { Button } from '../ui/Button'
import { Alert, EmptyState, LoadingBlock } from '../ui/Feedback'
import { Icon } from '../ui/Icon'
import { useTestCases, useTestTasks } from '../lib/queries'
import { timeAgo } from '../lib/format'
import {
  caseStatusTone,
  caseStatusZh,
  caseTypeZh,
  priorityZh,
} from '../lib/testing'
import type { CaseStatus } from '../types'

const FILTERS: Array<CaseStatus | 'all'> = [
  'all',
  'draft',
  'pending_review',
  'approved',
  'rejected',
  'archived',
]

export function TestingCasesPage() {
  const navigate = useNavigate()
  const [status, setStatus] = useState<CaseStatus | 'all'>('all')
  const casesQuery = useTestCases()
  const tasksQuery = useTestTasks()

  const taskMap = useMemo(() => {
    const map = new Map<string, { title: string; project_id: string }>()
    for (const task of tasksQuery.data?.items ?? []) {
      map.set(task.id, { title: task.title, project_id: task.project_id })
    }
    return map
  }, [tasksQuery.data])

  const cases = useMemo(() => {
    const items = casesQuery.data?.items ?? []
    return status === 'all' ? items : items.filter((item) => item.status === status)
  }, [casesQuery.data, status])

  return (
    <>
      <PageHeader
        title="测试用例"
        description="全部用例及其审核状态。创建与审核在所属任务页面完成。"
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
        title="用例列表"
        subtitle={`${cases.length} 条`}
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
                  {item === 'all' ? '全部' : caseStatusZh[item]}
                </button>
              ))}
            </div>
          </div>
        }
      >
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
            title="没有匹配的测试用例"
            hint="进入任务后可以创建并审核用例。"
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
                  <th style={{ width: 90 }}>编号</th>
                  <th>用例</th>
                  <th style={{ width: 170 }}>任务</th>
                  <th style={{ width: 90 }}>类型</th>
                  <th style={{ width: 64 }}>优先级</th>
                  <th style={{ width: 96 }}>状态</th>
                  <th style={{ width: 110 }}>更新时间</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((item) => {
                  const task = taskMap.get(item.task_id)
                  return (
                    <tr
                      key={item.id}
                      className="row-clickable"
                      onClick={() =>
                        navigate(
                          `/testing/projects/${item.project_id}/tasks/${item.task_id}`,
                        )
                      }
                    >
                      <td className="col-mono">{item.case_no}</td>
                      <td>
                        <div className="testing-cell-title">{item.title}</div>
                        {item.tags.length > 0 ? (
                          <div className="testing-cell-sub">{item.tags.join(' · ')}</div>
                        ) : null}
                      </td>
                      <td>{task?.title ?? '—'}</td>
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
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  )
}
