<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api, formatTime, money } from './api'
import { animationsEnabled } from './motion'

const loading = ref(true)
const error = ref('')
const items = ref([])
const total = ref(0)

// ---------- 本机视图偏好：排序 / 隐藏 ----------
const ORDER_KEY = 'codefix_history_order'
const HIDDEN_KEY = 'codefix_history_hidden'

function readStore(key, fallback) {
  try {
    const raw = localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch (err) {
    return fallback
  }
}

function writeStore(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch (err) {
    // 隐私模式下忽略
  }
}

const orderIds = ref(readStore(ORDER_KEY, []))
const hiddenIds = ref(readStore(HIDDEN_KEY, []))

// ---------- 统计 ----------
const verifiedCount = computed(() => items.value.filter((item) => item.verified).length)
const totalSpent = computed(() =>
  items.value.reduce((sum, item) => sum + (Number(item.charged ?? item.amount) || 0), 0),
)

// ---------- 时间范围滑杆 ----------
const ranges = [
  { key: 'all', label: '全部', days: 0 },
  { key: '30d', label: '近 30 天', days: 30 },
  { key: '7d', label: '近 7 天', days: 7 },
  { key: 'today', label: '今天', days: 1 },
]

const rangeIndex = ref(0)
const thumbFloat = ref(0)
const thumbDragging = ref(false)
const thumbSettling = ref(false)
const sliderRef = ref(null)
let sliderSession = null
let lastCommitted = 0

const thumbPercent = computed(() => (thumbFloat.value / (ranges.length - 1)) * 100)

const visibleItems = computed(() => {
  const days = ranges[rangeIndex.value].days
  const now = Date.now()
  return items.value.filter((item) => {
    if (hiddenIds.value.includes(item.id)) return false
    if (!days) return true
    const time = new Date(item.created_at).getTime()
    if (Number.isNaN(time)) return true
    return now - time <= days * 86400000
  })
})

function onSliderDown(event) {
  if (event.target.closest('.range-tick')) return
  const track = sliderRef.value?.querySelector('.range-track')
  if (!track) return
  event.preventDefault()
  sliderSession = { startIndex: rangeIndex.value }
  lastCommitted = rangeIndex.value
  thumbDragging.value = true
  thumbSettling.value = false
  updateSlider(event, track)
  window.addEventListener('pointermove', onSliderMove)
  window.addEventListener('pointerup', onSliderUp, { once: true })
  window.addEventListener('pointercancel', onSliderUp, { once: true })
}

function onSliderMove(event) {
  const track = sliderRef.value?.querySelector('.range-track')
  if (!track || !sliderSession) return
  updateSlider(event, track)
}

function updateSlider(event, track) {
  const rect = track.getBoundingClientRect()
  const ratio = Math.min(1, Math.max(0, (event.clientX - rect.left) / (rect.width || 1)))
  const value = ratio * (ranges.length - 1)
  thumbFloat.value = value
  const next = Math.round(value)
  if (next !== rangeIndex.value) rangeIndex.value = next
}

function onSliderUp() {
  window.removeEventListener('pointermove', onSliderMove)
  thumbDragging.value = false
  if (!sliderSession) return
  const target = Math.round(thumbFloat.value)
  const direction = target >= lastCommitted ? 1 : -1
  sliderSession = null
  commitSnap(target, direction)
}

function snapTo(index) {
  if (index === rangeIndex.value) return
  const direction = index >= thumbFloat.value ? 1 : -1
  rangeIndex.value = index
  commitSnap(index, direction)
}

// 松手后先惯性过冲，再回弹吸附到刻度
function commitSnap(target, direction) {
  lastCommitted = target
  if (!animationsEnabled()) {
    thumbSettling.value = false
    thumbFloat.value = target
    rangeIndex.value = target
    return
  }
  const overshoot = Math.min(ranges.length - 1, Math.max(0, target + direction * 0.26))
  thumbSettling.value = false
  thumbFloat.value = overshoot
  nextTick(() => {
    thumbSettling.value = true
    requestAnimationFrame(() => {
      thumbFloat.value = target
      rangeIndex.value = target
    })
    setTimeout(() => {
      thumbSettling.value = false
    }, 480)
  })
}

// ---------- 批量勾选 ----------
const selectedIds = ref([])

const isSelected = (id) => selectedIds.value.includes(id)
const allVisibleSelected = computed(
  () => visibleItems.value.length > 0 && visibleItems.value.every((item) => isSelected(item.id)),
)

function toggleSelect(id) {
  if (isSelected(id)) {
    selectedIds.value = selectedIds.value.filter((sid) => sid !== id)
  } else {
    selectedIds.value = [...selectedIds.value, id]
  }
}

// 全选后逐个错峰打勾，每项由 CSS 弹性放大动画依次反馈
function toggleSelectAll() {
  const ids = visibleItems.value.map((item) => item.id)
  if (!ids.length) return
  if (allVisibleSelected.value) {
    selectedIds.value = selectedIds.value.filter((id) => !ids.includes(id))
    return
  }
  const reduced = !animationsEnabled()
  ids
    .filter((id) => !isSelected(id))
    .forEach((id, index) => {
      const delay = reduced ? 0 : index * 60
      setTimeout(() => {
        if (!isSelected(id)) selectedIds.value = [...selectedIds.value, id]
      }, delay)
    })
}

// ---------- 拖拽排序 ----------
const listRef = ref(null)
const dragIndex = ref(-1)
let dragSession = null
let suppressClick = false

function onDragStart(event, index) {
  if (event.button !== undefined && event.button !== 0) return
  const container = listRef.value
  if (!container || loading.value) return
  const cards = Array.from(container.querySelectorAll('.history-item'))
  if (!cards.length) return

  event.preventDefault()
  event.stopPropagation()

  // 拖动时暂时关闭吸附堆叠，避免 sticky 与 transform 互相干扰
  container.classList.add('no-stack')
  const rects = cards.map((card) => card.getBoundingClientRect())
  dragSession = {
    index,
    startY: event.clientY,
    rects,
    cards,
    targetIndex: index,
    heights: rects.map((rect) => rect.height),
    gap: 12,
    moved: false,
  }
  dragIndex.value = index
  cards[index].classList.add('is-dragging')
  cards[index].style.transform = 'translateY(0px)'

  window.addEventListener('pointermove', onDragMove)
  window.addEventListener('pointerup', onDragEnd)
  window.addEventListener('pointercancel', onDragEnd)
}

function onDragMove(event) {
  const session = dragSession
  if (!session) return
  const dy = event.clientY - session.startY
  if (Math.abs(dy) > 3) session.moved = true

  const dragged = session.cards[session.index]
  dragged.style.transform = `translateY(${dy}px)`

  const startRect = session.rects[session.index]
  const currentMid = startRect.top + startRect.height / 2 + dy
  let target = session.index
  session.rects.forEach((rect, i) => {
    if (i === session.index) return
    const mid = rect.top + rect.height / 2
    if (i > session.index && currentMid > mid) target = i
    if (i < session.index && currentMid < mid) target = i
  })
  session.targetIndex = target

  // 其余条目弹簧式让位，拖动项直接跟手（无过渡）
  const shift = session.heights[session.index] + session.gap
  session.cards.forEach((card, i) => {
    if (i === session.index) return
    let offset = 0
    if (target > session.index && i > session.index && i <= target) offset = -shift
    if (target < session.index && i >= target && i < session.index) offset = shift
    card.classList.toggle('is-shifting', offset !== 0)
    card.style.transform = offset ? `translateY(${offset}px)` : ''
  })
}

function onDragEnd() {
  const session = dragSession
  if (!session) return
  window.removeEventListener('pointermove', onDragMove)
  window.removeEventListener('pointerup', onDragEnd)
  window.removeEventListener('pointercancel', onDragEnd)

  const changed = session.moved && session.targetIndex !== session.index
  if (changed) {
    const visible = [...visibleItems.value]
    const movedItem = visible[session.index]
    const targetItem = visible[session.targetIndex]
    if (movedItem && targetItem) {
      const all = [...items.value]
      const from = all.indexOf(movedItem)
      all.splice(from, 1)
      const targetPos = all.indexOf(targetItem)
      all.splice(session.targetIndex > session.index ? targetPos + 1 : targetPos, 0, movedItem)
      items.value = all
      orderIds.value = all.map((item) => item.id)
      writeStore(ORDER_KEY, orderIds.value)
    }
  }

  suppressClick = session.moved
  dragSession = null
  dragIndex.value = -1
  session.cards.forEach((card) => {
    card.style.transform = ''
    card.classList.remove('is-shifting', 'is-dragging')
  })

  const container = listRef.value
  if (container) {
    requestAnimationFrame(() => {
      container.classList.remove('no-stack')
      updateStacking()
    })
  }
  setTimeout(() => {
    suppressClick = false
  }, 80)
}

function onCardClick(event) {
  if (!suppressClick) return
  event.preventDefault()
  event.stopPropagation()
}

// ---------- 卡片堆叠：滚动时顶部卡片压缩让位 ----------
let stackRaf = 0

function scheduleStackUpdate() {
  if (stackRaf) return
  stackRaf = requestAnimationFrame(() => {
    stackRaf = 0
    updateStacking()
  })
}

function updateStacking() {
  const container = listRef.value
  if (!container || container.classList.contains('no-stack')) return
  container.querySelectorAll('.history-item').forEach((card) => {
    const top = parseFloat(getComputedStyle(card).top) || 0
    const rect = card.getBoundingClientRect()
    card.classList.toggle('is-stacked', rect.top <= top + 1 && rect.bottom > top + 24)
  })
}

// ---------- 卡片删除：沿曲线飞向删除图标 ----------
const trashDock = ref(null)
const deletingIds = ref([])
const undoState = ref(null)
let undoTimer = null

function removeItem(id, event) {
  const card = event.currentTarget.closest('.history-item')
  const dock = trashDock.value

  const hide = () => {
    if (!hiddenIds.value.includes(id)) {
      hiddenIds.value = [...hiddenIds.value, id]
      writeStore(HIDDEN_KEY, hiddenIds.value)
    }
    selectedIds.value = selectedIds.value.filter((sid) => sid !== id)
    undoState.value = { id }
    if (undoTimer) clearTimeout(undoTimer)
    undoTimer = setTimeout(() => {
      undoState.value = null
    }, 4200)
    nextTick(updateStacking)
  }

  if (!animationsEnabled() || !card || !dock || typeof card.animate !== 'function') {
    hide()
    return
  }

  const from = card.getBoundingClientRect()
  const to = dock.getBoundingClientRect()
  const dx = to.left + to.width / 2 - (from.left + from.width / 2)
  const dy = to.top + to.height / 2 - (from.top + from.height / 2)

  deletingIds.value = [...deletingIds.value, id]
  const animation = card.animate(
    [
      { transform: 'translate(0, 0) scale(1) rotate(0deg)', opacity: 1, offset: 0 },
      {
        transform: `translate(${dx * 0.42}px, ${dy * 0.1 - 70}px) scale(0.82) rotate(-7deg)`,
        opacity: 0.9,
        offset: 0.45,
      },
      { transform: `translate(${dx}px, ${dy}px) scale(0.12) rotate(26deg)`, opacity: 0, offset: 1 },
    ],
    { duration: 640, easing: 'cubic-bezier(.45, -0.15, .7, .35)', fill: 'forwards' },
  )
  animation.onfinish = () => {
    card.style.visibility = 'hidden'
    deletingIds.value = deletingIds.value.filter((deleting) => deleting !== id)
    hide()
  }
}

function undoRemove() {
  if (!undoState.value) return
  const id = undoState.value.id
  hiddenIds.value = hiddenIds.value.filter((hidden) => hidden !== id)
  writeStore(HIDDEN_KEY, hiddenIds.value)
  undoState.value = null
  nextTick(updateStacking)
}

// ---------- 数据加载 ----------
onMounted(() => {
  load()
  window.addEventListener('scroll', scheduleStackUpdate, { passive: true })
  window.addEventListener('resize', scheduleStackUpdate)
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', scheduleStackUpdate)
  window.removeEventListener('resize', scheduleStackUpdate)
  window.removeEventListener('pointermove', onSliderMove)
  window.removeEventListener('pointermove', onDragMove)
  window.removeEventListener('pointerup', onDragEnd)
  window.removeEventListener('pointercancel', onDragEnd)
  if (undoTimer) clearTimeout(undoTimer)
  if (stackRaf) cancelAnimationFrame(stackRaf)
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.getHistory()
    let list = data.items || []
    if (orderIds.value.length) {
      const position = new Map(orderIds.value.map((id, index) => [id, index]))
      list = [...list].sort((a, b) => {
        const pa = position.has(a.id) ? position.get(a.id) : Number.MAX_SAFE_INTEGER
        const pb = position.has(b.id) ? position.get(b.id) : Number.MAX_SAFE_INTEGER
        return pa - pb
      })
    }
    items.value = list
    total.value = data.total
  } catch (err) {
    error.value = err.message
  } finally {
    loading.value = false
    await nextTick()
    updateStacking()
  }
}
</script>

<template>
  <div class="container history-page">
    <div class="page-head history-head">
      <div>
        <span class="eyebrow">Reports</span>
        <h1>历史诊断记录</h1>
        <p>支付 ¥9.9 一次买断、永久使用，后续诊断不再收费；每份报告都可追溯。</p>
      </div>
      <div class="head-actions">
        <button class="btn btn-ghost btn-sm" type="button" :disabled="loading" @click="load">刷新</button>
        <RouterLink to="/input" class="btn btn-primary btn-sm">新诊断</RouterLink>
      </div>
    </div>

    <div v-if="items.length" class="stats-row">
      <div class="mini-stat card">
        <span>累计诊断</span>
        <strong>{{ total }}<small> 次</small></strong>
      </div>
      <div class="mini-stat card">
        <span>复跑验证通过</span>
        <strong>{{ verifiedCount }}<small> 份</small></strong>
      </div>
      <div class="mini-stat card">
        <span>累计支付</span>
        <strong>{{ money(totalSpent) }}</strong>
      </div>
    </div>

    <!-- 时间范围滑杆 -->
    <div v-if="items.length && !loading && !error" class="filter-card card">
      <div class="filter-copy">
        <span class="filter-label">时间范围</span>
        <strong>{{ ranges[rangeIndex].label }}</strong>
        <span class="muted">显示 {{ visibleItems.length }} / {{ items.length }} 条</span>
      </div>
      <div ref="sliderRef" class="range-slider" @pointerdown="onSliderDown">
        <div class="range-track">
          <span class="range-fill" :style="{ width: thumbPercent + '%' }"></span>
          <span
            class="range-thumb"
            :class="{ dragging: thumbDragging, settling: thumbSettling }"
            :style="{ left: thumbPercent + '%' }"
          ></span>
        </div>
        <div class="range-ticks">
          <button
            v-for="(option, index) in ranges"
            :key="option.key"
            class="range-tick"
            :class="{ active: rangeIndex === index }"
            type="button"
            @click.stop="snapTo(index)"
          >
            <span class="tick-dot"></span>
            {{ option.label }}
          </button>
        </div>
      </div>
    </div>

    <!-- 列表工具条 -->
    <div v-if="items.length && !loading && !error" class="list-tools">
      <span class="muted list-hint">拖动左侧手柄调整展示顺序，仅保存在本机</span>
      <div class="list-tools-actions">
        <span v-if="selectedIds.length" class="tag tag-accent">已勾选 {{ selectedIds.length }} 条</span>
        <button class="btn btn-ghost btn-sm" type="button" @click="toggleSelectAll">
          {{ allVisibleSelected ? '取消全选' : '全选' }}
        </button>
        <button v-if="selectedIds.length" class="btn btn-ghost btn-sm" type="button" @click="selectedIds = []">
          清空选择
        </button>
      </div>
    </div>

    <div v-if="loading" class="loading-list">
      <div v-for="index in 3" :key="index" class="skeleton card"></div>
    </div>

    <div v-else-if="error" class="empty card">
      <span class="empty-icon">!</span>
      <h2>历史记录加载失败</h2>
      <p class="muted">{{ error }}</p>
      <button class="btn btn-primary" type="button" @click="load">重试</button>
    </div>

    <div v-else-if="!items.length" class="empty card">
      <span class="empty-mark mono">&lt;/&gt;</span>
      <h2>还没有诊断记录</h2>
      <p class="muted">粘贴一段会报错的代码，完成支付后，报告会自动出现在这里。</p>
      <RouterLink to="/input" class="btn btn-primary">发起第一次诊断</RouterLink>
    </div>

    <div v-else-if="!visibleItems.length" class="empty card">
      <span class="empty-mark mono">⌕</span>
      <h2>当前筛选下没有记录</h2>
      <p class="muted">试试把时间范围切回「全部」，或撤销刚才隐藏的记录。</p>
      <button class="btn btn-primary" type="button" @click="snapTo(0)">查看全部</button>
    </div>

    <div v-else ref="listRef" class="history-list">
      <div
        v-for="(item, index) in visibleItems"
        :key="item.id"
        class="history-item card"
        :class="{ deleting: deletingIds.includes(item.id) }"
        :style="{ '--stack-i': Math.min(index, 5) }"
        :data-id="item.id"
      >
        <button
          class="drag-handle"
          type="button"
          aria-label="拖动排序"
          title="拖动排序"
          @pointerdown="onDragStart($event, index)"
          @click.stop.prevent
        >
          <svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <circle cx="6" cy="4" r="1.4" />
            <circle cx="10" cy="4" r="1.4" />
            <circle cx="6" cy="8" r="1.4" />
            <circle cx="10" cy="8" r="1.4" />
            <circle cx="6" cy="12" r="1.4" />
            <circle cx="10" cy="12" r="1.4" />
          </svg>
        </button>

        <button
          class="check-box"
          :class="{ checked: isSelected(item.id) }"
          type="button"
          :aria-pressed="isSelected(item.id)"
          :aria-label="isSelected(item.id) ? '取消勾选' : '勾选记录'"
          @click.stop.prevent="toggleSelect(item.id)"
        >
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.4 8.4l3 3 6.2-6.6" /></svg>
        </button>

        <RouterLink
          :to="`/report/${item.order_id}`"
          class="item-link"
          draggable="false"
          @dragstart.prevent
          @click.capture="onCardClick"
        >
          <div class="item-main">
            <div class="item-title-row">
              <span class="error-chip mono" :class="item.error_type === 'NoError' ? 'ok' : ''">
                {{ item.error_type || 'NoError' }}
              </span>
              <h3>{{ item.title }}</h3>
            </div>
            <div class="item-meta">
              <span class="mono">{{ item.id }}</span>
              <span>{{ formatTime(item.created_at) }}</span>
              <span>{{ item.language === 'python' ? 'Python' : item.language }}</span>
              <span>{{ item.engine === 'deepseek-coder' ? 'DeepSeek-Coder' : '本地规则引擎' }}</span>
            </div>
          </div>
          <div class="item-side">
            <span class="tag" :class="item.verified ? 'tag-accent' : 'tag-amber'">
              {{ item.verified ? '✓ 已验证' : '待确认' }}
            </span>
            <span class="amount">{{ Number(item.charged ?? item.amount) === 0 ? '已买断' : money(item.amount) }}</span>
            <span class="open-arrow">→</span>
          </div>
        </RouterLink>

        <button
          class="delete-btn"
          type="button"
          aria-label="隐藏这条记录"
          title="隐藏记录（仅影响本机展示，可撤销）"
          @click.stop.prevent="removeItem(item.id, $event)"
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
            <path d="M4 7h16M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M6.5 7l.8 11a2 2 0 0 0 2 1.9h5.4a2 2 0 0 0 2-1.9l.8-11" stroke-linecap="round" />
            <path d="M10 11v5M14 11v5" stroke-linecap="round" />
          </svg>
        </button>
      </div>
    </div>

    <!-- 删除动效的终点图标 -->
    <div ref="trashDock" class="trash-dock" :class="{ active: deletingIds.length > 0 }" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
        <path d="M4 7h16M9 7V5.5A1.5 1.5 0 0 1 10.5 4h3A1.5 1.5 0 0 1 15 5.5V7M6.5 7l.8 11a2 2 0 0 0 2 1.9h5.4a2 2 0 0 0 2-1.9l.8-11" stroke-linecap="round" />
        <path d="M10 11v5M14 11v5" stroke-linecap="round" />
      </svg>
    </div>

    <Transition name="fade">
      <div v-if="undoState" class="undo-toast">
        <span>已隐藏 1 条记录</span>
        <button type="button" @click="undoRemove">撤销</button>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.history-page {
  max-width: 980px;
}

.history-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
}

