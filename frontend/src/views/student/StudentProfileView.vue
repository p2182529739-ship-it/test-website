/**
 * Student personal profile: edit name/phone; class change requires admin approval.
 */

<template>
  <div class="ts-page">
    <header class="ts-page-header">
      <div>
        <h2 class="ts-page-title">个人资料</h2>
      </div>
    </header>

    <el-card v-loading="loading" shadow="never">
      <el-form v-if="profile" label-position="top" style="max-width: 480px">
        <el-form-item label="身份证号">
          <el-input :model-value="profile.id_card || '—'" disabled />
        </el-form-item>
        <el-form-item label="姓名" required>
          <el-input v-model="form.real_name" />
        </el-form-item>
        <el-form-item label="手机号码（登录账号）" required>
          <el-input v-model="form.phone" maxlength="11" />
        </el-form-item>
        <el-form-item label="当前班级">
          <el-input :model-value="profile.class_name || '待选择'" disabled />
        </el-form-item>
        <el-button type="primary" :loading="saving" @click="saveProfile">保存资料</el-button>
      </el-form>
    </el-card>

    <el-card shadow="never" style="margin-top: 16px">
      <template #header>
        <span>申请更换班级</span>
      </template>
      <el-alert
        v-if="profile?.pending_class_change"
        type="warning"
        show-icon
        :closable="false"
        :title="`待审核：${profile.pending_class_change.from_class_name || '待选择'} → ${profile.pending_class_change.to_class_name}`"
        style="margin-bottom: 12px"
      />
      <div class="profile-class-row">
        <el-select
          v-model="toClassId"
          placeholder="选择目标班级"
          style="min-width: 220px"
          :disabled="Boolean(profile?.pending_class_change)"
        >
          <el-option
            v-for="item in classOptions"
            :key="item.id"
            :label="item.name"
            :value="item.id"
            :disabled="item.id === profile?.class_id"
          />
        </el-select>
        <el-button
          type="primary"
          :loading="requesting"
          :disabled="Boolean(profile?.pending_class_change) || !toClassId"
          @click="submitClassChange"
        >
          提交改班申请
        </el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ElMessage } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import { toErrorMessage } from '@/api/errors'
import {
  fetchStudentProfile,
  listPublicClasses,
  requestClassChange,
  updateStudentProfile,
} from '@/api/students'
import type { PublicClassOption, StudentProfile } from '@/api/types'

const loading = ref(false)
const saving = ref(false)
const requesting = ref(false)
const profile = ref<StudentProfile | null>(null)
const classes = ref<PublicClassOption[]>([])
const toClassId = ref<number | null>(null)
const form = reactive({ real_name: '', phone: '' })

const classOptions = computed(() => classes.value)

async function load(): Promise<void> {
  loading.value = true
  try {
    const [me, list] = await Promise.all([fetchStudentProfile(), listPublicClasses()])
    profile.value = me
    classes.value = list
    form.real_name = me.real_name
    form.phone = me.phone
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    loading.value = false
  }
}

async function saveProfile(): Promise<void> {
  saving.value = true
  try {
    profile.value = await updateStudentProfile({
      real_name: form.real_name.trim(),
      phone: form.phone.trim(),
    })
    ElMessage.success('资料已保存')
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    saving.value = false
  }
}

async function submitClassChange(): Promise<void> {
  if (!toClassId.value) return
  requesting.value = true
  try {
    await requestClassChange(toClassId.value)
    ElMessage.success('改班申请已提交，等待管理员审核')
    toClassId.value = null
    await load()
  } catch (error) {
    ElMessage.error(toErrorMessage(error))
  } finally {
    requesting.value = false
  }
}

onMounted(() => {
  void load()
})
</script>

<style scoped>
.profile-class-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: center;
}
</style>
