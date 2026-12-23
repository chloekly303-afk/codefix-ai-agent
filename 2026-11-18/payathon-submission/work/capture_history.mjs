import fs from 'node:fs'
import path from 'node:path'

const OUT = process.argv[2]
const BASE = process.argv[3] || 'http://127.0.0.1:8000'
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

async function findTarget() {
  for (let i = 0; i < 60; i += 1) {
    try {
      const list = await (await fetch('http://127.0.0.1:9333/json')).json()
      const page = list.find((item) => item.type === 'page')
      if (page) return page.webSocketDebuggerUrl
    } catch (error) {
      // wait
    }
    await sleep(300)
  }
  throw new Error('no target')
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
          message.error ? task.reject(new Error(message.error.message)) : task.resolve(message.result)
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
  width: 1440,
  height: 1100,
  deviceScaleFactor: 1,
  mobile: false,
})

const loaded = cdp.once('Page.loadEventFired')
await cdp.send('Page.navigate', { url: `${BASE}/#/history` })
await Promise.race([loaded, sleep(3000)])
await sleep(2200)

async function evaluate(expression) {
  const result = await cdp.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.text || 'eval failed')
  return result.result.value
}

// 数据已清理为纯 9.9 口径，直接整页截图（含统计区）
await sleep(600)

const metrics = await cdp.send('Page.getLayoutMetrics')
const shot = await cdp.send('Page.captureScreenshot', {
  format: 'png',
  captureBeyondViewport: true,
  clip: {
    x: 0,
    y: 0,
    width: 1440,
    height: Math.min(Math.ceil(metrics.contentSize.height), 2200),
    scale: 1,
  },
})
fs.writeFileSync(path.join(OUT, '05-历史记录.png'), Buffer.from(shot.data, 'base64'))
console.log('saved 05-历史记录.png')
process.exit(0)