.head-actions {
  display: flex;
  gap: 8px;
  padding-bottom: 4px;
}

/* ================= 统计 ================= */
.stats-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  margin-bottom: 18px;
}

.mini-stat {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.mini-stat span {
  font-size: 11.5px;
  color: var(--muted);
}

.mini-stat strong {
  font-size: 24px;
  letter-spacing: -0.03em;
  line-height: 1.3;
}

.mini-stat small {
  font-size: 12px;
  font-weight: 500;
  color: var(--muted);
}

/* ================= 时间范围滑杆 ================= */
.filter-card {
  display: flex;
  align-items: center;
  gap: 26px;
  padding: 14px 20px 10px;
  margin-bottom: 12px;
}

.filter-copy {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 132px;
}

.filter-label {
  font-size: 10.5px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--muted);
}

.filter-copy strong {
  font-size: 15px;
  letter-spacing: -0.01em;
}

.filter-copy .muted {
  font-size: 11px;
}

.range-slider {
  position: relative;
  flex: 1;
  min-width: 0;
  padding: 8px 6px 0;
  touch-action: none;
}

.range-track {
  position: relative;
  height: 4px;
  margin: 10px 0 16px;
  border-radius: 999px;
  background: var(--line);
}

.range-fill {
  position: absolute;
  inset: 0 auto 0 0;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--accent), var(--accent-dark));
}

