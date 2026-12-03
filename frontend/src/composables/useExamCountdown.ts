/**
 * Exam countdown.
 *
 * The server owns the authoritative deadline; this is a UI aid only. The
 * countdown recalculates whenever the tab becomes visible again, because
 * background tabs are throttled and the interval can drift.
 *
 * The clock is injectable so callers can supply a server-derived clock. A
 * browser clock that drifts (VMs, unsynced devices) would otherwise report
 * the exam as expired and trigger an immediate auto-submit.
 */

import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

export function useExamCountdown(
  deadline: () => number | null,
  now: () => number = Date.now,
) {
  const remaining = ref(0)
  const expired = ref(false)

  let timer: ReturnType<typeof setInterval> | null = null

  /** Recomputes the remaining seconds from the deadline. */
  function tick(): void {
    const target = deadline()
    if (target === null) {
      remaining.value = 0
      return
    }

    const diff = Math.floor((target - now()) / 1000)
    remaining.value = diff > 0 ? diff : 0

    if (diff <= 0) {
      expired.value = true
      stop()
    }
  }

  function start(): void {
    stop()
    tick()
    timer = setInterval(tick, 1000)
  }

  function stop(): void {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
  }

  /** Recalculates immediately — used after the tab regains focus. */
  function resync(): void {
    tick()
  }

  const progress = computed(() => {
    // The ratio is derived from the remaining time against a one-hour
    // nominal window; the exact progress needs the exam duration, which the
    // caller owns.
    return Math.max(0, Math.min(100, (remaining.value / 3600) * 100))
  })

  const display = computed(() => {
    const total = remaining.value
    const hours = Math.floor(total / 3600)
    const minutes = Math.floor((total % 3600) / 60)
    const seconds = total % 60

    const pad = (n: number) => String(n).padStart(2, '0')
    return hours > 0 ? `${pad(hours)}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`
  })

  /** True once the countdown has run out. */
  const isUrgent = computed(() => remaining.value > 0 && remaining.value <= 300)

  onMounted(() => {
    start()
    document.addEventListener('visibilitychange', onVisibilityChange)
  })

  onBeforeUnmount(() => {
    stop()
    document.removeEventListener('visibilitychange', onVisibilityChange)
  })

  function onVisibilityChange(): void {
    if (document.visibilityState === 'visible') {
      resync()
    }
  }

  return { remaining, expired, display, progress, isUrgent, start, stop, resync, tick }
}
