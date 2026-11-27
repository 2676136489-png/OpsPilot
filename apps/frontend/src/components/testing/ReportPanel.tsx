import { useMemo, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Panel } from '../../ui/Panel'
import { Button } from '../../ui/Button'
import { Badge } from '../../ui/Badge'
import { Alert, EmptyState, LoadingBlock } from '../../ui/Feedback'
import { Icon } from '../../ui/Icon'
import { useToast } from '../../ui/Toast'
import { useTestExecutions, useTestReports } from '../../lib/queries'
import { api } from '../../api/client'
import { timeAgo } from '../../lib/format'
import {
  executionModeZh,
  reportStatusTone,
  reportStatusZh,
} from '../../lib/testing'
import type { TestReport } from '../../types'

/**
 * 报告面板：统计来自后端程序计算，正文里的模型叙述只作为草稿。
 * 用户必须审核后才能把报告标记为批准或归档。
 */
export function ReportPanel({ taskId }: { taskId: string }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const reportsQuery = useTestReports(taskId)
  const executionsQuery = useTestExecutions(taskId)
  const reports = reportsQuery.data?.items ?? []
  const executions = (executionsQuery.data?.items ?? []).filter(
    (item) => item.status === 'passed' || item.status === 'failed' || item.status === 'error',
  )

  const [executionId, setExecutionId] = useState('')
  const [selected, setSelected] = useState<TestReport | null>(null)
  const [reviewing, setReviewing] = useState<'approve' | 'reject' | null>(null)
  const [reviewer, setReviewer] = useState('')
  const [comment, setComment] = useState('')

  const selectedExecution = useMemo(
    () => executions.find((item) => item.id === (executionId || executions[0]?.id)),
    [executions, executionId],
  )

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['testing'] })

  const generate = useMutation({
    mutationFn: () =>
      api.testing.generateReport(taskId, selectedExecution?.id as string),
    onSuccess: (report) => {
      toast.success('测试报告草稿已生成')
      setSelected(report)
      invalidate()
    },
    onError: (error) =>
      toast.error('生成报告失败', error instanceof Error ? error.message : String(error)),
  })

  const decide = useMutation({
    mutationFn: () => {
      if (!selected || !reviewing) throw new Error('没有待审核报告')
      return reviewing === 'approve'
        ? api.testing.approveReport(
            selected.id,
            reviewer.trim() || undefined,
            comment.trim() || undefined,
          )
        : api.testing.rejectReport(selected.id, comment.trim(), reviewer.trim() || undefined)
    },
    onSuccess: (report) => {
      toast.success(report.status === 'approved' ? '报告已批准' : '报告已驳回')
      setSelected(report)
      setReviewing(null)
      setComment('')
      setReviewer('')
      invalidate()
    },
    onError: (error) =>
      toast.error('审核失败', error instanceof Error ? error.message : String(error)),
  })

  const archive = useMutation({
    mutationFn: (reportId: string) => api.testing.archiveReport(reportId),
    onSuccess: (report) => {
      toast.success('报告已归档')
      setSelected(report)
      invalidate()
    },
    onError: (error) =>
      toast.error('归档失败', error instanceof Error ? error.message : String(error)),
  })

  return (
    <Panel
      title="测试报告"
      subtitle="统计由程序计算，模型只生成文字草稿"
      actions={
        <div className="testing-inline-actions">
          <select
            className="field-select field-select-inline"
            value={executionId || executions[0]?.id || ''}
            onChange={(event) => setExecutionId(event.target.value)}
          >
            {executions.length === 0 ? <option value="">暂无可用执行</option> : null}
            {executions.map((execution) => (
              <option key={execution.id} value={execution.id}>
                {executionModeZh[execution.mode]} · {execution.id.slice(0, 8)}
              </option>
            ))}
          </select>
          <Button
            variant="primary"
            icon={<Icon name="book" size={14} />}
            loading={generate.isPending}
            disabled={!selectedExecution}
            onClick={() => generate.mutate()}
          >
            生成报告
          </Button>
        </div>
      }
    >
      <div className="testing-stack">
        {generate.error ? (
          <Alert tone="critical" title="生成失败">
            {generate.error instanceof Error ? generate.error.message : String(generate.error)}
          </Alert>
        ) : null}

        {reportsQuery.isLoading ? (
          <LoadingBlock label="加载报告…" />
        ) : reports.length === 0 ? (
          <EmptyState
            compact
            title="还没有测试报告"
            hint="选择一次完成的执行，生成包含真实统计的报告草稿。"
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>报告</th>
                  <th style={{ width: 100 }}>状态</th>
                  <th style={{ width: 90 }}>通过率</th>
                  <th style={{ width: 120 }}>生成时间</th>
                  <th style={{ width: 60 }} />
                </tr>
              </thead>
              <tbody>
                {reports.map((report) => (
                  <tr
                    key={report.id}
                    className="row-clickable"
                    onClick={() => setSelected(report)}
                  >
                    <td>{report.title}</td>
                    <td>
                      <Badge tone={reportStatusTone(report.status)} size="sm">
                        {reportStatusZh[report.status]}
                      </Badge>
                    </td>
                    <td className="col-mono">
                      {report.stats ? `${(report.stats.pass_rate * 100).toFixed(1)}%` : '—'}
                    </td>
                    <td className="col-mono" style={{ color: 'var(--muted)' }}>
                      {timeAgo(report.created_at)}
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

        {selected ? (
          <div className="testing-stack">
            <div className="testing-inline-actions">
              <div className="testing-cell-title">{selected.title}</div>
              <Badge tone={reportStatusTone(selected.status)}>
                {reportStatusZh[selected.status]}
              </Badge>
              {selected.stats ? (
                <span className="testing-hint">
                  总 {selected.stats.total} · 通过 {selected.stats.passed} · 失败{' '}
                  {selected.stats.failed} · 错误 {selected.stats.error}
                </span>
              ) : null}
              <Button size="sm" onClick={() => setSelected(null)}>
                收起
              </Button>
            </div>

            {selected.review_comment ? (
              <Alert tone={selected.status === 'rejected' ? 'warning' : 'info'} title="审核意见">
                {selected.review_comment}
              </Alert>
            ) : null}

            {reviewing ? (
              <form
                className="testing-form"
                onSubmit={(event) => {
                  event.preventDefault()
                  if (reviewing === 'reject' && !comment.trim()) {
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
                      maxLength={128}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">
                      审核意见{reviewing === 'reject' ? '（必填）' : '（可选）'}
                    </span>
                    <input
                      className="field-input"
                      value={comment}
                      onChange={(event) => setComment(event.target.value)}
                      maxLength={2000}
                    />
                  </label>
                </div>
                <div className="form-actions">
                  <Button
                    type="submit"
                    variant={reviewing === 'approve' ? 'success' : 'danger'}
                    loading={decide.isPending}
                  >
                    {reviewing === 'approve' ? '确认批准' : '确认驳回'}
                  </Button>
                  <Button onClick={() => setReviewing(null)}>取消</Button>
                </div>
              </form>
            ) : (
              <div className="testing-inline-actions">
                {selected.status === 'draft' ? (
                  <>
                    <Button
                      variant="success"
                      onClick={() => {
                        setReviewing('approve')
                        setComment('')
                        setReviewer('')
                      }}
                    >
                      批准报告
                    </Button>
                    <Button
                      variant="danger-ghost"
                      onClick={() => {
                        setReviewing('reject')
                        setComment('')
                        setReviewer('')
                      }}
                    >
                      驳回报告
                    </Button>
                  </>
                ) : null}
                {selected.status !== 'archived' ? (
                  <Button
                    variant="ghost"
                    loading={archive.isPending}
                    onClick={() => archive.mutate(selected.id)}
                  >
                    归档
                  </Button>
                ) : null}
                <a
                  className="btn btn-default btn-sm"
                  href={api.testing.reportExportUrl(selected.id)}
                  target="_blank"
                  rel="noreferrer"
                >
                  导出 Markdown
                </a>
              </div>
            )}

            <pre className="report-md">{selected.content_md || '报告正文为空'}</pre>
          </div>
        ) : null}
      </div>
    </Panel>
  )
}