.range-thumb {
  position: absolute;
  top: 50%;
  width: 18px;
  height: 18px;
  transform: translate(-50%, -50%);
  border-radius: 50%;
  border: 2px solid var(--accent);
  background: var(--surface);
  box-shadow: 0 2px 10px -2px rgba(15, 118, 110, 0.55);
  pointer-events: none;
}

.range-thumb.dragging {
  transition: none;
}

.range-thumb.settling {
  transition: left 0.42s cubic-bezier(0.22, 1.55, 0.36, 1);
}

.range-ticks {
  display: flex;
  justify-content: space-between;
  gap: 4px;
}

.range-tick {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--muted);
  font-size: 11.5px;
  line-height: 1.5;
  transition: color 0.2s ease, transform 0.3s cubic-bezier(0.34, 1.56, 0.64, 1);
}

.range-tick.active {
  color: var(--accent-dark);
  font-weight: 600;
  transform: translateY(-1px);
}

.tick-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--line-strong);
  transition: background 0.2s ease, transform 0.25s ease;
}

.range-tick.active .tick-dot {
  background: var(--accent);
  transform: scale(1.5);
}

/* ================= 工具条 ================= */
.list-tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 10px;
  padding: 0 4px;
  font-size: 11.5px;
}

.list-tools-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

