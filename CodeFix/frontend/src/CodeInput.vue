<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import QRCode from 'qrcode'
import { api, money } from './api'

const router = useRouter()

// ---------- 页面状态 ----------
const code = ref('')
const samples = ref([])
const activeSample = ref('')
const config = ref({ price: 9.9, pay_mode: 'mock', llm_enabled: false })
const unlocked = ref(false)
const error = ref('')
const creating = ref(false)

// ---------- 支付与诊断状态 ----------
const order = ref(null)
const payOpen = ref(false)
const qrDataUrl = ref('')
const paying = ref(false)
const diagnosing = ref(false)
const stepIndex = ref(0)
const stepError = ref('')

let pollTimer = null
let stepTimer = null

const diagnosisSteps = [
  { title: '运行代码', detail: '在隔离子进程中真实执行，捕获 stdout 与 stderr' },
  { title: '捕获异常', detail: '解析 traceback，定位异常类型与出错行' },
  { title: '分析根因', detail: '匹配课程知识点，生成修复策略' },
  { title: '验证修复', detail: '重新运行修复代码，确认异常消失' },
]

const codeLength = computed(() => code.value.length)
const lineCount = computed(() => (code.value ? code.value.split('\n').length : 0))
const canSubmit = computed(() => code.value.trim().length > 0 && !creating.value && !diagnosing.value)
const payMode = computed(() => config.value.pay_mode || 'mock')
const stepPercent = computed(() => ((stepIndex.value + 1) / diagnosisSteps.length) * 100)

// ---------- 示例类型标签：选中放大，周边标签向两侧让位 ----------
const activeTopic = ref('全部')

const topicOptions = computed(() => {
  const topics = []
  samples.value.forEach((sample) => {
    if (sample.topic && !topics.includes(sample.topic)) topics.push(sample.topic)
  })
  return ['全部', ...topics]
})

const activeTopicIndex = computed(() => {
  const index = topicOptions.value.indexOf(activeTopic.value)
  return index < 0 ? 0 : index
})

const filteredSamples = computed(() =>
  activeTopic.value === '全部'
    ? samples.value
    : samples.value.filter((sample) => sample.topic === activeTopic.value),
)

function topicShift(index) {
  if (index === activeTopicIndex.value) return '0px'
  return index < activeTopicIndex.value ? '-6px' : '6px'
}

onMounted(async () => {
  try {
    config.value = await api.getConfig()
    unlocked.value = !!config.value.unlocked
  } catch (err) {
    error.value = `后端服务暂不可用：${err.message}`
  }
  try {
    samples.value = (await api.getSamples()).items
  } catch (err) {
    console.warn('示例代码加载失败：', err.message)
  }
})

onBeforeUnmount(clearTimers)

function clearTimers() {
  if (pollTimer) clearInterval(pollTimer)
  if (stepTimer) clearInterval(stepTimer)
  pollTimer = null
  stepTimer = null
}

function useSample(sample) {
  code.value = sample.code
  activeSample.value = sample.id
  error.value = ''
}

function clearCode() {
  code.value = ''
  activeSample.value = ''
  error.value = ''
}

function onKeydown(event) {
  if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
    event.preventDefault()
    submit()
  }
}

// ---------- 1. 创建订单 ----------
async function submit() {
  if (!canSubmit.value) return
  error.value = ''
  creating.value = true
  try {
    const data = await api.createOrder(code.value, 'python')
    order.value = data.order
    unlocked.value = !!data.unlocked
    // 真实支付从支付宝回跳到 /#/report 时没有订单号，这里做一次本地兜底
    localStorage.setItem('codefix_last_order', data.order.id)
    stepError.value = ''

    // 已买断：相同代码直接打开缓存报告，否则跳过支付直接诊断
    if (data.unlocked) {
      if (data.cached && data.order.report_id) {
        router.push({ name: 'report', params: { orderId: data.order.id } })
        return
      }
      payOpen.value = true
      await startDiagnosis()
      return
    }

    payOpen.value = true
    if (payMode.value === 'real') {
      await renderQr(data.order.payment.qr_code)
      startPolling(data.order.id)
    }
  } catch (err) {
    error.value = err.message
  } finally {
    creating.value = false
  }
}

