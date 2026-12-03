/**
 * Reusable pagination state for list pages.
 */

import { computed, ref } from 'vue'

export interface PaginationOptions {
  pageSize?: number
  pageSizes?: number[]
}

export function usePagination(options: PaginationOptions = {}) {
  const page = ref(1)
  const pageSize = ref(options.pageSize ?? 20)
  const total = ref(0)
  const pageSizes = options.pageSizes ?? [10, 20, 50, 100]

  const pageCount = computed(() => Math.max(1, Math.ceil(total.value / pageSize.value)))

  /** Backend contract: `page_size` is capped at 100. */
  function setPageSize(size: number): void {
    pageSize.value = Math.min(100, Math.max(1, size))
    page.value = 1
  }

  function handleCurrentChange(next: number): void {
    page.value = next
  }

  function handleSizeChange(next: number): void {
    setPageSize(next)
  }

  /** Resets to the first page — call this whenever filters change. */
  function reset(): void {
    page.value = 1
    total.value = 0
  }

  /** Updates the total and clamps the page if it now points past the end. */
  function setTotal(value: number): void {
    total.value = value
    const maxPage = Math.max(1, Math.ceil(value / pageSize.value))
    if (page.value > maxPage) {
      page.value = maxPage
    }
  }

  const query = computed(() => ({
    page: page.value,
    page_size: pageSize.value,
  }))

  return {
    page,
    pageSize,
    pageSizes,
    total,
    pageCount,
    query,
    setPageSize,
    setTotal,
    handleCurrentChange,
    handleSizeChange,
    reset,
  }
}
