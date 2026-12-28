// Report a Problem's relay (ROADMAP 3.82): a Cloudflare Worker that makes an issue in a private repository of each report the
// app sends (packages/player/src/exp_runtime/problem_report.py). The key stays here, never in the app. Setup: README.md.
//
// What the Worker has: the secret GITHUB_TOKEN (a fine-grained key for the reports' repository alone: Issues and Contents, read
// and write), the KV namespace LIMITS (counts), and optionally the variables REPO, and CLOSED = yes, which turns reports away (the
// app keeps them and tries again another day).

const REPO = '1timewire1/shshd-reports'
const MOST_BYTES = 1_500_000            // a whole report, its picture included
const PER_HOUR = 6                      // from one network address
const PER_DAY = 100                     // from everyone
const DAY = 86400

export default {
  async fetch(request, env) {
    const missing = ['LIMITS', 'GITHUB_TOKEN'].filter(name => !env[name])
    if (request.method === 'GET') {
      return reply(200, 'SHSHD Runtime problem reports' + (missing.length ? ` (not ready: no ${missing.join(', no ')})` : ''))
    }
    if (request.method !== 'POST') return reply(405, 'POST a report')
    if (env.CLOSED === 'yes' || missing.length) return reply(503, 'closed')
    if (Number(request.headers.get('content-length') || 0) > MOST_BYTES) return reply(413, 'too large')
    const text = await request.text()
    if (text.length > MOST_BYTES) return reply(413, 'too large')
    let report
    try { report = checked(JSON.parse(text)) } catch { return reply(400, 'not a report') }

    // The same report again (its first reply was lost): already an issue.
    if (await env.LIMITS.get('r:' + report.id)) return reply(200, 'known')
    const now = new Date(), day = now.toISOString().slice(0, 10)
    const sender = await digest(day + (request.headers.get('cf-connecting-ip') || ''))      // (never the address itself)
    const hour = `a:${sender}:${now.getUTCHours()}`, whole = `d:${day}`
    const [mine, all] = (await Promise.all([env.LIMITS.get(hour), env.LIMITS.get(whole)])).map(Number)
    if (mine >= PER_HOUR || all >= PER_DAY) return reply(429, 'too many')
    await Promise.all([count(env, hour, mine, 2 * 3600), count(env, whole, all, 2 * DAY)])

    const picture = await keepPicture(env, report, day)
    if (!await makeIssue(env, report, picture)) return reply(502, 'not kept')
    await count(env, 'r:' + report.id, 0, 30 * DAY)
    return reply(201, 'thank you')
  },
}

const reply = (status, text) => new Response(text, { status, headers: { 'content-type': 'text/plain' } })

async function count(env, key, now, seconds) {
  try { await env.LIMITS.put(key, String(now + 1), { expirationTtl: seconds }) } catch { /* (KV: one write a second to a key) */ }
}

async function digest(text) {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)))
  return [...bytes.slice(0, 8)].map(b => b.toString(16).padStart(2, '0')).join('')
}

// -- the report ------------------------------------------------------------------------------------------------------

const words = (value, most) => typeof value === 'string' ? value.slice(0, most) : ''
const plain = value => ['string', 'number', 'boolean'].includes(typeof value) || value === null

// Only the fields a report has, each cut to its size. Throws on anything else.
function checked(data) {
  if (data === null || typeof data !== 'object' || data.v !== 1 || !/^[0-9a-f]{32}$/.test(data.id)) throw new Error('report')
  const flat = (value, most) => Object.fromEntries(Object.entries(value && typeof value === 'object' ? value : {})
    .slice(0, 80).map(([key, item]) => [key.slice(0, 40), (plain(item) ? String(item) : JSON.stringify(item)).slice(0, most)]))
  const story = data.story && typeof data.story === 'object' ? data.story : {}
  const { history, ...place } = story
  const list = (value, count, most) => (Array.isArray(value) ? value : []).slice(0, count).map(item => words(item, most))
  return {
    id: data.id, time: words(data.time, 30), comment: words(data.comment, 1000), app: words(data.app, 40),
    device: words(data.device, 120), platform: words(data.platform, 20), game: words(data.game, 60), screen: words(data.screen, 30),
    story: flat(place, 400), history: list(history, 10, 600), options: flat(data.options, 100), addons: list(data.addons, 60, 100),
    log: words(data.log, 45_000), picture: jpeg(data.picture),
  }
}

