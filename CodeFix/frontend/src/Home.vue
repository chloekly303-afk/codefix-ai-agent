<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api, money } from './api'

const meta = ref({ price: 9.9, pay_mode: 'mock', llm_enabled: false })
const total = ref(0)

onMounted(async () => {
  try {
    const [config, history] = await Promise.all([api.getConfig(), api.getHistory()])
    meta.value = config
    total.value = history.total
  } catch (error) {
    console.warn(error.message)
  }
})

const steps = [
  { no: '01', title: '粘贴代码', desc: '支持 Python 基础、操作系统、计算机网络相关代码，直接粘贴即可。' },
  { no: '02', title: '支付宝一次买断', desc: '¥9.9 买断，永久使用。支付一次之后，再发起诊断都不再收费。' },
  { no: '03', title: '自动诊断并出报告', desc: 'Agent 真实运行代码、捕获异常、定位 bug，输出修复代码与知识点讲解。' },
]

const courses = [
  { name: 'Python 程序设计', detail: '异常处理、数据类型、作用域、函数与递归' },
  { name: '数据结构', detail: '列表 / 字典 / 栈 / 队列 / 递归与复杂度' },
  { name: '操作系统', detail: '文件描述符、进程线程、fork、死锁与并发' },
  { name: '计算机网络', detail: 'TCP 三次握手、socket 编程、IP 与子网划分' },
]
</script>

