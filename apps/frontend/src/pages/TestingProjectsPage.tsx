import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { PageHeader, Panel } from '../ui/Panel'
import { Button } from '../ui/Button'
import { Badge } from '../ui/Badge'
import { Alert, EmptyState, LoadingBlock } from '../ui/Feedback'
import { Icon } from '../ui/Icon'
import { useToast } from '../ui/Toast'
import { useTestProjects } from '../lib/queries'
import { api } from '../api/client'
import { timeAgo } from '../lib/format'
import { projectStatusZh, projectTypeZh } from '../lib/testing'
import type { ProjectType } from '../types'

/**
 * 测试项目列表 + 新建表单。
 *
 * 阶段 1 的项目字段很少，用内联表单而不是弹窗：创建后页面立即出现新行，
 * 不需要用户理解“保存并关闭”这种额外步骤。
 */
export function TestingProjectsPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const queryClient = useQueryClient()
  const query = useTestProjects()

  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [projectType, setProjectType] = useState<ProjectType>('general')

  const createProject = useMutation({
    mutationFn: () =>
      api.testing.createProject({
        name: name.trim(),
        description: description.trim() || null,
        project_type: projectType,
      }),
    onSuccess: (project) => {
      toast.success('测试项目已创建', project.name)
      setName('')
      setDescription('')
      setProjectType('general')
      setCreating(false)
      queryClient.invalidateQueries({ queryKey: ['testing'] })
    },
    onError: (error) => {
      toast.error('创建失败', error instanceof Error ? error.message : String(error))
    },
  })

  const projects = query.data?.items ?? []

  return (
    <>
      <PageHeader
        title="测试项目"
        description="测试任务的容器。先建项目，再在项目下创建任务与用例。"
        actions={
          <Button
            variant={creating ? 'default' : 'primary'}
            icon={<Icon name={creating ? 'x' : 'plus'} size={14} />}
            onClick={() => setCreating((value) => !value)}
          >
            {creating ? '取消' : '新建项目'}
          </Button>
        }
      />

      {creating ? (
        <Panel title="新建测试项目">
          <form
            className="testing-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (!name.trim()) return
              createProject.mutate()
            }}
          >
            <div className="form-grid">
              <label className="field">
                <span className="field-label">项目名称</span>
                <input
                  className="field-input"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="例如：支付中心功能测试"
                  maxLength={200}
                  autoFocus
                />
              </label>
              <label className="field">
                <span className="field-label">项目类型</span>
                <select
                  className="field-select"
                  value={projectType}
                  onChange={(event) => setProjectType(event.target.value as ProjectType)}
                >
                  <option value="general">通用软件</option>
                  <option value="game">游戏功能</option>
                  <option value="llm">大模型应用</option>
                </select>
              </label>
            </div>
            <label className="field">
              <span className="field-label">项目说明</span>
              <textarea
                className="field-textarea"
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="说明测试范围、环境或约束"
                rows={3}
                maxLength={4000}
              />
            </label>
            <div className="form-actions">
              <Button type="submit" variant="primary" loading={createProject.isPending}>
                创建项目
              </Button>
              <Button onClick={() => setCreating(false)}>取消</Button>
            </div>
          </form>
        </Panel>
      ) : null}

      <Panel
        flush
        title="项目列表"
        subtitle={`${projects.length} 个项目`}
      >
        {query.isLoading ? (
          <LoadingBlock label="加载测试项目…" />
        ) : query.error ? (
          <div className="testing-pad">
            <Alert
              tone="critical"
              title="加载失败"
              action={
                <Button size="sm" onClick={() => query.refetch()}>
                  重试
                </Button>
              }
            >
              {query.error instanceof Error ? query.error.message : String(query.error)}
            </Alert>
          </div>
        ) : projects.length === 0 ? (
          <EmptyState
            icon={<Icon name="layers" size={20} />}
            title="还没有测试项目"
            hint="创建第一个项目后，就可以在项目下建任务和用例。"
            action={
              <Button size="sm" variant="primary" onClick={() => setCreating(true)}>
                新建项目
              </Button>
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>项目</th>
                  <th style={{ width: 120 }}>类型</th>
                  <th style={{ width: 100 }}>状态</th>
                  <th style={{ width: 110 }}>创建时间</th>
                  <th style={{ width: 80 }} />
                </tr>
              </thead>
              <tbody>
                {projects.map((project) => (
                  <tr
                    key={project.id}
                    className="row-clickable"
                    onClick={() => navigate(`/testing/projects/${project.id}`)}
                  >
                    <td>
                      <div className="testing-cell-title">{project.name}</div>
                      {project.description ? (
                        <div className="testing-cell-sub">{project.description}</div>
                      ) : null}
                    </td>
                    <td>{projectTypeZh[project.project_type]}</td>
                    <td>
                      <Badge
                        tone={project.status === 'active' ? 'success' : 'neutral'}
                        size="sm"
                      >
                        {projectStatusZh[project.status]}
                      </Badge>
                    </td>
                    <td className="col-mono" style={{ color: 'var(--muted)' }}>
                      {timeAgo(project.created_at)}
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
