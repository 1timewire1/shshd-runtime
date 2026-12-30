// Report a Problem's relay (ROADMAP 3.82): a Cloudflare Worker that makes an issue in a private repository of each report the
// app sends (packages/player/src/exp_runtime/problem_report.py). The key stays here, never in the app. Setup: README.md.
//
// An episode or add-on the project doesn't have comes after its report, at /files/SHA256?report=ID, and is passed straight on to a
// release of the same repository.
//
// What the Worker has: the secret GITHUB_TOKEN (a fine-grained key for the reports' repository alone: Issues and Contents, read
// and write), the KV namespace LIMITS (counts), and optionally the variables REPO, and CLOSED = yes, which turns reports away (the
// app keeps them and tries again another day).

const REPO = '1timewire1/shshd-reports'
const MOST_BYTES = 1_500_000            // a whole report, its picture included
const PER_HOUR = 6                      // from one network address
const PER_DAY = 100                     // from everyone
const DAY = 86400
const SAVE_LETTERS = 560_000             // a story's save, gzipped, as base64 (report_save.py's MOST)
const FILE_BYTES = 50_000_000           // an episode; the add-ons of a report have as much again together (known_files.py)
const FILES = 5                         // with one report
const FILES_PER_DAY = 40                // from everyone
const PLATFORMS = ['Android', 'iOS', 'Windows', 'macOS', 'Linux']       // (labels: only words of these two lists become one)
const GAMES = ['Surviving High School', 'Cause of Death']

export default {
  async fetch(request, env, context) {
    const missing = ['LIMITS', 'GITHUB_TOKEN'].filter(name => !env[name])
    if (request.method === 'GET') {
      return reply(200, 'SHSHD Runtime problem reports' + (missing.length ? ` (not ready: no ${missing.join(', no ')})` : ''))
    }
    if (!['POST', 'PUT'].includes(request.method)) return reply(405, 'POST a report')
    if (env.CLOSED === 'yes' || missing.length) return reply(503, 'closed')
    if (request.method === 'PUT') return takeFile(request, env)
    // (a web page can't send this type from its visitors' browsers without asking first, and OPTIONS is turned away)
    if (!/^application\/json\b/i.test(request.headers.get('content-type') || '')) return reply(415, 'POST a report')
    if (Number(request.headers.get('content-length') || 0) > MOST_BYTES) return reply(413, 'too large')
    const text = await wholeText(request, MOST_BYTES)
    if (text === null) return reply(413, 'too large')
    let report
    try { report = checked(JSON.parse(text)) } catch { return reply(400, 'not a report') }

    // (finished even if the app closes or loses its connection meanwhile: else the picture was kept and no issue made)
    const work = take(request, env, report)
    context?.waitUntil(work.catch(() => {}))
    return work
  },
}

async function take(request, env, report) {
  // The same report again (its first reply was lost): already an issue.
  if (await env.LIMITS.get('r:' + report.id)) return reply(200, 'known')
  const now = new Date(), day = now.toISOString().slice(0, 10)
  const sender = await digest(day + (request.headers.get('cf-connecting-ip') || ''))      // (never the address itself)
  const hour = `a:${sender}:${now.getUTCHours()}`, whole = `d:${day}`
  const room = await taken(env, [[hour, PER_HOUR, 2 * 3600], [whole, PER_DAY, 2 * DAY]])
  if (room !== true) return room
  if (await dayIsFull(env, day)) return reply(429, 'too many')

  // (one after the other: two changes to a repository at once turn one away)
  const picture = await keep(env, report, day, 'pictures', 'jpg', report.picture)
  const save = await keep(env, report, day, 'saves', 'json.gz', report.save)
  report.release = `files-${day.slice(0, 7)}`
  // Only what a report named, at the size it named, is taken afterwards.
  try {
    await Promise.all(report.files.filter(file => file.sent === 'included').map(file =>
      env.LIMITS.put(`f:${report.id}:${file.sha256}`, `${file.size} ${report.release}`, { expirationTtl: 31 * DAY })))
  } catch (error) { console.log('files', String(error)) }
  if (!await makeIssue(env, report, picture, save)) return reply(502, 'not kept')
  await put(env, 'r:' + report.id, 1, 30 * DAY)
  return reply(201, 'thank you')
}

