/**
 * Question editor (admin).
 *
 * New questions are created with POST; edits use PATCH so the backend keeps
 * untouched fields and does not rebuild the programming configuration and its
 * test cases (PUT would recreate them with new ids).
 */

<template>
  <div v-loading="loading" class="ts-page question-editor">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ isEditing ? '编辑题目' : '新建题目' }}</h2>
      </div>
      <el-button :icon="Back" @click="goBack">返回</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <el-form ref="formRef" :model="form" :rules="rules">
      <el-row :gutter="16">
        <el-col :xs="24" :md="16">
          <el-card shadow="never" class="question-editor__card">
            <template #header><span>基本信息</span></template>

            <el-form-item prop="question_code">
              <TsField
                layout="stacked"
                label="题号"
                hint="例如 JS-001，仅支持字母、数字、下划线、点和短横线"
                :filled="!!form.question_code"
                required
              >
                <el-input v-model="form.question_code" maxlength="40" />
              </TsField>
            </el-form-item>

            <el-form-item prop="title">
              <TsField layout="stacked" label="标题" :filled="!!form.title" required>
                <el-input v-model="form.title" maxlength="255" show-word-limit />
              </TsField>
            </el-form-item>

            <el-form-item prop="type">
              <span class="ts-field-label">题型</span>
              <el-radio-group v-model="form.type" @change="handleTypeChange">
                <el-radio-button
                  v-for="type in QUESTION_TYPES"
                  :key="type"
                  :label="type"
                  :value="type"
                >
                  {{ questionTypeLabel(type) }}
                </el-radio-button>
              </el-radio-group>
            </el-form-item>

            <el-form-item prop="difficulty">
              <span class="ts-field-label">难度</span>
              <el-radio-group v-model="form.difficulty">
                <el-radio-button
                  v-for="level in DIFFICULTIES"
                  :key="level"
                  :label="level"
                  :value="level"
                >
                  {{ difficultyLabel(level) }}
                </el-radio-button>
              </el-radio-group>
            </el-form-item>

            <el-form-item prop="content">
              <TsField
                layout="stacked"
                label="题干"
                hint="选择题的选项请写在下方选项列表中；图片以 Markdown ![说明](地址) 插入"
                :filled="!!form.content"
                required
              >
                <el-input v-model="form.content" type="textarea" :rows="6" />
              </TsField>
              <div class="question-editor__media">
                <el-upload
                  :show-file-list="false"
                  accept="image/jpeg,image/png,image/gif,image/webp"
                  :http-request="handleImageUpload"
                >
                  <el-button :loading="uploading" size="small">插入图片</el-button>
                </el-upload>
              </div>
              <div v-if="stemImageRefs.length" class="question-editor__image-preview">
                <AuthImage
                  v-for="(image, index) in stemImageRefs"
                  :key="`${image.src}-${index}`"
                  :src="image.src"
                  :alt="image.alt"
                />
              </div>
            </el-form-item>

            <el-form-item prop="tag_ids">
              <TsField layout="stacked" label="知识标签" :filled="form.tag_ids.length > 0">
                <el-select
                  v-model="form.tag_ids"
                  multiple
                  filterable
                  style="width: 100%"
                >
                  <el-option
                    v-for="tag in selectableTags"
                    :key="tag.id"
                    :label="tag.full_path || tag.name"
                    :value="tag.id"
                  />
                </el-select>
              </TsField>
            </el-form-item>

            <el-form-item prop="stage_ids">
              <TsField
                layout="stacked"
                label="学习阶段"
                hint="可多选；与知识标签独立"
                :filled="form.stage_ids.length > 0"
              >
                <el-select
                  v-model="form.stage_ids"
                  multiple
                  filterable
                  clearable
                  style="width: 100%"
                >
                  <el-option
                    v-for="stage in selectableStages"
                    :key="stage.id"
                    :label="stage.full_path || stage.name"
                    :value="stage.id"
                  />
                </el-select>
              </TsField>
            </el-form-item>

            <el-form-item prop="category_ids">
              <TsField
                layout="stacked"
                label="考试分类"
                hint="可多选；知识点考试 / 企业招聘等"
                :filled="form.category_ids.length > 0"
              >
                <el-select
                  v-model="form.category_ids"
                  multiple
                  filterable
                  clearable
                  style="width: 100%"
                >
                  <el-option
                    v-for="category in selectableCategories"
                    :key="category.id"
                    :label="category.full_path || category.name"
                    :value="category.id"
                  />
                </el-select>
              </TsField>
            </el-form-item>

            <el-form-item prop="explanation">
              <TsField
                layout="stacked"
                label="答案解析"
                hint="可选，学生交卷后可查看"
                :filled="!!form.explanation"
              >
                <el-input v-model="form.explanation" type="textarea" :rows="3" />
              </TsField>
            </el-form-item>
          </el-card>
        </el-col>

        <el-col :xs="24" :md="8">
          <el-card v-if="needsOptions" shadow="never" class="question-editor__card">
            <template #header>
              <div class="question-editor__card-header">
                <span>选项</span>
                <el-button link type="primary" :icon="Plus" @click="addOption">添加选项</el-button>
              </div>
            </template>

            <div v-for="(option, index) in options" :key="index" class="question-editor__option">
              <el-input v-model="option.key" placeholder="A" style="width: 72px" maxlength="1" />
              <el-input v-model="option.text" placeholder="选项内容" />
              <el-button link type="danger" :icon="Delete" @click="removeOption(index)" />
            </div>

            <p class="ts-form-tip">选项会以「A. 内容」的格式合并进题干。</p>
          </el-card>

          <el-card v-if="form.type === 'PROGRAMMING'" shadow="never" class="question-editor__card">
            <template #header><span>评测参数</span></template>

            <el-form-item prop="allowed_languages">
              <TsField layout="stacked" label="允许语言" :filled="programming.allowed_languages.length > 0">
                <el-select
                  v-model="programming.allowed_languages"
                  multiple
                  filterable
                  allow-create
                  default-first-option
                  style="width: 100%"
                >
                  <el-option
                    v-for="language in PROGRAMMING_LANGUAGE_OPTIONS"
                    :key="language.value"
                    :label="language.label"
                    :value="language.value"
                  />
                </el-select>
              </TsField>
            </el-form-item>

            <el-form-item prop="time_limit_ms">
              <TsField layout="stacked" label="时间限制（毫秒）" :filled="true">
                <el-input-number
                  v-model="programming.time_limit_ms"
                  :min="1"
                  :max="120000"
                  :step="100"
                  controls-position="right"
                  style="width: 100%"
                />
              </TsField>
            </el-form-item>

            <el-form-item prop="memory_limit_kb">
              <TsField layout="stacked" label="内存限制（KB）" :filled="true">
                <el-input-number
                  v-model="programming.memory_limit_kb"
                  :min="1024"
                  :max="1048576"
                  :step="1024"
                  controls-position="right"
                  style="width: 100%"
                />
              </TsField>
            </el-form-item>

            <div class="question-editor__cases-header">
              <span>测试用例</span>
              <el-button link type="primary" :icon="Plus" @click="addTestCase">添加用例</el-button>
            </div>

            <el-alert
              type="warning"
              show-icon
              :closable="false"
              title="公开用例会下发给学生，请勿包含答案或关键测试数据。"
              class="question-editor__cases-alert"
            />

            <div
              v-for="(testCase, index) in programming.test_cases"
              :key="index"
              class="question-editor__case"
            >
              <div class="question-editor__case-header">
                <span class="ts-mono">用例 {{ index + 1 }}</span>
                <div>
                  <el-checkbox v-model="testCase.is_public" label="公开" size="small" />
                  <el-button link type="danger" :icon="Delete" @click="removeTestCase(index)" />
                </div>
              </div>
              <TsField layout="stacked" label="输入" :filled="!!testCase.input_data">
                <el-input v-model="testCase.input_data" type="textarea" :rows="2" />
              </TsField>
              <TsField layout="stacked" label="期望输出" :filled="!!testCase.expected_output">
                <el-input v-model="testCase.expected_output" type="textarea" :rows="2" />
              </TsField>
              <TsField layout="stacked" label="分值" :filled="true">
                <el-input-number
                  v-model="testCase.score"
                  :min="0"
                  :max="100000"
                  size="small"
                  controls-position="right"
                />
              </TsField>
            </div>
          </el-card>

          <el-card v-else-if="form.type === 'SHORT_ANSWER'" shadow="never" class="question-editor__card">
            <template #header><span>参考答案与评分点</span></template>
            <el-form-item prop="shortAnswer">
              <TsField layout="stacked" label="参考答案（不对学员端返回）" :filled="!!shortAnswer" required>
                <el-input v-model="shortAnswer" type="textarea" :rows="4" />
              </TsField>
            </el-form-item>
            <div class="question-editor__cases-header">
              <span>评分点</span>
              <el-button link type="primary" :icon="Plus" @click="addRubric">添加评分点</el-button>
            </div>
            <div v-for="(rubric, index) in rubrics" :key="index" class="question-editor__case">
              <div class="question-editor__case-header">
                <span class="ts-mono">评分点 {{ index + 1 }}</span>
                <el-button link type="danger" :icon="Delete" @click="removeRubric(index)" />
              </div>
              <TsField layout="stacked" label="标题" :filled="!!rubric.title">
                <el-input v-model="rubric.title" maxlength="200" />
              </TsField>
              <TsField layout="stacked" label="分值" :filled="true">
                <el-input-number v-model="rubric.points" :min="0" :max="100000" controls-position="right" />
              </TsField>
              <TsField layout="stacked" label="说明" :filled="!!rubric.description">
                <el-input v-model="rubric.description" type="textarea" :rows="2" />
              </TsField>
            </div>
          </el-card>

          <el-card v-else shadow="never" class="question-editor__card">
            <template #header><span>标准答案</span></template>

            <el-form-item v-if="form.type === 'SINGLE_CHOICE'" prop="singleAnswer">
              <TsField layout="stacked" label="正确选项" :filled="!!singleAnswer" required>
                <el-select v-model="singleAnswer" style="width: 100%">
                  <el-option
                    v-for="option in options"
                    :key="option.key"
                    :label="`${option.key}. ${option.text}`"
                    :value="option.key"
                  />
                </el-select>
              </TsField>
            </el-form-item>

            <el-form-item v-else-if="form.type === 'MULTIPLE_CHOICE'" prop="multipleAnswer">
              <TsField layout="stacked" label="正确选项" :filled="multipleAnswer.length > 0" required>
                <el-select v-model="multipleAnswer" multiple style="width: 100%">
                  <el-option
                    v-for="option in options"
                    :key="option.key"
                    :label="`${option.key}. ${option.text}`"
                    :value="option.key"
                  />
                </el-select>
              </TsField>
            </el-form-item>

            <el-form-item v-else-if="form.type === 'TRUE_FALSE'" prop="booleanAnswer">
              <span class="ts-field-label">正确选项</span>
              <el-radio-group v-model="booleanAnswer">
                <el-radio :value="true">正确</el-radio>
                <el-radio :value="false">错误</el-radio>
              </el-radio-group>
            </el-form-item>

            <el-form-item v-else-if="form.type === 'FILL_BLANK'" prop="fillBlankAnswer">
              <TsField layout="stacked" label="可接受答案" :filled="fillBlankAnswer.length > 0">
                <el-select
                  v-model="fillBlankAnswer"
                  multiple
                  filterable
                  allow-create
                  default-first-option
                  style="width: 100%"
                />
              </TsField>
            </el-form-item>
          </el-card>
        </el-col>
      </el-row>
      <div class="question-editor__actions">
        <el-button @click="goBack">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">
          {{ isEditing ? '保存修改' : '创建题目' }}
        </el-button>
      </div>
    </el-form>
  </div>
