const fs = require('fs')

const file = process.argv[2]
const data = JSON.parse(fs.readFileSync(file, 'utf8'))

const reports = Object.values(data.reports || {}).filter(
  (report) => Number(report?.payment?.amount) === 9.9,
)
const keepOrders = new Set(reports.map((report) => report.order_id))

const clean = {
  orders: Object.fromEntries(
    Object.entries(data.orders || {}).filter(([id]) => keepOrders.has(id)),
  ),
  reports: Object.fromEntries(reports.map((report) => [report.id, report])),
  licenses: {},
}

fs.writeFileSync(file, JSON.stringify(clean, null, 2), 'utf8')
console.log('orders=' + Object.keys(clean.orders).length)
console.log('reports=' + Object.keys(clean.reports).length)
console.log('licenses=' + Object.keys(clean.licenses).length)
reports.forEach((report) => {
  console.log(
    [report.id, report.order_id, report.payment.amount, report.payment.mode, report.created_at].join(
      ' | ',
    ),
  )
})
