/**
 * Exam editor (admin): metadata plus the question assembly area.
 *
 * A published exam becomes read-only, matching the backend's lifecycle.
 */

<template>
  <div v-loading="loading" class="ts-page exam-editor">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">{{ isEditing ? '编辑考试' : '新建考试' }}</h2>
        <p class="ts-page-subtitle">
          {{
            isPublished
              ? '考试已发布，组卷与考试信息不可修改。'
              : '设置考试信息，选择题目并调整分值，完成后发布。'
          }}
        </p>
      </div>
      <el-button :icon="Back" @click="goBack">返回列表</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />
    <el-alert
      v-if="isSittingDraft"
      title="本场次沿用原卷题目（开新场次）。请确认时间与参加范围后发布；改题请改用「克隆改卷」。"
      type="info"
      show-icon
      :closable="false"
      style="margin-bottom: 12px"
    />

    <el-card shadow="never" class="exam-editor__card">
      <template #header><span>考试信息</span></template>

      <el-form ref="formRef" :model="form" :rules="rules">
        <el-form-item prop="title">
          <TsField layout="stacked" label="标题" :filled="!!form.title" required>
            <el-input
              v-model="form.title"
              maxlength="255"
              :disabled="isPublished"
            />
          </TsField>
        </el-form-item>

        <el-form-item prop="duration_minutes">
          <TsField layout="stacked" label="时长（分钟）" :filled="true" required>
            <el-input-number
              v-model="form.duration_minutes"
              :min="1"
              :max="1440"
              :step="5"
              controls-position="right"
              :disabled="isPublished"
            />
          </TsField>
        </el-form-item>

        <el-form-item>
          <TsField
            layout="stacked"
            label="考试时间窗口"
            hint="按本机本地时间设置；选同一天时默认结束到当天 23:59。发布时结束时间必须晚于当前时刻"
            :filled="!!form.starts_at && !!form.ends_at"
            required
          >
            <el-date-picker
              v-model="scheduleRange"
              type="datetimerange"
              range-separator="至"
              start-placeholder="开始时间"
              end-placeholder="结束时间"
              :default-time="scheduleDefaultTime"
              :disabled="isPublished"
              style="width: 100%"
            />
          </TsField>
        </el-form-item>

        <el-form-item prop="description">
          <TsField layout="stacked" label="说明" hint="考试说明，例如注意事项" :filled="!!form.description">
            <el-input
              v-model="form.description"
              type="textarea"
              :rows="4"
              maxlength="10000"
              show-word-limit
              :disabled="isPublished"
            />
          </TsField>
        </el-form-item>

        <el-form-item>
          <TsField
            layout="stacked"
            label="考试分类"
            hint="用于考试管理归档筛选；与选题时的分类筛选相互独立"
            :filled="examCategoryIds.length > 0"
          >
            <el-select
              v-model="examCategoryIds"
              multiple
              filterable
              clearable
              placeholder="选择考试分类"
              style="width: 100%"
              :disabled="isPublished"
            >
              <el-option
                v-for="category in categories"
                :key="category.id"
                :label="category.full_path || category.name"
                :value="category.id"
              />
            </el-select>
          </TsField>
        </el-form-item>

        <el-form-item>
          <el-checkbox v-model="form.scores_published" :disabled="isPublished && form.scores_published">
            {{ isPublished ? '成绩已对学生公布' : '发布后立即公布成绩（可稍后在列表中公布）' }}
          </el-checkbox>
        </el-form-item>

        <el-form-item label="切屏强交阈值">
          <el-input-number
            v-model="form.focus_leave_limit"
            :min="0"
            :max="100"
            controls-position="right"
          />
          <span class="exam-editor__hint">0 表示仅计数不强交；大于 0 时达到次数后强制交卷</span>
        </el-form-item>
      </el-form>

      <div v-if="!isPublished" class="exam-editor__actions">
        <el-button type="primary" :loading="saving" @click="handleSaveMeta">
          {{ isEditing ? '保存信息' : '创建考试' }}
        </el-button>
      </div>
      <div v-else-if="isEditing" class="exam-editor__actions">
        <el-button v-if="!form.scores_published" type="success" :loading="saving" @click="handleReleaseScores">
          公布成绩
        </el-button>
        <el-button :loading="saving" @click="handleSaveFocusLimit">保存切屏阈值</el-button>
      </div>
    </el-card>

    <el-card v-if="isEditing && isPublished" shadow="never" class="exam-editor__card">
      <template #header>
        <div class="exam-editor__card-header">
          <span>考试广播</span>
          <span class="exam-editor__total">发送后学生答题页将轮询展示</span>
        </div>
      </template>
      <el-input
        v-model="broadcastBody"
        type="textarea"
        :rows="3"
        maxlength="2000"
        show-word-limit
        placeholder="例如：请注意第 3 题题干勘误……"
      />
      <div class="exam-editor__actions">
        <el-button type="warning" :loading="broadcasting" @click="handleBroadcast">发送广播</el-button>
      </div>
    </el-card>

    <el-card v-if="isEditing" shadow="never" class="exam-editor__card">
      <template #header>
        <div class="exam-editor__card-header">
          <span>参加范围</span>
          <span class="exam-editor__total">空名单发布后仍按组织开放；指定后仅名单内学生可入场</span>
        </div>
      </template>

      <template v-if="!isPublished">
        <el-form label-position="top">
          <el-form-item label="指定班级">
            <el-select
              v-model="selectedClassIds"
              multiple
              filterable
              clearable
              placeholder="选择班级（可选）"
              style="width: 100%"
            >
              <el-option
                v-for="room in classOptions"
                :key="room.id"
                :label="`${room.name}（${room.member_count} 人）`"
                :value="room.id"
              />
            </el-select>
          </el-form-item>
          <el-form-item label="指定学生">
            <el-select
              v-model="selectedUserIds"
              multiple
              filterable
              remote
              clearable
              :remote-method="searchStudents"
              :loading="studentsLoading"
              placeholder="搜索用户名或邮箱"
              style="width: 100%"
            >
              <el-option
                v-for="student in studentOptions"
                :key="student.id"
                :label="`${student.username} <${student.email}>`"
                :value="student.id"
              />
            </el-select>
          </el-form-item>
        </el-form>
        <el-button type="primary" :loading="assigneeSaving" @click="handleSaveAssignees">保存参加范围</el-button>
      </template>

      <template v-else>
        <el-empty v-if="participants.length === 0" description="未指定名单（组织内开放）" :image-size="64" />
        <el-table v-else :data="participants" size="small" max-height="240">
          <el-table-column prop="username" label="学生" min-width="120" />
          <el-table-column prop="class_name" label="班级" min-width="120">
            <template #default="{ row }">{{ row.class_name || '—' }}</template>
          </el-table-column>
        </el-table>
      </template>
    </el-card>

    <el-card v-if="isEditing && isPublished" shadow="never" class="exam-editor__card">
      <template #header>
        <div class="exam-editor__card-header">
          <span>考试入口</span>
          <el-button size="small" @click="loadChannels">刷新</el-button>
        </div>
      </template>
      <el-alert
        v-if="freshChannels.length"
        type="success"
        show-icon
        :closable="false"
        title="刚发布时生成的完整链接仅显示一次，请立即复制发给学生。"
        style="margin-bottom: 12px"
      />
      <el-table :data="displayChannels" size="small">
        <el-table-column prop="name" label="入口" min-width="120" />
        <el-table-column prop="exam_code" label="考试码" width="140" />
        <el-table-column label="链接" min-width="220">
          <template #default="{ row }">
            <span v-if="row.entry_path" class="exam-editor__mono">{{ absoluteEntryUrl(row.entry_path) }}</span>
            <span v-else class="exam-editor__mono">…{{ row.token_hint }}（完整链接仅在发布/重生成时可见）</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160" align="center">
          <template #default="{ row }">
            <el-button
              v-if="row.entry_path"
              link
              type="primary"
              @click="copyText(absoluteEntryUrl(row.entry_path))"
            >
              复制链接
            </el-button>
            <el-button link type="primary" @click="copyText(row.exam_code)">复制码</el-button>
            <el-button link type="warning" :loading="regeneratingId === row.id" @click="handleRegenerate(row)">
              重生成
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-row v-if="isEditing" :gutter="16">
      <el-col :xs="24" :lg="12">
        <el-card shadow="never" class="exam-editor__card">
          <template #header>
            <div class="exam-editor__card-header">
              <span>已选题目 ({{ examQuestions.length }})</span>
              <span class="exam-editor__total">总分 {{ totalScore }}</span>
            </div>
          </template>

          <el-empty v-if="examQuestions.length === 0" description="尚未添加题目" />

          <el-table v-else :data="examQuestions" size="small">
            <el-table-column prop="position" label="题号" width="70" align="center" />
            <el-table-column prop="title" label="标题" min-width="160" show-overflow-tooltip />
            <el-table-column label="分值" width="130" align="center">
              <template #default="{ row }">
                <el-input-number
                  v-model="row.score"
                  :min="1"
                  :max="1000"
                  size="small"
                  controls-position="right"
                  :disabled="isPublished"
                  @change="handleScoreChange(row)"
                />
              </template>
            </el-table-column>
            <el-table-column v-if="!isPublished" label="操作" width="80" align="center">
              <template #default="{ row }">
                <el-popconfirm title="确认从考试中移除这道题？" confirm-button-text="移除" cancel-button-text="取消" @confirm="handleRemoveQuestion(row)">
                  <template #reference><el-button link type="danger">移除</el-button></template>
                </el-popconfirm>
              </template>
            </el-table-column>
          </el-table>

          <el-alert
            v-if="isPublished"
            type="info"
            show-icon
            :closable="false"
            title="考试已发布，题目与分值已锁定。"
          />
        </el-card>
      </el-col>

      <el-col :xs="24" :lg="12">
        <el-card shadow="never" class="exam-editor__card">
          <template #header><span>添加题目</span></template>

          <div class="ts-toolbar">
            <el-input
              v-model="pickerKeyword"
              placeholder="搜索题号或题目"
              clearable
              style="width: 200px"
              :prefix-icon="Search"
              @keyup.enter="loadPicker"
              @clear="loadPicker"
            />
            <el-select v-model="pickerType" clearable placeholder="题型" style="width: 140px">
              <el-option v-for="item in questionTypes" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
            <el-select v-model="pickerDifficulty" clearable placeholder="难度" style="width: 120px">
              <el-option label="简单" value="EASY" />
              <el-option label="中等" value="MEDIUM" />
              <el-option label="困难" value="HARD" />
            </el-select>
            <el-select v-model="pickerTagIds" multiple collapse-tags clearable placeholder="知识标签" style="min-width: 180px">
              <el-option v-for="tag in tags" :key="tag.id" :label="tag.full_path || tag.name" :value="tag.id" />
            </el-select>
            <el-select
              v-model="pickerStageIds"
              multiple
              collapse-tags
              clearable
              filterable
              placeholder="学习阶段"
              style="min-width: 180px"
            >
              <el-option
                v-for="stage in stages"
                :key="stage.id"
                :label="stage.full_path || stage.name"
                :value="stage.id"
              />
            </el-select>
            <el-select
              v-model="pickerCategoryIds"
              multiple
              collapse-tags
              clearable
              filterable
              placeholder="考试分类"
              style="min-width: 180px"
            >
              <el-option
                v-for="category in categories"
                :key="category.id"
                :label="category.full_path || category.name"
                :value="category.id"
              />
            </el-select>
            <el-radio-group v-model="pickerTagMatch" size="small">
              <el-radio-button value="any">任一标签</el-radio-button>
              <el-radio-button value="all">全部标签</el-radio-button>
            </el-radio-group>
            <el-button type="primary" :icon="Search" @click="loadPicker">筛选</el-button>
            <el-button :icon="MagicStick" @click="generationVisible = true">一键组卷</el-button>
          </div>

          <el-table v-loading="pickerLoading" :data="pickerItems" size="small" class="exam-editor__picker">
            <el-table-column prop="question_code" label="题号" width="120" show-overflow-tooltip />
            <el-table-column prop="title" label="标题" min-width="160" show-overflow-tooltip />
            <el-table-column label="操作" width="140" align="center">
              <template #default="{ row }">
                <el-button
                  link
                  type="primary"
                  :disabled="isPublished || isSelected(row.id)"
                  @click="handleAddQuestion(row)"
                >
                  {{ isSelected(row.id) ? '已添加' : '添加' }}
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-card>
      </el-col>
    </el-row>

    <el-dialog v-model="generationVisible" title="一键组卷" width="min(860px, 96vw)" :close-on-click-modal="false">
      <p class="exam-editor__dialog-copy">可套用模板，先预览再确认写入。同一题型+难度只能有一条规则（数量可调大）。题库不足时不会生成部分试卷。</p>
      <div class="exam-editor__rule-actions">
        <el-select v-model="selectedTemplateId" clearable filterable placeholder="选择组卷模板" style="width: 260px" @change="applyTemplate">
          <el-option v-for="item in paperTemplates" :key="item.id" :label="item.is_default ? `${item.name}（默认）` : item.name" :value="item.id" />
        </el-select>
        <el-button link type="primary" @click="loadGenerationHistory">查看生成记录</el-button>
      </div>
      <div class="exam-editor__rule-actions">
        <span>全局难度比例</span>
        <span>简单 <el-input-number v-model="difficultyRatio.easy" :min="0" :max="100" size="small" /></span>
        <span>中等 <el-input-number v-model="difficultyRatio.medium" :min="0" :max="100" size="small" /></span>
        <span>困难 <el-input-number v-model="difficultyRatio.hard" :min="0" :max="100" size="small" /></span>
        <span>合计 {{ difficultyRatio.easy + difficultyRatio.medium + difficultyRatio.hard }}%</span>
      </div>
      <el-table :data="generationRules" size="small">
        <el-table-column label="题型" min-width="180">
          <template #default="{ row }">
            <el-select v-model="row.type" style="width: 100%">
              <el-option v-for="item in questionTypes" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="难度" width="145">
          <template #default="{ row }">
            <el-select v-model="row.difficulty" clearable placeholder="按比例" style="width: 100%">
              <el-option label="简单" value="EASY" />
              <el-option label="中等" value="MEDIUM" />
              <el-option label="困难" value="HARD" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="数量" width="120">
          <template #default="{ row }"><el-input-number v-model="row.count" :min="1" :max="500" /></template>
        </el-table-column>
        <el-table-column label="单题分值" width="130">
          <template #default="{ row }"><el-input-number v-model="row.score" :min="1" :max="1000" /></template>
        </el-table-column>
        <el-table-column label="操作" width="70">
          <template #default="{ $index }">
            <el-popconfirm title="确认删除这条组卷规则？" confirm-button-text="删除" cancel-button-text="取消" @confirm="generationRules.splice($index, 1)">
              <template #reference><el-button link type="danger">删除</el-button></template>
            </el-popconfirm>
          </template>
        </el-table-column>
      </el-table>
      <div class="exam-editor__rule-actions">
        <el-button :icon="Plus" @click="addGenerationRule">增加题型规则</el-button>
        <el-input-number v-model="generationSeed" :min="0" :max="9007199254740991" controls-position="right" />
        <span>随机种子（留空随机生成）</span>
      </div>
      <el-alert v-if="previewResult" class="exam-editor__preview" type="success" :closable="false" show-icon>
        <template #title>
          预览成功：{{ previewResult.generated_count }} 题，总分 {{ previewResult.total_score }}，种子 {{ previewResult.seed }}
        </template>
        <div class="exam-editor__preview-list">
          <div v-for="item in previewResult.items" :key="item.question_id">
            {{ item.question_code }} · {{ item.title }}（{{ item.difficulty }} / {{ item.score }} 分）
          </div>
        </div>
      </el-alert>
      <el-table v-if="generationHistory.length" :data="generationHistory" size="small" class="exam-editor__history">
        <el-table-column prop="id" label="记录" width="70" />
        <el-table-column prop="seed" label="种子" width="120" />
        <el-table-column label="类型" width="90">
          <template #default="{ row }">{{ row.preview_only ? '预览' : '写入' }}</template>
        </el-table-column>
        <el-table-column prop="generated_count" label="题量" width="70" />
        <el-table-column label="时间" min-width="160">
          <template #default="{ row }">{{ new Date(row.created_at).toLocaleString() }}</template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button link type="primary" @click="reuseSeed(row.seed)">使用种子</el-button>
          </template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="generationVisible = false">取消</el-button>
        <el-button :loading="generating" :disabled="generationRules.length === 0 && !selectedTemplateId" @click="handlePreviewPaper">预览</el-button>
        <el-button type="primary" :loading="generating" :disabled="!previewResult" @click="handleConfirmPaper">确认写入试卷</el-button>
      </template>
    </el-dialog>

    <div v-if="isEditing && !isPublished" class="exam-editor__publish">
      <el-button type="success" :icon="Promotion" @click="handlePublish">发布考试</el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Back, MagicStick, Plus, Promotion, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError, toErrorMessage } from '@/api/errors'
