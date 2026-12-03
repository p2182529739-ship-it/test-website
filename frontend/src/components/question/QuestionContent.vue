/**
 * Renders a question stem plus its options.
 *
 * Option parsing prefers the structured `options` field from the backend and
 * falls back to parsing the legacy `content` format.
 */

<template>
  <div class="question-content">
    <div class="question-content__stem">
      <template v-for="(block, index) in stemBlocks" :key="index">
        <AuthImage v-if="block.kind === 'image'" :src="block.src" :alt="block.alt" />
        <p v-else class="question-content__line">{{ block.text }}</p>
      </template>
    </div>

    <el-radio-group
      v-if="type === 'SINGLE_CHOICE'"
      :model-value="modelValue as string"
      class="question-content__options"
      @update:model-value="emit('update:modelValue', $event)"
    >
      <el-radio v-for="option in optionList" :key="option.key" :value="option.key" class="question-content__option">
        <span class="question-content__option-key">{{ option.key }}</span>
        <span class="question-content__option-text">{{ option.text }}</span>
      </el-radio>
    </el-radio-group>

    <el-checkbox-group
      v-else-if="type === 'MULTIPLE_CHOICE'"
      :model-value="(modelValue as string[]) ?? []"
      class="question-content__options"
      @update:model-value="emit('update:modelValue', $event)"
    >
      <el-checkbox
        v-for="option in optionList"
        :key="option.key"
        :value="option.key"
        class="question-content__option"
      >
        <span class="question-content__option-key">{{ option.key }}</span>
        <span class="question-content__option-text">{{ option.text }}</span>
      </el-checkbox>
    </el-checkbox-group>

    <el-radio-group
      v-else-if="type === 'TRUE_FALSE'"
      :model-value="modelValue as boolean"
      class="question-content__options"
      @update:model-value="emit('update:modelValue', $event)"
    >
      <el-radio :value="true" class="question-content__option">正确</el-radio>
      <el-radio :value="false" class="question-content__option">错误</el-radio>
    </el-radio-group>

    <el-input
      v-else-if="type === 'FILL_BLANK'"
      :model-value="(modelValue as string) ?? ''"
      type="textarea"
      :rows="2"
      placeholder="请输入答案"
      @update:model-value="emit('update:modelValue', $event)"
    />

    <el-input
      v-else-if="type === 'SHORT_ANSWER'"
      :model-value="(modelValue as string) ?? ''"
      type="textarea"
      :rows="6"
      placeholder="请输入文字作答"
      @update:model-value="emit('update:modelValue', $event)"
    />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import type { AnswerValue, QuestionType } from '@/api/types'
import AuthImage from '@/components/question/AuthImage.vue'
import { resolveQuestionContent, stripOptionLines } from '@/utils/content'

const props = defineProps<{
  content: string
  type: QuestionType
  options?: { key: string; text: string }[]
  modelValue?: AnswerValue
}>()

const emit = defineEmits<{
  (event: 'update:modelValue', value: AnswerValue): void
}>()

/**
 * Resolves the options for display. Structured options win; otherwise the
 * content is parsed.
 */
const parsed = computed(() => {
  if (props.options && props.options.length > 0) {
    return { stem: stripOptionLines(props.content), options: props.options }
  }
  return resolveQuestionContent({
    id: 0,
    question_code: '',
    type: props.type,
    title: '',
    content: props.content,
    options: [],
    difficulty: 'EASY',
    created_at: '',
    tags: [],
    programming: null,
  })
})

type StemBlock =
  | { kind: 'text'; text: string }
  | { kind: 'image'; src: string; alt: string }

/** Split stem into text/image blocks; images use markdown `![alt](url)`. */
const stemBlocks = computed((): StemBlock[] => {
  const lines = parsed.value.stem.split('\n').filter((line) => line.trim().length > 0)
  const blocks: StemBlock[] = []
  const imagePattern = /^!\[([^\]]*)\]\(([^)]+)\)$/
  for (const line of lines) {
    const match = line.trim().match(imagePattern)
    if (match?.[2]) {
      blocks.push({ kind: 'image', alt: match[1] || '题目图片', src: match[2] })
    } else {
      blocks.push({ kind: 'text', text: line })
    }
  }
  return blocks
})

const optionList = computed(() => parsed.value.options)
</script>

<style scoped lang="scss">
.question-content {
  &__line {
    margin: 0 0 var(--ts-space-xs);
    line-height: 1.7;
    white-space: pre-wrap;
  }

  &__options {
    display: flex;
    flex-direction: column;
    gap: var(--ts-space-sm);
    width: 100%;
  }

  &__option {
    display: flex;
    align-items: flex-start;
    height: auto;
    margin-right: 0;
    padding: var(--ts-space-sm) var(--ts-space-md);
    border: 1px solid var(--ts-border-color);
    border-radius: var(--ts-radius-control);
    transition: border-color 0.15s ease;
  }

  &__option-key {
    display: inline-block;
    min-width: 20px;
    font-weight: 600;
    color: var(--ts-text-primary);
  }

  &__option-text {
    line-height: 1.6;
    word-break: break-word;
  }
}
</style>
