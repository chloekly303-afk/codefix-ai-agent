import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import App from './App.vue'
import Home from './Home.vue'
import CodeInput from './CodeInput.vue'
import Report from './Report.vue'
import History from './History.vue'

// 使用 hash 路由：打包后由 FastAPI 直接托管时，刷新任意页面都不会 404
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'home', component: Home },
    { path: '/input', name: 'input', component: CodeInput },
    { path: '/report/:orderId', name: 'report', component: Report },
    { path: '/history', name: 'history', component: History },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

createApp(App).use(router).mount('#app')
