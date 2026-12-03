/**
 * Async request state helper.
 *
 * Tracks loading and error state so views can render consistent loading and
 * error states without repeating boilerplate.
 */

import { ref } from 'vue'

import { toErrorMessage } from '@/api/errors'

export function useAsyncState<T>(initial: T) {
  const data = ref<T>(initial)
  const loading = ref(false)
  const error = ref('')

  async function run(task: () => Promise<T>): Promise<T | null> {
    loading.value = true
    error.value = ''

    try {
      const result = await task()
      data.value = result
      return result
    } catch (err) {
      error.value = toErrorMessage(err)
      return null
    } finally {
      loading.value = false
    }
  }

  function reset(): void {
    data.value = initial
    loading.value = false
    error.value = ''
  }

  return { data, loading, error, run, reset }
}
