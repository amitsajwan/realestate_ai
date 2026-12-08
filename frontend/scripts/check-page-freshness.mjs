import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import ts from 'typescript'

const root = resolve(process.cwd(), '..')
const base = process.env.PAGE_FRESHNESS_BASE
if (!base) throw new Error('PAGE_FRESHNESS_BASE must be the pull request base or previous main commit')

const collections = [
  { file: 'shared/marketing/localities.ts', name: 'LOCALITIES' },
  { file: 'frontend/lib/marketing/insights.ts', name: 'INSIGHTS' },
]
const printer = ts.createPrinter({ newLine: ts.NewLineKind.LineFeed })

function source(text, file) {
  return ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS)
}

function propertyName(node) {
  if (ts.isIdentifier(node.name) || ts.isStringLiteral(node.name)) return node.name.text
  return null
}

function records(text, file, collection) {
  const tree = source(text, file)
  let array
  function visit(node) {
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.name.text === collection && node.initializer && ts.isArrayLiteralExpression(node.initializer)) {
      array = node.initializer
    }
    ts.forEachChild(node, visit)
  }
  visit(tree)
  if (!array) throw new Error(`${file}: could not find ${collection}`)
  const found = new Map()
  for (const element of array.elements) {
    if (!ts.isObjectLiteralExpression(element)) continue
    const props = new Map(element.properties.flatMap((p) => propertyName(p) ? [[propertyName(p), p]] : []))
    const literal = (key) => {
      const p = props.get(key)
      return p && ts.isPropertyAssignment(p) && ts.isStringLiteral(p.initializer) ? p.initializer.text : null
    }
    const slug = literal('slug')
    if (!slug) continue
    const updated = literal('updated')
    const content = printer.printNode(ts.EmitHint.Unspecified, ts.factory.updateObjectLiteralExpression(element,
      element.properties.filter((p) => !['updated', 'updatedLabel'].includes(propertyName(p)))), tree)
    found.set(slug, { updated, content })
  }
  return found
}

function readBase(file) {
  return execFileSync('git', ['show', `${base}:${file}`], { cwd: root, encoding: 'utf8' })
}

function validDay(day) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day || '')) return false
  const d = new Date(`${day}T00:00:00Z`)
  return !Number.isNaN(d.valueOf()) && d.toISOString().slice(0, 10) === day
}

const errors = []
for (const { file, name } of collections) {
  const path = resolve(root, file)
  const previous = records(readBase(file), file, name)
  const current = records(readFileSync(path, 'utf8'), file, name)
  for (const [slug, record] of current) {
    const old = previous.get(slug)
    if (!validDay(record.updated)) errors.push(`${file} (${slug}): updated must be a valid YYYY-MM-DD date`)
    if (old && old.content !== record.content && (!validDay(record.updated) || record.updated <= (old.updated || ''))) {
      errors.push(`${file} (${slug}): content changed but updated did not move forward (was ${old.updated || 'unset'})`)
    }
  }
}

const changed = new Set(execFileSync('git', ['diff', '--name-only', `${base}...HEAD`], { cwd: root, encoding: 'utf8' }).trim().split(/\r?\n/))
const dateConstants = [
  { files: ['frontend/app/editorial-policy/page.tsx', 'frontend/app/corrections/page.tsx', 'frontend/app/how-we-check/page.tsx', 'frontend/app/about/newsroom/page.tsx'], file: 'frontend/lib/news/policies.ts', name: 'POLICIES_UPDATED_ISO' },
  { files: ['frontend/lib/marketing/strings.ts'], file: 'frontend/lib/marketing/strings.ts', name: 'LEGAL_LAST_UPDATED_ISO', contentNames: ['LEGAL_NOTICE', 'privacyDoc', 'termsDoc', 'deletionDoc'] },
]
for (const group of dateConstants) {
  if (!group.files.some((file) => changed.has(file))) continue
  const before = source(readBase(group.file), group.file)
  const after = source(readFileSync(resolve(root, group.file), 'utf8'), group.file)
  const value = (tree) => {
    let result = null
    function visit(node) {
      if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.name.text === group.name
          && node.initializer && ts.isStringLiteral(node.initializer)) result = node.initializer.text
      ts.forEachChild(node, visit)
    }
    visit(tree)
    return result
  }
  const oldDate = value(before), newDate = value(after)
  let contentChanged = true
  if (group.contentNames) {
    const declarations = (tree) => {
      const out = new Map()
      function visit(node) {
        if ((ts.isFunctionDeclaration(node) && node.name) || ts.isVariableDeclaration(node)) {
          const name = ts.isFunctionDeclaration(node) ? node.name.text : ts.isIdentifier(node.name) ? node.name.text : ''
          if (group.contentNames.includes(name)) out.set(name, printer.printNode(ts.EmitHint.Unspecified, node, tree))
        }
        ts.forEachChild(node, visit)
      }
      visit(tree)
      return out
    }
    const oldContent = declarations(before), newContent = declarations(after)
    contentChanged = group.contentNames.some((name) => oldContent.get(name) !== newContent.get(name))
  }
  if (contentChanged && (!validDay(newDate) || newDate <= (oldDate || ''))) {
    errors.push(`${group.file}: changed page copy requires ${group.name} to move forward`)
  }
}

if (errors.length) {
  console.error('Page freshness check failed:')
  for (const error of errors) console.error(`- ${error}`)
  process.exitCode = 1
} else {
  console.log('Page freshness dates are present and advanced with their content.')
}
