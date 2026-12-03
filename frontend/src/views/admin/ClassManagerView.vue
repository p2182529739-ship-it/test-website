/**
 * Admin class roster: rename classes, assign academic/instructor staff, manage members.
 */

<template>
  <div class="ts-page class-manager">
    <div class="ts-page-header">
      <div>
        <h2 class="ts-page-title">班级管理</h2>
        <p class="ts-page-subtitle">{{ classes.length }} 个班级 · 学校/专业在学生资料中维护</p>
      </div>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建班级</el-button>
    </div>

    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" />

    <div class="class-manager__panels">
      <el-card v-loading="loading" shadow="never" class="ts-table-card class-manager__panel">
        <el-empty v-if="!loading && classes.length === 0" description="暂无班级" />
        <el-table
          v-else
          :data="classes"
          highlight-current-row
          size="small"
          class="class-manager__table"
          height="100%"
          style="width: 100%"
          @current-change="handleSelectClass"
        >
          <el-table-column prop="name" label="班级" min-width="100" show-overflow-tooltip />
          <el-table-column prop="member_count" label="人数" width="56" align="center" />
          <el-table-column label="教务老师" min-width="90" show-overflow-tooltip>
            <template #default="{ row }">{{ formatStaff(row.academic_staff) }}</template>
          </el-table-column>
          <el-table-column label="讲师" min-width="90" show-overflow-tooltip>
            <template #default="{ row }">{{ formatStaff(row.instructor_staff) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="108" align="center" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" size="small" @click.stop="openEdit(row)">编辑</el-button>
              <el-popconfirm
                title="确认删除该班级？需先移出学生；历史改班记录会清理。"
                confirm-button-text="删除"
                cancel-button-text="取消"
                @confirm="handleDeleteClass(row)"
              >
                <template #reference>
                  <el-button link type="danger" size="small" @click.stop>删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card v-loading="membersLoading" shadow="never" class="ts-table-card class-manager__panel">
        <template #header>
          <div class="class-manager__header">
            <span>{{ selectedClass ? `${selectedClass.name} · 成员` : '选择班级查看成员' }}</span>
            <el-button
              type="primary"
              size="small"
              :disabled="!selectedClass"
              :icon="Plus"
              @click="openAddMembers"
            >
              添加学生
            </el-button>
          </div>
        </template>

        <div class="class-manager__members">
          <el-empty v-if="!selectedClass" description="请先选择左侧班级" />
          <el-empty v-else-if="!membersLoading && members.length === 0" description="暂无成员" />
          <template v-else>
            <div class="class-manager__table-stage">
              <Transition :name="membersFlipName" mode="out-in">
                <div :key="membersPage" class="class-manager__table-frame">
                  <el-table
                    :data="pagedMembers"
                    size="small"
                    class="class-manager__table"
                    height="100%"
                    style="width: 100%"
                  >
                    <el-table-column prop="real_name" label="姓名" width="72" show-overflow-tooltip>
                      <template #default="{ row }">{{ row.real_name || '—' }}</template>
                    </el-table-column>
                    <el-table-column prop="phone" label="手机号" width="118" show-overflow-tooltip>
                      <template #default="{ row }">{{ row.phone || '—' }}</template>
                    </el-table-column>
                    <el-table-column prop="school_name" label="学校" min-width="110" show-overflow-tooltip>
                      <template #default="{ row }">{{ row.school_name || '—' }}</template>
                    </el-table-column>
                    <el-table-column prop="major_name" label="专业" min-width="120" show-overflow-tooltip>
                      <template #default="{ row }">{{ row.major_name || '—' }}</template>
                    </el-table-column>
                    <el-table-column label="操作" width="64" align="center" fixed="right">
                      <template #default="{ row }">
                        <el-popconfirm
                          title="确认移出该学生？"
                          confirm-button-text="移出"
                          cancel-button-text="取消"
                          @confirm="handleRemoveMember(row)"
                        >
                          <template #reference>
                            <el-button link type="danger" size="small">移出</el-button>
                          </template>
                        </el-popconfirm>
                      </template>
                    </el-table-column>
                  </el-table>
                </div>
              </Transition>
            </div>
            <div class="class-manager__pager">
              <span>共 {{ members.length }} 人</span>
              <el-pagination
                layout="prev, pager, next"
                :total="members.length"
                :current-page="membersPage"
                :page-size="membersPageSize"
                @current-change="handleMembersPage"
              />
            </div>
          </template>
        </div>
      </el-card>
    </div>

    <el-dialog
      v-model="editorVisible"
      :title="editingClass ? '编辑班级' : '新建班级'"
      width="480px"
      @closed="resetEditor"
    >
      <TsField label="班级名称" :filled="!!editorName" required>
        <el-input v-model="editorName" maxlength="255" show-word-limit />
      </TsField>
      <TsField label="教务老师" :filled="editorAcademicIds.length > 0">
        <el-select
          v-model="editorAcademicIds"
          multiple
          filterable
          clearable
          style="width: 100%"
          placeholder="选择教务部门管理员"
        >
          <el-option
            v-for="item in academicOptions"
            :key="item.user_id"
            :label="`${item.real_name}（${item.account}）`"
            :value="item.user_id"
          />
        </el-select>
      </TsField>
      <TsField label="讲师" :filled="editorInstructorIds.length > 0">
        <el-select
          v-model="editorInstructorIds"
          multiple
          filterable
          clearable
          style="width: 100%"
          placeholder="选择讲师部门管理员"
        >
          <el-option
            v-for="item in instructorOptions"
            :key="item.user_id"
            :label="`${item.real_name}（${item.account}）`"
            :value="item.user_id"
          />
        </el-select>
      </TsField>
      <template #footer>
        <el-button @click="editorVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSaveClass">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="addVisible" title="添加学生" width="560px" @open="loadStudents">
      <el-input
        v-model="studentKeyword"
        placeholder="搜索学号、姓名或手机号"
        clearable
        style="margin-bottom: 12px"
        @keyup.enter="loadStudents"
        @clear="loadStudents"
      />
      <el-table
        v-loading="studentsLoading"
        :data="students"
        height="320"
        @selection-change="(rows: OrgStudent[]) => (selectedStudentIds = rows.map((r) => r.id))"
      >
        <el-table-column type="selection" width="48" :selectable="(row: OrgStudent) => !memberIdSet.has(row.id)" />
        <el-table-column prop="real_name" label="姓名" min-width="100">
          <template #default="{ row }">{{ row.real_name || '—' }}</template>
        </el-table-column>
        <el-table-column prop="class_name" label="当前班级" min-width="120">
          <template #default="{ row }">{{ row.class_name || '—' }}</template>
        </el-table-column>
        <el-table-column prop="phone" label="手机号" min-width="120">
          <template #default="{ row }">{{ row.phone || '—' }}</template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="selectedStudentIds.length === 0" @click="handleAddMembers">
          添加 {{ selectedStudentIds.length || '' }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { Plus } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  addClassMembers,
  createClass,
  deleteClass,
  listClassMembers,
  listClassStaffOptions,
  listClasses,
  listOrgStudents,
  removeClassMember,
  updateClass,
} from '@/api/orgs'
import type { ClassRoom, ClassStaffMember, ClassStaffOption, OrgStudent } from '@/api/types'
import TsField from '@/components/form/TsField.vue'