</template>

<script setup lang="ts">
import { Back, Delete, Plus } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules, UploadRequestOptions } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import { uploadMedia } from '@/api/media'
import { createQuestion, patchQuestion } from '@/api/questions'
import { listExamCategories } from '@/api/categories'
import { listLearningStages } from '@/api/stages'
import { listTags } from '@/api/tags'
import type {
  AnswerValue,
  Difficulty,
  ExamCategory,
  LearningStage,
  QaRubric,
  QuestionAdmin,
  QuestionInput,
  QuestionOption,
  QuestionType,
  Tag,
  TestCaseInput,
} from '@/api/types'
import AuthImage from '@/components/question/AuthImage.vue'
import TsField from '@/components/form/TsField.vue'
import { RoutePaths } from '@/router/routes'
import { useQuestionBankStore } from '@/stores/questionBank'
import { parseQuestionContent, stripOptionLines } from '@/utils/content'
import {
  DIFFICULTIES,
  QUESTION_TYPES,
  difficultyLabel,
  questionTypeLabel,
} from '@/utils/questionType'
import { PROGRAMMING_LANGUAGE_OPTIONS } from '@/utils/programmingLanguages'
import { validateQuestionInput } from '@/utils/validation'

const route = useRoute()
const router = useRouter()
const store = useQuestionBankStore()

