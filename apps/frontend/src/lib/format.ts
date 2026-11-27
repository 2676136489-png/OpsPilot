/**
 * Shared formatting helpers. Every date/duration/number the UI prints goes
 * through here so the whole product reads consistently.
 */

/**
 * Backend timestamps are naive UTC (`datetime.utcnow()` shape, no suffix).
 * `new Date("2026-11-26T08:00:00")` interprets that as **local** time, so in
 * Asia/Shanghai every row created seconds ago displayed as "8 小时前". Attach
 * `Z` only when the value has no timezone, so simulator values that already
 * carry an offset are left alone.
 */
function parseTimestamp(iso: string): number {
  const value = iso.trim()
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value)
  return new Date(hasZone ? value : `${value}Z`).getTime()
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const then = parseTimestamp(iso)
  if (Number.isNaN(then)) return String(iso)
  return new Date(then).toLocaleString('zh-CN', { hour12: false })
}

export function formatClock(iso: string | null | undefined): string {
  if (!iso) return '—'
  const then = parseTimestamp(iso)
  if (Number.isNaN(then)) return String(iso)
  return new Date(then).toLocaleTimeString('zh-CN', { hour12: false })
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return '—'
  const then = parseTimestamp(iso)
  if (Number.isNaN(then)) return String(iso)

  const diffSec = Math.floor((Date.now() - then) / 1000)
  if (diffSec < 60) return '刚刚'
  const min = Math.floor(diffSec / 60)
  if (min < 60) return `${min} 分钟前`
  const hour = Math.floor(min / 60)
  if (hour < 24) return `${hour} 小时前`
  const day = Math.floor(hour / 24)
  if (day < 30) return `${day} 天前`
  return new Date(then).toLocaleDateString('zh-CN')
}

/** Elapsed duration since an instant, e.g. "12m 30s" — used by live timers. */
export function elapsedSince(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return '—'
  const then = parseTimestamp(iso)
  if (Number.isNaN(then)) return '—'
  return formatDuration((now - then) / 1000)
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return '—'
  const s = Math.floor(seconds)
  if (s < 60) return `${s}s`
  const m = Math.floor(s / 60)
  const rem = s % 60
  if (m < 60) return `${m}m ${rem}s`
  const h = Math.floor(m / 60)
  return `${h}h ${m % 60}m`
}

export function formatPercent(rate: number | null | undefined, digits = 0): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) return '—'
  return `${(rate * 100).toFixed(digits)}%`
}

export function formatNumber(n: number | null | undefined, digits = 0): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  return n.toLocaleString('zh-CN', { maximumFractionDigits: digits })
}

/** Compact id for display — UUIDs are unreadable at full length. */
export function shortId(id: string | null | undefined, len = 8): string {
  if (!id) return '—'
  return id.length > len ? id.slice(0, len) : id
}