const classes = ref<ClassRoom[]>([])
const members = ref<OrgStudent[]>([])
const students = ref<OrgStudent[]>([])
const staffOptions = ref<ClassStaffOption[]>([])
const selectedClass = ref<ClassRoom | null>(null)
const selectedStudentIds = ref<number[]>([])
const editingClass = ref<ClassRoom | null>(null)
const editorName = ref('')
const editorAcademicIds = ref<number[]>([])
const editorInstructorIds = ref<number[]>([])
const studentKeyword = ref('')
const loading = ref(false)
const membersLoading = ref(false)
const studentsLoading = ref(false)
const saving = ref(false)
const editorVisible = ref(false)
const addVisible = ref(false)
const error = ref('')
const membersPage = ref(1)
const membersPageSize = 10
const membersFlipName = ref('ts-flip-next')

const memberIdSet = computed(() => new Set(members.value.map((m) => m.id)))
const academicOptions = computed(() => staffOptions.value.filter((item) => item.department_code === 'ACADEMIC'))
const instructorOptions = computed(() =>
  staffOptions.value.filter((item) => item.department_code === 'INSTRUCTOR'),
)
const pagedMembers = computed(() => {
  const start = (membersPage.value - 1) * membersPageSize
  return members.value.slice(start, start + membersPageSize)
})

function handleMembersPage(next: number): void {
  membersFlipName.value = next >= membersPage.value ? 'ts-flip-next' : 'ts-flip-prev'
  membersPage.value = next
}

function formatStaff(rows: ClassStaffMember[] | undefined): string {
  if (!rows?.length) return '—'
  return rows.map((item) => item.real_name).join('、')
}

async function loadStaffOptions(): Promise<void> {
  try {
    staffOptions.value = await listClassStaffOptions()
  } catch (err) {
    staffOptions.value = []
    ElMessage.error(toErrorMessage(err))
  }
}