const questionId = computed(() => {
  const raw = route.params.id
  return raw ? Number(raw) : null
})
const isEditing = computed(() => questionId.value !== null)

const formRef = ref<FormInstance>()
const loading = ref(false)
const saving = ref(false)
const uploading = ref(false)
const error = ref('')

const tags = ref<Tag[]>([])
const stages = ref<LearningStage[]>([])
const categories = ref<ExamCategory[]>([])

const form = reactive({
  question_code: '',
  type: 'SINGLE_CHOICE' as QuestionType,
  title: '',
  content: '',
  difficulty: 'EASY' as Difficulty,
  explanation: '',
  tag_ids: [] as number[],
  stage_ids: [] as number[],
  category_ids: [] as number[],
})

const selectableTags = computed(() =>
  tags.value.filter((tag) => tag.is_active || form.tag_ids.includes(tag.id)),
)

const selectableStages = computed(() =>
  stages.value.filter((stage) => stage.is_active || form.stage_ids.includes(stage.id)),
)

const selectableCategories = computed(() =>
  categories.value.filter(
    (category) => category.is_active || form.category_ids.includes(category.id),
  ),
)

/** Editable option rows, kept separate from the generated content. */
const options = ref<QuestionOption[]>([])

const STEM_IMAGE_LINE = /^!\[([^\]]*)\]\(([^)]+)\)$/