import {
  generatePaper,
  listExamAccessChannels,
  listExamAssignees,
  listExamParticipants,
  listPaperGenerations,
  listPaperTemplates,
  publishExamScores,
  regenerateExamAccessChannel,
  replaceExamAssignees,
} from '@/api/exams'
import { listClasses, listOrgStudents } from '@/api/orgs'
import { listQuestions } from '@/api/questions'
import { listExamCategories } from '@/api/categories'
import { listLearningStages } from '@/api/stages'
import { listTags } from '@/api/tags'
import type {
  ClassRoom,
  DifficultyRatio,
  ExamAccessChannel,
  ExamCategory,
  ExamParticipant,
  ExamQuestionItem,
  GeneratePaperResult,
  LearningStage,
  OrgStudent,
  PaperGenerationRecord,
  PaperTemplate,
  Question,
  QuestionType,
  Tag,
} from '@/api/types'
import TsField from '@/components/form/TsField.vue'
import { RoutePaths } from '@/router/routes'
import { useExamStore } from '@/stores/exam'
import { validateExamInput, validateExamPublishWindow } from '@/utils/validation'

const route = useRoute()
const router = useRouter()
const store = useExamStore()

const examId = computed(() => {
  const raw = route.params.id
  return raw ? Number(raw) : null
})
const isEditing = computed(() => examId.value !== null)
const isPublished = computed(() => store.current?.status === 'PUBLISHED')
const isSittingDraft = computed(
  () => !isPublished.value && store.current?.creation_mode === 'SITTING',
)

