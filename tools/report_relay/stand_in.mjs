// The relay (worker.js) run on this computer, with a stand-in GitHub that keeps what it is sent in a folder: for the tests and for
// trying the app's Send without the real service.   node stand_in.mjs FOLDER [PORT] [closed|no-key|github-down|no-pictures|cut-short|issue-lost|slow-counts|counts-full|day-full]
import { createServer } from 'node:http'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import worker from './worker.js'

const [folder, port = '0', mode = ''] = process.argv.slice(2)
mkdirSync(folder, { recursive: true })
const kept = new Map(), pause = () => new Promise(done => setTimeout(done, mode === 'slow-counts' ? 40 : 0))
const limits = {
  get: async key => { await pause(); return kept.get(key) ?? null },
  put: async (key, value) => { await pause(); if (mode === 'counts-full') throw new Error('no writes left'); kept.set(key, value) },
}
let issues = mode === 'day-full' ? 100 : 0
if (mode === 'day-full') kept.set('i:' + new Date().toISOString().slice(0, 10), '0')
const releases = new Map(), assets = []
let cut = false, lost = false
const files = new Set()

const read = async request => { const parts = []; for await (const part of request) parts.push(part); return Buffer.concat(parts) }
const listen = (handle, at) => new Promise(done => { const server = createServer(handle).listen(at, '127.0.0.1', () => done(server.address().port)) })

const api = await listen(async (request, response) => {
  const raw = await read(request), url = new URL(request.url, 'http://api')
  const answer = (status, data) => { response.writeHead(status, { 'content-type': 'application/json' }); response.end(JSON.stringify(data)) }
  if (request.headers.authorization !== 'Bearer stand-in') return answer(401, {})
  if (mode === 'github-down') return answer(500, {})
  const tag = url.pathname.match(/\/releases\/tags\/(.*)$/), upload = url.pathname.match(/\/releases\/(\d+)\/assets$/)
  if (tag) return releases.has(tag[1]) ? answer(200, { id: releases.get(tag[1]) }) : answer(404, {})
  if (upload && request.method === 'GET') return answer(200, assets)
  if (upload) {
    const name = url.searchParams.get('name')
    if (assets.some(asset => asset.name === name)) return answer(422, {})
    if (mode === 'cut-short' && !cut) { cut = true; assets.push({ id: 7, name, state: 'starter', size: 0 }); return answer(502, {}) }
    writeFileSync(join(folder, name), raw)
    assets.push({ id: assets.length + 10, name, state: 'uploaded', size: raw.length })
    return answer(201, {})
  }
  if (request.method === 'DELETE') {
    assets.splice(assets.findIndex(asset => url.pathname.endsWith(`/${asset.id}`)), 1)
    response.writeHead(204); return response.end()
  }
  if (request.method === 'HEAD') { response.writeHead(files.has(url.pathname) ? 200 : 404); return response.end() }
  if (request.method === 'GET' && url.pathname.endsWith('/issues')) return answer(200, issues ? [{ number: issues }] : [])
  const body = JSON.parse(raw)
  if (url.pathname.endsWith('/releases')) {
    releases.set(body.tag_name, releases.size + 1)
    return answer(201, { id: releases.size })
  }
  const picture = request.url.match(/\/contents\/((?:pictures|saves)\/.*)$/)
  if (picture) {
    if (mode === 'no-pictures') return answer(409, {})
    if (files.has(url.pathname)) return answer(422, {})
    files.add(url.pathname)
    writeFileSync(join(folder, picture[1].startsWith('saves/') ? 'save.json.gz' : 'picture.jpg'), Buffer.from(body.content, 'base64'))
    return answer(201, { content: { html_url: `https://github.com/${request.url.split('/').slice(2, 4).join('/')}/blob/main/${picture[1]}` } })
  }
  if (mode === 'issue-lost' && !lost) { lost = true; return answer(502, {}) }
  issues += 1
  writeFileSync(join(folder, `issue${issues}.json`), JSON.stringify(body))
  answer(201, { number: issues })
}, 0)

const env = { LIMITS: limits, GITHUB_TOKEN: mode === 'no-key' ? '' : 'stand-in', GITHUB_API: `http://127.0.0.1:${api}`, GITHUB_UPLOADS: `http://127.0.0.1:${api}`, CLOSED: mode === 'closed' ? 'yes' : '' }
const relay = await listen(async (request, response) => {
  const body = await read(request)
  const answer = await worker.fetch(new Request('http://relay' + request.url,
    { method: request.method, headers: request.headers, body: ['POST', 'PUT'].includes(request.method) ? body : undefined }), env)
  response.writeHead(answer.status); response.end(await answer.text())
}, Number(port))
console.log(relay)
