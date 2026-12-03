/**
 * Copy Monaco AMD `min/vs` into public/ so the editor loads from the same
 * origin (LAN / offline labs) instead of a public CDN.
 *
 * Run via postinstall / predev / prebuild. Safe to re-run.
 */

import { cpSync, existsSync, mkdirSync, rmSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const source = join(root, 'node_modules', 'monaco-editor', 'min', 'vs')
const target = join(root, 'public', 'monaco', 'vs')

if (!existsSync(source)) {
  console.error(
    '[copy-monaco] monaco-editor not found under node_modules. Run npm install first.',
  )
  process.exit(1)
}

mkdirSync(dirname(target), { recursive: true })
rmSync(target, { recursive: true, force: true })
cpSync(source, target, { recursive: true })
console.log(`[copy-monaco] synced ${source} → ${target}`)
