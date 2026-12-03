<template>
  <img
    v-if="objectUrl"
    :src="objectUrl"
    :alt="alt"
    class="auth-image"
    @error="failed = true"
  />
  <p v-else-if="failed" class="auth-image__error">图片加载失败</p>
  <p v-else class="auth-image__loading">图片加载中…</p>
</template>

<script setup lang="ts">
/**
 * Renders a question image loaded through the authenticated media API.
 *
 * Plain <img src> cannot attach the JWT, and relative paths break when the
 * SPA and API are hosted separately. Fetches bytes with Authorization and
 * displays a blob URL.
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { fetchMediaObjectUrl, mediaStorageKey } from '@/api/media'

const props = defineProps<{
  src: string
  alt?: string
}>()

const objectUrl = ref('')
const failed = ref(false)

async function load(): Promise<void> {
  failed.value = false
  if (objectUrl.value) {
    URL.revokeObjectURL(objectUrl.value)
    objectUrl.value = ''
  }

  const key = mediaStorageKey(props.src)
  if (!key) {
    // External absolute URL (rare) — use directly.
    if (/^https?:\/\//i.test(props.src)) {
      objectUrl.value = props.src
      return
    }
    failed.value = true
    return
  }

  try {
    objectUrl.value = await fetchMediaObjectUrl(key)
  } catch {
    failed.value = true
  }
}

onMounted(() => {
  void load()
})

watch(
  () => props.src,
  () => {
    void load()
  },
)

onBeforeUnmount(() => {
  if (objectUrl.value && objectUrl.value.startsWith('blob:')) {
    URL.revokeObjectURL(objectUrl.value)
  }
})
</script>

<style scoped lang="scss">
.auth-image {
  display: block;
  /* Cap size so stem images sit beside the question text, not fill the viewport. */
  width: auto;
  max-width: min(100%, 28rem);
  max-height: 14rem;
  height: auto;
  margin: 0.5rem 0 0.75rem;
  object-fit: contain;
  border-radius: var(--ts-radius-control, 6px);
}

.auth-image__loading,
.auth-image__error {
  margin: 8px 0;
  font-size: 13px;
  color: var(--ts-text-muted);
}

@media (max-width: 640px) {
  .auth-image {
    max-width: 100%;
    max-height: 11rem;
  }
}
</style>