async function renderQr(text) {
  try {
    qrDataUrl.value = await QRCode.toDataURL(text || 'codefix', {
      width: 220,
      margin: 1,
      color: { dark: '#13201d', light: '#ffffff' },
    })
  } catch (err) {
    qrDataUrl.value = ''
  }
}

// ---------- 2. 模拟支付（演示路径） ----------
async function mockPay() {
  if (!order.value || paying.value) return
  paying.value = true
  stepError.value = ''
  try {
    await api.mockPay(order.value.id)
    unlocked.value = true
    await startDiagnosis()
  } catch (err) {
    stepError.value = err.message
  } finally {
    paying.value = false
  }
}

// ---------- 3. 支付成功后自动诊断 ----------
async function startDiagnosis() {
  if (!order.value || diagnosing.value) return
  diagnosing.value = true
  paying.value = false
  stepIndex.value = 0
  stepError.value = ''

  // 进度动画只是交互反馈，真正的进度以接口返回为准
  stepTimer = setInterval(() => {
    if (stepIndex.value < diagnosisSteps.length - 1) stepIndex.value += 1
  }, 1200)

  const orderId = order.value.id
  try {
    await api.diagnose(orderId)
    clearTimers()
    payOpen.value = false
    diagnosing.value = false
    router.push({ name: 'report', params: { orderId } })
  } catch (err) {
    clearTimers()
    diagnosing.value = false
    stepError.value = err.message
  }
}

// ---------- 真实支付：轮询订单状态 ----------
function startPolling(orderId) {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = setInterval(async () => {
    try {
      const { order: latest } = await api.getOrder(orderId)
      if (latest.status === 'paid' || latest.status === 'diagnosed') {
        clearTimers()
        order.value = latest
        await startDiagnosis()
      }
    } catch (err) {
      // 轮询失败时静默重试，避免打断扫码支付
    }
  }, 2500)
}

function closePay() {
  if (diagnosing.value || paying.value) return
  payOpen.value = false
  clearTimers()
}
</script>

<template>
  <div class="container">
    <div class="page-head input-head">
      <div>
        <span class="eyebrow">Step 1 / 2 · 提交代码</span>
        <h1>把报错的代码贴进来</h1>
        <p>支持 Python 基础、操作系统、计算机网络相关代码。支付 ¥9.9 一次买断后永久解锁，Agent 会自动开始诊断。</p>
      </div>
      <div class="head-meta">
        <span class="tag tag-accent">{{ payMode === 'mock' ? '演示支付已开启' : '支付宝真实支付' }}</span>
        <span class="tag">{{ unlocked ? '已永久解锁' : `买断 ${money(config.price)}` }}</span>
      </div>
    </div>

    <div class="input-grid">
      <!-- 代码编辑器 -->
      <section class="editor card">
        <div class="editor-head">
          <div class="editor-tabs">
            <span class="tab active">Python</span>
            <span class="tab muted-tab" title="比赛演示版本仅支持 Python">其他语言（规划中）</span>
          </div>
          <button class="link-btn" type="button" :disabled="!code" @click="clearCode">清空</button>
        </div>

        <textarea
          v-model="code"
          class="editor-area"
          spellcheck="false"
          placeholder="把出错的代码粘贴到这里，例如：