const reply = (status, text) => new Response(text, { status, headers: { 'content-type': 'text/plain' } })

// The counts this Worker's copy made lately. LIMITS is read and written a moment apart, so reports sent all at once would each
// read the same number there; here each counts as it comes. (Another copy of the Worker, far away, has its own.)
const lately = new Map()

// One more under each [key, most, seconds] of `counts`: true, or the reply that turns the request away.
async function taken(env, counts) {
  let kept
  try { kept = (await Promise.all(counts.map(([key]) => env.LIMITS.get(key)))).map(Number) } catch { return reply(503, 'closed') }
  // (nothing waits from here to `lately.set`)
  const now = counts.map(([key], at) => Math.max(kept[at], lately.get(key) || 0) + 1)
  if (now.some((number, at) => number > counts[at][1])) return reply(429, 'too many')
  if (lately.size > 5000) for (const key of lately.keys()) if (key.startsWith('a:')) lately.delete(key)       // (never the day's)
  counts.forEach(([key], at) => lately.set(key, now[at]))
  const written = await Promise.all(counts.map(([key, , seconds], at) => put(env, key, now[at], seconds, true)))
  // A count that can't be kept (the day's writes are used up) limits nothing: turned away, and the app tries another day.
  return written.every(Boolean) || reply(503, 'closed')
}

// Whether LIMITS took it. It takes one write a second to a key, so a count waits and tries once more, with the newest number.
async function put(env, key, value, seconds, again = false) {
  try { await env.LIMITS.put(key, String(value), { expirationTtl: seconds }); return true } catch { if (!again) return false }
  await new Promise(done => setTimeout(done, 1100))
  return put(env, key, Math.max(value, lately.get(key) || 0), seconds)
}

// A request's text, or null past `most` bytes, without reading further.
async function wholeText(request, most) {
  const reader = request.body?.getReader(), parts = []
  let size = 0
  while (reader) {
    const { done, value } = await reader.read()
    if (done) break
    size += value.length
    if (size > most) { await reader.cancel(); return null }
    parts.push(value)
  }
  return new Blob(parts).text()
}

async function digest(text) {
  const bytes = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)))
  return [...bytes.slice(0, 8)].map(b => b.toString(16).padStart(2, '0')).join('')
}

// -- the report ------------------------------------------------------------------------------------------------------

