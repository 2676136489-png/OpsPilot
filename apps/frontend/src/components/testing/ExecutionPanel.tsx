import { useMemo, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Panel } from '../../ui/Panel'
import { Button } from '../../ui/Button'
import { Badge } from '../../ui/Badge'
import { EmptyState, LoadingBlock } from '../../ui/Feedback'
import { Icon } from '../../ui/Icon'
import { useToast } from '../../ui/Toast'
import {
  useExecutionAnalysis,
  useTestExecutionResults,
  useTestExecutions,
} from '../../lib/queries'
import { api } from '../../api/client'
import { timeAgo } from '../../lib/format'
import {
  executionModeZh,
  executionStatusTone,
  executionStatusZh,
  resultStatusTone,
  resultStatusZh,
} from '../../lib/testing'
import type { ExecutionMode, ResultStatus, TestCase, TestExecution } from '../../types'

const RESULT_OPTIONS: ResultStatus[] = ['passed', 'failed', 'error', 'skipped', 'blocked']

export function ExecutionPanel({
  taskId,
  cases,
  onChanged,
}: {
  taskId: string
  cases: TestCase[]
  onChanged?: () => void
}) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const executionsQuery = useTestExecutions(taskId)
  const executions = executionsQuery.data?.items ?? []
  const approved = useMemo(() => cases.filter((item) => item.status === 'approved'), [cases])

  const [mode, setMode] = useState<ExecutionMode>('manual')
  const [selectedIds, setSelectedIds] = useState<string[]>([])
  const [manualStatus, setManualStatus] = useState<Record<string, ResultStatus>>({})
  const [actual, setActual] = useState<Record<string, string>>({})
  const [bindings, setBindings] = useState<Record<string, string>>({})
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | undefined>()
  const [selectedExecution, setSelectedExecution] = useState<TestExecution | undefined>()

  const resultsQuery = useTestExecutionResults(selectedExecutionId)
  const analysisQuery = useExecutionAnalysis(selectedExecutionId)
  const caseMap = useMemo(() => {
    const map = new Map<string, TestCase>()
    for (const item of cases) map.set(item.id, item)
    return map
  }, [cases])

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['testing'] })

  const runManual = useMutation({
    mutationFn: () =>
      api.testing.createExecution(taskId, {
        mode: 'manual',
        manual_results: selectedIds.map((caseId) => ({
          case_id: caseId,
          status: manualStatus[caseId] ?? 'passed',
          actual_result: actual[caseId]?.trim() || null,
        })),
      }),
    onSuccess: (execution) => {
      toast.success('手动执行已记录', `${execution.summary?.total ?? 0} 条结果`)
      setSelectedExecutionId(execution.id)
      setSelectedExecution(execution)
      setSelectedIds([])
      invalidate()
    },
    onError: (error) =>
      toast.error('提交失败', error instanceof Error ? error.message : String(error)),
  })

  const runPytest = useMutation({
    mutationFn: () =>
      api.testing.createExecution(taskId, {
        mode: 'pytest',
        case_ids: approved.filter((item) => item.automation_ref).map((item) => item.id),
      }),
    onSuccess: (execution) => {
      toast.success('pytest 执行完成', executionStatusZh[execution.status])
      setSelectedExecutionId(execution.id)
      setSelectedExecution(execution)
      invalidate()
    },
    onError: (error) =>
      toast.error('执行失败', error instanceof Error ? error.message : String(error)),
  })

  const runStatic = useMutation({
    mutationFn: () => api.testing.createExecution(taskId, { mode: 'static_analysis' }),
    onSuccess: (execution) => {
      toast.success('代码检测完成', executionStatusZh[execution.status])
      setSelectedExecutionId(execution.id)
      setSelectedExecution(execution)
      invalidate()
    },
    onError: (error) =>
      toast.error('检测失败', error instanceof Error ? error.message : String(error)),
  })

  const bindAutomation = useMutation({
    mutationFn: (caseId: string) => {
      const existing = approved.find((item) => item.id === caseId)?.automation_ref ?? ''
      const ref = (bindings[caseId] ?? existing).trim() || null
      return api.testing.updateCase(caseId, { automation_ref: ref })
    },
    onSuccess: () => {
      toast.success('自动化节点已绑定')
      invalidate()
      onChanged?.()
    },
    onError: (error) =>
      toast.error('绑定失败', error instanceof Error ? error.message : String(error)),
  })

  const analyze = useMutation({
    mutationFn: (executionId: string) => api.testing.analyzeExecution(executionId),
    onSuccess: () => {
      toast.success('失败分析已生成')
      invalidate()
    },
    onError: (error) =>
      toast.error('分析失败', error instanceof Error ? error.message : String(error)),
  })

  const toggle = (caseId: string) =>
    setSelectedIds((prev) =>
      prev.includes(caseId) ? prev.filter((id) => id !== caseId) : [...prev, caseId],
    )

  const analysis = analysisQuery.data
  const failedCount =
    (selectedExecution?.summary?.failed ?? 0) + (selectedExecution?.summary?.error ?? 0)

  return (
    <Panel
      title="测试执行"
      subtitle="手动记录、受控 pytest 与静态代码检测，结果均落库"
      actions={
        <div className="filter-row">
          {(['manual', 'pytest', 'static_analysis'] as ExecutionMode[]).map((item) => (
            <button
              key={item}
              className={`filter-chip${mode === item ? ' active' : ''}`}
              onClick={() => setMode(item)}
            >
              {executionModeZh[item]}
            </button>
          ))}
        </div>
      }
    >
      <div className="testing-stack">
        {mode === 'manual' ? (
          approved.length === 0 ? (
            <div className="testing-hint">没有已批准的用例，先完成用例审核再执行。</div>
          ) : (
            <>
              <div className="execution-case-list">
                {approved.map((item) => (
                  <div className="execution-case-row" key={item.id}>
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(item.id)}
                      onChange={() => toggle(item.id)}
                      aria-label={`选择 ${item.case_no}`}
                    />
                    <span className="mono">{item.case_no}</span>
                    <span className="testing-cell-title">{item.title}</span>
                    <select
                      className="field-select field-select-inline"
                      value={manualStatus[item.id] ?? 'passed'}
                      onChange={(event) =>
                        setManualStatus((prev) => ({
                          ...prev,
                          [item.id]: event.target.value as ResultStatus,
                        }))
                      }
                    >
                      {RESULT_OPTIONS.map((status) => (
                        <option key={status} value={status}>
                          {resultStatusZh[status]}
                        </option>
                      ))}
                    </select>
                    <input
                      className="field-input"
                      placeholder="实际结果（可选）"
                      value={actual[item.id] ?? ''}
                      onChange={(event) =>
                        setActual((prev) => ({ ...prev, [item.id]: event.target.value }))
                      }
                    />
                  </div>
                ))}
              </div>
              <div className="testing-inline-actions">
                <span className="testing-hint">已选 {selectedIds.length} 条</span>
                <Button
                  variant="primary"
                  loading={runManual.isPending}
                  disabled={selectedIds.length === 0}
                  onClick={() => runManual.mutate()}
                >
                  提交手动执行
                </Button>
              </div>
            </>
          )
        ) : null}

        {mode === 'pytest' ? (
          <div className="testing-stack">
            {approved.length === 0 ? (
              <div className="testing-hint">没有已批准用例。</div>
            ) : (
              <>
                <div className="testing-hint">
                  只运行 `executable_tests/` 下已绑定的测试节点，不执行用户代码。
                </div>
                <div className="execution-case-list">
                  {approved.map((item) => (
                    <div className="execution-case-row execution-case-row-wide" key={item.id}>
                      <span className="mono">{item.case_no}</span>
                      <span className="testing-cell-title">{item.title}</span>
                      <input
                        className="field-input"
                        placeholder="executable_tests/test_login.py::test_name"
                        defaultValue={item.automation_ref ?? ''}
                        onChange={(event) =>
                          setBindings((prev) => ({ ...prev, [item.id]: event.target.value }))
                        }
                      />
                      <Button
                        size="sm"
                        loading={bindAutomation.isPending}
                        onClick={() => bindAutomation.mutate(item.id)}
                      >
                        绑定
                      </Button>
                    </div>
                  ))}
                </div>
                <div className="testing-inline-actions">
                  <span className="testing-hint">
                    已绑定 {approved.filter((item) => item.automation_ref).length} 条
                  </span>
                  <Button
                    variant="primary"
                    loading={runPytest.isPending}
                    disabled={!approved.some((item) => item.automation_ref)}
                    onClick={() => runPytest.mutate()}
                  >
                    运行 pytest
                  </Button>
                </div>
              </>
            )}
          </div>
        ) : null}

        {mode === 'static_analysis' ? (
          <div className="testing-inline-actions">
            <span className="testing-hint">
              扫描后端源码的语法错误、`eval`/`exec`、`shell=True` 等危险调用。
            </span>
            <Button variant="primary" loading={runStatic.isPending} onClick={() => runStatic.mutate()}>
              运行代码检测
            </Button>
          </div>
        ) : null}

        <div className="testing-divider" />

        <div className="testing-inline-actions">
          <div className="case-detail-label">执行历史</div>
          <Badge tone="neutral">{executions.length} 次</Badge>
        </div>
        {executionsQuery.isLoading ? (
          <LoadingBlock label="加载执行记录…" />
        ) : executions.length === 0 ? (
          <EmptyState compact title="还没有执行记录" hint="完成一次手动或自动执行后会出现在这里。" />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 110 }}>方式</th>
                  <th style={{ width: 110 }}>状态</th>
                  <th style={{ width: 90 }}>总数</th>
                  <th style={{ width: 90 }}>通过</th>
                  <th style={{ width: 90 }}>失败/错误</th>
                  <th style={{ width: 120 }}>开始时间</th>
                  <th style={{ width: 70 }} />
                </tr>
              </thead>
              <tbody>
                {executions.map((execution) => (
                  <tr
                    key={execution.id}
                    className="row-clickable"
                    onClick={() => {
                      setSelectedExecutionId(execution.id)
                      setSelectedExecution(execution)
                    }}
                  >
                    <td>{executionModeZh[execution.mode]}</td>
                    <td>
                      <Badge tone={executionStatusTone(execution.status)} size="sm">
                        {executionStatusZh[execution.status]}
                      </Badge>
                    </td>
                    <td className="col-mono">{execution.summary?.total ?? '—'}</td>
                    <td className="col-mono">{execution.summary?.passed ?? '—'}</td>
                    <td className="col-mono">
                      {(execution.summary?.failed ?? 0) + (execution.summary?.error ?? 0)}
                    </td>
                    <td className="col-mono" style={{ color: 'var(--muted)' }}>
                      {timeAgo(execution.started_at)}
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

        {selectedExecution ? (
          <div className="execution-detail">
            <div className="testing-inline-actions">
              <div className="case-detail-label">执行结果</div>
              <Badge tone={executionStatusTone(selectedExecution.status)}>
                {executionStatusZh[selectedExecution.status]}
              </Badge>
              <Button
                size="sm"
                onClick={() => {
                  setSelectedExecution(undefined)
                  setSelectedExecutionId(undefined)
                }}
              >
                收起
              </Button>
            </div>
            {resultsQuery.isLoading ? (
              <LoadingBlock label="加载结果…" />
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ width: 90 }}>用例</th>
                      <th style={{ width: 90 }}>状态</th>
                      <th style={{ width: 80 }}>耗时</th>
                      <th>错误 / 日志</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(resultsQuery.data ?? []).map((result) => {
                      const testCase = result.case_id
                        ? caseMap.get(result.case_id)
                        : undefined
                      return (
                        <tr key={result.id}>
                          <td className="col-mono">{testCase?.case_no ?? '静态检查'}</td>
                          <td>
                            <Badge tone={resultStatusTone(result.status)} size="sm">
                              {resultStatusZh[result.status]}
                            </Badge>
                          </td>
                          <td className="col-mono">
                            {result.duration_ms != null ? `${result.duration_ms}ms` : '—'}
                          </td>
                          <td>
                            <div className="execution-error">
                              {result.error_message || result.actual_result || '—'}
                            </div>
                            {result.log_excerpt ? (
                              <pre className="execution-log">{result.log_excerpt.slice(0, 600)}</pre>
                            ) : null}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}

            {failedCount > 0 ? (
              <div className="testing-inline-actions">
                <Button
                  size="sm"
                  icon={<Icon name="activity" size={13} />}
                  loading={analyze.isPending}
                  onClick={() =>
                    selectedExecutionId && analyze.mutate(selectedExecutionId)
                  }
                >
                  Agent 失败分析
                </Button>
                <span className="testing-hint">
                  只针对 {failedCount} 条失败/错误结果，引用真实日志。
                </span>
              </div>
            ) : null}

            {analysis ? (
              <div className="analysis-panel">
                <div className="analysis-block">
                  <div className="case-detail-label">摘要</div>
                  <p>{analysis.summary}</p>
                </div>
                <div className="analysis-grid">
                  <div className="analysis-block">
                    <div className="case-detail-label">可能原因</div>
                    <ul>
                      {analysis.causes.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="analysis-block">
                    <div className="case-detail-label">证据</div>
                    <ul>
                      {analysis.evidence.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="analysis-block">
                    <div className="case-detail-label">排查建议</div>
                    <ul>
                      {analysis.recommendations.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="analysis-block">
                    <div className="case-detail-label">置信度</div>
                    <p>{analysis.confidence != null ? `${(analysis.confidence * 100).toFixed(0)}%` : '—'}</p>
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </Panel>
  )
}

