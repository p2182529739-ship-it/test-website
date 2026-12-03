/**
 * Application entry point.
 *
 * Order matters: Pinia must be installed before the router, because the
 * navigation guards use the auth store.
 */

import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { createPinia } from 'pinia'
import { createApp } from 'vue'
import 'element-plus/dist/index.css'

import { AUTH_EXPIRED_EVENT } from './api/http'
import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'

import './styles/index.scss'

/* Apply the persisted HUD preference before first paint so hover styles
 * match the toggle state even before the ui store initializes. */
try {
  if (localStorage.getItem('ts_magnifier_enabled') !== 'true') {
    document.documentElement.classList.add('magnifier-off')
  }
} catch {
  document.documentElement.classList.add('magnifier-off')
}

const app = createApp(App)

app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })

/**
 * The HTTP layer signals an expired session through a DOM event instead of
 * importing the router, which would create a dependency cycle.
 */
window.addEventListener(AUTH_EXPIRED_EVENT, () => {
  const auth = useAuthStore()
  auth.clear()

  const current = router.currentRoute.value
  if (current.meta.requiresAuth) {
    void router.replace({
      path: '/login',
      query: current.fullPath === '/' ? {} : { redirect: current.fullPath },
    })
  }
})

app.mount('#app')