/* ================= 列表与堆叠 ================= */
.history-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding-bottom: 8px;
}

.history-item {
  position: sticky;
  top: calc(var(--stack-top) + var(--stack-i, 0) * 9px);
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 13px 14px 13px 10px;
  transform-origin: center top;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease, scale 0.3s ease,
    opacity 0.2s ease;
  will-change: transform;
}

.history-item.is-stacked {
  scale: 1 0.955;
  box-shadow: 0 16px 30px -26px rgba(20, 40, 34, 0.55);
}

.history-item:hover {
  transform: translateY(-2px);
  border-color: var(--line-strong);
  box-shadow: var(--shadow-md);
}

.history-item.is-dragging {
  z-index: 8;
  border-color: var(--accent);
  box-shadow: 0 28px 54px -26px rgba(10, 25, 20, 0.6);
  transition: none;
}

.history-item.is-shifting {
  transition: transform 0.34s cubic-bezier(0.22, 1.4, 0.36, 1);
}

.history-list.no-stack .history-item {
  position: relative;
  top: auto;
}

/* 拖拽手柄 */
.drag-handle {
  flex: none;
  width: 24px;
  height: 34px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--line-strong);
  cursor: grab;
  touch-action: none;
  transition: color 0.15s ease, background 0.15s ease;
}

