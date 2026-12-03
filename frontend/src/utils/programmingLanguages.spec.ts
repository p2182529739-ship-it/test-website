import { describe, expect, it } from 'vitest'

import {
  monacoLanguageId,
  programmingLanguageLabel,
  programmingStarterTemplate,
} from './programmingLanguages'

describe('programmingLanguages helpers', () => {
  it('maps system languages to Monaco ids', () => {
    expect(monacoLanguageId('c')).toBe('c')
    expect(monacoLanguageId('cpp')).toBe('cpp')
    expect(monacoLanguageId('c++')).toBe('cpp')
    expect(monacoLanguageId('python3')).toBe('python')
    expect(monacoLanguageId('js')).toBe('javascript')
  })

  it('returns readable labels', () => {
    expect(programmingLanguageLabel('cpp')).toBe('C++')
    expect(programmingLanguageLabel('python')).toBe('Python')
  })

  it('builds runnable starter templates', () => {
    expect(programmingStarterTemplate('c')).toContain('#include')
    expect(programmingStarterTemplate('c')).toContain('main')
    expect(programmingStarterTemplate('python')).toContain('stdin')
    expect(programmingStarterTemplate('java')).toContain('public class Main')
  })
})
