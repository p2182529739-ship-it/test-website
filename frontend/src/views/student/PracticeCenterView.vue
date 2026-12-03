/**
 * Practice center: pick a knowledge module, filters, count and feedback mode.
 * Knowledge tree starts collapsed; expand/collapse all + root pagination keep
 * the page within a typical laptop viewport without long scrolling.
 */

<template>
  <div class="ts-page practice-center">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">刷题中心</h2>
        <p class="ts-page-subtitle">选择知识模块与练习条件，开始一套练习</p>
      </div>
      <div class="practice-center__actions">
        <el-button v-if="currentSession" type="warning" @click="resumeCurrent">
          继续未完成练习
        </el-button>
        <el-button type="primary" plain @click="goBank">题库练习</el-button>
        <el-button @click="goExamPapers">试卷练习</el-button>
        <el-button @click="goSets">题单</el-button>
        <el-button @click="goProgress">我的进展</el-button>
        <el-button @click="goHistory">练习记录</el-button>
        <el-button @click="goWrongBook">错题集</el-button>
      </div>
    </div>

    <el-alert
      v-if="error"
      :title="error"
      type="error"
      show-icon
      :closable="false"
      class="practice-center__alert"
    />

    <div class="practice-center__grid">
      <el-card shadow="never" class="practice-center__modules">
        <template #header>
          <div class="practice-center__modules-header">
            <span>知识模块</span>
            <div class="practice-center__modules-tools">
              <el-button link type="primary" size="small" @click="expandAllModules">
                全部展开
              </el-button>
              <el-button link size="small" @click="collapseAllModules">全部折叠</el-button>
            </div>
          </div>
        </template>

        <div class="practice-center__tree-wrap">
          <Transition :name="moduleFlipName" mode="out-in">
            <el-tree
              :key="`${modulePage}-${treeEpoch}`"
              ref="treeRef"
              v-loading="modulesLoading"
              class="practice-center__tree"
              :data="pagedModules"
              node-key="id"
              highlight-current
              :default-expand-all="false"
              :props="{ label: 'name', children: 'children' }"
              :current-node-key="selectedTagId ?? undefined"
              @node-click="handleModuleClick"
            >
              <template #default="{ data }">
                <span class="practice-center__tree-node">
                  <span class="practice-center__tree-name">{{ data.name }}</span>
                  <span class="ts-mono practice-center__count">{{ data.question_count }}</span>
                </span>
              </template>
            </el-tree>
          </Transition>
        </div>

        <div class="practice-center__pager">
          <span>共 {{ modules.length }} 个一级模块</span>
          <el-pagination
            layout="prev, pager, next"
            :total="modules.length"
            :current-page="modulePage"
            :page-size="modulePageSize"
            @current-change="handleModulePage"
          />
        </div>
      </el-card>

      <el-card shadow="never" class="practice-center__setup">
        <template #header>
          <span>练习设置</span>
        </template>

        <div class="practice-center__setup-body">
          <el-form label-position="top" class="practice-center__form" size="small">
            <el-form-item label="已选模块">
              <el-tag v-if="selectedPath" type="info" effect="plain" closable @close="clearModule">
                {{ selectedPath }}
              </el-tag>
              <span v-else class="practice-center__hint">
                {{
                  questionType
                    ? '按所选题型抽取'
                    : objectiveOnly
                      ? '未选择时从全部客观题中抽取（不含编程）'
                      : '未选择时从全部可练题型中抽取（含编程）'
                }}
              </span>
            </el-form-item>

            <el-form-item label="题型">
              <el-select
                v-model="questionType"
                clearable
                placeholder="全部可练题型"
                style="width: 100%"
              >
                <el-option
                  v-for="type in PRACTICE_TYPES"
                  :key="type"
                  :label="questionTypeLabel(type)"
                  :value="type"
                />
              </el-select>
            </el-form-item>

            <el-form-item v-if="!questionType">
              <el-checkbox v-model="objectiveOnly">仅客观题（不含编程）</el-checkbox>
            </el-form-item>

            <el-alert
              v-if="questionType === 'PROGRAMMING'"
              class="practice-center__alert"
              type="success"
              show-icon
              :closable="false"
              title="编程题练习将在提交答案时自动评测"
            />

            <el-form-item label="难度">
              <el-select v-model="difficulty" clearable placeholder="全部难度" style="width: 100%">
                <el-option
                  v-for="level in DIFFICULTIES"
                  :key="level"
                  :label="difficultyLabel(level)"
                  :value="level"
                />
              </el-select>
            </el-form-item>

            <el-form-item label="学习阶段">
              <el-select
                v-model="selectedStageId"
                clearable
                filterable
                placeholder="全部阶段"
                style="width: 100%"
              >
                <el-option
                  v-for="stage in activeStages"
                  :key="stage.id"
                  :label="stage.full_path || stage.name"
                  :value="stage.id"
                />
              </el-select>
            </el-form-item>

            <el-form-item label="考试分类">
              <el-select
                v-model="selectedCategoryId"
                clearable
                filterable
                placeholder="全部分类"
                style="width: 100%"
              >
                <el-option
                  v-for="category in activeCategories"
                  :key="category.id"
                  :label="category.full_path || category.name"
                  :value="category.id"
                />
              </el-select>
            </el-form-item>

            <el-form-item label="题目来源">
              <el-radio-group v-model="fromWrongBook">
                <el-radio :value="false">题库抽题</el-radio>
                <el-radio :value="true">错题重练</el-radio>
              </el-radio-group>
            </el-form-item>

            <el-form-item label="练习数量">
              <el-radio-group v-model="countPreset">
                <el-radio-button :value="10">10</el-radio-button>
                <el-radio-button :value="20">20</el-radio-button>
                <el-radio-button :value="30">30</el-radio-button>
                <el-radio-button :value="50">50</el-radio-button>
                <el-radio-button value="custom">自定义</el-radio-button>
              </el-radio-group>
              <el-input-number
                v-if="countPreset === 'custom'"
                v-model="customCount"
                :min="1"
                :max="100"
                class="practice-center__custom-count"
              />
            </el-form-item>

            <el-form-item label="解析展示">
              <el-radio-group v-model="feedbackMode" :disabled="questionType === 'PROGRAMMING'">
                <el-radio value="IMMEDIATE">每题提交后立即显示</el-radio>
                <el-radio value="END">全部完成后统一显示</el-radio>
              </el-radio-group>
              <p v-if="questionType === 'PROGRAMMING'" class="practice-center__hint">
                编程题固定为「每题提交后立即显示」
              </p>
            </el-form-item>
          </el-form>

          <div class="practice-center__footer">
            <div class="practice-center__preview">
              <span class="ts-mono">可练习 {{ availableCount }} 题</span>
              <span
                v-if="availableCount > 0 && requestedCount > availableCount"
                class="practice-center__warn"
              >
                题量超过可用数量，请改为 {{ availableCount }} 或更少
              </span>
            </div>
            <el-button
              type="primary"
              :loading="starting"
              :disabled="availableCount === 0 || requestedCount > availableCount"
              @click="handleStart"
            >
              开始练习
            </el-button>
          </div>
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { ElTree } from 'element-plus'
import { ElMessageBox } from 'element-plus'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { getCurrentPracticeSession, listPracticeModules, previewPracticePool } from '@/api/practice'
import { listExamCategories } from '@/api/categories'
import { listLearningStages } from '@/api/stages'
import type {
  Difficulty,
  ExamCategory,
  LearningStage,
  PracticeFeedbackMode,
  PracticeModule,
  PracticeSessionDetail,
  QuestionType,
} from '@/api/types'
import { RoutePaths } from '@/router/routes'
import { usePracticeStore } from '@/stores/practice'
import { DIFFICULTIES, difficultyLabel, questionTypeLabel } from '@/utils/questionType'

