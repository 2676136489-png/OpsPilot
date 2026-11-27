import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Panel } from '../../ui/Panel'
import { Button } from '../../ui/Button'
import { Badge } from '../../ui/Badge'
import { EmptyState, LoadingBlock } from '../../ui/Feedback'
import { Icon } from '../../ui/Icon'
import { useToast } from '../../ui/Toast'
import {
  useRegressionComparisons,
  useRegressionSuites,
  useTestExecutions,
} from '../../lib/queries'
import { api } from '../../api/client'
import { timeAgo } from '../../lib/format'
import {
  executionModeZh,
  executionStatusZh,
  resultStatusZh,
} from '../../lib/testing'
import type { BadgeTone } from '../../ui/Badge'
import type { RegressionChange, TestCase } from '../../types'

const CHANGE_LABEL: Record<RegressionChange['change'], string> = {
  regressed: '回归失败',
  fixed: '已修复',
  changed: '状态变化',
  unchanged: '未变化',
  new_case: '新增用例',
  missing: '结果缺失',
}

function changeTone(change: RegressionChange['change']): BadgeTone {
  if (change === 'regressed') return 'critical'
  if (change === 'fixed') return 'success'
  if (change === 'changed') return 'warning'
  if (change === 'new_case') return 'info'
  return 'neutral'
}

/**
 * 回归测试：从已批准用例建集、复用受控 pytest 执行、对比两次真实结果。
 * 对比变化完全由结果状态计算，模型不参与。
 */