.drag-handle:hover {
  color: var(--accent);
  background: var(--accent-soft);
}

.drag-handle:active {
  cursor: grabbing;
}

.drag-handle svg {
  width: 15px;
  height: 15px;
}

/* 勾选框 */
.check-box {
  flex: none;
  width: 20px;
  height: 20px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 1.5px solid var(--line-strong);
  border-radius: 6px;
  background: var(--surface);
  transition: background 0.18s ease, border-color 0.18s ease;
}

.check-box svg {
  width: 12px;
  height: 12px;
  fill: none;
  stroke: #ffffff;
  stroke-width: 2.4;
  stroke-linecap: round;
  stroke-linejoin: round;
  opacity: 0;
  transform: scale(0.5);
  transition: opacity 0.15s ease, transform 0.18s ease;
}

.check-box:hover {
  border-color: var(--accent);
}

.check-box.checked {
  background: var(--accent);
  border-color: var(--accent);
  animation: checkPop 0.36s cubic-bezier(0.34, 1.56, 0.64, 1);
}

.check-box.checked svg {
  opacity: 1;
  transform: scale(1);
}

@keyframes checkPop {
  0% {
    transform: scale(0.82);
  }
  55% {
    transform: scale(1.18);
  }
  100% {
    transform: scale(1);
  }
}

