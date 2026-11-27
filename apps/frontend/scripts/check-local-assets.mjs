/**
 * Fail the build if the shipped frontend would load anything from another
 * origin.
 *
 * The product requirement is that the published unit is self-contained: every
 * script, stylesheet, font, image and XHR target must live under `dist/` (or
 * be a relative API path). A CDN URL can slip back in through a copied style,
 * an icon link or a third-party snippet, and it is invisible in local testing
 * because the request succeeds — it only surfaces when the network is blocked
 * or the CDN changes. Checking the build output makes that failure happen at
 * build time instead of at runtime.
 *
 * Run: node scripts/check-local-assets.mjs
 */
import { readFile, readdir } from 'node:fs/promises'
import { extname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const DIST = fileURLToPath(new URL('../dist/', import.meta.url))

/**
 * Only patterns that cause a browser to *fetch* something are listed. Plain
 * `https://` strings in comments and documentation are ignored on purpose:
 * libraries ship license and docs links in their bundles, and failing on those
 * would train everyone to bypass the check.
 */
const RULES = [
  { file: '.html', label: 'HTML 资源地址', re: /\b(?:src|href)\s*=\s*["']https?:\/\//gi },
  { file: '.css', label: 'CSS url()', re: /url\(\s*["']?https?:\/\//gi },
  { file: '.css', label: 'CSS @import', re: /@import\s+(?:url\()?\s*["']?https?:\/\//gi },
  { file: '.js', label: 'JS 远程模块', re: /\bfrom\s*["']https?:\/\//g },
  { file: '.js', label: 'JS 远程加载', re: /\b(?:import|fetch|EventSource|Worker)\s*\(\s*["'`]https?:\/\//g },
]

async function* walk(dir) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) yield* walk(path)
    else yield path
  }
}

const violations = []
for await (const path of walk(DIST)) {
  const ext = extname(path)
  const rules = RULES.filter((rule) => rule.file === ext)
  if (rules.length === 0) continue
  const text = await readFile(path, 'utf8')
  for (const rule of rules) {
    for (const match of text.matchAll(rule.re)) {
      const start = Math.max(0, (match.index ?? 0) - 40)
      violations.push({
        file: path.slice(DIST.length),
        label: rule.label,
        snippet: text.slice(start, (match.index ?? 0) + match[0].length + 60).replace(/\s+/g, ' '),
      })
    }
  }
}

if (violations.length > 0) {
  console.error('前端产物包含外部资源，必须下载到本地后再构建：')
  for (const item of violations) {
    console.error(`- [${item.label}] ${item.file}\n  ${item.snippet}`)
  }
  process.exit(1)
}

console.log('前端资源检查通过：dist/ 内无外部来源的脚本、样式、字体或图片。')
