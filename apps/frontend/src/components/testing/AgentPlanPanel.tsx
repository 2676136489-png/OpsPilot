import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Panel } from '../../ui/Panel'
import { Button } from '../../ui/Button'
import { Badge } from '../../ui/Badge'
import { Alert } from '../../ui/Feedback'
import { Icon } from '../../ui/Icon'
import { useToast } from '../../ui/Toast'
import { useTaskAnalysis, useTestPlans } from '../../lib/queries'
import { api } from '../../api/client'
import { planStatusTone, planStatusZh } from '../../lib/testing'

/**
 * 需求分析 + 测试计划 + Agent 用例生成。
 *
 * 生成结果一律是草稿：计划需提交审核并批准后才能生成用例，用例生成后仍需
 * 逐条审核。这个面板只负责触发与展示，权限和状态由后端服务校验。
 */
export function AgentPlanPanel({
  taskId,
  onCasesChanged,
}: {
  taskId: string
  onCasesChanged?: () => void
}) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const analysisQuery = useTaskAnalysis(taskId)
  const plansQuery = useTestPlans(taskId)
  const analysis = analysisQuery.data
  const plans = plansQuery.data?.items ?? []
  const latest = plans[0]

  const [reviewing, setReviewing] = useState<'approve' | 'reject' | null>(null)
  const [reviewer, setReviewer] = useState('')
  const [comment, setComment] = useState('')
  const [caseCount, setCaseCount] = useState(8)

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['testing'] })

  const analyze = useMutation({
    mutationFn: () => api.testing.analyzeTask(taskId),
    onSuccess: () => {
      toast.success('需求分析已生成')
      invalidate()
    },
    onError: (error) =>
      toast.error('分析失败', error instanceof Error ? error.message : String(error)),
  })

  const createPlan = useMutation({
    mutationFn: () => api.testing.generatePlan(taskId),
    onSuccess: () => {
      toast.success('测试计划已生成')
      invalidate()
    },
    onError: (error) =>
      toast.error('生成计划失败', error instanceof Error ? error.message : String(error)),
  })

  const submitPlan = useMutation({
    mutationFn: (planId: string) => api.testing.submitPlanReview(planId),
    onSuccess: () => {
      toast.success('测试计划已提交审核')
      invalidate()
    },
    onError: (error) =>
      toast.error('提交失败', error instanceof Error ? error.message : String(error)),
  })

  const decidePlan = useMutation({
    mutationFn: () => {
      if (!latest || !reviewing) throw new Error('没有待审核计划')
      return reviewing === 'approve'
        ? api.testing.approvePlan(latest.id, reviewer.trim() || undefined, comment.trim() || undefined)
        : api.testing.rejectPlan(latest.id, comment.trim(), reviewer.trim() || undefined)
    },
    onSuccess: () => {
      toast.success('测试计划状态已更新')
      setReviewing(null)
      setComment('')
      setReviewer('')
      invalidate()
    },
    onError: (error) =>
      toast.error('审核失败', error instanceof Error ? error.message : String(error)),
  })

  const archivePlan = useMutation({
    mutationFn: (planId: string) => api.testing.archivePlan(planId),
    onSuccess: () => {
      toast.success('测试计划已归档')
      invalidate()
    },
    onError: (error) =>
      toast.error('归档失败', error instanceof Error ? error.message : String(error)),
  })

  const generateCases = useMutation({
    mutationFn: () => api.testing.generateCases(latest?.id as string, caseCount),
    onSuccess: (cases) => {
      toast.success('已生成测试用例草稿', `${cases.length} 条，待逐条审核`)
      invalidate()
      onCasesChanged?.()
    },
    onError: (error) =>
      toast.error('生成用例失败', error instanceof Error ? error.message : String(error)),
  })

  const analysisError = analysisQuery.error as { status?: number } | null

  return (
    <Panel
      title="Agent 需求分析与测试计划"
      subtitle={analysis ? `模型：${analysis.model ?? '未标注'}` : '先分析需求，再生成计划与用例'}
      actions={
        <Button
          icon={<Icon name="cpu" size={14} />}
          loading={analyze.isPending}
          onClick={() => analyze.mutate()}
        >
          {analysis ? '重新分析' : 'Agent 分析需求'}
        </Button>
      }
    >
      <div className="testing-stack">
        {analyze.error ? (
          <Alert tone="critical" title="需求分析失败">
            {analyze.error instanceof Error ? analyze.error.message : String(analyze.error)}
          </Alert>
        ) : null}

        {!analysis ? (
          <div className="testing-hint">
            {analysisError && analysisError.status !== 404
              ? '需求分析加载失败，请重试。'
              : '尚未生成需求分析。Agent 会提取功能点、边界条件、风险与待澄清问题。'}
          </div>
        ) : (
          <>
            <div className="analysis-grid">
              <div className="analysis-block">
                <div className="case-detail-label">功能点</div>
                <ul>
                  {analysis.functional_points.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div className="analysis-block">
                <div className="case-detail-label">边界条件</div>
                <ul>
                  {analysis.boundary_conditions.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div className="analysis-block">
                <div className="case-detail-label">风险</div>
                <ul>
                  {analysis.risks.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div className="analysis-block">
                <div className="case-detail-label">待澄清问题</div>
                <ul>
                  {analysis.open_questions.length > 0 ? (
                    analysis.open_questions.map((item) => <li key={item}>{item}</li>)
                  ) : (
                    <li>无</li>
                  )}
                </ul>
              </div>
            </div>
            {analysis.scope ? (
              <div className="case-detail-block">
                <div className="case-detail-label">分析范围</div>
                <p>{analysis.scope}</p>
              </div>
            ) : null}
          </>
        )}

        <div className="testing-divider" />

        {!latest ? (
          <div className="testing-inline-actions">
            <span className="testing-hint">基于需求分析生成结构化测试计划。</span>
            <Button
              variant="primary"
              loading={createPlan.isPending}
              disabled={!analysis}
              onClick={() => createPlan.mutate()}
            >
              生成测试计划
            </Button>
          </div>
        ) : (
          <div className="testing-stack">
            <div className="testing-inline-actions">
              <div className="testing-cell-title">{latest.title}</div>
              <Badge tone={planStatusTone(latest.status)}>{planStatusZh[latest.status]}</Badge>
            </div>
            <div className="plan-grid">
              <div>
                <div className="case-detail-label">目标</div>
                <p>{latest.objective || '—'}</p>
              </div>
              <div>
                <div className="case-detail-label">范围</div>
                <p>{latest.scope || '—'}</p>
              </div>
              <div>
                <div className="case-detail-label">策略</div>
                <p>{latest.strategy || '—'}</p>
              </div>
              <div>
                <div className="case-detail-label">环境</div>
                <p>{latest.environment ? JSON.stringify(latest.environment) : '—'}</p>
              </div>
            </div>
            <div className="analysis-grid">
              <div className="analysis-block">
                <div className="case-detail-label">风险</div>
                <ul>
                  {latest.risks.length > 0 ? (
                    latest.risks.map((item) => <li key={item}>{item}</li>)
                  ) : (
                    <li>无</li>
                  )}
                </ul>
              </div>
              <div className="analysis-block">
                <div className="case-detail-label">退出标准</div>
                <ul>
                  {latest.exit_criteria.length > 0 ? (
                    latest.exit_criteria.map((item) => <li key={item}>{item}</li>)
                  ) : (
                    <li>无</li>
                  )}
                </ul>
              </div>
            </div>

            {latest.review_comment ? (
              <Alert tone={latest.status === 'rejected' ? 'warning' : 'info'} title="审核意见">
                {latest.review_comment}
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
                  decidePlan.mutate()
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
                    loading={decidePlan.isPending}
                  >
                    {reviewing === 'approve' ? '确认批准' : '确认驳回'}
                  </Button>
                  <Button onClick={() => setReviewing(null)}>取消</Button>
                </div>
              </form>
            ) : (
              <div className="testing-inline-actions">
                {latest.status === 'draft' || latest.status === 'rejected' ? (
                  <Button
                    loading={submitPlan.isPending}
                    onClick={() => submitPlan.mutate(latest.id)}
                  >
                    提交审核
                  </Button>
                ) : null}
                {latest.status === 'pending_review' ? (
                  <>
                    <Button
                      variant="success"
                      onClick={() => {
                        setReviewing('approve')
                        setComment('')
                        setReviewer('')
                      }}
                    >
                      批准计划
                    </Button>
                    <Button
                      variant="danger-ghost"
                      onClick={() => {
                        setReviewing('reject')
                        setComment('')
                        setReviewer('')
                      }}
                    >
                      驳回计划
                    </Button>
                  </>
                ) : null}
                {latest.status === 'approved' ? (
                  <>
                    <select
                      className="field-select field-select-inline"
                      value={caseCount}
                      onChange={(event) => setCaseCount(Number(event.target.value))}
                    >
                      <option value={5}>5 条用例</option>
                      <option value={8}>8 条用例</option>
                      <option value={12}>12 条用例</option>
                    </select>
                    <Button
                      variant="primary"
                      icon={<Icon name="flask" size={14} />}
                      loading={generateCases.isPending}
                      onClick={() => generateCases.mutate()}
                    >
                      Agent 生成用例
                    </Button>
                  </>
                ) : null}
                {latest.status !== 'archived' ? (
                  <Button
                    variant="ghost"
                    loading={archivePlan.isPending}
                    onClick={() => archivePlan.mutate(latest.id)}
                  >
                    归档计划
                  </Button>
                ) : null}
              </div>
            )}
            {latest.status !== 'approved' && latest.status !== 'pending_review' ? (
              <div className="testing-hint">计划批准后才能生成 Agent 用例。</div>
            ) : null}
          </div>
        )}
      </div>
    </Panel>
  )
}

