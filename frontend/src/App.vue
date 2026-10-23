<script setup lang="ts">
import { ref } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'

type Profile = { id:number; username:string; email:string; role:string; is_active:boolean }
const mode = ref<'login'|'register'>('login')
const username = ref('')
const email = ref('')
const password = ref('')
const token = ref(sessionStorage.getItem('access_token') || '')
const profile = ref<Profile|null>(null)
const loading = ref(false)

async function loadProfile() {
  if (!token.value) return
  try {
    const {data} = await axios.get<Profile>('/api/users/me', {headers:{Authorization:`Bearer ${token.value}`}})
    profile.value = data
  } catch { logout() }
}
function logout() { token.value=''; profile.value=null; sessionStorage.removeItem('access_token') }
async function submit() {
  loading.value=true
  try {
    if (mode.value==='register') {
      await axios.post('/api/auth/register',{username:username.value,email:email.value,password:password.value})
      ElMessage.success('注册成功，请登录'); mode.value='login'
    } else {
      const {data} = await axios.post('/api/auth/login',{username:username.value,password:password.value})
      token.value=data.access_token; sessionStorage.setItem('access_token',token.value)
      await loadProfile(); ElMessage.success('登录成功')
    }
  } catch(e) { ElMessage.error(axios.isAxiosError(e) ? (e.response?.data?.detail || '请求失败') : '请求失败') }
  finally { loading.value=false }
}
loadProfile()
</script>
<template>
  <main class="layout">
    <header><h1>Test WebSite</h1><p>在线测试与编程评测平台 · 第一阶段</p></header>
    <el-card v-if="profile" class="panel">
      <h2>欢迎，{{ profile.username }}</h2>
      <p>邮箱：{{ profile.email }}</p><p>角色：{{ profile.role === 'admin' ? '管理员' : '普通用户' }}</p>
      <el-alert title="基础框架已运行。题库、组卷和 Judge0 将在后续阶段接入。" type="success" :closable="false" />
      <el-button style="margin-top:18px" @click="logout">退出登录</el-button>
    </el-card>
    <el-card v-else class="panel">
      <h2>{{mode==='login'?'用户登录':'用户注册'}}</h2>
      <el-form label-position="top" @submit.prevent="submit">
        <el-form-item label="用户名"><el-input v-model="username" autocomplete="username" /></el-form-item>
        <el-form-item v-if="mode==='register'" label="电子邮箱"><el-input v-model="email" type="email" autocomplete="email" /></el-form-item>
        <el-form-item label="密码"><el-input v-model="password" type="password" show-password :autocomplete="mode==='login'?'current-password':'new-password'" /></el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" style="width:100%">{{mode==='login'?'登录':'注册'}}</el-button>
      </el-form>
      <p class="switch" @click="mode=mode==='login'?'register':'login'">{{mode==='login'?'没有账号？立即注册':'已有账号？返回登录'}}</p>
    </el-card>
  </main>
</template>
<style scoped>
.layout{font-family:Arial,'Microsoft YaHei',sans-serif;min-height:100vh;background:#f4f7fc;padding:65px 16px;box-sizing:border-box}header{text-align:center;color:#1d3557;margin-bottom:32px}header h1{font-size:34px;margin:0 0 10px}header p{color:#718096}.panel{max-width:440px;margin:auto;border-radius:12px}.panel h2{margin-top:0}.switch{text-align:center;color:#409eff;cursor:pointer;margin-top:20px}
</style>
