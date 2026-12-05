const get = async (url) => {
  const r = await fetch(url)
  if (!r.ok) throw new Error((await r.text()) || r.statusText)
  return r.json()
}
const post = async (url, body) => {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}
export const api = {
  state: () => get('/api/state'),
  settings: (b) => post('/api/settings', b),
  startImport: () => post('/api/import'),
  players: () => get('/api/players'),
  track: (sid, tracked, note) => post(`/api/players/${sid}/track`, { tracked, note }),
  overview: (sid, maps, last) => get(`/api/overview/${sid}?${new URLSearchParams({ ...(maps ? { maps } : {}), ...(last ? { last } : {}) })}`),
  matches: (sid) => get(`/api/matches${sid ? `?steamid=${sid}` : ''}`),
  match: (id, player) => get(`/api/match/${id}${player ? `?player=${encodeURIComponent(player)}` : ''}`),
  replay: (id, r) => get(`/api/match/${id}/replay/${r}`),
  footprint: (id) => get(`/api/match/${id}/footprint`),
  mapFootprint: (m) => get(`/api/maps/${m}/footprint`),
  mapMeta: (m) => get(`/api/maps/${m}`),
  icons: () => get('/api/icons'),
}
api.habits = (sid, maps, last) => get(`/api/habits/${sid}?${new URLSearchParams({ ...(maps ? { maps } : {}), ...(last ? { last } : {}) })}`)
api.playbook = (sid, map, side, last) => get(`/api/playbook/${sid}?${new URLSearchParams({ map, side, ...(last ? { last } : {}) })}`)
api.places = (m) => get(`/api/maps/${m}/places`)
api.renamePlace = (m, place, zh) => post(`/api/maps/${m}/places/${encodeURIComponent(place)}`, { zh })
api.calloutMaps = () => get('/api/callouts')
api.utility = (sid, maps, last) => get(`/api/utility/${sid}?${new URLSearchParams({ ...(maps ? { maps } : {}), ...(last ? { last } : {}) })}`)
api.synergy = (sid, maps, last) => get(`/api/synergy/${sid}?${new URLSearchParams({ ...(maps ? { maps } : {}), ...(last ? { last } : {}) })}`)
api.economy = (sid, maps, last) => get(`/api/economy/${sid}?${new URLSearchParams({ ...(maps ? { maps } : {}), ...(last ? { last } : {}) })}`)
