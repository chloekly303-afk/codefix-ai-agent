import fs from 'node:fs'
import path from 'node:path'

const OUT = process.argv[2]
const BASE = process.argv[3] || 'http://127.0.0.1:8000'
const PORT = 9333
const WIDTH = 1440
const HEIGHT = 1100

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

const SAMPLE = `scores = [45, 52, 59]
count = 0
avg = sum(scores) / count
print(avg)`

async function findTarget() {
  for (let i = 0; i < 60; i += 1) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json()
      const page = list.find((item) => item.type === 'page')
      if (page) return page.webSocketDebuggerUrl
    } catch (error) {
      // Edge 还没起来，继续等
    }
    await sleep(300)
  }
  throw new Error('无法连接 Edge 调试端口')
}

class CDP {
  constructor(url) {
    this.ws = new WebSocket(url)
    this.id = 0
    this.pending = new Map()
    this.handlers = new Map()
    this.ready = new Promise((resolve, reject) => {
      this.ws.onopen = resolve
      this.ws.onerror = reject
    })
    this.ws.onmessage = (event) => {
      const message = JSON.parse(event.data)
      if (message.id) {
        const task = this.pending.get(message.id)
        if (task) {
          this.pending.delete(message.id)
          if (message.error) task.reject(new Error(message.error.message))
          else task.resolve(message.result)
        }
        return
      }
      const list = this.handlers.get(message.method) || []
      list.forEach((handler) => handler(message.params))
    }
  }

  async send(method, params = {}) {
    await this.ready
    return new Promise((resolve, reject) => {
      const id = (this.id += 1)
      this.pending.set(id, { resolve, reject })
      this.ws.send(JSON.stringify({ id, method, params }))
    })
  }

  on(method, handler) {
    const list = this.handlers.get(method) || []
    list.push(handler)
    this.handlers.set(method, list)
  }

  once(method) {
    return new Promise((resolve) => this.on(method, resolve))
  }
}

const cdp = new CDP(await findTarget())
await cdp.send('Page.enable')
await cdp.send('Runtime.enable')
await cdp.send('Emulation.setDeviceMetricsOverride', {
  width: WIDTH,
  height: HEIGHT,
  deviceScaleFactor: 1,
  mobile: false,
})

async function goto(url) {
  const loaded = cdp.once('Page.loadEventFired')
  await cdp.send('Page.navigate', { url })
  await Promise.race([loaded, sleep(3000)])
  await sleep(1800)
}

async function evaluate(expression) {
  const result = await cdp.send('Runtime.evaluate', {
    expression,
    awaitPromise: true,
    returnByValue: true,
  })
  if (result.exceptionDetails) {
    throw new Error(result.exceptionDetails.text || '页面脚本执行失败')
  }
  return result.result.value
}

async function shot(name, { full = true, format = 'png' } = {}) {
  const params = { format, quality: format === 'jpeg' ? 92 : undefined, captureBeyondViewport: full }
  if (full) {
    const { contentSize } = await cdp.send('Page.getLayoutMetrics')
    params.clip = {
      x: 0,
      y: 0,
      width: WIDTH,
      height: Math.min(Math.ceil(contentSize.height), 6500),
      scale: 1,
    }
  }
  const result = await cdp.send('Page.captureScreenshot', params)
  fs.writeFileSync(path.join(OUT, name), Buffer.from(result.data, 'base64'))
  console.log('saved', name)
}

// 1. 首页（价格区）
await goto(`${BASE}/#/`)
await shot('01-首页.png')

// 2. 代码输入页
await goto(`${BASE}/#/input`)
await shot('02-代码输入.png')

// 3. 支付弹层：填入示例代码并提交（新 profile，未买断）
await evaluate(`(() => {
  const area = document.querySelector('textarea.editor-area')
  const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set
  setter.call(area, ${JSON.stringify(SAMPLE)})
  area.dispatchEvent(new Event('input', { bubbles: true }))
  return area.value.length
})()`)
await sleep(400)
await evaluate(`document.querySelector('.order-card .btn-primary').click(); true`)
let payReady = false
for (let i = 0; i < 60; i += 1) {
  payReady = await evaluate(`!!document.querySelector('.pay-modal')`)
  if (payReady) break
  await sleep(200)
}
if (!payReady) throw new Error('支付弹层未出现')
await sleep(800)
await shot('03-支付弹层.jpg', { full: false, format: 'jpeg' })

// 4. 诊断进度：拦住 diagnose 请求，截图后再放行
let paused = null
cdp.on('Fetch.requestPaused', (params) => {
  if (params.request.url.includes('/diagnose')) paused = params.requestId
})
await cdp.send('Fetch.enable', {
  patterns: [{ urlPattern: '*/diagnose', requestStage: 'Request' }],
})
await evaluate(`(() => {
  const button = [...document.querySelectorAll('.pay-actions button')].find((item) =>
    item.textContent.includes('模拟支付'),
  )
  if (!button) throw new Error('未找到模拟支付按钮')
  button.click()
  return true
})()`)
for (let i = 0; i < 80; i += 1) {
  if (paused) break
  await sleep(100)
}
if (!paused) throw new Error('诊断请求没有被拦截')
await sleep(900)
await shot('03b-诊断进度.png', { full: false })
await cdp.send('Fetch.continueRequest', { requestId: paused })
await cdp.send('Fetch.disable')

// 5. 报告页
let reportReady = false
for (let i = 0; i < 120; i += 1) {
  const hash = await evaluate('location.hash')
  if (hash.startsWith('#/report/')) {
    reportReady = true
    break
  }
  await sleep(200)
}
if (!reportReady) throw new Error('诊断完成但没有进入报告页')
await sleep(1800)
await shot('04-诊断报告.png')

// 6. 历史记录
await goto(`${BASE}/#/history`)
await sleep(800)
await shot('05-历史记录.png')

console.log('done')
process.exit(0)