// (no control characters, nor what turns writing round: a report is read in a terminal too)
const CONTROLS = /[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g
const words = (value, most) => typeof value === 'string' ? value.replace(CONTROLS, '').slice(0, most) : ''
const plain = value => ['string', 'number', 'boolean'].includes(typeof value) || value === null

// Only the fields a report has, each cut to its size. Throws on anything else.
function checked(data) {
  if (data === null || typeof data !== 'object' || data.v !== 1 || !/^[0-9a-f]{32}$/.test(data.id)) throw new Error('report')
  const flat = (value, most) => Object.fromEntries(Object.entries(value && typeof value === 'object' ? value : {})
    .slice(0, 80).map(([key, item]) => [words(key, 40), words(plain(item) ? String(item) : JSON.stringify(item), most)]))
  const story = data.story && typeof data.story === 'object' ? data.story : {}
  const { history, ...place } = story
  const list = (value, count, most) => (Array.isArray(value) ? value : []).slice(0, count).map(item => words(item, most))
  return {
    id: data.id, time: words(data.time, 30), comment: words(data.comment, 1000), app: words(data.app, 40),
    device: words(data.device, 120), platform: words(data.platform, 20), game: words(data.game, 60), screen: words(data.screen, 30),
    story: flat(place, 400), history: list(history, 10, 600), options: flat(data.options, 100), addons: list(data.addons, 60, 100),
    files: files(data.files), log: words(data.log, 45_000), picture: jpeg(data.picture), save: gzipped(data.save),
  }
}

// The files a report names. Those to come: one episode, and the rest within one more file's room together.
function files(list) {
  const seen = new Set()
  let room = FILE_BYTES, episodes = 0
  return (Array.isArray(list) ? list : []).slice(0, 2 * FILES).filter(file => {
    const good = file && /^[0-9a-f]{64}$/.test(file.sha256) && Number.isInteger(file.size) && file.size > 0 && !seen.has(file.sha256)
    if (good) seen.add(file.sha256)
    return good
  }).map((file, at) => {
    const addon = file.kind === 'addon' || ++episodes > 1
    const fits = at < FILES && file.size <= (addon ? room : FILE_BYTES)
    if (addon && fits) room -= file.size
    return { kind: addon ? 'add-on' : 'episode', name: words(file.name, 120), sha256: file.sha256, size: file.size,
      sent: file.sent === 'included' ? (fits ? 'included' : 'too large') : words(file.sent, 20) }
  })
}

// A gzip's base64, or null.
function gzipped(value) {
  return typeof value === 'string' && value.length <= SAVE_LETTERS && value.startsWith('H4sI') && /^[A-Za-z0-9+/]+={0,2}$/.test(value)
    ? value : null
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

function issue(report, picture, save, repo) {
  const line = text => text.replace(/[\s@#`<>[\]]+/g, ' ').trim()
  const first = line(report.comment).slice(0, 70) || line(report.story.error || '').slice(0, 70) || 'no comment'
  const place = line(report.story.episode || '').slice(0, 60)
  const parts = [
    block(report.comment || '(nothing written)'),
    picture ? `![The screen](${picture}?raw=true)` : report.picture ? '(Its picture could not be kept.)' : '(No picture.)',
    table({ time: report.time, app: report.app, device: report.device, game: report.game, screen: report.screen, ...report.story }),
  ]
  if (save) parts.push(`[The story's save](${save}?raw=true) (typed names taken out)`)
  else if (report.save) parts.push('(Its save could not be kept.)')
  if (report.files.length) {
    const told = report.files.map(file => `${file.kind}: ${file.name} (${file.size} bytes, ${file.sent})\n${file.sha256}`)
    const links = report.files.filter(file => file.sent === 'included').map(file =>
      `- [${file.kind} ${file.sha256.slice(0, 16)}](https://github.com/${repo}/releases/download/${report.release}/${file.sha256}.exp)`)
    parts.push('**Files we may not have**\n\n' + block(told.join('\n')))
    if (links.length) parts.push('They follow the report: a link works once its file is in.\n\n' + links.join('\n'))
  }
  if (report.history.length) parts.push(folded('Last lines', block(report.history.join('\n'))))
  if (Object.keys(report.options).length) parts.push(folded('Options changed', table(report.options)))
  if (report.addons.length) parts.push(folded('Add-ons', block(report.addons.join('\n'))))
  parts.push(folded('Log', block(report.log || '(empty)')))
  parts.push(`Report ${report.id}`)
  return {
    title: `${place || line(report.game) || 'App'}: ${first}`,
    body: parts.join('\n\n').slice(0, 65_000),
    labels: [[GAMES, report.game], [PLATFORMS, report.platform]].filter(([list, label]) => list.includes(label)).map(([, label]) => label),
  }
}

// -- GitHub ----------------------------------------------------------------------------------------------------------

function headers(env, type) {
  return {
    authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: 'application/vnd.github+json', 'content-type': type,
    'x-github-api-version': '2022-11-28', 'user-agent': 'shshd-report-relay',
  }
}

function github(env, method, path, body) {
  return fetch(`${env.GITHUB_API || 'https://api.github.com'}/repos/${env.REPO || REPO}/${path}`, {
    method, body: body && JSON.stringify(body), headers: headers(env, 'application/json'),
  })
}

// The page in the repository of a report's picture or save, or null: the report is worth keeping without it.
async function keep(env, report, day, folder, kind, content) {
  if (!content) return null
  const path = `contents/${folder}/${day.slice(0, 7)}/${report.id}.${kind}`
  try {
    const answer = await github(env, 'PUT', path,
      { message: `${folder === 'saves' ? 'Save' : 'Picture'} of report ${report.id}`, content })
    if (answer.ok) return (await answer.json()).content.html_url
    // The same report sent again: its first try kept this, and only the rest is missing.
    if (answer.status === 422 && (await github(env, 'HEAD', path)).ok) {
      return `https://github.com/${env.REPO || REPO}/blob/HEAD/${path.slice('contents/'.length)}`
    }
    console.log(folder, answer.status)
  } catch (error) { console.log(folder, String(error)) }
  return null
}

// Whether the day has its reports by the repository's own count, which every copy of the Worker sees at once (`taken`'s doesn't):
// the newest issue's number less what it was as the day's first report came.
async function dayIsFull(env, day) {
  try {
    const answer = await github(env, 'GET', 'issues?state=all&sort=created&direction=desc&per_page=1')
    if (!answer.ok) return false
    const newest = (await answer.json())[0]?.number || 0, first = await env.LIMITS.get('i:' + day)
    if (first !== null) return newest - Number(first) >= PER_DAY
    await env.LIMITS.put('i:' + day, String(newest), { expirationTtl: 2 * DAY })
  } catch (error) { console.log('count', String(error)) }
  return false
}

async function makeIssue(env, report, picture, save) {
  const made = issue(report, picture, save, env.REPO || REPO)
  try {
    let answer = await github(env, 'POST', 'issues', made)
    if (answer.status === 422) answer = await github(env, 'POST', 'issues', { title: made.title, body: made.body })
    if (!answer.ok) console.log('issue', answer.status)
    return answer.ok
  } catch (error) { console.log('issue', String(error)); return false }
}

// -- a report's files -------------------------------------------------------------------------------------------------

// PUT /files/SHA256?report=ID: kept as SHA256.exp in the month's release, without ever being held here.
async function takeFile(request, env) {
  const url = new URL(request.url), sha = (url.pathname.match(/^\/files\/([0-9a-f]{64})$/) || [])[1]
  const report = url.searchParams.get('report') || ''
  if (!sha || !/^[0-9a-f]{32}$/.test(report)) return reply(400, 'not a file')
  const named = await env.LIMITS.get(`f:${report}:${sha}`)
  if (!named) return reply(409, 'no report names it')             // (or not yet: the app tries again another day)
  const [size, release] = named.split(' ')
  if (request.headers.get('content-length') !== size || !request.body) return reply(400, 'another size')
  const kept = `s:${release}:${sha}`
  if (await env.LIMITS.get(kept)) return reply(200, 'known')
  const room = await taken(env, [[`n:${new Date().toISOString().slice(0, 10)}`, FILES_PER_DAY, 2 * DAY]])
  if (room !== true) return room
  try {
    const id = await releaseId(env, release)
    if (!id) return reply(502, 'no release')
    const body = typeof FixedLengthStream === 'undefined' ? request.body : request.body.pipeThrough(new FixedLengthStream(Number(size)))
    const answer = await fetch(`${env.GITHUB_UPLOADS || 'https://uploads.github.com'}/repos/${env.REPO || REPO}/releases/${id}/assets?name=${sha}.exp`,
      { method: 'POST', body, duplex: 'half', headers: { ...headers(env, 'application/octet-stream'), 'content-length': size } })
    // The name is taken: there already, or an upload cut short, which goes to make room for the next try.
    if (answer.status === 422 && !await complete(env, id, `${sha}.exp`, Number(size))) return reply(502, 'try again')
    if (!answer.ok && answer.status !== 422) { console.log('file', answer.status); return reply(502, 'not kept') }
  } catch (error) { console.log('file', String(error)); return reply(502, 'not kept') }
  await put(env, kept, 1, 60 * DAY)
  return reply(201, 'thank you')
}

// The month's release, made the first time.
async function releaseId(env, tag) {
  const known = await env.LIMITS.get('t:' + tag)
  if (known) return known
  let answer = await github(env, 'GET', `releases/tags/${tag}`)
  if (answer.status === 404) {
    answer = await github(env, 'POST', 'releases', { tag_name: tag, name: `Files sent with reports, ${tag.slice(6)}`, body: 'Each is named by its SHA-256.' })
  }
  if (!answer.ok) { console.log('release', answer.status); return null }
  const id = String((await answer.json()).id)
  try { await env.LIMITS.put('t:' + tag, id, { expirationTtl: 60 * DAY }) } catch { /* (asked for again) */ }
  return id
}

async function complete(env, id, name, size) {
  for (let page = 1; page <= 10; page++) {
    const answer = await github(env, 'GET', `releases/${id}/assets?per_page=100&page=${page}`)
    if (!answer.ok) return false
    const assets = await answer.json(), found = assets.find(asset => asset.name === name)
    if (found) {
      if (found.state === 'uploaded' && found.size === size) return true
      await github(env, 'DELETE', `releases/assets/${found.id}`)
      return false
    }
    if (assets.length < 100) return false
  }
  return false
}