scores = [45, 52, 59]
count = 0
avg = sum(scores) / count
print(avg)"
          @keydown="onKeydown"
          @input="activeSample = ''"
        ></textarea>

        <div class="editor-foot">
          <span class="mono">{{ lineCount }} 行 · {{ codeLength }} 字符</span>
          <span>Ctrl / ⌘ + Enter 提交</span>
        </div>
      </section>

      <!-- 右侧信息 -->
      <aside class="side">
        <div class="order-card card">
          <span class="eyebrow">AI 技能 · 一次买断</span>
          <div class="price-row">
            <strong>{{ unlocked ? '已解锁' : money(config.price) }}</strong>
            <span>{{ unlocked ? '永久使用' : '一次买断' }}</span>
          </div>
          <ul class="order-points">
            <li><i>✓</i> 真实运行代码并捕获异常</li>
            <li><i>✓</i> 输出完整修复代码 + 复跑验证</li>
            <li><i>✓</i> 配套课程知识点讲解</li>
            <li><i>✓</i> 支付一次，永久解锁，后续诊断不再收费</li>
          </ul>
          <button class="btn btn-primary full" :disabled="!canSubmit" @click="submit">
            <span v-if="creating" class="spinner"></span>
            {{ creating ? '正在创建订单…' : unlocked ? '开始诊断（已解锁）' : `¥${Number(config.price).toFixed(1)} 买断并诊断` }}
          </button>
          <p class="pay-note">
            {{ unlocked ? '已永久解锁，后续诊断不再收费；相同代码直接返回缓存报告。' : '支付一次 ¥9.9，永久解锁，之后诊断不再收费。' }}
          </p>
        </div>

        <div class="samples card">
          <div class="samples-head">
            <h3>试试示例代码</h3>
            <span class="muted">按类型筛选</span>
          </div>
          <div class="sample-topics">
            <button
              v-for="(topic, index) in topicOptions"
              :key="topic"
              type="button"
              class="topic-tag"
              :class="{ active: activeTopic === topic }"
              :style="{ '--tag-shift': topicShift(index) }"
              :aria-pressed="activeTopic === topic"
              @click="activeTopic = topic"
            >
              {{ topic }}
            </button>
          </div>
          <button
            v-for="sample in filteredSamples"
            :key="sample.id"
            type="button"
            class="sample-item"
            :class="{ active: activeSample === sample.id }"
            @click="useSample(sample)"
          >
            <span class="sample-main">
              <strong>{{ sample.title }}</strong>
              <small>{{ sample.topic }}</small>
            </span>
            <span class="tag tag-danger mono">{{ sample.expect }}</span>
          </button>
          <p v-if="!filteredSamples.length" class="muted sample-empty">
            {{ samples.length ? '该类型下暂无示例' : '示例加载中…' }}
          </p>
        </div>
      </aside>
    </div>

    <p v-if="error" class="alert alert-danger">{{ error }}</p>

    <!-- 支付弹层 -->
    <Teleport to="body">
      <Transition name="fade">
        <div v-if="payOpen && order" class="pay-overlay" @click.self="closePay">
          <div class="pay-modal">
            <button v-if="!diagnosing && !paying" class="pay-close" type="button" @click="closePay">×</button>

            <template v-if="!diagnosing">
              <div class="pay-title">
                <span class="alipay-mark">支</span>
                <div>
                  <h2>支付宝支付</h2>
                  <p class="muted">Skill Pay · 一次买断 · 永久使用</p>
                </div>
                <span class="tag" :class="payMode === 'mock' ? 'tag-amber' : 'tag-accent'">
                  {{ payMode === 'mock' ? '演示模式' : '真实支付' }}
                </span>
              </div>

              <div class="pay-amount">
                <span>应付金额</span>
                <strong>{{ money(order.amount) }}</strong>
                <small>{{ order.subject }}</small>
              </div>

              <div class="pay-qr">
                <img
                  v-if="payMode === 'mock'"
                  class="pay-qr-img"
                  src="/alipay-qr.jpg"
                  alt="支付宝收款码"
                />
                <img v-else-if="qrDataUrl" :src="qrDataUrl" alt="支付宝支付二维码" />
                <div v-else class="qr-fallback mono">二维码生成中…</div>
                <div class="pay-qr-side">
                  <p class="order-no mono">订单号 {{ order.id }}</p>
                  <p v-if="payMode === 'mock'" class="mock-tip">
                    当前为本地演示订单，扫码付款不会自动回传结果。点击下方按钮模拟支付宝异步通知，与你真实支付后的状态流转完全一致；支付成功一次即永久解锁。
                  </p>
                  <p v-else class="real-tip">请使用支付宝扫码支付，支付完成后页面会自动开始诊断。</p>
                  <div class="pay-actions">
                    <button v-if="payMode === 'mock'" class="btn btn-primary" :disabled="paying" @click="mockPay">
                      <span v-if="paying" class="spinner"></span>
                      {{ paying ? '正在确认支付…' : '模拟支付成功（演示）' }}
                    </button>
                    <div v-else class="polling">
                      <span class="spinner dark"></span>
                      等待支付结果…
                    </div>
                    <button class="btn btn-ghost btn-sm" type="button" :disabled="paying" @click="closePay">取消</button>
                  </div>
                  <p class="secure-note">订单金额与支付回调金额会在服务端二次校验。</p>
                </div>
              </div>
            </template>

            <!-- 诊断进度 -->
            <template v-else>
              <div class="diag-head">
                <span class="diag-spinner"></span>
                <div>
                  <h2>{{ unlocked ? '已解锁，Agent 正在诊断' : '支付成功，Agent 正在诊断' }}</h2>
                  <p class="muted">订单 {{ order.id }} · {{ unlocked ? '永久解锁已生效' : '本次调用已解锁' }}</p>
                </div>
              </div>
              <div class="diag-progress">
                <div class="diag-progress-track">
                  <span class="diag-progress-fill" :style="{ width: stepPercent + '%' }"></span>
                </div>
                <span class="diag-progress-label mono">
                  {{ Math.min(stepIndex + 1, diagnosisSteps.length) }} / {{ diagnosisSteps.length }}
                </span>
              </div>
              <div class="diag-steps">
                <div
                  v-for="(step, index) in diagnosisSteps"
                  :key="step.title"
                  class="diag-step"
                  :class="{ done: index < stepIndex, active: index === stepIndex }"
                >
                  <span class="step-index">
                    <template v-if="index < stepIndex">✓</template>
                    <template v-else>{{ index + 1 }}</template>
                  </span>
                  <div>
                    <strong>{{ step.title }}</strong>
                    <small>{{ step.detail }}</small>
                  </div>
                  <span v-if="index === stepIndex" class="step-pulse"></span>
                </div>
              </div>
              <p v-if="stepError" class="alert alert-danger modal-alert">{{ stepError }}</p>
              <button v-if="stepError" class="btn btn-primary full" type="button" @click="startDiagnosis">
                重试诊断（不再收费）
              </button>
            </template>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.input-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
}

