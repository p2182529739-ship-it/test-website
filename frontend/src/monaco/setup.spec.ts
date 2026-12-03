import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('@guolao/vue-monaco-editor', () => ({
  loader: {
    config: vi.fn(),
  },
}))

describe('monaco setup', () => {
  beforeEach(() => {
    vi.resetModules()
  })

  it('points loader at same-origin monaco/vs (not a public CDN)', async () => {
    const { loader } = await import('@guolao/vue-monaco-editor')
    const { ensureMonacoConfigured, monacoVsPath } = await import('./setup')

    expect(monacoVsPath()).toMatch(/\/monaco\/vs$/)
    expect(monacoVsPath()).not.toMatch(/jsdelivr|unpkg|cdnjs/i)

    ensureMonacoConfigured()
    ensureMonacoConfigured()

    expect(loader.config).toHaveBeenCalledTimes(1)
    expect(loader.config).toHaveBeenCalledWith({
      paths: { vs: monacoVsPath() },
    })
  })
})
