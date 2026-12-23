<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { api, formatTime, money } from './api'

const route = useRoute()
const router = useRouter()

const loading = ref(true)
const report = ref(null)
const error = ref('')
const toast = ref('')

// 文本展开：容器高度平滑变化，箭头同步旋转 180°
const rootOpen = ref(true)
const collapsedKnowledge = ref([])

function toggleKnowledge(title) {
  if (collapsedKnowledge.value.includes(title)) {
    collapsedKnowledge.value = collapsedKnowledge.value.filter((item) => item !== title)
  } else {
    collapsedKnowledge.value = [...collapsedKnowledge.value, title]
  }
}

const isKnowledgeOpen = (title) => !collapsedKnowledge.value.includes(title)


const originalLines = computed(() => (report.value?.original_code || '').split('\n'))
const fixedLines = computed(() => (report.value?.fixed_code || '').split('\n'))
const errorLine = computed(() => report.value?.error?.line || null)
const hasError = computed(() => Boolean(report.value?.error?.type))
const codeChanged = computed(
  () => report.value && report.value.fixed_code?.trim() !== report.value.original_code?.trim(),
)
const engineLabel = computed(() => report.value?.engine_label || '本地规则引擎（演示模式）')
const paymentMode = computed(() => {
  const mode = report.value?.payment?.mode
  if (mode === 'license') return '买断授权 · 本次免费'
  return mode === 'alipay' ? '支付宝支付' : '支付宝（演示）'
})

onMounted(() => {
  // 支付宝同步回跳地址是固定的 /#/report，没有订单号时从本地读取最近一笔订单
  if (!route.params.orderId) {
    const saved = localStorage.getItem('codefix_last_order')
    if (saved) {
      router.replace({ name: 'report', params: { orderId: saved } })
      return
    }
  }
  load()
})

watch(
  () => route.params.orderId,
  (value, oldValue) => {
    if (value && value !== oldValue) load()
  },
)

async function load() {
  const orderId = route.params.orderId
  if (!orderId) {
    error.value = '缺少订单号'
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    const data = await api.diagnose(orderId)
    report.value = data.report
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
  }
}

async function copyCode() {
  if (!report.value?.fixed_code) return
  try {
    await navigator.clipboard.writeText(report.value.fixed_code)
    showToast('修复代码已复制')
  } catch (err) {
    // 兼容不支持剪贴板 API 的浏览器
    const area = document.createElement('textarea')
    area.value = report.value.fixed_code
    document.body.appendChild(area)
    area.select()
    document.execCommand('copy')
    document.body.removeChild(area)
    showToast('修复代码已复制')
  }
}

function showToast(message) {
  toast.value = message
  setTimeout(() => {
    toast.value = ''
  }, 1800)
}

function downloadReport() {
  if (!report.value) return
  const data = report.value
  const lines = [
    '# CodeFix 诊断报告',
    '',
    `- 报告编号：${data.id}`,
    `- 订单编号：${data.order_id}`,
    `- 生成时间：${formatTime(data.created_at)}`,
    `- 执行引擎：${engineLabel.value}`,
    `- 支付金额：${money(data.payment?.mode === 'license' ? 0 : data.payment?.amount)}（${paymentMode.value}）`,
    `- 交易号：${data.payment?.trade_no || '—'}`,
    '',
    '## 异常信息',
    '',
    hasError.value
      ? `- 类型：${data.error.type}\n- 行号：${data.error.line || '—'}\n- 信息：${data.error.message}`
      : '- 代码运行成功，未捕获到异常。',
    '',
    '## 根因分析',
    '',
    data.diagnosis.root_cause || '—',
    '',
    `**修复思路：** ${data.diagnosis.fix_strategy || '—'}`,
    '',
    data.diagnosis.explanation || '',
    '',
    '## 原始代码',
    '',
    '```python',
    data.original_code,
    '```',
    '',
    '## 修复代码',
    '',
    '```python',
    data.fixed_code,
    '```',
    '',
    `复跑验证：${data.verify?.ok ? '通过' : '未通过或无需复跑'}`,
    '',
    '## 知识点',
    '',
    ...(data.knowledge || []).flatMap((card) => [
      `### ${card.title}`,
      '',
      card.cause || '',
      '',
      ...(card.points || []).map((point) => `- ${point}`),
      '',
    ]),
  ]
  const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `CodeFix-${data.id}.md`
  link.click()
  URL.revokeObjectURL(url)
  showToast('报告已下载')
}
</script>

