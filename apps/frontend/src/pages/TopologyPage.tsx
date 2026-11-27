import { useEffect, useMemo, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import dagre from 'dagre'
import '@xyflow/react/dist/style.css'
import { PageHeader, Panel } from '../ui/Panel'
import { Button } from '../ui/Button'
import { Alert, EmptyState, LoadingBlock } from '../ui/Feedback'
import { HealthDot, LiveDot } from '../ui/Badge'
import { Icon } from '../ui/Icon'
import { useTopology, useIncidents } from '../lib/queries'
import { zhHealth } from '../i18n'
import { serviceLabel } from '../lib/labels'
import { formatPercent } from '../lib/format'
import type { ServiceHealth, ServiceTopology, TopologyEdge } from '../types'

const NODE_W = 240
const NODE_H = 62

const KIND_LABEL: Record<string, string> = {
  service: '服务',
  cache: '缓存',
  datastore: '数据库',
  external: '外部',
}

interface ServiceNodeData extends Record<string, unknown> {
  label: string
  kind: string
  /** True for a graph entrypoint (the component traffic enters through). */
  entry: boolean
  /**
   * Nullable to match `Service.health`. A node whose health was never measured
   * must render as "未知", not as a healthy green dot — the topology is the
   * one screen where a fabricated green is most misleading.
   */
  health: ServiceHealth | null
  errorRate: number | null
  p95: number | null
  incidentCount: number
}

type ServiceNode = Node<ServiceNodeData, 'service'>

/**
 * React Flow keys its internal node registry on this object's identity, so it
 * has to be created once. Passing `{{ service: ServiceNodeView }}` inline made a
 * new object every render — and this page re-renders on each services refetch —
 * which invalidates every node entry and rebuilds the node subtrees. Rebuilding
 * DOM under a library that also measures and positions those nodes is exactly
 * how a commit ends up inserting against a node that is no longer a child.
 */
const NODE_TYPES = { service: ServiceNodeView }

/**
 * TopologyPage — the service dependency graph.
 *
 * Edges are real: they come from the simulator's `depends_on` tuples, the same
 * graph it propagates fault state along. The page previously inferred edges
 * from name prefixes, which produced zero edges for this catalogue (nothing is
 * named `gateway-*`), so every component rendered as an isolated card.
 *
 * Layout is dagre top-to-bottom, so traffic flows from the entrypoint at the
 * top down to datastores at the bottom. Arrow direction is caller → dependency;
 * line width encodes dependency criticality and dashed lines are cache calls.
 */
export function TopologyPage() {
  return (
    <ReactFlowProvider>
      <TopologyInner />
    </ReactFlowProvider>
  )
}

function TopologyInner() {
  const topologyQ = useTopology()
  const incidentsQ = useIncidents({ limit: 100 })
  const navigate = useNavigate()
  const { fitView } = useReactFlow()
  const fitted = useRef(false)

  const { nodes: layoutNodes, edges: layoutEdges } = useMemo(
    () =>
      buildGraph(
        topologyQ.data,
        (incidentsQ.data?.items ?? []).map((i) => serviceLabel(i)),
      ),
    [topologyQ.data, incidentsQ.data],
  )

  const [nodes, setNodes, onNodesChange] = useNodesState<ServiceNode>(layoutNodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(layoutEdges)

  // Re-apply layout whenever the underlying graph changes.
  useEffect(() => {
    setNodes(layoutNodes)
    setEdges(layoutEdges)
  }, [layoutNodes, layoutEdges, setNodes, setEdges])

  // Fit once, when the graph first arrives. Refitting on every poll would yank
  // the viewport out from under an operator who has panned to a component.
  useEffect(() => {
    if (fitted.current || layoutNodes.length === 0) return
    fitted.current = true
    const frame = requestAnimationFrame(() => fitView({ duration: 400, padding: 0.16 }))
    return () => cancelAnimationFrame(frame)
  }, [layoutNodes, fitView])

  // `!== 'healthy'` used to count every service with no verdict as degraded.
  // Only an actual verdict counts.
  const degraded = (topologyQ.data?.nodes ?? []).filter(
    (s) => s.health === 'down' || s.health === 'degraded',
  ).length

  const nodeCount = topologyQ.data?.nodes.length ?? 0
  const edgeCount = topologyQ.data?.edges.length ?? 0

  return (
    <>
      <PageHeader
        title="服务拓扑"
        description="依赖关系与实时健康状态。箭头由调用方指向被依赖方，线宽表示依赖强度。"
        actions={
          <>
            <LiveDot
              state={topologyQ.isFetching ? 'connecting' : 'live'}
              label={topologyQ.isFetching ? '刷新中' : '实时'}
            />
            <Button
              icon={<Icon name="refresh" size={14} />}
              loading={topologyQ.isFetching}
              onClick={() => {
                topologyQ.refetch()
                incidentsQ.refetch()
              }}
            >
              刷新
            </Button>
          </>
        }
      />

      {topologyQ.error ? (
        <Alert
          tone="critical"
          title="加载拓扑失败"
          action={
            <Button size="sm" onClick={() => topologyQ.refetch()}>
              重试
            </Button>
          }
        >
          {topologyQ.error instanceof Error
            ? topologyQ.error.message
            : String(topologyQ.error)}
        </Alert>
      ) : null}

      <Panel
        flush
        title="依赖图"
        subtitle={`${nodeCount} 个服务 · ${edgeCount} 条依赖${degraded > 0 ? ` · ${degraded} 个异常` : ''}`}
      >
        {topologyQ.isLoading ? (
          <LoadingBlock label="构建拓扑…" />
        ) : nodeCount === 0 ? (
          <EmptyState
            icon={<Icon name="topology" size={20} />}
            title="暂无拓扑数据"
            hint="模拟器未返回依赖关系。检查后端连接后重试。"
          />
        ) : (
          <div className="topo-canvas">
            <ReactFlow<ServiceNode>
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              nodeTypes={NODE_TYPES}
              proOptions={{ hideAttribution: true }}
              minZoom={0.3}
              maxZoom={1.8}
              onNodeClick={(_, node) => navigate(`/incidents?service=${node.data.label}`)}
            >
              <Background gap={20} size={1} color="var(--topo-grid)" />
              <Controls showInteractive={false} />
            </ReactFlow>

            <div className="topology-legend">
              <span className="topology-legend-item">
                <span className="topology-legend-line" />
                同步调用 / 数据存储
              </span>
              <span className="topology-legend-item">
                <span className="topology-legend-line is-cache" />
                缓存
              </span>
              <span className="topology-legend-note">箭头指向被依赖服务</span>
            </div>

            <Button
              size="sm"
              variant="ghost"
              className="topo-fit"
              onClick={() => fitView({ duration: 400, padding: 0.16 })}
            >
              适应视图
            </Button>
          </div>
        )}
      </Panel>
    </>
  )
}

function ServiceNodeView({ data }: NodeProps<ServiceNode>) {
  const health = data.health ?? 'unknown'
  return (
    <div className={`topo-node topo-node-${health}`}>
      {/* React Flow v12 resolves an edge position from the handle bounds of
          both endpoints. A custom node without handles has none, so every edge
          attached to it is dropped before it reaches the DOM — the graph then
          renders as isolated cards with valid edge data and no lines. */}
      <Handle type="target" position={Position.Top} isConnectable={false} />
      <div className="topo-node-top">
        <span className="topo-node-name" title={data.label}>
          {data.label}
        </span>
        {data.entry || data.kind !== 'service' ? (
          <span className={`topo-node-kind${data.entry ? ' is-entry' : ''}`}>
            {data.entry ? '入口' : KIND_LABEL[data.kind] ?? data.kind}
          </span>
        ) : null}
        <HealthDot health={health} label={zhHealth(health)} />
      </div>
      <div className="topo-node-metrics">
        <span className="mono">{formatPercent(data.errorRate, 2)}</span>
        <span className="mono">{data.p95 != null ? `${data.p95}ms` : '—'}</span>
        {data.incidentCount > 0 && <span className="topo-node-badge">{data.incidentCount}</span>}
      </div>
      <Handle type="source" position={Position.Bottom} isConnectable={false} />
    </div>
  )
}

/**
 * Build a dagre-laid-out graph from the simulator's dependency list.
 *
 * The topology payload is used as-is: nodes are components, edges are the
 * simulator's own `depends_on` tuples. Nothing is inferred from names here,
 * because a naming heuristic can only invent edges that the fault model does
 * not propagate along.
 */
function buildGraph(topology: ServiceTopology | undefined, incidentServices: string[]) {
  const incidentCounts = new Map<string, number>()
  for (const name of incidentServices) {
    incidentCounts.set(name, (incidentCounts.get(name) ?? 0) + 1)
  }

  const services = topology?.nodes ?? []
  const links = topology?.edges ?? []
  const entrypoints = new Set(topology?.entrypoints ?? [])
  const healthByName = new Map(services.map((s) => [s.name, s.health]))

  const nodes: ServiceNode[] = []
  const edges: Edge[] = []

  const g = new dagre.graphlib.Graph()
  g.setGraph({
    rankdir: 'TB',
    nodesep: 44,
    ranksep: 84,
    edgesep: 20,
    marginx: 24,
    marginy: 24,
  })
  g.setDefaultEdgeLabel(() => ({}))

  for (const svc of services) {
    g.setNode(svc.name, { width: NODE_W, height: NODE_H })
  }

  for (const link of links) {
    // An edge to a component outside the catalogue cannot be laid out or
    // drawn, so it is skipped rather than rendered as a dangling line.
    if (!g.hasNode(link.source) || !g.hasNode(link.target)) continue
    g.setEdge(link.source, link.target, { weight: 1 + link.criticality * 2 })
    edges.push(toEdge(link, healthByName))
  }

  dagre.layout(g)

  for (const svc of services) {
    const pos = g.node(svc.name)
    nodes.push({
      id: svc.name,
      type: 'service',
      position: { x: pos.x - NODE_W / 2, y: pos.y - NODE_H / 2 },
      data: {
        label: svc.name,
        kind: svc.kind,
        entry: entrypoints.has(svc.name),
        health: svc.health,
        errorRate: svc.error_rate,
        p95: svc.latency_p95,
        incidentCount: incidentCounts.get(svc.name) ?? 0,
      },
    })
  }

  return { nodes, edges }
}

function toEdge(
  link: TopologyEdge,
  healthByName: Map<string, ServiceHealth | null>,
): Edge {
  // Colour follows the dependency, not the caller: an edge turns red when the
  // component it points at is failing, which is the direction a fault travels.
  const target = healthByName.get(link.target) ?? null
  const stroke =
    target === 'down'
      ? 'var(--critical)'
      : target === 'degraded'
        ? 'var(--warning)'
        : 'var(--topo-edge)'

  return {
    id: `${link.source}->${link.target}`,
    source: link.source,
    target: link.target,
    type: 'default',
    markerEnd: {
      type: MarkerType.ArrowClosed,
      width: 14,
      height: 14,
      color: stroke,
    },
    style: {
      stroke,
      // Criticality in [0, 1] — a 0.3 edge is a hint, a 1.0 edge is a
      // dependency whose failure is the caller's failure.
      strokeWidth: 1 + link.criticality * 1.2,
      // Dashed means cache, and only cache. An animated "unhealthy" edge would
      // use the same dash channel and make the legend a lie.
      strokeDasharray: link.type === 'cache' ? '5 4' : undefined,
      opacity: 0.55 + link.criticality * 0.35,
    },
  }
}