/** Markdown images currently embedded in the stem textarea. */
const stemImageRefs = computed(() => {
  const refs: { alt: string; src: string }[] = []
  for (const line of form.content.split(/\r?\n/)) {
    const match = line.trim().match(STEM_IMAGE_LINE)
    if (match?.[2]) {
      refs.push({ alt: match[1] || '题目图片', src: match[2] })
    }
  }
  return refs
})

const programming = reactive({
  allowed_languages: ['c', 'cpp'] as string[],
  time_limit_ms: 2000,
  memory_limit_kb: 131072,
  test_cases: [] as TestCaseInput[],
})

/* Answer bindings per question type. */
const singleAnswer = ref<string>('')
const multipleAnswer = ref<string[]>([])
const booleanAnswer = ref<boolean>(true)
const fillBlankAnswer = ref<string[]>([])
const shortAnswer = ref<string>('')
const rubrics = ref<QaRubric[]>([])

const needsOptions = computed(
  () => form.type === 'SINGLE_CHOICE' || form.type === 'MULTIPLE_CHOICE',
)

const rules: FormRules = {
  question_code: [{ required: true, message: '请输入题号', trigger: 'blur' }],
  title: [{ required: true, message: '请输入标题', trigger: 'blur' }],
  content: [{ required: true, message: '请输入题干', trigger: 'blur' }],
  type: [{ required: true, message: '请选择题型', trigger: 'change' }],
  difficulty: [{ required: true, message: '请选择难度', trigger: 'change' }],
}

/* ------------------------------------------------------------------ */
/* Content and options                                                 */
/* ------------------------------------------------------------------ */

/**
 * Rebuilds the `content` text from the stem and the option rows.
 */
function buildContent(): string {
  const stem = form.content.trim()
  if (!needsOptions.value || options.value.length === 0) {
    return stem
  }

  const optionLines = options.value.map((option) => `${option.key}. ${option.text}`)
  return [stem, ...optionLines].join('\n')
}