<template>
  <div class="container report-page">
    <!-- 加载中 -->
    <div v-if="loading" class="state-card card">
      <span class="big-spinner"></span>
      <h2>正在生成诊断报告</h2>
      <p class="muted">正在运行代码并验证修复结果，通常只需要几秒钟。</p>
    </div>

    <!-- 加载失败 -->
    <div v-else-if="error" class="state-card card">
      <span class="state-icon">!</span>
      <h2>报告暂时无法打开</h2>
      <p class="muted">{{ error }}</p>
      <div class="state-actions">
        <button class="btn btn-primary" @click="load">重新加载</button>
        <RouterLink to="/input" class="btn btn-ghost">去发起诊断</RouterLink>
        <RouterLink to="/history" class="btn btn-ghost">查看历史</RouterLink>
      </div>
    </div>

    <!-- 报告正文 -->
    <template v-else-if="report">
      <div class="report-top">
        <div>
          <RouterLink to="/history" class="back-link">← 返回历史记录</RouterLink>
          <h1>诊断报告</h1>
          <p class="report-sub">
            报告编号 <span class="mono">{{ report.id }}</span> · {{ formatTime(report.created_at) }}
          </p>
        </div>
        <div class="report-actions">
          <span class="tag tag-accent">{{ engineLabel }}</span>
          <span class="tag" :class="report.verify?.ok ? 'tag-accent' : 'tag-amber'">
            {{ report.verify?.ok ? '修复已验证' : '查看分析' }}
          </span>
          <button class="btn btn-ghost btn-sm" type="button" @click="downloadReport">下载报告</button>
        </div>
      </div>

      <!-- 支付凭证 -->
      <div class="receipt card">
        <div class="receipt-item">
          <span>支付状态</span>
          <strong class="paid"><i>✓</i> {{ report.payment?.mode === 'license' ? '买断已解锁' : '已支付' }}</strong>
        </div>
        <div class="receipt-item">
          <span>本次扣费</span>
          <strong>{{ money(report.payment?.mode === 'license' ? 0 : report.payment?.amount) }}</strong>
        </div>
        <div class="receipt-item">
          <span>支付方式</span>
          <strong>{{ paymentMode }}</strong>
        </div>
        <div class="receipt-item wide">
          <span>支付宝交易号</span>
          <strong class="mono small">{{ report.payment?.trade_no || '—' }}</strong>
        </div>
        <div class="receipt-item">
          <span>支付时间</span>
          <strong>{{ formatTime(report.payment?.paid_at) }}</strong>
        </div>
      </div>

      <!-- 结论概览 -->
      <section class="overview">
        <div class="summary-card card" :class="hasError ? 'has-error' : 'is-ok'">
          <span class="card-label">{{ hasError ? '捕获到的异常' : '运行结果' }}</span>
          <div class="error-title mono">{{ hasError ? report.error.type : 'No Exception' }}</div>
          <p class="error-msg">{{ hasError ? report.error.message : '代码正常执行结束，没有异常输出。' }}</p>
          <div class="error-meta">
            <span v-if="hasError" class="tag tag-danger">第 {{ report.error.line || '—' }} 行</span>
            <span v-if="report.execution?.timed_out" class="tag tag-amber">执行超时</span>
            <span class="tag">耗时 {{ report.execution?.duration_ms || 0 }} ms</span>
          </div>
        </div>

        <div class="summary-card card">
          <span class="card-label">一句话结论</span>
          <h2 class="summary-text">{{ report.diagnosis.summary }}</h2>
          <p class="fix-strategy">{{ report.diagnosis.fix_strategy }}</p>
          <div class="error-meta">
            <span class="tag" :class="report.verify?.ok ? 'tag-accent' : 'tag-amber'">
              {{ report.verify?.ok ? '修复代码复跑通过' : codeChanged ? '修复代码仍需确认' : '未生成改写代码' }}
            </span>
            <span class="tag">一次买断 · 永久使用</span>
          </div>
        </div>
      </section>

      <!-- 根因分析 -->
      <section class="block card">
        <div class="block-head">
          <h2>根因分析</h2>
          <div class="block-head-side">
            <button
              class="fold-btn"
              type="button"
              :aria-expanded="rootOpen"
              @click="rootOpen = !rootOpen"
            >
              {{ rootOpen ? '收起' : '展开' }}
              <svg class="fold-chevron" :class="{ open: rootOpen }" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8">
                <path d="M4 6.5l4 4 4-4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <span class="block-index mono">01</span>
          </div>
        </div>
        <div class="fold" :class="{ open: rootOpen }">
          <div class="fold-inner">
            <div class="prose">
              <p>{{ report.diagnosis.root_cause }}</p>
              <p>{{ report.diagnosis.explanation }}</p>
            </div>
            <div v-if="report.execution?.stdout" class="output-box">
              <span class="output-label">程序标准输出</span>
              <pre class="output">{{ report.execution.stdout }}</pre>
            </div>
          </div>
        </div>
      </section>

      <!-- 原始代码定位 -->
      <section class="block card">
        <div class="block-head">
          <h2>异常定位</h2>
          <span class="block-index mono">02</span>
        </div>
        <div class="code-panel original-panel">
          <div
            v-for="(line, index) in originalLines"
            :key="index"
            class="code-line"
            :class="{ 'line-error': errorLine === index + 1 }"
          >
            <span class="line-no">{{ index + 1 }}</span>
            <span class="line-content">{{ line || ' ' }}</span>
            <span v-if="errorLine === index + 1" class="line-flag">← 报错位置</span>
          </div>
        </div>
        <details v-if="report.error?.traceback" class="trace-details">
          <summary>查看完整 traceback</summary>
          <pre class="output trace">{{ report.error.traceback }}</pre>
        </details>
      </section>

      <!-- 修复代码 -->
      <section class="block card fix-block">
        <div class="block-head">
          <div>
            <h2>修复代码</h2>
            <p class="muted block-sub">可直接复制运行，已保留原有业务逻辑。</p>
          </div>
          <div class="block-actions">
            <span class="tag" :class="report.verify?.ok ? 'tag-accent' : 'tag-amber'">
              {{ report.verify?.ok ? '✓ 复跑验证通过' : '待验证' }}
            </span>
            <button class="btn btn-dark btn-sm" type="button" @click="copyCode">复制代码</button>
          </div>
        </div>
        <div class="code-panel">
          <span v-for="(line, index) in fixedLines" :key="index" class="code-line">
            <span class="line-no">{{ index + 1 }}</span>
            <span class="line-content">{{ line || ' ' }}</span>
          </span>
        </div>

        <div v-if="report.verify?.stdout" class="output-box verify-box">
          <span class="output-label">修复后运行输出</span>
          <pre class="output">{{ report.verify.stdout }}</pre>
        </div>
        <p v-if="report.verify?.stderr && !report.verify.ok" class="verify-warn">
          修复代码复跑仍出现异常：{{ report.verify.error_type || '未知异常' }}。建议结合知识点手动检查。
        </p>
      </section>

      <!-- 知识点 -->
      <section v-if="report.knowledge?.length" class="block">
        <div class="block-head plain">
          <div>
            <h2>配套知识点</h2>
            <p class="muted block-sub">把这次 bug 和课堂知识对应起来。</p>
          </div>
          <span class="block-index mono">03</span>
        </div>
        <div class="knowledge-grid">
          <article v-for="card in report.knowledge" :key="card.title" class="knowledge-card card">
            <div class="knowledge-tags">
              <span v-for="tag in card.tags" :key="tag" class="tag tag-accent">{{ tag }}</span>
            </div>
            <h3>{{ card.title }}</h3>
            <p class="knowledge-cause">{{ card.cause }}</p>
            <button
              class="fold-btn knowledge-toggle"
              type="button"
              :aria-expanded="isKnowledgeOpen(card.title)"
              @click="toggleKnowledge(card.title)"
            >
              {{ isKnowledgeOpen(card.title) ? '收起要点' : '展开要点' }}
              <svg
                class="fold-chevron"
                :class="{ open: isKnowledgeOpen(card.title) }"
                viewBox="0 0 16 16"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
              >
                <path d="M4 6.5l4 4 4-4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <div class="fold knowledge-fold" :class="{ open: isKnowledgeOpen(card.title) }">
              <div class="fold-inner">
                <ul>
                  <li v-for="point in card.points" :key="point">{{ point }}</li>
                </ul>
              </div>
            </div>
          </article>
        </div>
      </section>

      <!-- 底部操作 -->
      <div class="bottom-actions card">
        <div>
          <h3>这次诊断已完成</h3>
          <p class="muted">本次诊断已完成。已永久解锁，之后可继续诊断新代码，不再收费；报告可随时在历史记录中查看。</p>
        </div>
        <div class="bottom-buttons">
          <button class="btn btn-primary" type="button" @click="router.push('/input')">再诊断一份代码</button>
          <RouterLink to="/history" class="btn btn-ghost">查看历史记录</RouterLink>
        </div>
      </div>
    </template>

    <Transition name="fade">
      <div v-if="toast" class="toast">{{ toast }}</div>
    </Transition>
  </div>
