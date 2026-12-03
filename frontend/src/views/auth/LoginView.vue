/**
 * Login page — quiet exam-paper split.
 *
 * Left: plain statement of what the product does. Right: the form card,
 * full width. No decorative preview. Entrance is one fade-rise;
 * controls add their own focus/press motion.
 */

<template>
  <div class="auth-view">
    <div class="auth-view__shell">
      <!-- Statement side -->
      <section class="auth-view__brand">
        <div class="auth-view__brand-inner">
          <div class="auth-view__logo-row rise" style="--d: 0ms">
            <span class="auth-view__logo"><el-icon><Reading /></el-icon></span>
            <span class="auth-view__logo-text">Test WebSite</span>
            <span class="auth-view__version">v2.0</span>
          </div>

          <h1 class="auth-view__headline rise" style="--d: 60ms"> 粤嵌学习平台 </h1>
          <p class="auth-view__sub rise" style="--d: 120ms">
            未来的工程师们,欢迎来到粤嵌科技
          </p>

          <dl class="auth-view__facts rise" style="--d: 180ms">
            <div class="auth-view__fact">
              <dt>作答</dt>
              <dd class="auth-view__fact-tags"><span>限时作答</span><span>自动保存</span></dd>
            </div>
            <div class="auth-view__fact">
              <dt>阅卷</dt>
              <dd>客观题自动判分</dd>
            </div>
            <div class="auth-view__fact">
              <dt>题型</dt>
              <dd>选择、判断、填空、编程</dd>
            </div>
          </dl>
        </div>
      </section>

      <!-- Form side -->
      <section class="auth-view__panel">
        <el-card class="auth-view__card rise" shadow="never" style="--d: 100ms">
          <div class="auth-view__intro">
            <h2 class="auth-view__heading">登录</h2>
          </div>

          <el-form
            ref="formRef"
            :model="form"
            :rules="rules"
            size="large"
            class="auth-view__form"
            @submit.prevent="handleSubmit"
          >
            <el-form-item prop="username" class="auth-view__field">
              <TsField label="手机号 / 账号" hint="学生用手机号登录" :filled="!!form.username" required>
                <el-input
                  ref="usernameInputRef"
                  v-model="form.username"
                  class="auth-view__input"
                  autocomplete="username"
                  :prefix-icon="User"
                />
              </TsField>
            </el-form-item>

            <el-form-item prop="password" class="auth-view__field">
              <TsField label="密码" :filled="!!form.password" required>
                <el-input
                  v-model="form.password"
                  class="auth-view__input"
                  type="password"
                  autocomplete="current-password"
                  show-password
                  :prefix-icon="Lock"
                  @keyup.enter="handleSubmit"
                />
              </TsField>
            </el-form-item>

            <el-alert
              v-if="errorMessage"
              class="auth-view__error"
              :title="errorMessage"
              type="error"
              show-icon
              :closable="false"
            />

            <el-button
              class="auth-view__submit"
              type="primary"
              native-type="submit"
              :loading="submitting"
              :disabled="submitting"
            >
              {{ submitting ? '登录中…' : '登录' }}
            </el-button>

            <div class="auth-view__footer">
              还没有账号？
              <el-link type="primary" @click="goRegister">学生注册</el-link>
              <span class="auth-view__sep">·</span>
              <el-link type="primary" @click="goAdminRegister">管理员注册</el-link>
            </div>
          </el-form>
        </el-card>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Lock, Reading, User } from '@element-plus/icons-vue'
import type { FormInstance, FormRules, InputInstance } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { toErrorMessage } from '@/api/errors'
import TsField from '@/components/form/TsField.vue'
import { RoutePaths } from '@/router/routes'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const formRef = ref<FormInstance>()
const usernameInputRef = ref<InputInstance>()
const submitting = ref(false)
const errorMessage = ref('')

const form = reactive({ username: '', password: '' })