export function RegressionPanel({
  taskId,
  cases,
}: {
  taskId: string
  cases: TestCase[]
}) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const suitesQuery = useRegressionSuites({ task_id: taskId })
  const executionsQuery = useTestExecutions(taskId)
  const suites = suitesQuery.data?.items ?? []
  const executions = (executionsQuery.data?.items ?? []).filter(
    (item) => item.status !== 'running' && item.status !== 'pending',
  )
  const approved = cases.filter((item) => item.status === 'approved')

  const [name, setName] = useState('')
  const [selectedCaseIds, setSelectedCaseIds] = useState<string[]>([])
  const [selectedSuiteId, setSelectedSuiteId] = useState('')
  const [baseId, setBaseId] = useState('')
  const [targetId, setTargetId] = useState('')
  const comparisonsQuery = useRegressionComparisons(selectedSuiteId || undefined)
  const selectedSuite = suites.find((item) => item.id === selectedSuiteId)

  useEffect(() => {
    if (!selectedSuiteId && suites.length > 0) setSelectedSuiteId(suites[0].id)
  }, [selectedSuiteId, suites])

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['testing'] })

  const createSuite = useMutation({
    mutationFn: () =>
      api.testing.createRegressionSuite({
        task_id: taskId,
        name: name.trim(),
        case_ids: selectedCaseIds,
      }),
    onSuccess: (suite) => {
      toast.success('回归测试集已创建', suite.name)
      setName('')
      setSelectedCaseIds([])
      setSelectedSuiteId(suite.id)
      invalidate()
    },
    onError: (error) =>
      toast.error('创建失败', error instanceof Error ? error.message : String(error)),
  })

  const runSuite = useMutation({
    mutationFn: () => api.testing.runRegressionSuite(selectedSuiteId),
    onSuccess: (execution) => {
      toast.success('回归执行完成', executionStatusZh[execution.status])
      invalidate()
    },
    onError: (error) =>
      toast.error('执行失败', error instanceof Error ? error.message : String(error)),
  })

  const compare = useMutation({
    mutationFn: () =>
      api.testing.compareExecutions({
        suite_id: selectedSuiteId || null,
        base_execution_id: baseId,
        target_execution_id: targetId,
      }),
    onSuccess: (comparison) => {
      toast.success('对比完成', `${comparison.changes.length} 条用例`)
      invalidate()
    },
    onError: (error) =>
      toast.error('对比失败', error instanceof Error ? error.message : String(error)),
  })

  const toggleCase = (caseId: string) =>
    setSelectedCaseIds((prev) =>
      prev.includes(caseId) ? prev.filter((id) => id !== caseId) : [...prev, caseId],
    )

  return (
    <Panel
      title="回归测试"
      subtitle="历史已批准用例 → 复用 pytest → 对比真实结果"
      actions={
        <Button
          size="sm"
          icon={<Icon name="refresh" size={13} />}
          onClick={() => {
            suitesQuery.refetch()
            executionsQuery.refetch()
            comparisonsQuery.refetch()
          }}
        >
          刷新
        </Button>
      }
    >
      <div className="testing-stack">
        <div className="testing-stack">
          <div className="case-detail-label">创建回归测试集</div>
          <div className="form-grid">
            <label className="field">
              <span className="field-label">名称</span>
              <input
                className="field-input"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="例如：登录主流程回归"
                maxLength={200}
              />
            </label>
          </div>
          {approved.length === 0 ? (
            <div className="testing-hint">没有已批准用例，无法创建回归集。</div>
          ) : (
            <div className="execution-case-list">
              {approved.map((item) => (
                <label className="execution-case-row" key={item.id}>
                  <input
                    type="checkbox"
                    checked={selectedCaseIds.includes(item.id)}
                    onChange={() => toggleCase(item.id)}
                  />
                  <span className="mono">{item.case_no}</span>
                  <span className="testing-cell-title">{item.title}</span>
                  <span className="testing-hint">
                    {item.automation_ref ? '已绑定自动化' : '未绑定自动化'}
                  </span>
                </label>
              ))}
            </div>
          )}
          <div className="testing-inline-actions">
            <span className="testing-hint">已选 {selectedCaseIds.length} 条</span>
            <Button
              variant="primary"
              loading={createSuite.isPending}
              disabled={!name.trim() || selectedCaseIds.length === 0}
              onClick={() => createSuite.mutate()}
            >
              创建回归集
            </Button>
          </div>
        </div>

        <div className="testing-divider" />

        <div className="case-detail-label">回归测试集</div>
        {suitesQuery.isLoading ? (
          <LoadingBlock label="加载回归集…" />
        ) : suites.length === 0 ? (
          <EmptyState compact title="还没有回归测试集" hint="从上方选择已批准用例创建。" />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>名称</th>
                  <th style={{ width: 90 }}>用例数</th>
                  <th style={{ width: 120 }}>创建时间</th>
                  <th style={{ width: 60 }} />
                </tr>
              </thead>
              <tbody>
                {suites.map((suite) => (
                  <tr
                    key={suite.id}
                    className="row-clickable"
                    onClick={() => setSelectedSuiteId(suite.id)}
                  >
                    <td>{suite.name}</td>
                    <td className="col-mono">{suite.case_ids.length}</td>
                    <td className="col-mono" style={{ color: 'var(--muted)' }}>
                      {timeAgo(suite.created_at)}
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

        {selectedSuite ? (
          <div className="testing-inline-actions">
            <span className="testing-hint">当前：{selectedSuite.name}</span>
            <Button
              variant="primary"
              loading={runSuite.isPending}
              onClick={() => runSuite.mutate()}
            >
              运行回归
            </Button>
          </div>
        ) : null}

        <div className="testing-divider" />

        <div className="case-detail-label">对比两次执行</div>
        <div className="form-grid form-grid-3">
          <label className="field">
            <span className="field-label">基准执行</span>
            <select
              className="field-select"
              value={baseId}
              onChange={(event) => setBaseId(event.target.value)}
            >
              <option value="">选择执行</option>
              {executions.map((execution) => (
                <option key={execution.id} value={execution.id}>
                  {executionModeZh[execution.mode]} · {execution.id.slice(0, 8)} ·{' '}
                  {executionStatusZh[execution.status]}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field-label">目标执行</span>
            <select
              className="field-select"
              value={targetId}
              onChange={(event) => setTargetId(event.target.value)}
            >
              <option value="">选择执行</option>
              {executions.map((execution) => (
                <option key={execution.id} value={execution.id}>
                  {executionModeZh[execution.mode]} · {execution.id.slice(0, 8)} ·{' '}
                  {executionStatusZh[execution.status]}
                </option>
              ))}
            </select>
          </label>
          <div className="testing-inline-actions" style={{ alignItems: 'flex-end' }}>
            <Button
              loading={compare.isPending}
              disabled={!baseId || !targetId || baseId === targetId}
              onClick={() => compare.mutate()}
            >
              开始对比
            </Button>
          </div>
        </div>

        {(comparisonsQuery.data ?? []).slice(0, 1).map((comparison) => (
          <div className="testing-stack" key={comparison.id}>
            <div className="testing-inline-actions">
              <Badge tone="neutral">
                回归失败 {comparison.summary?.regressed ?? 0}
              </Badge>
              <Badge tone="success">已修复 {comparison.summary?.fixed ?? 0}</Badge>
              <Badge tone="warning">变化 {comparison.summary?.changed ?? 0}</Badge>
              <Badge tone="neutral">未变化 {comparison.summary?.unchanged ?? 0}</Badge>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 90 }}>用例</th>
                    <th>标题</th>
                    <th style={{ width: 90 }}>基准</th>
                    <th style={{ width: 90 }}>目标</th>
                    <th style={{ width: 100 }}>变化</th>
                  </tr>
                </thead>
                <tbody>
                  {comparison.changes.map((change) => (
                    <tr key={`${change.case_id ?? change.case_no}`}>
                      <td className="col-mono">{change.case_no}</td>
                      <td>{change.title}</td>
                      <td>{change.base_status ? resultStatusZh[change.base_status as keyof typeof resultStatusZh] : '—'}</td>
                      <td>{change.target_status ? resultStatusZh[change.target_status as keyof typeof resultStatusZh] : '—'}</td>
                      <td>
                        <Badge tone={changeTone(change.change)} size="sm">
                          {CHANGE_LABEL[change.change]}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ))}
      </div>
    </Panel>
  )
}