</template>

<style scoped>
.report-page {
  max-width: 980px;
}

/* ================= 加载 / 错误 ================= */
.state-card {
  padding: 60px 28px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.state-card h2 {
  font-size: 20px;
  margin-top: 10px;
}

.state-card p {
  font-size: 13.5px;
  max-width: 480px;
}

.state-icon {
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
  border-radius: 50%;
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 22px;
  font-weight: 700;
}

.big-spinner {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: 3px solid var(--accent-soft);
  border-top-color: var(--accent);
  animation: spin 0.9s linear infinite;
}

.state-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  justify-content: center;
  margin-top: 14px;
}

/* ================= 顶部 ================= */
.report-top {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
  margin-bottom: 18px;
}

.back-link {
  font-size: 12.5px;
  color: var(--muted);
}

.back-link:hover {
  color: var(--accent-dark);
}

.report-top h1 {
  font-size: 32px;
  letter-spacing: -0.03em;
  margin-top: 6px;
}

.report-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--muted);
}

.report-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-bottom: 4px;
}

/* ================= 支付凭证 ================= */
.receipt {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 0;
  padding: 12px 6px;
  background: var(--surface-soft);
}

.receipt-item {
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding: 0 18px;
  border-right: 1px solid var(--line);
  min-width: 120px;
}