async function loadClasses(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    classes.value = await listClasses()
    if (selectedClass.value) {
      const still = classes.value.find((c) => c.id === selectedClass.value?.id)
      selectedClass.value = still ?? null
      if (still) await loadMembers()
      else members.value = []
    }
  } catch (err) {
    error.value = toErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function loadMembers(): Promise<void> {
  if (!selectedClass.value) {
    members.value = []
    membersPage.value = 1
    return
  }
  membersLoading.value = true
  try {
    members.value = await listClassMembers(selectedClass.value.id)
    const maxPage = Math.max(1, Math.ceil(members.value.length / membersPageSize) || 1)
    if (membersPage.value > maxPage) membersPage.value = maxPage
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
    members.value = []
  } finally {
    membersLoading.value = false
  }
}

async function loadStudents(): Promise<void> {
  studentsLoading.value = true
  try {
    const data = await listOrgStudents({
      keyword: studentKeyword.value,
      page: 1,
      pageSize: 500,
    })
    students.value = data.items
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    studentsLoading.value = false
  }
}

function resetEditor(): void {
  editingClass.value = null
  editorName.value = ''
  editorAcademicIds.value = []
  editorInstructorIds.value = []
}

function openCreate(): void {
  resetEditor()
  editorVisible.value = true
}

function openEdit(row: ClassRoom): void {
  editingClass.value = row
  editorName.value = row.name
  editorAcademicIds.value = (row.academic_staff || []).map((item) => item.user_id)
  editorInstructorIds.value = (row.instructor_staff || []).map((item) => item.user_id)
  editorVisible.value = true
}

function openAddMembers(): void {
  selectedStudentIds.value = []
  studentKeyword.value = ''
  addVisible.value = true
}

function handleSelectClass(row: ClassRoom | null): void {
  selectedClass.value = row
  membersPage.value = 1
  void loadMembers()
}

async function handleSaveClass(): Promise<void> {
  const name = editorName.value.trim()
  if (!name) {
    ElMessage.error('班级名称不能为空')
    return
  }
  saving.value = true
  try {
    if (editingClass.value) {
      await updateClass(editingClass.value.id, {
        name,
        academic_user_ids: editorAcademicIds.value,
        instructor_user_ids: editorInstructorIds.value,
      })
      ElMessage.success('班级已更新')
    } else {
      await createClass({
        name,
        academic_user_ids: editorAcademicIds.value,
        instructor_user_ids: editorInstructorIds.value,
      })
      ElMessage.success('班级已创建')
    }
    editorVisible.value = false
    await loadClasses()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

async function handleDeleteClass(row: ClassRoom): Promise<void> {
  try {
    await deleteClass(row.id)
    ElMessage.success('班级已删除')
    if (selectedClass.value?.id === row.id) {
      selectedClass.value = null
      members.value = []
    }
    await loadClasses()
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

async function handleAddMembers(): Promise<void> {
  if (!selectedClass.value || selectedStudentIds.value.length === 0) return
  saving.value = true
  try {
    const result = await addClassMembers(selectedClass.value.id, selectedStudentIds.value)
    ElMessage.success(`已添加 ${result.added} 名学生`)
    addVisible.value = false
    await Promise.all([loadMembers(), loadClasses()])
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  } finally {
    saving.value = false
  }
}

async function handleRemoveMember(row: OrgStudent): Promise<void> {
  if (!selectedClass.value) return
  try {
    await removeClassMember(selectedClass.value.id, row.id)
    ElMessage.success('已移出')
    await Promise.all([loadMembers(), loadClasses()])
  } catch (err) {
    ElMessage.error(toErrorMessage(err))
  }
}

onMounted(() => {
  void Promise.all([loadClasses(), loadStaffOptions()])
})
</script>

<style scoped lang="scss">
.class-manager {
  height: calc(100vh - var(--ts-header-height) - var(--ts-space-lg) - var(--ts-space-xl) - 12px);
  min-height: 0;
  overflow: hidden;
  gap: 12px;
}

.class-manager__panels {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 11fr) minmax(0, 13fr);
  gap: 16px;
}

.class-manager__panel {
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;

  :deep(.el-card__header) {
    flex-shrink: 0;
    padding: 10px 14px;
  }

  :deep(.el-card__body) {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    padding: 0;
    overflow: hidden;
  }

  :deep(.el-empty) {
    padding: 32px 16px;
  }
}

.class-manager__members {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.class-manager__table-stage {
  flex: 1;
  min-height: 0;
  position: relative;
  overflow: hidden;
}

.class-manager__table-frame {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.class-manager__pager {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 8px 12px;
  border-top: 1px solid var(--ts-border-color);
  font-size: 12px;
  color: var(--ts-text-secondary);
}

.class-manager__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
}

.class-manager__table {
  flex: 1;
  font-size: 12.5px;

  :deep(.el-table .cell) {
    padding: 4px 8px;
    line-height: 1.35;
    white-space: nowrap;
  }

  :deep(.el-table th.el-table__cell) {
    font-size: 12px;
    font-weight: 600;
  }

  :deep(.el-table td.el-table__cell) {
    height: 36px;
  }
}

@media (max-width: 960px) {
  .class-manager {
    height: auto;
    overflow: visible;
  }

  .class-manager__panels {
    grid-template-columns: 1fr;
  }

  .class-manager__panel {
    min-height: 320px;
  }
}
</style>
