// 后端 API 封装。开发环境走 Vite 代理，生产环境由 FastAPI 同源托管。
const BASE = import.meta.env.VITE_API_BASE || '/api'

// 浏览器级客户端标识：服务端据此记录「支付一次、永久解锁」的授权
function getClientId() {
  const key = 'codefix_client_id'
  try {
    let id = localStorage.getItem(key)
    if (!id) {
      const random =
        typeof crypto !== 'undefined' && crypto.randomUUID
          ? crypto.randomUUID()
          : `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`
      id = `cf_${random}`
      localStorage.setItem(key, id)
    }
    return id
  } catch (error) {
    return `cf_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`
  }
}

const CLIENT_ID = getClientId()

async function request(path, options = {}) {
  const response = await fetch(BASE + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-Client-Id': CLIENT_ID,
      ...(options.headers || {}),
    },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const error = new Error(data.detail || `请求失败（${response.status}）`)
    error.status = response.status
    throw error
  }
  return data
}

export const api = {
  // 基础信息：单价、支付模式、模型是否就绪
  getConfig: () => request('/config'),

  // 内置示例代码
  getSamples: () => request('/samples'),

  // 创建订单：提交代码，返回订单与支付信息
  createOrder: (code, language = 'python') =>
    request('/orders', {
      method: 'POST',
      body: JSON.stringify({ code, language }),
    }),

  // 查询订单状态（真实支付时轮询）
  getOrder: (orderId) => request(`/orders/${orderId}`),

  // 模拟支付成功（仅 mock 模式）
  mockPay: (orderId) => request(`/orders/${orderId}/mock-pay`, { method: 'POST' }),

  // 支付成功后执行诊断（一次订单只会真正调用一次 Agent）
  diagnose: (orderId) => request(`/orders/${orderId}/diagnose`, { method: 'POST' }),

  // 报告与历史
  getReport: (reportId) => request(`/reports/${reportId}`),
  getHistory: () => request('/history'),
}

export function formatTime(value) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function money(value) {
  const number = Number(value) || 0
  return `¥${number.toFixed(2)}`
}
