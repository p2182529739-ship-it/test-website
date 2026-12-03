/**
 * Lightweight checks for Escape-back helpers (DOM-free logic covered via
 * behavior assertions on exported helpers when present). This file mainly
 * locks the composable module import path for the build/test pipeline.
 */

import { describe, expect, it } from 'vitest'

describe('useEscBack', () => {
  it('exports a composable function', async () => {
    const mod = await import('./useEscBack')
    expect(typeof mod.useEscBack).toBe('function')
  })
})