<template>
  <div class="home">
    <!-- Hero -->
    <section class="hero container">
      <div class="hero-copy">
        <span class="eyebrow">PAYATHON 2026 · Skill Pay</span>
        <h1>
          粘贴代码，一次买断，<br />
          修好每一个 bug。
        </h1>
        <p class="hero-lead">
          CodeFix 是面向计算机专业学生的代码诊断智能体。它会真实运行你的代码、捕获异常、
          定位根因，并给出可以直接运行的修复代码和对应的课程知识点。
        </p>
        <div class="hero-actions">
          <RouterLink to="/input" class="btn btn-primary">
            立即诊断 · {{ money(meta.price) }}
            <span class="arrow">→</span>
          </RouterLink>
          <RouterLink to="/history" class="btn btn-ghost">查看历史报告</RouterLink>
        </div>
        <div class="hero-assurance">
          <span><i class="dot"></i>支付宝一次买断</span>
          <span>一次支付 · 永久使用</span>
          <span>{{ meta.llm_enabled ? 'DeepSeek-Coder 驱动' : '本地规则引擎驱动' }}</span>
        </div>
      </div>

      <div class="hero-visual" aria-hidden="true">
        <div class="preview-card">
          <div class="preview-head">
            <span class="window-dots"><i></i><i></i><i></i></span>
            <span class="mono">student.py</span>
            <span class="tag tag-accent">诊断中</span>
          </div>
          <pre class="preview-code"><span class="code-line"><em>1</em>scores = [45, 52, 59, 38, 47]</span><span class="code-line"><em>2</em>count = 0</span><span class="code-line"><em>3</em>for s in scores:</span><span class="code-line"><em>4</em>    if s &gt;= 60:</span><span class="code-line"><em>5</em>        count += 1</span><span class="code-line danger"><em>6</em>avg = total / count</span></pre>
          <div class="preview-error">
            <span class="error-dot"></span>
            <div>
              <strong class="mono">ZeroDivisionError</strong>
              <span>line 6 · division by zero</span>
            </div>
          </div>
          <div class="preview-fix">
            <span class="fix-label">修复建议</span>
            <code>avg = total / count if count else 0</code>
            <span class="verify"><i>✓</i> 复跑验证通过</span>
          </div>
          <div class="preview-knowledge">
            <span class="tag">Python 基础</span>
            <span class="tag">异常处理</span>
            <span class="tag">边界条件</span>
          </div>
        </div>
        <div class="float-chip chip-pay">
          <span class="chip-icon">支</span>
          <div>
            <strong>支付成功</strong>
            <small class="mono">{{ money(meta.price) }} · 永久授权</small>
          </div>
        </div>
      </div>
    </section>

    <!-- 数据条 -->
    <section class="stats container">
      <div class="stat">
        <strong>{{ money(meta.price) }}</strong>
        <span>一次买断价格</span>
      </div>
      <div class="stat">
        <strong>∞</strong>
        <span>解锁后可无限次诊断</span>
      </div>
      <div class="stat">
        <strong>6+</strong>
        <span>内置经典异常修复规则</span>
      </div>
      <div class="stat">
        <strong>{{ total }}</strong>
        <span>本机已完成诊断</span>
      </div>
    </section>

    <!-- 使用流程 -->
    <section class="section container">
      <div class="section-head">
        <span class="eyebrow">How it works</span>
        <h2 class="section-title">三步完成一次诊断</h2>
        <p class="muted">支付一次 ¥9.9 永久解锁，之后诊断不再收费。</p>
      </div>
      <div class="steps">
        <article v-for="step in steps" :key="step.no" class="step card">
          <span class="step-no mono">{{ step.no }}</span>
          <h3>{{ step.title }}</h3>
          <p>{{ step.desc }}</p>
        </article>
      </div>
    </section>

    <!-- Skill Pay 闭环 -->
    <section class="section container">
      <div class="loop-card card">
        <div class="loop-copy">
          <span class="eyebrow">Skill Pay</span>
          <h2 class="section-title">为「一次 AI 技能买断」收费</h2>
          <p>
            CodeFix 把代码诊断封装成一个可买断的 AI 技能。用户支付 ¥9.9 后
            <strong>永久解锁，之后发起诊断不再收费</strong>；未解锁用户仍会被拦截，
            相同代码重复提交直接返回缓存报告，不会重复消耗模型额度。
          </p>
          <div class="loop-notes">
            <span><i>✓</i> 支付一次 ¥9.9，永久使用</span>
            <span><i>✓</i> 支付回调与模拟支付共用同一状态机</span>
            <span><i>✓</i> 相同内容命中缓存，不重复调用模型</span>
            <span><i>✓</i> 报告永久保存在历史记录，可反复查看</span>
          </div>
        </div>
        <div class="loop-flow">
          <div class="flow-node">
            <span class="flow-icon">1</span>
            <strong>提交代码</strong>
            <small>创建待支付订单</small>
          </div>
          <span class="flow-arrow">→</span>
          <div class="flow-node accent">
            <span class="flow-icon">2</span>
            <strong>支付宝买断</strong>
            <small>{{ meta.pay_mode === 'mock' ? '演示：模拟回调' : '真实扫码支付' }} · {{ money(meta.price) }}</small>
          </div>
          <span class="flow-arrow">→</span>
          <div class="flow-node">
            <span class="flow-icon">3</span>
            <strong>自动诊断</strong>
            <small>运行 · 定位 · 修复</small>
          </div>
          <span class="flow-arrow">→</span>
          <div class="flow-node">
            <span class="flow-icon">4</span>
            <strong>诊断报告</strong>
            <small>代码 + 知识点</small>
          </div>
        </div>
      </div>
    </section>

    <!-- 课程方向 -->
    <section class="section container">
      <div class="section-head">
        <span class="eyebrow">For CS students</span>
        <h2 class="section-title">不止改代码，还讲清楚为什么</h2>
        <p class="muted">每份报告都会把异常映射回课堂上学的知识点。</p>
      </div>
      <div class="courses">
        <article v-for="course in courses" :key="course.name" class="course card">
          <h3>{{ course.name }}</h3>
          <p>{{ course.detail }}</p>
        </article>
      </div>
    </section>

    <!-- 尾号 CTA -->
    <section class="container">
      <div class="cta card">
        <div>
          <h2>下一次实验课，把报错交给 CodeFix。</h2>
          <p>粘贴代码 → 支付宝 ¥9.9 买断 → 永久使用，随时拿到可运行的修复代码和知识点讲解。</p>
        </div>
        <RouterLink to="/input" class="btn btn-dark">开始诊断 · {{ money(meta.price) }}</RouterLink>
      </div>
    </section>
  </div>