.head-meta {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  padding-bottom: 6px;
}

.input-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 18px;
  align-items: start;
}

/* ================= 编辑器 ================= */
.editor {
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.editor-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-soft);
}

.editor-tabs {
  display: flex;
  align-items: center;
  gap: 6px;
}

.tab {
  padding: 4px 10px;
  border-radius: 7px;
  font-size: 12px;
  font-weight: 600;
}

.tab.active {
  background: var(--ink);
  color: #f3faf7;
}

.muted-tab {
  color: var(--muted);
  font-weight: 400;
}

.link-btn {
  border: 0;
  background: none;
  color: var(--muted);
  font-size: 12.5px;
  padding: 4px 6px;
  border-radius: 6px;
}

.link-btn:hover:not(:disabled) {
  color: var(--danger);
  background: var(--danger-soft);
}

.link-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.editor-area {
  width: 100%;
  min-height: 460px;
  resize: vertical;
  border: 0;
  outline: none;
  padding: 20px 22px;
  background: var(--code-bg);
  color: #dcebe6;
  font-family: var(--font-mono);
  font-size: 13.5px;
  line-height: 1.8;
  tab-size: 4;
}

.editor-area::placeholder {
  color: #5f7a73;
}

.editor-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px;
  border-top: 1px solid var(--line);
  background: var(--surface-soft);
  font-size: 11.5px;
  color: var(--muted);
}

/* ================= 侧栏 ================= */
.side {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.order-card {
  padding: 22px;
}

.price-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin-top: 12px;
}

.price-row strong {
  font-size: 38px;
  font-weight: 700;
  letter-spacing: -0.04em;
  line-height: 1.1;
}

.price-row span {
  color: var(--muted);
  font-size: 13px;
}

.order-points {
  list-style: none;
  margin: 16px 0 20px;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 13px;
  color: var(--ink-soft);
}

.order-points i {
  color: var(--accent);
  font-style: normal;
  font-weight: 700;
  margin-right: 7px;
}