.receipt-item:last-child {
  border-right: 0;
}

.receipt-item.wide {
  flex: 1;
  min-width: 220px;
}

.receipt-item span {
  font-size: 10.5px;
  color: var(--muted);
  letter-spacing: 0.02em;
}

.receipt-item strong {
  font-size: 13px;
  font-weight: 600;
}

.receipt-item strong.small {
  font-size: 11px;
  font-weight: 500;
  word-break: break-all;
}

.paid {
  color: var(--accent-dark);
}

.paid i {
  font-style: normal;
  margin-right: 4px;
}

/* ================= 概览 ================= */
.overview {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  margin-top: 14px;
}

.summary-card {
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.summary-card.has-error {
  border-top: 3px solid var(--danger);
}

.summary-card.is-ok {
  border-top: 3px solid var(--accent);
}

.card-label {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--muted);
}

.error-title {
  font-size: 25px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--danger);
}

.is-ok .error-title {
  color: var(--accent-dark);
}

.error-msg {
  font-size: 13px;
  color: var(--ink-soft);
  word-break: break-word;
}

.error-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 4px;
}

.summary-text {
  font-size: 17px;
  line-height: 1.6;
  letter-spacing: -0.01em;
}

.fix-strategy {
  font-size: 13px;
  color: var(--muted);
  line-height: 1.8;
}

/* ================= 区块 ================= */
.block {
  margin-top: 14px;
  padding: 24px;
}

.block-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.block-head.plain {
  margin-bottom: 12px;
}

.block-head h2 {
  font-size: 19px;
  letter-spacing: -0.02em;
}

.block-head-side {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: none;
}

/* 文本展开：高度随内容平滑变化 */
.fold {
  display: grid;
  grid-template-rows: 0fr;
  transition: grid-template-rows 0.4s cubic-bezier(0.22, 1, 0.36, 1);
}

.fold.open {
  grid-template-rows: 1fr;
}

.fold-inner {
  min-height: 0;
  overflow: hidden;
}

.fold-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 10px;
  border: 1px solid var(--line-strong);
  border-radius: 8px;
  background: var(--surface-soft);
  color: var(--ink-soft);
  font-size: 12px;
  line-height: 1;
  transition: color 0.18s ease, border-color 0.18s ease, background 0.18s ease;
}