</template>

<style scoped>
/* ================= Hero ================= */
.hero {
  display: grid;
  grid-template-columns: 1.06fr 0.94fr;
  gap: 56px;
  align-items: center;
  padding-top: 18px;
}

.hero h1 {
  margin-top: 16px;
  font-size: clamp(38px, 5vw, 58px);
  line-height: 1.14;
  letter-spacing: -0.045em;
  font-weight: 700;
}

.hero-lead {
  margin-top: 20px;
  max-width: 520px;
  color: var(--ink-soft);
  font-size: 16px;
  line-height: 1.85;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 28px;
}

.hero-actions .arrow {
  font-size: 16px;
  transition: transform 0.15s ease;
}

.hero-actions .btn:hover .arrow {
  transform: translateX(3px);
}

.hero-assurance {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-top: 24px;
  font-size: 12.5px;
  color: var(--muted);
}

.hero-assurance span {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}

.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--accent);
}

/* ================= 右侧诊断卡片 ================= */
.hero-visual {
  position: relative;
  padding: 8px 0 36px 14px;
}

.preview-card {
  position: relative;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-lg);
  box-shadow: 0 30px 60px -42px rgba(20, 40, 34, 0.55);
  overflow: hidden;
}

.preview-head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-soft);
  font-size: 12px;
  color: var(--muted);
}

.preview-head .tag {
  margin-left: auto;
}

.window-dots {
  display: inline-flex;
  gap: 5px;
}

.window-dots i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #d6dbd3;
}

.preview-code {
  margin: 0;
  padding: 16px 0;
  background: var(--code-bg);
  color: #cfe2dc;
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.9;
}

.preview-code .code-line {
  display: block;
  padding: 0 18px;
  border-left: 2px solid transparent;
}

.preview-code em {
  display: inline-block;
  width: 22px;
  margin-right: 10px;
  color: #5d7a72;
  font-style: normal;
  text-align: right;
  user-select: none;
}

.preview-code .danger {
  background: rgba(180, 35, 24, 0.22);
  border-left-color: #f97066;
  color: #ffd9d4;
}

.preview-error {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 14px 16px 0;
  padding: 10px 12px;
  border: 1px solid rgba(180, 35, 24, 0.18);
  background: var(--danger-soft);
  border-radius: 10px;
}

.error-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--danger);
  flex: none;
}

.preview-error div {
  display: flex;
  flex-direction: column;
  line-height: 1.4;
}

.preview-error strong {
  font-size: 12.5px;
  color: var(--danger);
}

.preview-error span {
  font-size: 11.5px;
  color: #8a4a44;
}

.preview-fix {
  margin: 10px 16px 0;
  padding: 12px;
  border: 1px solid rgba(15, 118, 110, 0.2);
  background: var(--accent-soft);
  border-radius: 10px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.fix-label {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.08em;
  color: var(--accent-dark);
}

.preview-fix code {
  font-size: 12px;
  color: #0a4b45;
  white-space: nowrap;
  overflow-x: auto;
}

.verify {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11.5px;
  color: var(--accent-dark);
}

.verify i {
  font-style: normal;
  font-weight: 700;
}

.preview-knowledge {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 14px 16px 18px;
}

.float-chip {
  position: absolute;
  left: 0;
  bottom: 6px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: 12px;
  box-shadow: var(--shadow-md);
  animation: float 5s ease-in-out infinite;
}

.chip-icon {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background: #1677ff;
  color: #fff;
  font-size: 15px;
  font-weight: 700;
}

.float-chip div {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
}

.float-chip strong {
  font-size: 12.5px;
}

.float-chip small {
  font-size: 11px;
  color: var(--muted);
}

@keyframes float {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-6px);
  }
}

/* ================= 数据条 ================= */
.stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 1px;
  margin-top: 58px;
  background: var(--line);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  overflow: hidden;
}