.full {
  width: 100%;
}

.pay-note {
  margin-top: 12px;
  font-size: 11.5px;
  color: var(--muted);
  line-height: 1.7;
}

.samples {
  padding: 18px;
}

.samples-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.samples-head h3 {
  font-size: 14px;
}

.samples-head span {
  font-size: 11px;
}

/* 示例类型标签：选中放大，周边标签向两侧移动腾出空间 */
.sample-topics {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.topic-tag {
  padding: 3px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 11px;
  line-height: 1.6;
  transform: translateX(var(--tag-shift, 0)) scale(1);
  transition: transform 0.32s cubic-bezier(0.34, 1.56, 0.64, 1), background 0.18s ease,
    color 0.18s ease, border-color 0.18s ease;
}

.topic-tag:hover {
  color: var(--accent-dark);
  border-color: var(--accent);
}

.topic-tag.active {
  background: var(--accent-soft);
  border-color: var(--accent);
  color: var(--accent-dark);
  font-weight: 600;
  transform: translateX(var(--tag-shift, 0)) scale(1.08);
}

.sample-item {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 10px;
  border: 1px solid transparent;
  border-radius: 9px;
  background: transparent;
  text-align: left;
  transition: background 0.15s ease, border-color 0.15s ease;
}

.sample-item + .sample-item {
  margin-top: 2px;
}

.sample-item:hover {
  background: var(--surface-soft);
  border-color: var(--line);
}

.sample-item.active {
  background: var(--accent-soft);
  border-color: rgba(15, 118, 110, 0.28);
}

.sample-main {
  display: flex;
  flex-direction: column;
  line-height: 1.45;
  min-width: 0;
}

.sample-main strong {
  font-size: 12.5px;
  font-weight: 600;
}

.sample-main small {
  font-size: 11px;
  color: var(--muted);
}

.sample-item .tag {
  flex: none;
  font-size: 10.5px;
  padding: 2px 7px;
}

.sample-empty {
  font-size: 12px;
}

/* ================= 提示 ================= */
.alert {
  margin-top: 16px;
  padding: 11px 14px;
  border-radius: 10px;
  font-size: 13px;
  line-height: 1.7;
}

.alert-danger {
  background: var(--danger-soft);
  border: 1px solid rgba(180, 35, 24, 0.18);
  color: var(--danger);
}

/* ================= 支付弹层 ================= */
.pay-overlay {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  background: rgba(19, 32, 29, 0.5);
  backdrop-filter: blur(4px);
}

.pay-modal {
  position: relative;
  width: min(620px, 100%);
  max-height: calc(100vh - 40px);
  overflow-y: auto;
  background: var(--surface);
  border-radius: 18px;
  box-shadow: 0 30px 80px -30px rgba(10, 25, 20, 0.6);
  padding: 26px;
}

.pay-close {
  position: absolute;
  top: 12px;
  right: 14px;
  width: 30px;
  height: 30px;
  border: 0;
  border-radius: 8px;
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 18px;
  line-height: 1;
}

.pay-close:hover {
  background: var(--danger-soft);
  color: var(--danger);
}

.pay-title {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-right: 26px;
}

.alipay-mark {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 11px;
  background: #1677ff;
  color: #fff;
  font-size: 18px;
  font-weight: 700;
  flex: none;
}

.pay-title h2 {
  font-size: 19px;
  letter-spacing: -0.02em;
}

.pay-title p {
  font-size: 12px;
}

.pay-title .tag {
  margin-left: auto;
}

.pay-amount {
  margin-top: 20px;
  padding: 16px 18px;
  border-radius: 12px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.pay-amount span {
  font-size: 11.5px;
  color: var(--muted);
}

.pay-amount strong {
  font-size: 34px;
  letter-spacing: -0.03em;
  line-height: 1.2;
}

.pay-amount small {
  font-size: 12px;
  color: var(--ink-soft);
}

.pay-qr {
  display: flex;
  gap: 20px;
  margin-top: 18px;
  align-items: flex-start;
}

.pay-qr img,
.qr-fallback {
  width: 180px;
  height: 180px;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 8px;
  background: #fff;
  flex: none;
}

.pay-qr img.pay-qr-img {
  width: 200px;
  height: auto;
  padding: 0;
  object-fit: contain;
}

.qr-fallback {
  display: grid;
  place-items: center;
  font-size: 12px;
  color: var(--muted);
}

.pay-qr-side {
  flex: 1;
  min-width: 0;
}

.order-no {
  font-size: 11.5px;
  color: var(--muted);
  word-break: break-all;
}

.mock-tip,
.real-tip {
  margin-top: 8px;
  font-size: 12.5px;
  line-height: 1.75;
  color: var(--ink-soft);
}

.mock-tip {
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--amber-soft);
  color: #7a4608;
}

.pay-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 14px;
}