const PRACTICE_TYPES: QuestionType[] = [
  'SINGLE_CHOICE',
  'MULTIPLE_CHOICE',
  'TRUE_FALSE',
  'FILL_BLANK',
  'PROGRAMMING',
]

const router = useRouter()
const practice = usePracticeStore()

const modules = ref<PracticeModule[]>([])
const modulesLoading = ref(false)
const selectedTagId = ref<number | null>(null)
const selectedPath = ref('')
const stages = ref<LearningStage[]>([])
const selectedStageId = ref<number | null>(null)
const categories = ref<ExamCategory[]>([])
const selectedCategoryId = ref<number | null>(null)
const questionType = ref<QuestionType | ''>('')
const difficulty = ref<Difficulty | ''>('')
const fromWrongBook = ref(false)
const objectiveOnly = ref(false)

const modulePage = ref(1)
const modulePageSize = 10
const moduleFlipName = ref('ts-flip-next')
const treeEpoch = ref(0)
const treeRef = ref<InstanceType<typeof ElTree> | null>(null)

const activeStages = computed(() => stages.value.filter((stage) => stage.is_active))
const activeCategories = computed(() => categories.value.filter((category) => category.is_active))
const countPreset = ref<number | 'custom'>(10)
const customCount = ref(15)
const feedbackMode = ref<PracticeFeedbackMode>('IMMEDIATE')
const availableCount = ref(0)
const starting = ref(false)
const error = ref('')
const currentSession = ref<PracticeSessionDetail | null>(null)

