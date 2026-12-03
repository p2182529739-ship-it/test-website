/**
 * Answer input for a programming question (Monaco editor).
 *
 * Code is saved with the attempt/practice answer as `{ language, code }`.
 * Automatic grading runs on exam submit / practice submit via Judge0.
 */

<template>
  <div class="answer-programming">
    <el-alert
      type="info"
      show-icon
      :closable="false"
      title="提交后自动评测：请写完整可运行程序（含头文件 / main 等），从标准输入读、向标准输出写"
    />

    <div class="answer-programming__toolbar">
      <el-select
        v-model="selectedLanguage"
        placeholder="选择语言"
        style="width: 180px"
        @change="handleLanguageChange"
      >
        <el-option
          v-for="language in languages"
          :key="language"
          :label="languageLabel(language)"
          :value="language"
        />
      </el-select>

      <el-button @click="handleInsertTemplate">插入模板</el-button>

      <span v-if="timeLimit" class="answer-programming__meta">时限 {{ timeLimit }} 毫秒</span>
      <span v-if="memoryLimit" class="answer-programming__meta">
        内存 {{ memoryLimit }} MB
      </span>
    </div>

    <div class="answer-programming__editor">
      <VueMonacoEditor
        v-model:value="code"
        :language="editorLanguage"
        theme="vs"
        :height="editorHeight"
        :options="editorOptions"
        @change="handleCodeChange"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { VueMonacoEditor } from '@guolao/vue-monaco-editor'
import { ElMessageBox } from 'element-plus'
import { computed, ref, watch } from 'vue'

import { ensureMonacoConfigured } from '@/monaco/setup'
import {
  monacoLanguageId,
  programmingLanguageLabel,
  programmingStarterTemplate,
} from '@/utils/programmingLanguages'

ensureMonacoConfigured()

interface ProgrammingAnswer {
  language: string
  code: string
}

const props = withDefaults(
  defineProps<{
    modelValue?: unknown
    allowedLanguages?: string[]
    timeLimitMs?: number
    memoryLimitKb?: number
    /** Monaco editor height (px or CSS length). */
    editorHeight?: string
  }>(),
  {
    editorHeight: '360px',
  },
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: ProgrammingAnswer): void
}>()

const languages = computed(() => props.allowedLanguages ?? [])

const selectedLanguage = ref<string>('')
const code = ref('')

const editorLanguage = computed(() => monacoLanguageId(selectedLanguage.value || 'plaintext'))

const editorOptions = {
  automaticLayout: true,
  fontSize: 14,
  fontFamily: "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace",
  minimap: { enabled: false },
  scrollBeyondLastLine: false,
  wordWrap: 'on' as const,
  tabSize: 4,
  insertSpaces: true,
  renderLineHighlight: 'line' as const,
  quickSuggestions: true,
  suggestOnTriggerCharacters: true,
  wordBasedSuggestions: 'currentDocument' as const,
  snippetSuggestions: 'inline' as const,
  padding: { top: 8, bottom: 8 },
}

// Hydrate from an existing answer.
watch(
  () => props.modelValue,
  (value) => {
    if (value && typeof value === 'object' && 'code' in value) {
      const answer = value as Partial<ProgrammingAnswer>
      code.value = answer.code ?? ''
      selectedLanguage.value = answer.language ?? languages.value[0] ?? ''
    }
  },
  { immediate: true },
)

// Fall back to the first allowed language when none is selected.
watch(
  languages,
  (list) => {
    if (!selectedLanguage.value && list.length > 0) {
      selectedLanguage.value = list[0] as string
    }
  },
  { immediate: true },
)

const timeLimit = computed(() => props.timeLimitMs)
const memoryLimit = computed(() =>
  props.memoryLimitKb ? Math.round(props.memoryLimitKb / 1024) : undefined,
)

function emitAnswer(): void {
  emit('update:modelValue', { language: selectedLanguage.value, code: code.value })
}

function handleLanguageChange(): void {
  emitAnswer()
}

function handleCodeChange(value: string | undefined): void {
  code.value = value ?? ''
  emitAnswer()
}

async function handleInsertTemplate(): Promise<void> {
  const template = programmingStarterTemplate(selectedLanguage.value)
  if (!template) {
    return
  }
  if (code.value.trim()) {
    try {
      await ElMessageBox.confirm('将用语言模板覆盖当前编辑器内容，是否继续？', '插入模板', {
        confirmButtonText: '覆盖',
        cancelButtonText: '取消',
        type: 'warning',
      })
    } catch {
      return
    }
  }
  code.value = template
  emitAnswer()
}

function languageLabel(language: string): string {
  return programmingLanguageLabel(language)
}
</script>

<style scoped lang="scss">
.answer-programming {
  &__toolbar {
    display: flex;
    align-items: center;
    gap: var(--ts-space-lg);
    margin: var(--ts-space-lg) 0 var(--ts-space-md);
    flex-wrap: wrap;
  }

  &__meta {
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__editor {
    border: 1px solid var(--el-border-color);
    border-radius: 6px;
    overflow: hidden;
    background: #fff;
  }
}
</style>