.pay-actions .btn {
  height: 40px;
}

.polling {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  font-size: 13px;
  color: var(--ink-soft);
}

.spinner.dark {
  border-color: rgba(15, 118, 110, 0.25);
  border-top-color: var(--accent);
}

.secure-note {
  margin-top: 12px;
  font-size: 11px;
  color: var(--muted);
}

/* ================= 诊断进度 ================= */
.diag-head {
  display: flex;
  gap: 14px;
  align-items: center;
  padding-right: 20px;
}

.diag-spinner {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 3px solid var(--accent-soft);
  border-top-color: var(--accent);
  animation: spin 0.9s linear infinite;
  flex: none;
}

.diag-head h2 {
  font-size: 18px;
}

.diag-head p {
  font-size: 12px;
  margin-top: 2px;
}

.diag-steps {
  margin-top: 22px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* 四步诊断进度：完成一格时先小幅超调再回弹 */
.diag-progress {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 20px;
}

.diag-progress-track {
  flex: 1;
  height: 6px;
  border-radius: 999px;
  background: var(--line);
  overflow: hidden;
}

.diag-progress-fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, var(--accent), var(--accent-dark));
  transition: width 0.58s cubic-bezier(0.34, 1.56, 0.64, 1);
}

.diag-progress-label {
  font-size: 11.5px;
  color: var(--muted);
  flex: none;
}

.diag-step {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--surface-soft);
  opacity: 0.55;
  transition: all 0.2s ease;
}

.diag-step.active {
  opacity: 1;
  border-color: rgba(15, 118, 110, 0.4);
  background: var(--accent-soft);
}

.diag-step.done {
  opacity: 1;
  background: var(--surface);
}

.step-index {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--line);
  color: var(--ink-soft);
  font-size: 11.5px;
  font-weight: 700;
  flex: none;
}

.diag-step.active .step-index {
  background: var(--accent);
  color: #fff;
}

.diag-step.done .step-index {
  background: var(--accent-soft);
  color: var(--accent-dark);
  animation: stepPop 0.42s cubic-bezier(0.34, 1.56, 0.64, 1);
}

@keyframes stepPop {
  0% {
    transform: scale(0.72);
  }
  60% {
    transform: scale(1.18);
  }
  100% {
    transform: scale(1);
  }
}

.diag-step div {
  display: flex;
  flex-direction: column;
  line-height: 1.5;
}

.diag-step strong {
  font-size: 13px;
}

.diag-step small {
  font-size: 11.5px;
  color: var(--muted);
}

.step-pulse {
  margin-left: auto;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--accent);
  animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 0.35;
    transform: scale(0.85);
  }
  50% {
    opacity: 1;
    transform: scale(1.1);
  }
}

.modal-alert {
  margin-top: 14px;
}

/* ================= 响应式 ================= */
@media (max-width: 940px) {
  .input-grid {
    grid-template-columns: 1fr;
  }

  .side {
    display: grid;
    grid-template-columns: 1fr 1fr;
    align-items: start;
  }

  .editor-area {
    min-height: 360px;
  }
}

@media (max-width: 720px) {
  .input-head {
    flex-direction: column;
    align-items: flex-start;
  }

  .side {
    grid-template-columns: 1fr;
  }

  .pay-qr {
    flex-direction: column;
    align-items: center;
  }

  .pay-qr-side {
    width: 100%;
  }

  .pay-modal {
    padding: 20px;
  }
}
</style>