const requestedCount = computed(() =>
  countPreset.value === 'custom' ? customCount.value : countPreset.value,
)

const pagedModules = computed(() => {
  const start = (modulePage.value - 1) * modulePageSize
  return modules.value.slice(start, start + modulePageSize)
})

function collectNodeIds(nodes: PracticeModule[]): Array<string | number> {
  const ids: Array<string | number> = []
  const walk = (list: PracticeModule[]) => {
    for (const node of list) {
      ids.push(node.id)
      if (node.children?.length) walk(node.children)
    }
  }
  walk(nodes)
  return ids
}

function expandAllModules(): void {
  const tree = treeRef.value
  if (!tree) return
  for (const id of collectNodeIds(pagedModules.value)) {
    const node = tree.getNode(id)
    if (node && !node.isLeaf) node.expanded = true
  }
}

function collapseAllModules(): void {
  const tree = treeRef.value
  if (!tree) return
  for (const id of collectNodeIds(pagedModules.value)) {
    const node = tree.getNode(id)
    if (node) node.expanded = false
  }
}

function handleModulePage(next: number): void {
  moduleFlipName.value = next >= modulePage.value ? 'ts-flip-next' : 'ts-flip-prev'
  modulePage.value = next
  treeEpoch.value += 1
  void nextTick(() => {
    collapseAllModules()
  })
}

async function loadModules(): Promise<void> {
  modulesLoading.value = true
  try {
    modules.value = await listPracticeModules()
    const maxPage = Math.max(1, Math.ceil(modules.value.length / modulePageSize) || 1)
    if (modulePage.value > maxPage) modulePage.value = maxPage
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    modulesLoading.value = false
  }
}

async function loadStages(): Promise<void> {
  try {
    stages.value = await listLearningStages()
  } catch {
    stages.value = []
  }
}

async function loadCategories(): Promise<void> {
  try {
    categories.value = await listExamCategories()
  } catch {
    categories.value = []
  }
}

async function refreshPreview(): Promise<void> {
  try {
    const preview = await previewPracticePool({
      tag_id: selectedTagId.value,
      stage_id: selectedStageId.value,
      category_id: selectedCategoryId.value,
      question_type: questionType.value,
      difficulty: difficulty.value,
      from_wrong_book: fromWrongBook.value,
      objective_only: !questionType.value && objectiveOnly.value,
    })
    availableCount.value = preview.available_count
  } catch (err) {
    error.value = toErrorMessage(err)
  }
}

function handleModuleClick(node: PracticeModule): void {
  selectedTagId.value = node.id
  selectedPath.value = node.full_path || node.name
}

function clearModule(): void {
  selectedTagId.value = null
  selectedPath.value = ''
  treeRef.value?.setCurrentKey(undefined)
}

watch(questionType, (type) => {
  if (type === 'PROGRAMMING' && feedbackMode.value !== 'IMMEDIATE') {
    feedbackMode.value = 'IMMEDIATE'
  }
})

async function handleStart(): Promise<void> {
  starting.value = true
  error.value = ''
  try {
    const mode =
      questionType.value === 'PROGRAMMING' ? 'IMMEDIATE' : feedbackMode.value
    feedbackMode.value = mode
    if (currentSession.value) {
      try {
        await ElMessageBox.confirm(
          '开始新练习将自动结束当前未完成的练习（已作答记录仍保留在练习历史中）。是否继续？',
          '开始新练习',
          { confirmButtonText: '开始新练习', cancelButtonText: '取消', type: 'warning' },
        )
      } catch {
        return
      }
    }
    const session = await practice.start({
      tag_id: selectedTagId.value,
      stage_id: selectedStageId.value,
      category_id: selectedCategoryId.value,
      question_type: questionType.value || null,
      difficulty: difficulty.value || null,
      count: requestedCount.value,
      feedback_mode: mode,
      from_wrong_book: fromWrongBook.value,
      objective_only: !questionType.value && objectiveOnly.value,
    })
    currentSession.value = null
    await router.push(RoutePaths.practiceSession(session.id))
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    starting.value = false
  }
}