/** Loads the option rows and the stem from an existing question. */
function hydrateFromQuestion(question: QuestionAdmin): void {
  form.question_code = question.question_code
  form.type = question.type
  form.title = question.title
  form.difficulty = question.difficulty
  form.explanation = question.explanation ?? ''
  form.tag_ids = question.tags.map((tag) => tag.id)
  form.stage_ids = (question.stages ?? []).map((stage) => stage.id)
  form.category_ids = (question.categories ?? []).map((category) => category.id)

  if (question.options && question.options.length > 0) {
    options.value = question.options.map((option) => ({ ...option }))
    form.content = stripOptionLines(question.content)
  } else {
    const parsed = parseQuestionContent(question.content)
    options.value = parsed.options
    form.content = parsed.stem
  }

  if (question.programming) {
    programming.allowed_languages = [...question.programming.allowed_languages]
    programming.time_limit_ms = question.programming.time_limit_ms
    programming.memory_limit_kb = question.programming.memory_limit_kb
    programming.test_cases = question.programming.test_cases.map((testCase) => ({
      input_data: testCase.input_data,
      expected_output: testCase.expected_output,
      is_public: testCase.is_public,
      score: testCase.score,
    }))
  }

  rubrics.value = (question.qa_rubrics ?? []).map((item) => ({
    title: item.title,
    points: item.points,
    description: item.description ?? '',
  }))

  hydrateAnswer(question.answer)
}

function hydrateAnswer(answer: AnswerValue): void {
  switch (form.type) {
    case 'SINGLE_CHOICE':
      singleAnswer.value = typeof answer === 'string' ? answer : ''
      break
    case 'MULTIPLE_CHOICE':
      multipleAnswer.value = Array.isArray(answer) ? answer : []
      break
    case 'TRUE_FALSE':
      booleanAnswer.value = answer === true
      break
    case 'FILL_BLANK':
      if (Array.isArray(answer)) {
        fillBlankAnswer.value = answer
      } else if (typeof answer === 'string') {
        fillBlankAnswer.value = [answer]
      } else {
        fillBlankAnswer.value = []
      }
      break
    case 'SHORT_ANSWER':
      shortAnswer.value = typeof answer === 'string' ? answer : ''
      break
    default:
      break
  }
}

/** Reads the answer from the per-type bindings. */
function collectAnswer(): AnswerValue {
  switch (form.type) {
    case 'SINGLE_CHOICE':
      return singleAnswer.value
    case 'MULTIPLE_CHOICE':
      return multipleAnswer.value
    case 'TRUE_FALSE':
      return booleanAnswer.value
    case 'FILL_BLANK':
      return fillBlankAnswer.value
    case 'SHORT_ANSWER':
      return shortAnswer.value
    case 'PROGRAMMING':
      return null
    default:
      return null
  }
}

/* ------------------------------------------------------------------ */
/* Option helpers                                                      */
/* ------------------------------------------------------------------ */

const OPTION_KEYS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

function nextOptionKey(): string {
  return OPTION_KEYS[options.value.length] ?? `O${options.value.length + 1}`
}

function addOption(): void {
  options.value.push({ key: nextOptionKey(), text: '' })
}

function removeOption(index: number): void {
  options.value.splice(index, 1)
}

/** Renumbers the option keys after a removal. */
watch(
  options,
  (list) => {
    list.forEach((option, index) => {
      const expected = OPTION_KEYS[index]
      if (expected && option.key && option.key !== expected && option.key.length === 1) {
        option.key = expected
      }
    })
  },
  { deep: true },
)

function handleTypeChange(): void {
  // Reset the answer because the previous one is invalid for the new type.
  singleAnswer.value = ''
  multipleAnswer.value = []
  booleanAnswer.value = true
  fillBlankAnswer.value = []
  shortAnswer.value = ''
  rubrics.value = []

  if (needsOptions.value && options.value.length === 0) {
    addOption()
    addOption()
  }
}

function addRubric(): void {
  rubrics.value.push({ title: '', points: 1, description: '' })
}

function removeRubric(index: number): void {
  rubrics.value.splice(index, 1)
}

async function handleImageUpload(options: UploadRequestOptions): Promise<void> {
  uploading.value = true
  try {
    const result = await uploadMedia(options.file as File, questionId.value ?? undefined)
    // Embed opaque asset:// ref — bytes live in DB; display loads via auth API.
    const markdown = `\n![${result.original_name}](${result.ref})\n`
    form.content = `${form.content.trim()}${markdown}`
    ElMessage.success('图片已上传并写入题干引用')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    uploading.value = false
  }
}