/* 内容区 */
.item-link {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
}

.item-main {
  min-width: 0;
}

.item-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.item-title-row h3 {
  font-size: 14.5px;
  font-weight: 600;
  letter-spacing: -0.01em;
}

.error-chip {
  flex: none;
  padding: 2px 8px;
  border-radius: 6px;
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 10.5px;
  font-weight: 600;
}

.error-chip.ok {
  background: var(--accent-soft);
  color: var(--accent-dark);
}

.item-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  margin-top: 5px;
  font-size: 11px;
  color: var(--muted);
}

.item-side {
  display: flex;
  align-items: center;
  gap: 14px;
  flex: none;
}

.amount {
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 600;
}

.open-arrow {
  color: var(--line-strong);
  font-size: 17px;
  transition: transform 0.15s ease, color 0.15s ease;
}

.history-item:hover .open-arrow {
  color: var(--accent);
  transform: translateX(2px);
}

/* 删除按钮 */
.delete-btn {
  flex: none;
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 8px;
  background: transparent;
  color: var(--muted);
  transition: color 0.15s ease, background 0.15s ease, border-color 0.15s ease;
}

.delete-btn:hover {
  color: var(--danger);
  background: var(--danger-soft);
  border-color: rgba(180, 35, 24, 0.2);
}