const formRef = ref<FormInstance>()
const loading = ref(false)
const saving = ref(false)
const error = ref('')

const form = reactive({
  title: '',
  description: '',
  duration_minutes: 60,
  starts_at: '' as string | null,
  ends_at: '' as string | null,
  scores_published: false,
  focus_leave_limit: 0 as number,
})
const broadcastBody = ref('')
const broadcasting = ref(false)
const examCategoryIds = ref<number[]>([])

/** Same-day picks often land on 00:00–00:00; end-of-day avoids「刚发布就已结束」. */
const scheduleDefaultTime: [Date, Date] = [
  new Date(2000, 0, 1, 0, 0, 0),
  new Date(2000, 0, 1, 23, 59, 59),
]

function defaultScheduleRange(durationMinutes: number): [Date, Date] {
  const starts = new Date()
  starts.setSeconds(0, 0)
  const ends = new Date(starts.getTime() + Math.max(durationMinutes, 60) * 60_000)
  // Prefer at least a full day so admins are not forced into a tight window.
  const minEnds = new Date(starts.getTime() + 24 * 60 * 60_000)
  if (ends < minEnds) return [starts, minEnds]
  return [starts, ends]
}

const scheduleRange = computed<[Date, Date] | null>({
  get() {
    if (!form.starts_at || !form.ends_at) return null
    const starts = new Date(form.starts_at)
    const ends = new Date(form.ends_at)
    if (Number.isNaN(starts.getTime()) || Number.isNaN(ends.getTime())) return null
    return [starts, ends]
  },
  set(value) {
    form.starts_at = value?.[0] ? value[0].toISOString() : null
    form.ends_at = value?.[1] ? value[1].toISOString() : null
  },
})

