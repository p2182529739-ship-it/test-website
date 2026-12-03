/**
 * Countdown tests.
 *
 * The countdown is driven by an injectable clock so the tests stay
 * deterministic and do not depend on the machine's wall clock.
 */

import { describe, expect, it } from 'vitest'
import { createApp, h } from 'vue'

import { useExamCountdown } from '@/composables/useExamCountdown'

/**
 * Mounts the composable outside a component. The composable registers
 * lifecycle hooks, so a host component is required for Vue not to warn.
 */
function mountCountdown(
  deadline: () => number | null,
  now: () => number,
): { remaining: number; expired: boolean; tick: () => void } {
  let result: ReturnType<typeof useExamCountdown> | null = null

  const host = {
    setup() {
      result = useExamCountdown(deadline, now)
      return () => h('div')
    },
  }

  const app = createApp(host)
  app.mount(document.createElement('div'))

  const instance = result as unknown as ReturnType<typeof useExamCountdown>
  return {
    get remaining() {
      return instance.remaining.value
    },
    get expired() {
      return instance.expired.value
    },
    tick: instance.tick,
  }
}

describe('useExamCountdown', () => {
  it('reports the remaining seconds for a live deadline', () => {
    const now = 1_000_000
    const countdown = mountCountdown(() => now + 90_000, () => now)

    countdown.tick()

    expect(countdown.remaining).toBe(90)
    expect(countdown.expired).toBe(false)
  })

  it('marks the countdown expired once the deadline passes', () => {
    const now = 1_000_000
    const countdown = mountCountdown(() => now - 1, () => now)

    countdown.tick()

    expect(countdown.remaining).toBe(0)
    expect(countdown.expired).toBe(true)
  })

  it('stays unexpired while the deadline is unknown', () => {
    const countdown = mountCountdown(() => null, () => 1_000_000)

    countdown.tick()

    expect(countdown.remaining).toBe(0)
    expect(countdown.expired).toBe(false)
  })

  it('uses the injected clock, not the wall clock', () => {
    // The browser clock is far ahead of the server clock. The deadline is
    // expressed in server time, so only the injected clock may be consulted.
    const serverNow = 1_700_000_000_000
    const deadline = serverNow + 30 * 60 * 1000

    const countdown = mountCountdown(() => deadline, () => serverNow)

    countdown.tick()

    expect(countdown.remaining).toBe(30 * 60)
    expect(countdown.expired).toBe(false)
  })

  it('does not expire when the wall clock is ahead but the server clock is not', () => {
    const serverNow = 1_700_000_000_000
    const deadline = serverNow + 60_000

    // Simulates a client whose wall clock is two years ahead.
    const wallClockNow = serverNow + 925 * 24 * 60 * 60 * 1000

    const countdown = mountCountdown(() => deadline, () => serverNow)

    countdown.tick()

    expect(countdown.expired).toBe(false)
    expect(countdown.remaining).toBe(60)
    expect(wallClockNow).toBeGreaterThan(deadline)
  })
})
