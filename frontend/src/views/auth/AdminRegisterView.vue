/**
 * Administrator registration — all profile fields required; login uses account + password.
 */

<template>
  <div class="admin-register">
    <div class="admin-register__shell">
      <div class="admin-register__head rise">
        <span class="admin-register__logo"><el-icon><EditPen /></el-icon></span>
        <h1 class="admin-register__heading">管理员注册</h1>
        <p class="admin-register__sub">请填写完整资料并选择部门；需主管部门审核通过后才能登录</p>
      </div>

      <el-card class="admin-register__card rise" shadow="never" style="--d: 80ms">
        <el-form ref="formRef" :model="form" :rules="rules" size="large" @submit.prevent="handleSubmit">
          <el-form-item prop="account" class="admin-register__field">
            <TsField label="账号" hint="3-50 位字母、数字或下划线" :filled="!!form.account" required>
              <el-input v-model="form.account" autocomplete="username" :prefix-icon="User" />
            </TsField>
          </el-form-item>

          <el-form-item prop="real_name" class="admin-register__field">
            <TsField label="姓名" :filled="!!form.real_name" required>
              <el-input v-model="form.real_name" autocomplete="name" />
            </TsField>
          </el-form-item>

          <el-form-item prop="phone" class="admin-register__field">
            <TsField label="手机号" :filled="!!form.phone" required>
              <el-input v-model="form.phone" autocomplete="tel" maxlength="11" />
            </TsField>
          </el-form-item>

          <el-form-item prop="id_card" class="admin-register__field">
            <TsField label="身份证号" :filled="!!form.id_card" required>
              <el-input v-model="form.id_card" maxlength="18" />
            </TsField>
          </el-form-item>

          <el-form-item prop="department_id" class="admin-register__field">
            <TsField label="部门" :filled="!!form.department_id" required>
              <el-select
                v-model="form.department_id"
                placeholder=" "
                style="width: 100%"
                :loading="departmentsLoading"
              >
                <el-option
                  v-for="dept in departments"
                  :key="dept.id"
                  :label="dept.is_supervisory ? `${dept.name}（最高级）` : dept.name"
                  :value="dept.id"
                />
              </el-select>
            </TsField>
          </el-form-item>

          <el-form-item prop="password" class="admin-register__field">
            <TsField label="密码" hint="至少 8 位" :filled="!!form.password" required>
              <el-input
                v-model="form.password"
                type="password"
                autocomplete="new-password"
                show-password
                :prefix-icon="Lock"
              />
            </TsField>
          </el-form-item>

          <el-form-item prop="confirmPassword" class="admin-register__field">
            <TsField label="确认密码" :filled="!!form.confirmPassword" required>
              <el-input
                v-model="form.confirmPassword"
                type="password"
                autocomplete="new-password"
                show-password
                :prefix-icon="Lock"
                @keyup.enter="handleSubmit"
              />
            </TsField>
          </el-form-item>

          <el-alert
            v-if="errorMessage"
            class="admin-register__error"
            :title="errorMessage"
            type="error"
            show-icon
            :closable="false"
          />

          <el-button
            class="admin-register__submit"
            type="primary"
            native-type="submit"
            :loading="submitting"
            :disabled="submitting"
          >
            注册管理员
          </el-button>

          <div class="admin-register__footer">
            已有账号？
            <el-link type="primary" @click="goLogin">返回登录</el-link>
            <span class="admin-register__sep">·</span>
            <el-link type="primary" @click="goStudentRegister">学生注册</el-link>
          </div>
        </el-form>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { EditPen, Lock, User } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { listPublicDepartments } from '@/api/departments'
import { toErrorMessage } from '@/api/errors'
import type { Department } from '@/api/types'
import TsField from '@/components/form/TsField.vue'
import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'
import { validateAdminRegisterInput } from '@/utils/validation'

const auth = useAuthStore()
const router = useRouter()

const formRef = ref<FormInstance>()
const submitting = ref(false)
const errorMessage = ref('')
const departments = ref<Department[]>([])
const departmentsLoading = ref(false)

const form = reactive({
  account: '',
  real_name: '',
  phone: '',
  id_card: '',
  department_id: null as number | null,
  password: '',
  confirmPassword: '',
})

const rules: FormRules = {
  account: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  real_name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  phone: [{ required: true, message: '请输入手机号', trigger: 'blur' }],
  id_card: [{ required: true, message: '请输入身份证号', trigger: 'blur' }],
  department_id: [{ required: true, message: '请选择部门', trigger: 'change' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  confirmPassword: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback: (error?: Error) => void) => {
        if (value !== form.password) {
          callback(new Error('两次输入的密码不一致'))
        } else {
          callback()
        }
      },
      trigger: 'blur',
    },
  ],
}

async function loadDepartments(): Promise<void> {
  departmentsLoading.value = true
  try {
    departments.value = await listPublicDepartments()
  } catch (error) {
    errorMessage.value = toErrorMessage(error)
  } finally {
    departmentsLoading.value = false
  }
}

async function handleSubmit(): Promise<void> {
  if (submitting.value) return

  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  const payload = {
    account: form.account.trim(),
    password: form.password,
    real_name: form.real_name.trim(),
    phone: form.phone.trim(),
    id_card: form.id_card.trim().toUpperCase(),
    department_id: Number(form.department_id),
  }
  const errors = validateAdminRegisterInput(payload)
  if (errors.length > 0) {
    errorMessage.value = errors[0] as string
    return
  }

  submitting.value = true
  errorMessage.value = ''

  try {
    const created = await auth.registerAdmin(payload)
    if (created.status === 'APPROVED') {
      ElMessage.success('管理员注册成功，请使用账号密码登录')
    } else {
      ElMessage.success('已提交注册申请，请等待主管部门审核通过后再登录')
    }
    await router.replace(RoutePaths.login)
  } catch (error) {
    errorMessage.value = toErrorMessage(error)
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  void loadDepartments()
})


function goLogin(): void {
  void router.push(RoutePaths.login)
}

function goStudentRegister(): void {
  void router.push(RoutePaths.register)
}
</script>

<style scoped lang="scss">
.admin-register {
  width: 100%;
  min-height: 100dvh;
  display: flex;
  justify-content: center;
  padding: clamp(24px, 4vw, 56px) 16px;
  background: var(--ts-bg-page);

  &__shell {
    width: 100%;
    max-width: 460px;
  }

  &__head {
    margin-bottom: 20px;
    text-align: left;
  }

  &__logo {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    margin-bottom: 12px;
    font-size: 17px;
    color: #fff;
    background: var(--ts-accent);
    border-radius: 8px;
  }

  &__heading {
    margin: 0;
    font-size: 22px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  &__sub {
    margin: 6px 0 0;
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__card {
    padding: 24px;
    border-radius: 12px;
  }

  &__field {
    margin-bottom: 10px;
  }

  &__error {
    margin-bottom: 12px;
    border-radius: 8px;
  }

  &__submit {
    width: 100%;
    height: 44px;
    margin-top: 8px;
    font-size: 15px;
    border-radius: 8px;
  }

  &__footer {
    margin-top: 16px;
    text-align: center;
    font-size: 13px;
    color: var(--ts-text-secondary);
  }

  &__sep {
    margin: 0 6px;
    color: var(--ts-text-muted);
  }
}

.rise {
  opacity: 0;
  animation: auth-rise 0.45s var(--ts-ease-out) forwards;
  animation-delay: var(--d, 0ms);
}

@keyframes auth-rise {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@media (prefers-reduced-motion: reduce) {
  .rise {
    opacity: 1;
    animation: none;
  }
}
</style>