// A JPEG's base64, or null.
function jpeg(value) {
  return typeof value === 'string' && value.startsWith('/9j/') && /^[A-Za-z0-9+/]+={0,2}$/.test(value) ? value : null
}

// Text shown exactly as written: no mention, link or markup of its own takes effect.
function block(text) {
  const longest = Math.max(2, ...(text.match(/`+/g) || []).map(run => run.length))
  const fence = '`'.repeat(longest + 1)
  return `${fence}text\n${text}\n${fence}`
}

const table = pairs => block(Object.entries(pairs).map(([key, value]) => `${key}: ${value}`).join('\n'))
const folded = (title, body) => `<details><summary>${title}</summary>\n\n${body}\n\n</details>`

function issue(report, picture) {
  const line = text => text.replace(/[\s@#`<>[\]]+/g, ' ').trim()
  const first = line(report.comment).slice(0, 70) || line(report.story.error || '').slice(0, 70) || 'no comment'
  const place = line(report.story.episode || '').slice(0, 60)
  const parts = [
    block(report.comment || '(nothing written)'),
    picture ? `![The screen](${picture}?raw=true)` : report.picture ? '(Its picture could not be kept.)' : '(No picture.)',
    table({ time: report.time, app: report.app, device: report.device, game: report.game, screen: report.screen, ...report.story }),
  ]
  if (report.history.length) parts.push(folded('Last lines', block(report.history.join('\n'))))
  if (Object.keys(report.options).length) parts.push(folded('Options changed', table(report.options)))
  if (report.addons.length) parts.push(folded('Add-ons', block(report.addons.join('\n'))))
  parts.push(folded('Log', block(report.log || '(empty)')))
  parts.push(`Report ${report.id}`)
  return {
    title: `${place || line(report.game) || 'App'}: ${first}`,
    body: parts.join('\n\n').slice(0, 65_000),
    labels: [line(report.game), report.platform].map(label => label.replace(/,/g, '').slice(0, 45).trim()).filter(Boolean),
  }
}

// -- GitHub ----------------------------------------------------------------------------------------------------------

function github(env, method, path, body) {
  return fetch(`${env.GITHUB_API || 'https://api.github.com'}/repos/${env.REPO || REPO}/${path}`, {
    method, body: JSON.stringify(body),
    headers: {
      authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: 'application/vnd.github+json', 'content-type': 'application/json',
      'x-github-api-version': '2022-11-28', 'user-agent': 'shshd-report-relay',
    },
  })
}

// The picture's page in the repository, or null: the report is worth keeping without it.
async function keepPicture(env, report, day) {
  if (!report.picture) return null
  try {
    const answer = await github(env, 'PUT', `contents/pictures/${day.slice(0, 7)}/${report.id}.jpg`,
      { message: `Picture of report ${report.id}`, content: report.picture })
    if (answer.ok) return (await answer.json()).content.html_url
    console.log('picture', answer.status)
  } catch (error) { console.log('picture', String(error)) }
  return null
}

async function makeIssue(env, report, picture) {
  const made = issue(report, picture)
  try {
    let answer = await github(env, 'POST', 'issues', made)
    if (answer.status === 422) answer = await github(env, 'POST', 'issues', { title: made.title, body: made.body })
    if (!answer.ok) console.log('issue', answer.status)
    return answer.ok
  } catch (error) { console.log('issue', String(error)); return false }
}