.fold-btn:hover {
  color: var(--accent-dark);
  border-color: var(--accent);
  background: var(--accent-soft);
}

.fold-chevron {
  width: 13px;
  height: 13px;
  flex: none;
  transition: transform 0.4s cubic-bezier(0.22, 1, 0.36, 1);
}

.fold-chevron.open {
  transform: rotate(180deg);
}

.block-sub {
  font-size: 12px;
  margin-top: 2px;
}

.block-index {
  font-size: 12px;
  color: var(--line-strong);
  font-weight: 700;
}

.block-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.prose p {
  font-size: 14px;
  line-height: 1.9;
  color: var(--ink-soft);
}

.prose p + p {
  margin-top: 10px;
  color: var(--muted);
}

.output-box {
  margin-top: 16px;
  border: 1px solid var(--line);
  border-radius: 10px;
  overflow: hidden;
}

.output-label {
  display: block;
  padding: 7px 12px;
  background: var(--surface-soft);
  border-bottom: 1px solid var(--line);
  font-size: 11px;
  font-weight: 600;
  color: var(--muted);
}

.output {
  margin: 0;
  padding: 14px 16px;
  background: var(--code-bg);
  color: #d7e6e1;
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.75;
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
}

/* ================= 代码 ================= */
.original-panel .code-line {
  display: flex;
  gap: 14px;
  padding: 0 4px;
  border-left: 2px solid transparent;
}

.original-panel .code-line.line-error {
  background: rgba(180, 35, 24, 0.24);
  border-left-color: #f97066;
}

.line-no {
  width: 26px;
  flex: none;
  text-align: right;
  color: #5d7a72;
  user-select: none;
}

.line-content {
  white-space: pre;
}

.line-flag {
  margin-left: auto;
  padding-left: 16px;
  color: #ffb4ad;
  font-size: 11px;
  white-space: nowrap;
}

.fix-block .code-panel .code-line {
  display: flex;
  gap: 14px;
}

.trace-details {
  margin-top: 12px;
}

.trace-details summary {
  cursor: pointer;
  font-size: 12.5px;
  color: var(--muted);
  padding: 6px 0;
}

.trace-details summary:hover {
  color: var(--accent-dark);
}

.trace {
  margin-top: 8px;
  border-radius: 8px;
}

.verify-box .output {
  color: #b9f0e4;
}

.verify-warn {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--amber-soft);
  color: var(--amber);
  font-size: 12.5px;
}

/* ================= 知识点 ================= */
.knowledge-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 12px;
}

.knowledge-card {
  padding: 20px;
}

.knowledge-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.knowledge-card h3 {
  font-size: 16px;
  letter-spacing: -0.01em;
}

.knowledge-cause {
  margin-top: 8px;
  font-size: 12.5px;
  color: var(--muted);
  line-height: 1.8;
  padding-bottom: 10px;
  border-bottom: 1px dashed var(--line);
}

.knowledge-toggle {
  margin-top: 10px;
  height: 28px;
  font-size: 11.5px;
}

.knowledge-fold {
  margin-top: 4px;
}

.knowledge-card ul {
  margin: 10px 0 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.knowledge-card li {
  font-size: 12.5px;
  color: var(--ink-soft);
  line-height: 1.75;
}

.knowledge-card li::marker {
  color: var(--accent);
}

/* ================= 底部 ================= */
.bottom-actions {
  margin-top: 20px;
  padding: 22px 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  flex-wrap: wrap;
}

.bottom-actions h3 {
  font-size: 16px;
}

.bottom-actions p {
  font-size: 12.5px;
  margin-top: 3px;
}

.bottom-buttons {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

/* ================= Toast ================= */
.toast {
  position: fixed;
  left: 50%;
  bottom: 34px;
  transform: translateX(-50%);
  z-index: 80;
  padding: 9px 18px;
  border-radius: 999px;
  background: var(--ink);
  color: #f2f8f5;
  font-size: 13px;
  box-shadow: var(--shadow-md);
}

/* ================= 响应式 ================= */
@media (max-width: 800px) {
  .report-top {
    flex-direction: column;
    align-items: flex-start;
  }

  .overview {
    grid-template-columns: 1fr;
  }

  .receipt-item {
    border-right: 0;
    padding: 4px 12px;
  }

  .receipt-item.wide {
    min-width: 100%;
  }

  .bottom-actions {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
