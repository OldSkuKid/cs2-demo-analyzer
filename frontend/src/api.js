const MAX_CACHE = 64
const _cache = new Map()
const _inflight = new Map()
const skipCache = (url) => url === '/api/state' || url.startsWith('/api/import')

const clearCache = (prefix) => {
  if (!prefix) { _cache.clear(); return }
  for (const k of [..._cache.keys()]) {
    if (k.startsWith(prefix)) _cache.delete(k)
  }
}

const get = async (url) => {
  if (!skipCache(url)) {
    if (_cache.has(url)) {
      const v = _cache.get(url)
      _cache.delete(url)
      _cache.set(url, v)
      return v
    }
    if (_inflight.has(url)) return _inflight.get(url)
  }
  const p = fetch(url).then(async (r) => {
    if (!r.ok) throw new Error((await r.text()) || r.statusText)
    const data = await r.json()
    if (!skipCache(url)) {
      _cache.set(url, data)
      if (_cache.size > MAX_CACHE) _cache.delete(_cache.keys().next().value)
    }
    return data
  }).finally(() => {
    _inflight.delete(url)
  })
  if (!skipCache(url)) _inflight.set(url, p)
  return p
}

const post = async (url, body) => {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}
const patch = async (url, body) => {
  const r = await fetch(url, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

function cached(toUrl) {
  const fn = (...args) => get(toUrl(...args))
  fn.peek = (...args) => {
    const u = toUrl(...args)
    return _cache.has(u) ? _cache.get(u) : null
  }
  return fn
}

const qs = (maps, last) => new URLSearchParams({ ...(maps ? { maps } : {}), ...(last ? { last } : {}) })

export const api = {
  state: () => get('/api/state'),
  settings: (b) => post('/api/settings', b).then((r) => { clearCache(); return r }),
  startImport: () => post('/api/import'),
  players: cached(() => '/api/players'),
  track: (sid, tracked, note) => post(`/api/players/${sid}/track`, { tracked, note }).then((r) => { clearCache('/api/players'); return r }),
  overview: cached((sid, maps, last) => `/api/overview/${sid}?${qs(maps, last)}`),
  matches: cached((sid) => `/api/matches${sid ? `?steamid=${sid}` : ''}`),
  match: cached((id, player) => `/api/match/${id}${player ? `?player=${encodeURIComponent(player)}` : ''}`),
  replay: (id, r) => get(`/api/match/${id}/replay/${r}`),
  footprint: (id) => get(`/api/match/${id}/footprint`),
  mapFootprint: (m) => get(`/api/maps/${m}/footprint`),
  mapMeta: (m) => get(`/api/maps/${m}`),
  icons: () => get('/api/icons'),
  clearCache,
}
api.habits = cached((sid, maps, last) => `/api/habits/${sid}?${qs(maps, last)}`)
api.playbook = cached((sid, map, side, last) => `/api/playbook/${sid}?${new URLSearchParams({ map, side, ...(last ? { last } : {}) })}`)
api.places = (m) => get(`/api/maps/${m}/places`)
api.renamePlace = (m, place, zh) => post(`/api/maps/${m}/places/${encodeURIComponent(place)}`, { zh }).then((r) => { clearCache(); return r })
api.calloutMaps = () => get('/api/callouts')
api.utility = cached((sid, maps, last) => `/api/utility/${sid}?${qs(maps, last)}`)
api.synergy = cached((sid, maps, last) => `/api/synergy/${sid}?${qs(maps, last)}`)
api.economy = cached((sid, maps, last) => `/api/economy/${sid}?${qs(maps, last)}`)
api.ratings = cached((sid, maps, last) => `/api/ratings/${sid}?${qs(maps, last)}`)
api.coach = cached((sid, maps, last) => `/api/coach/${sid}?${qs(maps, last)}`)
api.cheatSheet = cached((sid, map, last) => `/api/coach/${sid}/map/${encodeURIComponent(map)}?${new URLSearchParams({ ...(last ? { last } : {}) })}`)
api.dossier = (sid, maps, last, lang) => get(`/api/coach/${sid}/dossier?${new URLSearchParams({ ...(maps ? { maps } : {}), ...(last ? { last } : {}), ...(lang ? { lang } : {}) })}`)
api.askCoach = (sid, body) => post(`/api/coach/${sid}/ask`, body)
api.createMission = (sid, body) => post(`/api/missions/${sid}`, body).then((r) => { clearCache('/api/coach/'); clearCache('/api/digest/'); return r })
api.updateMission = (id, status) => patch(`/api/missions/${id}`, { status }).then((r) => { clearCache('/api/coach/'); clearCache('/api/digest/'); return r })
api.digest = cached((sid) => `/api/digest/${sid}`)