const examQuestions = ref<ExamQuestionItem[]>([])
const totalScore = computed(() => examQuestions.value.reduce((sum, item) => sum + item.score, 0))

const classOptions = ref<ClassRoom[]>([])
const studentOptions = ref<OrgStudent[]>([])
const studentsLoading = ref(false)
const selectedClassIds = ref<number[]>([])
const selectedUserIds = ref<number[]>([])
const assigneeSaving = ref(false)
const participants = ref<ExamParticipant[]>([])
const channels = ref<ExamAccessChannel[]>([])
const freshChannels = ref<ExamAccessChannel[]>([])
const regeneratingId = ref<number | null>(null)
const displayChannels = computed(() => {
  if (freshChannels.value.length) return freshChannels.value
  return channels.value
})

/* Picker state */
const pickerKeyword = ref('')
const pickerType = ref<QuestionType | ''>('')
const pickerDifficulty = ref<'EASY' | 'MEDIUM' | 'HARD' | ''>('')
const pickerTagIds = ref<number[]>([])
const pickerStageIds = ref<number[]>([])
const pickerCategoryIds = ref<number[]>([])
const pickerTagMatch = ref<'any' | 'all'>('any')
const tags = ref<Tag[]>([])
const stages = ref<LearningStage[]>([])
const categories = ref<ExamCategory[]>([])
const pickerItems = ref<Question[]>([])
const pickerLoading = ref(false)
const generationVisible = ref(false)
const generating = ref(false)
const generationSeed = ref<number>()
const generationRules = ref<Array<{ type: QuestionType; difficulty: 'EASY' | 'MEDIUM' | 'HARD' | ''; count: number; score: number }>>([
  { type: 'SINGLE_CHOICE', difficulty: '', count: 5, score: 5 },
])
const paperTemplates = ref<PaperTemplate[]>([])
const selectedTemplateId = ref<number>()
const difficultyRatio = reactive<DifficultyRatio>({ easy: 0, medium: 0, hard: 0 })
const previewResult = ref<GeneratePaperResult | null>(null)
const generationHistory = ref<PaperGenerationRecord[]>([])
const questionTypes: Array<{ value: QuestionType; label: string }> = [
  { value: 'SINGLE_CHOICE', label: '单选题' },
  { value: 'MULTIPLE_CHOICE', label: '多选题' },
  { value: 'TRUE_FALSE', label: '判断题' },
  { value: 'FILL_BLANK', label: '填空题' },
  { value: 'PROGRAMMING', label: '编程题' },
]