.stat {
  background: var(--surface);
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.stat strong {
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.stat span {
  font-size: 12px;
  color: var(--muted);
}

/* ================= 通用 section ================= */
.section {
  margin-top: 66px;
}

.section-head {
  max-width: 620px;
  margin-bottom: 22px;
}

.section-head h2 {
  margin-top: 10px;
}

.section-head p {
  margin-top: 8px;
  font-size: 14px;
}

/* ================= 步骤 ================= */
.steps {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
}

.step {
  padding: 22px;
  position: relative;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}

.step:hover {
  transform: translateY(-3px);
  box-shadow: var(--shadow-md);
}

.step-no {
  font-size: 12px;
  font-weight: 700;
  color: var(--accent);
  letter-spacing: 0.08em;
}

.step h3 {
  margin-top: 14px;
  font-size: 17px;
}

.step p {
  margin-top: 8px;
  font-size: 13.5px;
  color: var(--muted);
  line-height: 1.8;
}

/* ================= 闭环 ================= */
.loop-card {
  padding: 34px;
  background:
    linear-gradient(135deg, rgba(15, 118, 110, 0.055), transparent 55%),
    var(--surface);
}

.loop-copy {
  max-width: 640px;
}

.loop-copy h2 {
  margin-top: 10px;
}

.loop-copy p {
  margin-top: 12px;
  color: var(--ink-soft);
  font-size: 14.5px;
  line-height: 1.9;
}

.loop-copy strong {
  color: var(--accent-dark);
}

.loop-notes {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 16px;
  font-size: 13px;
  color: var(--muted);
}

.loop-notes i {
  color: var(--accent);
  font-style: normal;
  font-weight: 700;
  margin-right: 6px;
}

.loop-flow {
  display: flex;
  align-items: stretch;
  gap: 10px;
  margin-top: 28px;
  flex-wrap: wrap;
}

.flow-node {
  flex: 1;
  min-width: 140px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.flow-node.accent {
  border-color: rgba(15, 118, 110, 0.4);
  background: var(--accent-soft);
}

.flow-icon {
  display: inline-grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--ink);
  color: #fff;
  font-size: 11px;
  margin-bottom: 6px;
}

.flow-node.accent .flow-icon {
  background: var(--accent);
}

.flow-node strong {
  font-size: 14px;
}

.flow-node small {
  color: var(--muted);
  font-size: 11.5px;
}

.flow-arrow {
  align-self: center;
  color: var(--line-strong);
  font-size: 18px;
}

/* ================= 课程 ================= */
.courses {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.course {
  padding: 20px;
}

.course h3 {
  font-size: 15px;
}

.course p {
  margin-top: 6px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.8;
}

/* ================= CTA ================= */
.cta {
  margin-top: 66px;
  padding: 30px 34px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  background: var(--ink);
  border-color: var(--ink);
  color: #f2f8f5;
}

.cta h2 {
  font-size: 23px;
  letter-spacing: -0.02em;
}

.cta p {
  margin-top: 6px;
  color: #a9bdb6;
  font-size: 13.5px;
}

.cta .btn-dark {
  background: #f2f8f5;
  color: var(--ink);
}

.cta .btn-dark:hover {
  background: #ffffff;
}

/* ================= 响应式 ================= */
@media (max-width: 980px) {
  .hero {
    grid-template-columns: 1fr;
    gap: 34px;
  }

  .hero-visual {
    max-width: 560px;
    padding-left: 0;
  }

  .courses {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 720px) {
  .stats {
    grid-template-columns: repeat(2, 1fr);
    margin-top: 42px;
  }

  .steps {
    grid-template-columns: 1fr;
  }

  .loop-card {
    padding: 22px;
  }

  .flow-arrow {
    display: none;
  }

  .flow-node {
    min-width: calc(50% - 6px);
  }

  .cta {
    flex-direction: column;
    align-items: flex-start;
    padding: 24px;
  }

  .courses {
    grid-template-columns: 1fr;
  }
}
</style>