const rules: FormRules = {
  username: [{ required: true, message: '请输入手机号或账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function handleSubmit(): Promise<void> {
  if (submitting.value) return
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return
  submitting.value = true
  errorMessage.value = ''
  try {
    await auth.login({ username: form.username.trim(), password: form.password })
    const redirect = route.query.redirect
    const target = typeof redirect === 'string' && redirect ? redirect : RoutePaths.home
    await router.replace(target)
  } catch (error) {
    errorMessage.value = toErrorMessage(error)
  } finally {
    submitting.value = false
  }
}

function goRegister(): void {
  void router.push(RoutePaths.register)
}

function goAdminRegister(): void {
  void router.push(RoutePaths.registerAdmin)
}

onMounted(() => {
  usernameInputRef.value?.focus()
}
)
</script>

<style scoped lang="scss">
.auth-view {
  width: 100%;
  min-height: 100dvh;
  display: flex;
  align-items: stretch;
  justify-content: center;
  background: var(--ts-bg-page);

  &__shell {
    width: 100%;
    max-width: 1120px;
    margin: 0 auto;
    padding: clamp(24px, 4vw, 64px) clamp(16px, 3vw, 40px);
    display: grid;
    grid-template-columns: 1fr 400px;
    gap: clamp(24px, 4vw, 64px);
    align-items: center;
  }

  /* ----- statement side ----- */
  &__brand-inner {
    max-width: 480px;
  }

  &__logo-row {
    display: flex;
    align-items: center;
    gap: 10px;
  }

  &__logo {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 32px;
    height: 32px;
    font-size: 18px;
    color: #fff;
    background: var(--ts-accent);
    border-radius: 8px;
  }

  &__logo-text {
    font-size: 16px;
    font-weight: 600;
    letter-spacing: -0.01em;
  }

  &__version {
    font-size: 12px;
    color: var(--ts-text-muted);
  }

  &__headline {
    margin: 24px 0 0;
    font-size: clamp(32px, 4vw, 48px);
    line-height: 1.15;
    font-weight: 500;
    letter-spacing: -0.02em;
    color: var(--ts-text-primary);
    text-wrap: balance;
  }

  &__sub {
    margin: 12px 0 0;
    font-size: 14px;
    line-height: 1.6;
    color: var(--ts-text-secondary);
    max-width: 42ch;
  }

  &__facts {
    display: grid;
    gap: 0;
    margin: 28px 0 0;
    border-top: 0.5px solid var(--ts-border-color);
  }

  &__fact {
    display: flex;
    align-items: baseline;
    gap: 16px;
    padding: 10px 0;
    margin: 0;
    border-bottom: 0.5px solid var(--ts-border-color);

    dt {
      width: 40px;
      flex-shrink: 0;
      font-size: 13px;
      color: var(--ts-text-muted);
    }

    dd {
      margin: 0;
      font-size: 13px;
      color: var(--ts-text-regular);
    }
  }

  &__fact-tags {
    display: flex;
    gap: 8px;
  }

  &__fact-tags span {
    padding: 2px 8px;
    font-size: 12px;
    line-height: 1.5;
    color: var(--ts-text-regular);
    background: var(--ts-bg-raised);
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
  }

  /* ----- form side ----- */
  &__panel {
    display: flex;
    flex-direction: column;
    width: 100%;
  }

  &__card {
    width: 100%;
    max-width: 400px;
    margin-inline: auto;
    padding: 24px;
    border-radius: 12px;
    transition:
      border-color var(--ts-duration-fast) ease,
      box-shadow var(--ts-duration-base) var(--ts-ease-out),
      transform var(--ts-duration-base) var(--ts-ease-out);

    &:hover {
      transform: translateY(-2px);
    }
  }

  &__intro {
    margin-bottom: 16px;
  }

  &__heading {
    margin: 0;
    font-size: 20px;
    font-weight: 600;
    letter-spacing: -0.01em;
    text-wrap: balance;
  }

  &__form {
    width: 100%;
  }

  /* Fixed control geometry: both fields and the submit button share
     one width and one height, suffix icons included. */
  &__field {
    margin-bottom: 10px;

    :deep(.el-form-item__content) {
      display: block;
    }
  }

  &__input {
    display: block;
    width: 100%;
    height: 48px;

    :deep(.el-input__wrapper) {
      width: 100%;
      height: 48px;
      padding-inline: 12px;
      box-sizing: border-box;
      transition:
        box-shadow var(--ts-duration-fast) ease,
        background-color var(--ts-duration-fast) ease,
        transform var(--ts-duration-fast) var(--ts-ease-out);
    }

    :deep(.el-input__wrapper.is-focus) {
      transform: translateY(-1px);
    }

    /* Suffix (password peek) gets a fixed slot so the field never
       grows wider than its sibling without one. */
    :deep(.el-input__suffix) {
      width: 30px;
      justify-content: center;
    }

    :deep(.el-input__suffix-inner) {
      display: inline-flex;
    }

    :deep(.el-input__password) {
      border-radius: 6px;
      transition:
        background-color var(--ts-duration-fast) ease,
        transform var(--ts-duration-fast) var(--ts-ease-out);

      &:hover {
        background: var(--ts-bg-raised);
      }

      &:active {
        transform: scale(0.9);
      }
    }
  }

  &__error {
    margin-bottom: 12px;
    border-radius: 8px;
    animation: auth-shake 0.3s var(--ts-ease-out);
  }

  &__submit {
    width: 100%;
    height: 48px;
    margin-top: 8px;
    font-size: 15px;
    border-radius: 8px;
    transition:
      background-color var(--ts-duration-fast) ease,
      box-shadow var(--ts-duration-fast) ease,
      transform var(--ts-duration-fast) var(--ts-ease-out),
      filter var(--ts-duration-fast) ease;

    &:not(.is-disabled):hover {
      filter: brightness(1.06);
    }

    &:not(.is-disabled):active {
      transform: scale(0.98);
    }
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

/* one entrance: short fade + 8px rise, small stagger */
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

/* Short shake for the error alert when it appears. No color involved. */
@keyframes auth-shake {
  0%,
  100% {
    transform: translateX(0);
  }
  25% {
    transform: translateX(-4px);
  }
  75% {
    transform: translateX(4px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .rise {
    opacity: 1;
    animation: none;
  }
}

/* ---------- responsive ---------- */
@media (max-width: 960px) {
  .auth-view__shell {
    grid-template-columns: 1fr;
    max-width: 480px;
    gap: 24px;
  }

  .auth-view__brand-inner {
    max-width: none;
  }

  .auth-view__card {
    max-width: none;
  }
}
</style>