const rules: FormRules = {
  title: [{ required: true, message: '请输入考试标题', trigger: 'blur' }],
  duration_minutes: [{ required: true, message: '请输入考试时长', trigger: 'blur' }],
}

function isSelected(questionId: number): boolean {
  return examQuestions.value.some((item) => item.question_id === questionId)
}

async function loadPicker(): Promise<void> {
  pickerLoading.value = true
  try {
    const page = await listQuestions({
      page: 1,
      page_size: 50,
      keyword: pickerKeyword.value.trim() || undefined,
      type: pickerType.value || undefined,
      difficulty: pickerDifficulty.value || undefined,
      tag_ids: pickerTagIds.value.length > 0 ? pickerTagIds.value : undefined,
      tag_match: pickerTagIds.value.length > 0 ? pickerTagMatch.value : undefined,
      stage_ids: pickerStageIds.value.length > 0 ? pickerStageIds.value : undefined,
      category_ids: pickerCategoryIds.value.length > 0 ? pickerCategoryIds.value : undefined,
    })
    pickerItems.value = page.items
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    pickerLoading.value = false
  }
}

async function loadExamQuestions(): Promise<void> {
  if (examId.value === null) return
  const result = await store.fetchQuestions(examId.value)
  examQuestions.value = result.items
}

