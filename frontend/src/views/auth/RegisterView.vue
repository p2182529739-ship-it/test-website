/**
 * Student registration: phone as login; id_card matches roster.
 */

<template>
  <div class="register-view">
    <div class="register-view__shell">
      <div class="register-view__head rise">
        <span class="register-view__logo"><el-icon><EditPen /></el-icon></span>
        <h1 class="register-view__heading">学生注册</h1>
        <p class="register-view__sub">注册成功即可用手机号登录；老师审核后会加入花名册</p>
      </div>

      <el-card class="register-view__card rise" shadow="never" style="--d: 80ms">
        <el-form ref="formRef" :model="form" :rules="rules" size="large" @submit.prevent="handleSubmit">
          <el-form-item prop="real_name" class="register-view__field">
            <TsField label="姓名" :filled="!!form.real_name" required>
              <el-input v-model="form.real_name" autocomplete="name" />
            </TsField>
          </el-form-item>

          <el-form-item prop="id_card" class="register-view__field">
            <TsField label="身份证号" hint="作为身份标识；老师审核后写入花名册" :filled="!!form.id_card" required>
              <el-input v-model="form.id_card" maxlength="18" autocomplete="off" :prefix-icon="User" />
            </TsField>
          </el-form-item>

          <el-form-item prop="class_id" class="register-view__field">
            <TsField label="班级" :filled="!!form.class_id" required>
              <el-select
                v-model="form.class_id"
                placeholder=" "
                style="width: 100%"
                :loading="classesLoading"
              >
                <el-option v-for="item in classes" :key="item.id" :label="item.name" :value="item.id" />
              </el-select>
            </TsField>
          </el-form-item>

          <el-form-item prop="phone" class="register-view__field">
            <TsField label="手机号码" hint="注册成功后作为登录账号" :filled="!!form.phone" required>
              <el-input v-model="form.phone" autocomplete="username" maxlength="11" />
            </TsField>
          </el-form-item>

          <el-form-item prop="password" class="register-view__field">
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

          <el-form-item prop="confirmPassword" class="register-view__field">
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
            class="register-view__error"
            :title="errorMessage"
            type="error"
            show-icon
            :closable="false"
          />

          <el-button
            class="register-view__submit"
            type="primary"
            native-type="submit"
            :loading="submitting"
            :disabled="submitting"
          >
            提交注册
          </el-button>

          <div class="register-view__footer">
            已有账号？
            <el-link type="primary" @click="goLogin">返回登录</el-link>
            <span class="register-view__sep">·</span>
            <el-link type="primary" @click="goAdminRegister">管理员注册</el-link>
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

import { toErrorMessage } from '@/api/errors'
import { listPublicClasses } from '@/api/students'
import type { PublicClassOption } from '@/api/types'
import TsField from '@/components/form/TsField.vue'
import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'
import { validateRegisterInput } from '@/utils/validation'

const auth = useAuthStore()
const router = useRouter()

const formRef = ref<FormInstance>()
const submitting = ref(false)
const errorMessage = ref('')
const classes = ref<PublicClassOption[]>([])
const classesLoading = ref(false)

const form = reactive({
  real_name: '',
  id_card: '',
  class_id: null as number | null,
  phone: '',
  password: '',
  confirmPassword: '',
})

const rules: FormRules = {
  real_name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  id_card: [{ required: true, message: '请输入身份证号', trigger: 'blur' }],
  class_id: [{ required: true, message: '请选择班级', trigger: 'change' }],
  phone: [{ required: true, message: '请输入手机号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
  confirmPassword: [
    { required: true, message: '请再次输入密码', trigger: 'blur' },
    {
      validator: (_rule, value: string, callback: (error?: Error) => void) => {
        if (value !== form.password) callback(new Error('两次输入的密码不一致'))
        else callback()
      },
      trigger: 'blur',
    },
  ],
}

async function loadClasses(): Promise<void> {
  classesLoading.value = true
  try {
    classes.value = await listPublicClasses()
    if (!classes.value.length) {
      errorMessage.value = '暂无班级，请联系管理员先创建班级'
    }
  } catch (error) {
    errorMessage.value = toErrorMessage(error)
  } finally {
    classesLoading.value = false
  }
}

async function handleSubmit(): Promise<void> {
  if (submitting.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  const payload = {
    password: form.password,
    real_name: form.real_name.trim(),
    phone: form.phone.trim(),
    id_card: form.id_card.trim().toUpperCase(),
    class_id: Number(form.class_id),
  }
  const errors = validateRegisterInput(payload)
  if (errors.length > 0) {
    errorMessage.value = errors[0] as string
    return
  }

  submitting.value = true
  errorMessage.value = ''
  try {
    const result = await auth.register(payload)
    ElMessage.success(
      result.is_active ? '注册成功，请使用手机号登录' : '已提交，等待管理员审核通过后再登录',
    )
    await router.replace(RoutePaths.login)
  } catch (error) {
    errorMessage.value = toErrorMessage(error)
  } finally {
    submitting.value = false
  }
}

function goLogin(): void {
  void router.push(RoutePaths.login)
}

function goAdminRegister(): void {
  void router.push(RoutePaths.registerAdmin)
}

onMounted(() => {
  void loadClasses()
})
</script>

<style scoped lang="scss">
.register-view {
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
