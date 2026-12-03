/**
 * Student prefs for single-choice auto-submit / auto-next.
 * Shared by exam attempt runner and practice session runner.
 */

import { computed, ref, watch } from 'vue'

const STORAGE_KEY = 'ts.autoAnswerPrefs'

export interface AutoAnswerPrefs {
  /** After picking a single-choice option, submit/save automatically. */
  autoSubmit: boolean
  /** After auto-submit, advance to the next question (requires autoSubmit). */
  autoNext: boolean
}

const DEFAULT_PREFS: AutoAnswerPrefs = {
  autoSubmit: true,
  autoNext: true,
}

function readStored(): AutoAnswerPrefs {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...DEFAULT_PREFS }
    const parsed = JSON.parse(raw) as Partial<AutoAnswerPrefs>
    const autoSubmit = parsed.autoSubmit ?? DEFAULT_PREFS.autoSubmit
    return {
      autoSubmit,
      autoNext: autoSubmit ? (parsed.autoNext ?? DEFAULT_PREFS.autoNext) : false,
    }
  } catch {
    return { ...DEFAULT_PREFS }
  }
}

const prefs = ref<AutoAnswerPrefs>(readStored())
const dialogVisible = ref(false)

watch(
  prefs,
  (value) => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          autoSubmit: value.autoSubmit,
          autoNext: value.autoSubmit ? value.autoNext : false,
        }),
      )
    } catch {
      /* ignore quota / private mode */
    }
  },
  { deep: true },
)

export function useAutoAnswerPrefs() {
  const summary = computed(() => {
    if (!prefs.value.autoSubmit) return '自动提交：关'
    if (prefs.value.autoNext) return '自动提交 + 下一题'
    return '自动提交：开'
  })

  function openSettings(): void {
    dialogVisible.value = true
  }

  function closeSettings(): void {
    dialogVisible.value = false
  }

  function setAutoSubmit(enabled: boolean): void {
    prefs.value = {
      autoSubmit: enabled,
      autoNext: enabled ? prefs.value.autoNext : false,
    }
  }

  function setAutoNext(enabled: boolean): void {
    if (!prefs.value.autoSubmit) return
    prefs.value = { ...prefs.value, autoNext: enabled }
  }

  return {
    prefs,
    dialogVisible,
    summary,
    openSettings,
    closeSettings,
    setAutoSubmit,
    setAutoNext,
  }
}