async function handleAddQuestion(question: Question): Promise<void> {
  if (examId.value === null) return

  const nextPosition =
    examQuestions.value.reduce((max, item) => Math.max(max, item.position), 0) + 1

  try {
    await store.addQuestion(examId.value, {
      question_id: question.id,
      position: nextPosition,
      score: 5,
    })
    await loadExamQuestions()
    ElMessage.success('题目已添加')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleRemoveQuestion(item: ExamQuestionItem): Promise<void> {
  if (examId.value === null) return

  try {
    await store.removeQuestion(examId.value, item.question_id)
    await loadExamQuestions()
    ElMessage.success('题目已移除')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleScoreChange(item: ExamQuestionItem): Promise<void> {
  if (examId.value === null) return

  try {
    await store.updateQuestion(examId.value, item.question_id, { score: item.score })
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
    await loadExamQuestions()
  }
}

function addGenerationRule(): void {
  generationRules.value.push({ type: 'SINGLE_CHOICE', difficulty: '', count: 5, score: 5 })
  previewResult.value = null
}

function applyTemplate(templateId: number | undefined): void {
  previewResult.value = null
  if (!templateId) return
  const template = paperTemplates.value.find((item) => item.id === templateId)
  if (!template) return
  generationRules.value = template.rules.map((rule) => ({
    type: rule.type,
    difficulty: (rule.difficulty as 'EASY' | 'MEDIUM' | 'HARD' | '') || '',
    count: rule.count,
    score: rule.score,
  }))
  pickerTagIds.value = [...template.tag_ids]
  pickerTagMatch.value = template.tag_match
  if (template.difficulty_ratio) {
    difficultyRatio.easy = template.difficulty_ratio.easy
    difficultyRatio.medium = template.difficulty_ratio.medium
    difficultyRatio.hard = template.difficulty_ratio.hard
  } else {
    difficultyRatio.easy = 0
    difficultyRatio.medium = 0
    difficultyRatio.hard = 0
  }
}

function reuseSeed(seed: number): void {
  generationSeed.value = seed
  previewResult.value = null
  ElMessage.success(`已填入种子 ${seed}，请重新预览`)
}

async function loadGenerationHistory(): Promise<void> {
  if (examId.value === null) return
  try {
    generationHistory.value = await listPaperGenerations(examId.value)
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

function validateGenerationRules(): string | null {
  if (!generationRules.value.length && !selectedTemplateId.value) {
    return '请配置规则或选择模板'
  }
  const seen = new Set<string>()
  for (const rule of generationRules.value) {
    const key = `${rule.type}:${rule.difficulty || 'ANY'}`
    if (seen.has(key)) {
      return '同一题型和难度组合只能配置一条规则，请合并数量或删除重复行'
    }
    seen.add(key)
  }
  const byType = new Map<string, Array<(typeof generationRules.value)[number]>>()
  for (const rule of generationRules.value) {
    const list = byType.get(rule.type) ?? []
    list.push(rule)
    byType.set(rule.type, list)
  }
  for (const rules of byType.values()) {
    if (rules.length > 1 && rules.some((rule) => !rule.difficulty)) {
      return '同一题型不能同时配置“不限难度”和具体难度规则'
    }
  }
  const ratioSum = difficultyRatio.easy + difficultyRatio.medium + difficultyRatio.hard
  if (ratioSum !== 0 && ratioSum !== 100) {
    return '难度比例总和必须为 0 或 100'
  }
  return null
}

function buildGeneratePayload(preview: boolean) {
  const ratioSum = difficultyRatio.easy + difficultyRatio.medium + difficultyRatio.hard
  return {
    rules: generationRules.value.map((rule) => ({
      type: rule.type,
      difficulty: rule.difficulty || null,
      count: rule.count,
      score: rule.score,
    })),
    tag_ids: pickerTagIds.value.length > 0 ? pickerTagIds.value : [],
    tag_match: pickerTagMatch.value,
    stage_ids: pickerStageIds.value.length > 0 ? pickerStageIds.value : [],
    category_ids: pickerCategoryIds.value.length > 0 ? pickerCategoryIds.value : [],
    seed: generationSeed.value,
    template_id: selectedTemplateId.value,
    preview,
    difficulty_ratio: ratioSum === 100 ? { ...difficultyRatio } : null,
  }
}

function showShortageError(err: unknown): void {
  if (
    err instanceof ApiError &&
    err.isConflict &&
    err.details &&
    typeof err.details === 'object' &&
    'shortages' in err.details
  ) {
    const shortages = (
      err.details as {
        shortages: Array<{ type: string; difficulty: string | null; requested: number; available: number }>
      }
    ).shortages
    const labels: Record<string, string> = Object.fromEntries(questionTypes.map((item) => [item.value, item.label]))
    const detail = shortages
      .map(
        (item) =>
          `${labels[item.type] ?? item.type}${item.difficulty ? `（${item.difficulty}）` : ''}需 ${item.requested} 道、可用 ${item.available} 道`,
      )
      .join('；')
    ElMessage.error(`题库数量不足：${detail}`)
    return
  }
  ElMessage.error(toErrorMessage(err))
}

async function handlePreviewPaper(): Promise<void> {
  if (examId.value === null) return
  const validationError = validateGenerationRules()
  if (validationError) {
    ElMessage.warning(validationError)
    return
  }
  generating.value = true
  try {
    previewResult.value = await generatePaper(examId.value, buildGeneratePayload(true))
    generationSeed.value = previewResult.value.seed
    ElMessage.success(`预览完成：${previewResult.value.generated_count} 道题`)
    await loadGenerationHistory()
  } catch (err) {
    previewResult.value = null
    showShortageError(err)
  } finally {
    generating.value = false
  }
}

async function handleConfirmPaper(): Promise<void> {
  if (examId.value === null || !previewResult.value) return
  generating.value = true
  try {
    const result = await generatePaper(examId.value, {
      ...buildGeneratePayload(false),
      seed: previewResult.value.seed,
    })
    generationVisible.value = false
    previewResult.value = null
    ElMessage.success(`已写入 ${result.generated_count} 道题，随机种子 ${result.seed}`)
    await loadExamQuestions()
  } catch (err) {
    showShortageError(err)
  } finally {
    generating.value = false
  }
}

async function handleSaveMeta(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  const errors = validateExamInput({
    title: form.title.trim(),
    description: form.description.trim() || null,
    duration_minutes: form.duration_minutes,
    starts_at: form.starts_at,
    ends_at: form.ends_at,
  })
  if (errors.length > 0) {
    ElMessage.error(errors[0] as string)
    return
  }

  const endsMs = form.ends_at ? Date.parse(form.ends_at) : Number.NaN
  if (!Number.isNaN(endsMs) && endsMs <= Date.now()) {
    ElMessage.warning('当前结束时间已过期，发布前请调整时间窗口，否则学生将无法入场')
  }

  saving.value = true
  try {
    const payload = {
      title: form.title.trim(),
      description: form.description.trim() || null,
      duration_minutes: form.duration_minutes,
      starts_at: form.starts_at || null,
      ends_at: form.ends_at || null,
      scores_published: form.scores_published,
      focus_leave_limit: form.focus_leave_limit > 0 ? form.focus_leave_limit : null,
      category_ids: examCategoryIds.value,
    }
    if (examId.value !== null) {
      await store.updateExam(examId.value, payload)
      ElMessage.success('考试信息已保存')
    } else {
      await store.createExam(payload)
      ElMessage.success('考试已创建')
      await router.replace(RoutePaths.adminExamEdit(store.current?.id ?? ''))
    }
  } catch (err) {
    error.value = toErrorMessage(err)
    ElMessage.error(error.value)
  } finally {
    saving.value = false
  }
}

async function searchStudents(keyword: string): Promise<void> {
  studentsLoading.value = true
  try {
    const data = await listOrgStudents({ keyword, page: 1, pageSize: 500 })
    studentOptions.value = data.items
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    studentsLoading.value = false
  }
}

async function loadAssignees(): Promise<void> {
  if (examId.value === null) return
  const rows = await listExamAssignees(examId.value)
  selectedClassIds.value = rows.filter((r) => r.class_id != null).map((r) => r.class_id as number)
  selectedUserIds.value = rows.filter((r) => r.user_id != null).map((r) => r.user_id as number)
  const missing = rows
    .filter((r) => r.user_id != null && r.username)
    .map((r) => ({
      id: r.user_id as number,
      username: r.username as string,
      email: '',
      role: 'student' as const,
      org_id: 0,
      is_active: true,
    }))
  if (missing.length) {
    const known = new Set(studentOptions.value.map((s) => s.id))
    studentOptions.value = [...studentOptions.value, ...missing.filter((s) => !known.has(s.id))]
  }
}

async function loadParticipants(): Promise<void> {
  if (examId.value === null) return
  participants.value = await listExamParticipants(examId.value)
}

async function loadChannels(): Promise<void> {
  if (examId.value === null) return
  channels.value = await listExamAccessChannels(examId.value)
}

async function handleSaveAssignees(): Promise<void> {
  if (examId.value === null) return
  assigneeSaving.value = true
  try {
    await replaceExamAssignees(examId.value, {
      class_ids: selectedClassIds.value,
      user_ids: selectedUserIds.value,
    })
    ElMessage.success('参加范围已保存')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    assigneeSaving.value = false
  }
}

function absoluteEntryUrl(path: string): string {
  if (path.startsWith('http')) return path
  return `${window.location.origin}${path.startsWith('/') ? path : `/${path}`}`
}

async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch {
    ElMessage.error('复制失败，请手动选择文本')
  }
}

async function handleRegenerate(row: ExamAccessChannel): Promise<void> {
  if (examId.value === null) return
  try {
    await ElMessageBox.confirm(
      '重生成后旧链接与考试码立即失效，确定继续？',
      '重生成入口',
      { confirmButtonText: '重生成', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }
  regeneratingId.value = row.id
  try {
    const channel = await regenerateExamAccessChannel(examId.value, row.id)
    freshChannels.value = [
      channel,
      ...freshChannels.value.filter((c) => c.class_id !== channel.class_id || c.id === channel.id),
    ]
    await loadChannels()
    ElMessage.success('已生成新入口，请立即复制')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    regeneratingId.value = null
  }
}

async function handlePublish(): Promise<void> {
  if (examId.value === null) return

  if (examQuestions.value.length === 0) {
    ElMessage.error('考试没有题目，无法发布')
    return
  }
  const windowErrors = validateExamPublishWindow({
    starts_at: form.starts_at,
    ends_at: form.ends_at,
  })
  if (windowErrors.length > 0) {
    ElMessage.error(windowErrors[0] as string)
    return
  }

  try {
    await ElMessageBox.confirm(
      '发布后不能再修改组卷与考试信息，确定发布吗？',
      '发布考试',
      { confirmButtonText: '发布', cancelButtonText: '取消', type: 'warning' },
    )
  } catch {
    return
  }

  try {
    const result = await store.publish(examId.value)
    freshChannels.value = result.access_channels ?? []
    await Promise.all([loadExamQuestions(), loadParticipants(), loadChannels()])
    ElMessage.success('考试已发布，请复制考试码或链接')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

function goBack(): void {
  void router.push(RoutePaths.adminExams)
}

async function handleReleaseScores(): Promise<void> {
  if (examId.value === null) return
  try {
    await ElMessageBox.confirm('公布后学生可查看分数与答题明细。确定公布？', '公布成绩', {
      confirmButtonText: '公布',
      cancelButtonText: '取消',
      type: 'warning',
    })
  } catch {
    return
  }
  saving.value = true
  try {
    const exam = await publishExamScores(examId.value)
    form.scores_published = Boolean(exam.scores_published)
    if (store.current) store.current.scores_published = exam.scores_published
    ElMessage.success('成绩已公布')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

async function handleBroadcast(): Promise<void> {
  if (examId.value === null) return
  const body = broadcastBody.value.trim()
  if (!body) {
    ElMessage.warning('请输入广播内容')
    return
  }
  broadcasting.value = true
  try {
    const { createExamBroadcast } = await import('@/api/exams')
    await createExamBroadcast(examId.value, body)
    broadcastBody.value = ''
    ElMessage.success('已发送考试广播')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    broadcasting.value = false
  }
}

async function handleSaveFocusLimit(): Promise<void> {
  if (examId.value === null) return
  saving.value = true
  try {
    await store.updateExam(examId.value, {
      focus_leave_limit: form.focus_leave_limit > 0 ? form.focus_leave_limit : null,
    })
    ElMessage.success('切屏阈值已保存')
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

function resetForm(): void {
  form.title = ''
  form.description = ''
  form.duration_minutes = 60
  form.scores_published = false
  form.focus_leave_limit = 0
  const [starts, ends] = defaultScheduleRange(form.duration_minutes)
  form.starts_at = starts.toISOString()
  form.ends_at = ends.toISOString()
  examCategoryIds.value = []
  examQuestions.value = []
  selectedClassIds.value = []
  selectedUserIds.value = []
  participants.value = []
  channels.value = []
  freshChannels.value = []
  error.value = ''
}

async function loadForRoute(): Promise<void> {
  loading.value = true
  error.value = ''

  try {
    if (isEditing.value && examId.value !== null) {
      const exam = await store.fetchDetail(examId.value)
      form.title = exam.title
      form.description = exam.description ?? ''
      form.duration_minutes = exam.duration_minutes
      form.starts_at = exam.starts_at
      form.ends_at = exam.ends_at
      form.scores_published = Boolean(exam.scores_published)
      form.focus_leave_limit = exam.focus_leave_limit ?? 0
      examCategoryIds.value = exam.category_ids ?? exam.categories?.map((c) => c.id) ?? []

      await loadExamQuestions()
      if (exam.status === 'PUBLISHED') {
        await Promise.all([loadParticipants(), loadChannels()])
      } else {
        await loadAssignees()
      }
    } else {
      // /admin/exams/new reuses this component: clear stale edit state so a
      // second exam starts from a blank form instead of the previous exam.
      store.clearCurrent()
      resetForm()
    }

    const [tagItems, stageItems, categoryItems, templates, rooms] = await Promise.all([
      listTags(),
      listLearningStages().catch(() => [] as LearningStage[]),
      listExamCategories().catch(() => [] as ExamCategory[]),
      listPaperTemplates().catch(() => [] as PaperTemplate[]),
      listClasses().catch(() => [] as ClassRoom[]),
      loadPicker(),
      searchStudents(''),
    ])
    classOptions.value = rooms
    tags.value = tagItems
    stages.value = stageItems.filter((stage) => stage.is_active)
    categories.value = categoryItems.filter(
      (category) => category.is_active || examCategoryIds.value.includes(category.id),
    )
    paperTemplates.value = templates
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadForRoute()
})

// Same component instance serves both /new and /:id/edit, so reload on
// param change instead of only on mount.
watch(examId, () => {
  void loadForRoute()
})
</script>

<style scoped lang="scss">
.exam-editor {
  &__card {
    margin-bottom: var(--ts-space-lg);
  }

  &__card-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }

  &__total {
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__picker {
    margin-top: var(--ts-space-md);
  }

  &__dialog-copy {
    margin: 0 0 var(--ts-space-md);
    color: var(--ts-text-secondary);
  }

  &__rule-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--ts-space-sm);
    margin-top: var(--ts-space-md);
    color: var(--ts-text-secondary);
  }

  &__preview {
    margin-top: var(--ts-space-md);
  }

  &__preview-list {
    max-height: 180px;
    overflow: auto;
    margin-top: 8px;
    font-size: 13px;
    line-height: 1.6;
  }

  &__history {
    margin-top: var(--ts-space-md);
  }

  &__actions {
    display: flex;
    justify-content: flex-end;
    gap: var(--ts-space-sm);
    margin-top: var(--ts-space-md);
  }

  &__hint {
    margin-left: var(--ts-space-sm);
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__mono {
    font-family: var(--ts-font-mono, ui-monospace, monospace);
    font-size: 12px;
    word-break: break-all;
  }

  &__publish {
    display: flex;
    justify-content: center;
    padding-bottom: var(--ts-space-xl);
  }
}
</style>