.delete-btn svg {
  width: 16px;
  height: 16px;
}

.history-item.deleting {
  pointer-events: none;
}

/* 删除图标终点 */
.trash-dock {
  position: fixed;
  right: 26px;
  bottom: 30px;
  z-index: 45;
  width: 46px;
  height: 46px;
  display: grid;
  place-items: center;
  border: 1px solid var(--line-strong);
  border-radius: 14px;
  background: var(--surface);
  color: var(--muted);
  box-shadow: var(--shadow-md);
  transition: color 0.2s ease, border-color 0.2s ease, transform 0.2s ease;
}

.trash-dock.active {
  color: var(--danger);
  border-color: var(--danger);
  transform: scale(1.1) rotate(-4deg);
}

.trash-dock svg {
  width: 20px;
  height: 20px;
}

/* 撤销提示 */
.undo-toast {
  position: fixed;
  left: 50%;
  bottom: 30px;
  transform: translateX(-50%);
  z-index: 70;
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px 16px;
  border-radius: 999px;
  background: #13201d;
  color: #eaf5f1;
  font-size: 13px;
  box-shadow: var(--shadow-md);
}

.undo-toast button {
  padding: 0;
  border: 0;
  background: transparent;
  color: #7fe6d6;
  font-size: 13px;
  font-weight: 600;
}

