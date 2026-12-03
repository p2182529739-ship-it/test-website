/**
 * Question detail page (read-only, student facing).
 *
 * The backend already strips the solution for non-admin users, so this view
 * never renders an answer or an explanation.
 */

<template>
  <div v-loading="loading" class="ts-page question-detail">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <template v-else-if="question">
      <div class="ts-page-header">
        <div>
          <h2 class="ts-page-title">{{ question.title }}</h2>
          <p class="ts-page-subtitle">
            题号 {{ question.question_code }} · 创建于
            {{ formatDateTime(question.created_at) }}
          </p>
        </div>
        <el-button :icon="Back" @click="goBack">返回题库</el-button>
      </div>

      <el-card shadow="never">
        <div class="question-detail__meta">
          <el-tag :type="questionTypeTag(question.type)" effect="plain">
            {{ questionTypeLabel(question.type) }}
          </el-tag>
          <el-tag :type="difficultyTag(question.difficulty)" effect="light">
            {{ difficultyLabel(question.difficulty) }}
          </el-tag>
          <el-tag
            v-for="tag in question.tags"
            :key="tag.id"
            type="info"
            effect="plain"
          >
            {{ tag.name }}
          </el-tag>
        </div>

        <el-divider />

        <QuestionContent
          :content="question.content"
          :type="question.type"
          :options="question.options"
        />

        <template v-if="question.programming">
          <el-divider />
          <div class="question-detail__programming">
            <h4 class="question-detail__section-title">评测参数</h4>
            <el-descriptions :column="2" border size="small">
              <el-descriptions-item label="允许语言">
                {{
                  question.programming.allowed_languages
                    .map((lang) => languageLabel(lang))
                    .join('、')
                }}
              </el-descriptions-item>
              <el-descriptions-item label="时间限制">
                {{ question.programming.time_limit_ms }} 毫秒
              </el-descriptions-item>
              <el-descriptions-item label="内存限制">
                {{ Math.round(question.programming.memory_limit_kb / 1024) }} MB
              </el-descriptions-item>
              <el-descriptions-item label="公开用例">
                {{ question.programming.test_cases.length }} 个
              </el-descriptions-item>
            </el-descriptions>

            <el-table
              v-if="question.programming.test_cases.length"
              :data="question.programming.test_cases"
              size="small"
              class="question-detail__cases"
            >
              <el-table-column prop="input_data" label="输入" min-width="200" />
              <el-table-column prop="expected_output" label="期望输出" min-width="200" />
            </el-table>
          </div>
        </template>
      </el-card>
    </template>
  </div>
</template>

<script setup lang="ts">
import { Back } from '@element-plus/icons-vue'
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import type { Question } from '@/api/types'
import QuestionContent from '@/components/question/QuestionContent.vue'
import { RoutePaths } from '@/router/routes'
import { useQuestionBankStore } from '@/stores/questionBank'
import { formatDateTime } from '@/utils/format'
import { programmingLanguageLabel } from '@/utils/programmingLanguages'
import { difficultyLabel, difficultyTag, questionTypeLabel, questionTypeTag } from '@/utils/questionType'

const route = useRoute()
const router = useRouter()
const store = useQuestionBankStore()

const question = ref<Question | null>(null)
const loading = ref(true)
const error = ref('')

/** Maps a language identifier to a display name. */
function languageLabel(language: string): string {
  return programmingLanguageLabel(language)
}

function goBack(): void {
  void router.push(RoutePaths.questions)
}

onMounted(async () => {
  const id = Number(route.params.id)
  if (!Number.isInteger(id) || id <= 0) {
    error.value = '题目编号无效'
    loading.value = false
    return
  }

  try {
    question.value = await store.fetchDetail(id)
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
})
</script>

<style scoped lang="scss">
.question-detail {
  &__meta {
    display: flex;
    align-items: center;
    gap: var(--ts-space-sm);
    flex-wrap: wrap;
  }

  &__section-title {
    margin: 0 0 var(--ts-space-md);
    font-size: 15px;
  }

  &__programming {
    margin-top: var(--ts-space-lg);
  }

  &__cases {
    margin-top: var(--ts-space-md);
  }
}
</style>