function resumeCurrent(): void {
  if (!currentSession.value) return
  void router.push(RoutePaths.practiceSession(currentSession.value.id))
}

function goBank(): void {
  void router.push(RoutePaths.practiceBank)
}

function goExamPapers(): void {
  void router.push(RoutePaths.practiceExamPapers)
}

function goSets(): void {
  void router.push(RoutePaths.practiceSets)
}

function goProgress(): void {
  void router.push(RoutePaths.practiceProgress)
}

function goHistory(): void {
  void router.push(RoutePaths.practiceHistory)
}

function goWrongBook(): void {
  void router.push(RoutePaths.practiceWrong)
}

watch(
  [
    selectedTagId,
    selectedStageId,
    selectedCategoryId,
    questionType,
    difficulty,
    fromWrongBook,
    objectiveOnly,
  ],
  () => {
    void refreshPreview()
  },
)

onMounted(async () => {
  await Promise.all([loadModules(), loadStages(), loadCategories()])
  await refreshPreview()
  currentSession.value = await getCurrentPracticeSession()
})
</script>

<style scoped lang="scss">
.practice-center {
  height: calc(100vh - var(--ts-header-height) - var(--ts-space-lg) - var(--ts-space-xl) - 12px);
  min-height: 0;
  overflow: hidden;
  gap: 12px;

  &__actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  &__alert {
    margin-bottom: 0;
    flex-shrink: 0;
  }

  &__grid {
    flex: 1;
    min-height: 0;
    display: grid;
    grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
    gap: 16px;
  }

  &__modules,
  &__setup {
    min-height: 0;
    display: flex;
    flex-direction: column;
    overflow: hidden;

    :deep(.el-card__header) {
      flex-shrink: 0;
      padding: 12px 16px;
    }

    :deep(.el-card__body) {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      padding: 0;
      overflow: hidden;
    }
  }

  &__modules-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  &__modules-tools {
    display: flex;
    gap: 4px;
  }

  &__tree-wrap {
    flex: 1;
    min-height: 0;
    overflow: auto;
    padding: 8px 10px 4px;
  }

  &__tree {
    background: transparent;

    :deep(.el-tree-node__content) {
      height: 34px;
      border-radius: 8px;
    }

    :deep(.el-tree-node.is-current > .el-tree-node__content) {
      background: var(--ts-accent-soft);
      color: var(--ts-accent);
    }
  }

  &__tree-node {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    width: 100%;
    padding-right: 8px;
    min-width: 0;
  }

  &__tree-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: 13px;
  }

  &__count {
    font-size: 12px;
    color: var(--ts-text-muted);
    flex-shrink: 0;
  }

  &__pager {
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
    padding: 8px 12px;
    border-top: 1px solid var(--ts-border-color);
    font-size: 12px;
    color: var(--ts-text-secondary);
  }

  &__setup-body {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    overflow: auto;
    padding: 12px 16px 14px;
  }

  &__form {
    max-width: 440px;

    :deep(.el-form-item) {
      margin-bottom: 12px;
    }

    :deep(.el-form-item__label) {
      margin-bottom: 4px !important;
      font-size: 12px;
      color: var(--ts-text-secondary);
    }
  }

  &__hint {
    color: var(--ts-text-secondary);
    font-size: 12px;
    line-height: 1.5;
  }

  &__custom-count {
    margin-top: 8px;
  }

  &__footer {
    margin-top: auto;
    padding-top: 12px;
    border-top: 1px solid var(--ts-border-color);
    display: flex;
    flex-direction: column;
    gap: 10px;
    max-width: 440px;
  }

  &__preview {
    display: flex;
    flex-direction: column;
    gap: 4px;
    color: var(--ts-text-secondary);
    font-size: 12px;
  }

  &__warn {
    color: var(--el-color-warning);
  }
}

@media (max-width: 960px) {
  .practice-center {
    height: auto;
    overflow: visible;
  }

  .practice-center__grid {
    grid-template-columns: 1fr;
  }

  .practice-center__modules {
    min-height: 320px;
  }
}
</style>