/* ================= 空状态 / 骨架 ================= */
.empty {
  padding: 56px 24px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.empty h2 {
  font-size: 19px;
}

.empty p {
  max-width: 420px;
  font-size: 13px;
}

.empty .btn {
  margin-top: 8px;
}

.empty-mark {
  display: grid;
  place-items: center;
  width: 56px;
  height: 56px;
  border-radius: 16px;
  background: var(--ink);
  color: #cdeee7;
  font-size: 17px;
  margin-bottom: 6px;
}

.empty-icon {
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  background: var(--danger-soft);
  color: var(--danger);
  font-size: 22px;
  font-weight: 700;
}

.loading-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.skeleton {
  height: 78px;
  background: linear-gradient(90deg, var(--surface) 25%, var(--surface-soft) 37%, var(--surface) 63%);
  background-size: 400% 100%;
  animation: shimmer 1.4s ease infinite;
}

@keyframes shimmer {
  0% {
    background-position: 100% 50%;
  }
  100% {
    background-position: 0 50%;
  }
}

/* ================= 响应式 ================= */
@media (max-width: 720px) {
  .history-head {
    flex-direction: column;
    align-items: flex-start;
  }

  .stats-row {
    grid-template-columns: 1fr 1fr;
  }

  .stats-row .mini-stat:last-child {
    grid-column: span 2;
  }

  .filter-card {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
    padding: 14px 16px 8px;
  }

  .filter-copy {
    flex-direction: row;
    align-items: baseline;
    gap: 8px;
  }

  .range-tick {
    font-size: 11px;
  }

  .history-item {
    align-items: flex-start;
    gap: 8px;
    padding: 12px 12px 12px 8px;
  }

  .drag-handle {
    margin-top: 4px;
  }

  .check-box {
    margin-top: 7px;
  }

  .delete-btn {
    margin-top: 3px;
  }

  .item-link {
    flex-direction: column;
    align-items: flex-start;
    gap: 10px;
  }

  .item-side {
    width: 100%;
    justify-content: space-between;
  }

  .open-arrow {
    margin-left: auto;
  }

  .trash-dock {
    right: 16px;
    bottom: 88px;
    width: 42px;
    height: 42px;
  }
}
</style>