function addTestCase(): void {
  programming.test_cases.push({
    input_data: '',
    expected_output: '',
    is_public: false,
    score: 0,
  })
}

function removeTestCase(index: number): void {
  programming.test_cases.splice(index, 1)
}

/* ------------------------------------------------------------------ */
/* Saving                                                              */
/* ------------------------------------------------------------------ */

async function handleSave(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  const payload: QuestionInput = {
    question_code: form.question_code.trim(),
    type: form.type,
    title: form.title.trim(),
    content: buildContent(),
    difficulty: form.difficulty,
    answer: collectAnswer(),
    explanation: form.explanation.trim() || null,
    tag_ids: form.tag_ids,
    stage_ids: form.stage_ids,
    category_ids: form.category_ids,
    qa_rubrics:
      form.type === 'SHORT_ANSWER'
        ? rubrics.value
            .filter((item) => item.title.trim())
            .map((item) => ({
              title: item.title.trim(),
              points: item.points,
              description: item.description?.trim() || null,
            }))
        : null,
    programming:
      form.type === 'PROGRAMMING'
        ? {
            allowed_languages: programming.allowed_languages,
            time_limit_ms: programming.time_limit_ms,
            memory_limit_kb: programming.memory_limit_kb,
            test_cases: programming.test_cases,
          }
        : null,
  }

  // Mirror the backend validation to avoid a pointless round trip.
  const errors = validateQuestionInput(payload)
  if (errors.length > 0) {
    ElMessage.error(errors[0] as string)
    return
  }

  saving.value = true
  error.value = ''

  try {
    if (isEditing.value && questionId.value !== null) {
      await patchQuestion(questionId.value, payload)
      store.invalidate(questionId.value)
      ElMessage.success('题目已更新')
    } else {
      await createQuestion(payload)
      ElMessage.success('题目已创建')
    }

    await router.push(RoutePaths.adminQuestions)
  } catch (err) {
    error.value = toErrorMessage(err)
    ElMessage.error(error.value)
  } finally {
    saving.value = false
  }
}

function goBack(): void {
  void router.push(RoutePaths.adminQuestions)
}

onMounted(async () => {
  loading.value = true

  try {
    tags.value = await listTags()
  } catch {
    tags.value = []
  }

  try {
    stages.value = await listLearningStages()
  } catch {
    stages.value = []
  }

  try {
    categories.value = await listExamCategories()
  } catch {
    categories.value = []
  }

  if (isEditing.value && questionId.value !== null) {
    try {
      const question = await store.fetchDetail(questionId.value, true)
      // Admins always receive the solution, so the admin shape is guaranteed.
      hydrateFromQuestion(question as QuestionAdmin)
    } catch (err) {
      error.value = toErrorMessage(err)
    }
  } else {
    addOption()
    addOption()
  }

  loading.value = false
})
</script>

<style scoped lang="scss">
.question-editor {
  &__card {
    margin-bottom: var(--ts-space-lg);
  }

  &__card-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  &__option {
    display: flex;
    align-items: center;
    gap: var(--ts-space-sm);
    margin-bottom: var(--ts-space-sm);
  }

  &__cases-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin: var(--ts-space-lg) 0 var(--ts-space-sm);
    font-weight: 500;
  }

  &__cases-alert {
    margin-bottom: var(--ts-space-md);
  }

  &__case {
    padding: var(--ts-space-md);
    margin-bottom: var(--ts-space-md);
    border: 1px solid var(--ts-border-color);
    border-radius: var(--ts-radius-control);
    background-color: var(--ts-bg-page);
  }

  &__case-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: var(--ts-space-sm);
    font-size: 13px;
    color: var(--ts-text-regular);
  }

  &__media {
    margin-top: 8px;
  }

  &__image-preview {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    margin-top: 12px;

    :deep(.auth-image) {
      max-width: min(100%, 360px);
      max-height: 220px;
      object-fit: contain;
      border: 1px solid var(--ts-border-color);
      border-radius: var(--ts-radius-control);
      background: var(--ts-bg-page);
    }
  }

  &__actions {
    display: flex;
    justify-content: flex-end;
    gap: var(--ts-space-md);
    padding-bottom: var(--ts-space-xl);
  }
}
</style>
