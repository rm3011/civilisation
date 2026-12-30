import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

const API = 'http://localhost:8000'
const TILE = 20
const WIDTH = 48
const HEIGHT = 32
const IMPORTANT_EVENTS = new Set(['birth', 'death', 'fire', 'flood', 'romance', 'conflict', 'lightning', 'season', 'weather'])
const EVENT_ICONS = {
  birth: '✦', death: '†', fire: '🔥', flood: '≈', romance: '♥',
  conflict: '⚡', lightning: 'ϟ', extinguish: '⊗', pregnancy: '♡', settlement: '⌂',
  season: '❖', weather: '☁', water: '≈',
  theft: '⌁', collapse: '×', jealousy: '💢', betrayal: '💔',
  argument: '!', story: '·',
}
const SKIN = ['#f2c5a1', '#d9a276', '#b97954', '#8d5941', '#e8b88e']
const CLOTHES = ['#e88762', '#75a8b9', '#d4b866', '#9b82b7', '#789575', '#d77e92']
const HAIR = ['#302820', '#583a2c', '#b4814e', '#302b32', '#6a4030']

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value))
}

function drawHuman(ctx, human, x, y, tick, selected) {
  const id = human.id
  const phase = tick * 0.8 + id
  const moving = ['escape', 'explore', 'gather', 'approach'].includes(human.action)
  const stride = moving ? Math.sin(phase) * 2 : Math.sin(phase * 0.45) * 0.35
  const skin = SKIN[id % SKIN.length]
  const clothes = CLOTHES[(id * 7) % CLOTHES.length]
  const hair = HAIR[(id * 11) % HAIR.length]
  const childScale = human.age < 4 ? 0.62 : human.age < 10 ? 0.82 : 1

  ctx.save()
  ctx.translate(x + TILE / 2, y + TILE - 2)
  ctx.scale(childScale, childScale)
  ctx.fillStyle = 'rgba(8, 12, 15, .35)'
  ctx.beginPath()
  ctx.ellipse(0, 1, 6, 2, 0, 0, Math.PI * 2)
  ctx.fill()

  if (selected) {
    ctx.strokeStyle = 'rgba(255, 224, 142, .9)'
    ctx.lineWidth = 1
    ctx.beginPath()
    ctx.ellipse(0, 0, 8, 3, 0, 0, Math.PI * 2)
    ctx.stroke()
  }

  const running = human.action === 'escape'
  const lean = running ? -1 : 0
  ctx.fillStyle = '#342b2a'
  ctx.fillRect(-4, -7 + stride, 3, 7)
  ctx.fillRect(1, -7 - stride, 3, 7)
  ctx.fillStyle = clothes
  ctx.fillRect(-5 + lean, -15, 10, 9)
  ctx.fillStyle = skin
  ctx.fillRect(-7, -14 + (human.anger > 60 ? -1 : 0), 2, 6)
  ctx.fillRect(5, -14 + (human.anger > 60 ? -1 : 0), 2, 6)
  ctx.fillStyle = skin
  ctx.fillRect(-4, -23, 8, 8)
  ctx.fillStyle = hair
  ctx.fillRect(-5, -24, 10, 3)
  ctx.fillRect(-5, -22, 2, 4)

  ctx.fillStyle = '#282529'
  ctx.fillRect(-2, -20, 1, 1)
  ctx.fillRect(2, -20, 1, 1)
  ctx.fillStyle = human.anger > 60 ? '#7e3437' : '#713d42'
  ctx.fillRect(-1, -17, 2, human.happiness > 65 ? 1 : 2)
  if (human.sadness > 60) {
    ctx.fillStyle = '#87c9e6'
    ctx.fillRect(4, -18, 1, 3)
  }
  if (human.pregnant) {
    ctx.fillStyle = '#e8a685'
    ctx.fillRect(4, -12, 3, 3)
  }
  if (human.action === 'fight' || human.visual === 'arguing') {
    ctx.fillStyle = '#ffd273'
    ctx.fillRect(7, -21, 3, 2)
    ctx.fillRect(8, -23, 1, 6)
  }
  if (human.action === 'bond' && human.happiness > 45) {
    ctx.fillStyle = '#f38d9a'
    ctx.fillRect(5, -28, 3, 3)
    ctx.fillRect(8, -28, 3, 3)
    ctx.fillRect(6, -25, 4, 2)
  }
  if (human.action === 'steal') {
    ctx.fillStyle = '#a88a4e'
    ctx.fillRect(6, -11, 4, 4)
    ctx.fillStyle = '#e4c979'
    ctx.fillRect(7, -12, 2, 2)
  }
  ctx.restore()
}

function drawWorld(ctx, world, positions, selectedId, now, lightningFlash) {
  const terrain = world.terrain
  const food = world.food
  const fire = world.fire || []
  const smoke = world.smoke || []
  const water = world.water || []
  const burned = world.burned || []
  const tick = world.tick || 0
  const time = now / 1000
  const grass = ['#547b4b', '#5b8050', '#4e7548', '#628653']
  const forest = ['#2d553b', '#315c40', '#294d36', '#386444']

  ctx.clearRect(0, 0, WIDTH * TILE, HEIGHT * TILE)
  for (let y = 0; y < HEIGHT; y += 1) {
    for (let x = 0; x < WIDTH; x += 1) {
      const type = terrain[y][x]
      const variation = (x * 13 + y * 17 + x * y) % 4
      const left = x * TILE
      const top = y * TILE
      const sourceDepth = water[y]?.[x] || 0
      ctx.fillStyle = type === 1 ? sourceDepth < .35 ? '#79714e' : '#285d79' : type === 2 ? forest[variation] : type === 3 ? '#62686a' : grass[variation]
      ctx.fillRect(left, top, TILE, TILE)

      if (type === 0 && variation === 2) {
        ctx.fillStyle = '#7e9856'
        ctx.fillRect(left + 4, top + 5, 2, 2)
        ctx.fillRect(left + 15, top + 13, 2, 2)
      } else if (type === 2) {
        ctx.fillStyle = '#594b37'
        ctx.fillRect(left + 9, top + 11, 3, 8)
        ctx.fillStyle = ['#527750', '#5e8457', '#436c4b'][variation % 3]
        ctx.fillRect(left + 3, top + 2, 14, 11)
        ctx.fillRect(left + 6, top, 9, 5)
      } else if (type === 3) {
        ctx.fillStyle = '#818784'
        ctx.fillRect(left + 4, top + 5, 11, 9)
        ctx.fillRect(left + 7, top + 2, 6, 4)
        ctx.fillStyle = '#4c5253'
        ctx.fillRect(left + 5, top + 13, 9, 2)
      } else if (type === 1 && sourceDepth >= .35) {
        const wave = Math.sin(time * 2 + x * 1.7 + y) > 0
        ctx.fillStyle = wave ? 'rgba(126, 196, 201, .38)' : 'rgba(13, 48, 73, .3)'
        ctx.fillRect(left + ((x + Math.floor(time * 4)) % 3) * 4, top + 7, 5, 1)
      }

      if (burned[y]?.[x]) {
        ctx.fillStyle = '#302f2d'
        ctx.fillRect(left, top, TILE, TILE)
        ctx.fillStyle = '#51463d'
        ctx.fillRect(left + 4, top + 6, 7, 2)
      }
      const depth = water[y]?.[x] || 0
      if (depth > 0.04 && type !== 1) {
        ctx.fillStyle = `rgba(48, 139, 183, ${clamp(.15 + depth * .72, .15, .88)})`
        ctx.fillRect(left, top, TILE, TILE)
        ctx.fillStyle = 'rgba(157, 220, 226, .65)'
        ctx.fillRect(left + ((x * 3 + Math.floor(time * 5)) % 13), top + 6, 4, 1)
      }
      if (food[y][x] >= 1 && type !== 1) {
        ctx.fillStyle = '#c9bd73'
        ctx.fillRect(left + 7, top + 10, 2, 3)
        ctx.fillStyle = '#e67c6d'
        ctx.fillRect(left + 5, top + 8, 3, 3)
        ctx.fillRect(left + 10, top + 11, 3, 3)
      }
      if (world.buildings?.[y]?.[x]) {
        ctx.fillStyle = '#42382d'
        ctx.fillRect(left + 3, top + 11, 14, 8)
        ctx.fillStyle = '#b6794e'
        ctx.fillRect(left + 2, top + 8, 16, 4)
        ctx.fillRect(left + 5, top + 5, 10, 4)
        ctx.fillStyle = '#dbc08b'
        ctx.fillRect(left + 8, top + 13, 4, 6)
        ctx.fillStyle = '#8db7b3'
        ctx.fillRect(left + 5, top + 13, 2, 2)
      }

      const intensity = fire[y]?.[x] || 0
      if (intensity > 0.02) {
        const flicker = Math.sin(time * 12 + x * 4 + y) * 2
        ctx.fillStyle = 'rgba(255, 112, 41, .2)'
        ctx.fillRect(left - 3, top - 3, TILE + 6, TILE + 6)
        ctx.fillStyle = '#d94d2d'
        ctx.fillRect(left + 5, top + 8 - flicker, 10, 10)
        ctx.fillStyle = '#ff9d3b'
        ctx.fillRect(left + 7, top + 5 + flicker, 7, 10)
        ctx.fillStyle = '#ffdc79'
        ctx.fillRect(left + 9, top + 9 - flicker, 3, 6)
      }
      const smokeLevel = smoke[y]?.[x] || 0
      if (smokeLevel > 0.08) {
        ctx.fillStyle = `rgba(48, 48, 48, ${Math.min(.48, smokeLevel * .45)})`
        const drift = Math.sin(time + x) * 3
        ctx.beginPath()
        ctx.arc(left + 10 + drift, top + 5 - (time * 6 % 8), 4 + smokeLevel * 4, 0, Math.PI * 2)
        ctx.fill()
      }
    }
  }

  for (const grave of world.graves || []) {
    const [x, y] = grave.pos
    ctx.fillStyle = '#3a4140'
    ctx.fillRect(x * TILE + 7, y * TILE + 8, 7, 10)
    ctx.fillStyle = '#9a9b89'
    ctx.fillRect(x * TILE + 9, y * TILE + 6, 3, 9)
    ctx.fillRect(x * TILE + 7, y * TILE + 9, 7, 2)
  }

  if (world.weather === 'storm') {
    ctx.fillStyle = 'rgba(15, 25, 43, .28)'
    ctx.fillRect(0, 0, WIDTH * TILE, HEIGHT * TILE)
    ctx.fillStyle = 'rgba(25, 35, 49, .62)'
    for (let i = 0; i < 7; i += 1) {
      const x = (i * 167 + time * 8) % (WIDTH * TILE)
      ctx.beginPath()
      ctx.ellipse(x, 18 + (i % 2) * 10, 38, 12, 0, 0, Math.PI * 2)
      ctx.fill()
    }
  } else if (world.weather === 'drought') {
    ctx.fillStyle = 'rgba(178, 119, 55, .12)'
    ctx.fillRect(0, 0, WIDTH * TILE, HEIGHT * TILE)
  }

  const rainfall = world.rainfall || []
  const evaporation = world.evaporation || []
  for (let y = 0; y < HEIGHT; y += 1) {
    for (let x = 0; x < WIDTH; x += 1) {
      const intensity = rainfall[y]?.[x] || 0
      const left = x * TILE
      const top = y * TILE
      if (intensity > .06) {
        ctx.strokeStyle = `rgba(183, 219, 231, ${clamp(intensity * 1.25, .08, .48)})`
        ctx.beginPath()
        ctx.moveTo(left + 5 + (x % 4) * 3, top + 3)
        ctx.lineTo(left + 3 + (x % 4) * 3, top + 9)
        ctx.stroke()
      }
      if ((water[y]?.[x] || 0) > .1 && (evaporation[y]?.[x] || 0) > .0012) {
        const lift = (time * 3 + x + y) % 9
        ctx.fillStyle = 'rgba(224, 236, 218, .34)'
        ctx.fillRect(left + 8, top + 9 - lift, 2, 3)
        ctx.fillRect(left + 6, top + 6 - lift, 2, 2)
      }
    }
  }

  if (lightningFlash && now < lightningFlash.expires) {
    const [x, y] = lightningFlash.pos
    const centerX = x * TILE + TILE / 2
    const centerY = y * TILE + TILE / 2
    const fade = (lightningFlash.expires - now) / 500
    const glow = ctx.createRadialGradient(centerX, centerY, 1, centerX, centerY, 76)
    glow.addColorStop(0, `rgba(226, 241, 255, ${.72 * fade})`)
    glow.addColorStop(.25, `rgba(136, 190, 240, ${.32 * fade})`)
    glow.addColorStop(1, 'rgba(136, 190, 240, 0)')
    ctx.fillStyle = glow
    ctx.fillRect(centerX - 76, centerY - 76, 152, 152)
    ctx.strokeStyle = `rgba(238, 247, 255, ${fade})`
    ctx.lineWidth = 2
    ctx.beginPath()
    ctx.moveTo(centerX + 8, centerY - 42)
    ctx.lineTo(centerX - 5, centerY - 9)
    ctx.lineTo(centerX + 7, centerY - 4)
    ctx.lineTo(centerX - 7, centerY + 30)
    ctx.stroke()
  }

  for (const human of world.humans) {
    const transition = positions[human.id]
    const progress = transition ? clamp((now - transition.at) / 360, 0, 1) : 1
    const ease = progress * progress * (3 - 2 * progress)
    const from = transition?.from || human.pos
    const to = transition?.to || human.pos
    const x = (from[0] + (to[0] - from[0]) * ease) * TILE
    const y = (from[1] + (to[1] - from[1]) * ease) * TILE
    drawHuman(ctx, human, x, y, tick + time, human.id === selectedId)
  }

  const night = tick % 24 > 17 || tick % 24 < 4
  if (night) {
    ctx.fillStyle = 'rgba(7, 13, 30, .34)'
    ctx.fillRect(0, 0, WIDTH * TILE, HEIGHT * TILE)
    for (const human of world.humans) {
      const [x, y] = human.pos
      const glow = ctx.createRadialGradient(x * TILE + 10, y * TILE + 8, 2, x * TILE + 10, y * TILE + 8, 55)
      glow.addColorStop(0, 'rgba(248, 171, 91, .16)')
      glow.addColorStop(1, 'rgba(248, 171, 91, 0)')
      ctx.fillStyle = glow
      ctx.fillRect(x * TILE - 45, y * TILE - 45, 110, 110)
    }
  }
}

function mergeEventPages(existing, incoming) {
  const byId = new Map([...incoming, ...existing].map(event => [event.id, event]))
  return [...byId.values()].sort((a, b) => b.id - a.id)
}

function mergeStoryEvents(existing, incoming) {
  const byId = new Map([...existing, ...incoming].map(event => [event.id, event]))
  return [...byId.values()].sort((a, b) => a.id - b.id)
}

function groupStoryByDay(events) {
  const byDay = new Map()
  for (const event of events) {
    const day = event.day ?? Math.floor(event.tick / 24)
    if (!byDay.has(day)) byDay.set(day, [])
    byDay.get(day).push(event)
  }
  return [...byDay].map(([day, dayEvents]) => ({
    day,
    season: dayEvents[0].season,
    events: dayEvents,
  }))
}

function WorldChronicle({ world, events, hasOlder, loading, loadingOlder, error, scrollRef, onScroll, onOpen }) {
  const days = groupStoryByDay(events)
  return (
    <div className="story-panel">
      <div className="story-title">
        <div><span className="eyebrow">THE WORLD, AS IT HAPPENS</span><h2>The world story</h2></div>
        <span className="live-pill">LIVE</span>
      </div>
      <p className="story-progress">{events.length.toLocaleString()} of {world.eventCount.toLocaleString()} events loaded · {hasOlder ? 'Scroll up for earlier messages' : 'Complete story loaded'}</p>
      {error && <p className="history-error" role="alert">{error}</p>}
      <div className="event-list story-chronicle" ref={scrollRef} onScroll={onScroll} aria-label="World story messages">
        {loadingOlder && <p className="story-scroll-status">Loading earlier messages…</p>}
        {!hasOlder && events.length > 0 && <p className="story-scroll-status">Beginning of the world</p>}
        {loading && events.length === 0 && <p className="story-scroll-status">Loading the world story…</p>}
        {days.map(({ day, season, events: dayEvents }) => (
          <section className="story-day" key={day}>
            <h3>DAY {day + 1} <span>{season}</span></h3>
            {dayEvents.length ? dayEvents.map(event => (
              <button key={event.id} className="story-entry" onClick={() => onOpen(event)}>
                <span className={`event-icon event-${event.kind}`}>{EVENT_ICONS[event.kind] || EVENT_ICONS.story}</span>
                <span>{event.text}{event.pos && <small>Tile {event.pos[0] + 1}, {event.pos[1] + 1}</small>}</span>
              </button>
            )) : null}
          </section>
        ))}
      </div>
    </div>
  )
}

function HistoryDashboard({ world, events, total, filter, search, loading, loadingOlder, olderBefore, error, onFilter, onSearch, onOlder, onOpen }) {
  const kinds = {
    all: () => true,
    climate: event => ['season', 'weather'].includes(event.kind),
    disasters: event => ['fire', 'flood', 'lightning', 'extinguish', 'collapse'].includes(event.kind),
    people: event => !['season', 'weather', 'fire', 'flood', 'lightning', 'extinguish', 'collapse'].includes(event.kind),
  }
  const needle = search.trim().toLowerCase()
  const visible = events.filter(event => kinds[filter](event) && (!needle || event.text.toLowerCase().includes(needle) || event.kind.toLowerCase().includes(needle)))

  return (
    <main className="history-page">
      <div className="history-heading">
        <div><span className="eyebrow">A RECORD OF THIS WORLD</span><h2>World journal</h2><p>Browse every recorded event, from changing seasons to individual lives.</p></div>
        <span className="history-total">{total.toLocaleString()} EVENTS</span>
      </div>
      <section className="climate-summary" aria-label="Current climate">
        <div><span>SEASON</span><b>{world.season}</b><small>Day {(world.seasonDay ?? 0) + 1} of 120</small></div>
        <div><span>WORLD TEMPERATURE</span><b>{Math.round(world.temp)}°C</b><small>Seasonal average</small></div>
        <div><span>AVERAGE HUMIDITY</span><b>{Math.round((world.avgHumidity || 0) * 100)}%</b><small>{Math.round((world.rainCover || 0) * 100)}% of the map is raining</small></div>
        <div><span>ACTIVE FIRES</span><b>{world.fire.flat().filter(value => value > .05).length}</b><small>{world.weather} conditions</small></div>
      </section>
      <section className="history-controls" aria-label="Search and filter history">
        <label className="history-search">SEARCH EVENTS<input value={search} onChange={event => onSearch(event.target.value)} placeholder="Try rain, birth, fire…" /></label>
        <label className="history-filter">SHOW<select value={filter} onChange={event => onFilter(event.target.value)}>
          <option value="all">All events</option><option value="climate">Climate</option><option value="disasters">Hazards</option><option value="people">People & society</option>
        </select></label>
      </section>
      {error && <p className="history-error" role="alert">{error}</p>}
      <section className="history-content" aria-label="Recorded events">
        {visible.length ? <div className="history-timeline">{visible.map(event => (
          <button className="history-entry" key={event.id} onClick={() => onOpen(event)}>
            <span className={`event-icon event-${event.kind}`}>{EVENT_ICONS[event.kind] || EVENT_ICONS.story}</span>
            <span className="history-entry-main">
              <span className="history-entry-meta">DAY {(event.day ?? Math.floor(event.tick / 24)) + 1} · {event.season || world.season} · {event.kind}</span>
              <span className="history-entry-text">{event.text}</span>
              {event.pos && <span className="history-entry-location">MAP TILE {event.pos[0] + 1}, {event.pos[1] + 1}</span>}
            </span>
            <span className="event-arrow" aria-hidden="true">↗</span>
          </button>
        ))}</div> : <p className="history-empty">{loading ? 'Loading the world journal…' : 'No events match this search yet.'}</p>}
      </section>
      <div className="history-pagination">
        <span>Showing {visible.length.toLocaleString()} of {total.toLocaleString()} loaded events</span>
        {olderBefore && <button disabled={loadingOlder} onClick={onOlder}>{loadingOlder ? 'Loading…' : 'Load older events'}</button>}
      </div>
    </main>
  )
}

function App() {
  const [world, setWorld] = useState(null)
  const [selectedId, setSelectedId] = useState(1)
  const [tool, setTool] = useState('inspect')
  const [panel, setPanel] = useState('person')
  const [speed, setSpeed] = useState(1)
  const [zoom, setZoom] = useState(1)
  const [message, setMessage] = useState('')
  const [caption, setCaption] = useState('')
  const [observation, setObservation] = useState(false)
  const [autoFocus, setAutoFocus] = useState(true)
  const [providerStatus, setProviderStatus] = useState([])
  const [view, setView] = useState('world')
  const [historyEvents, setHistoryEvents] = useState([])
  const [historyTotal, setHistoryTotal] = useState(0)
  const [historyCursor, setHistoryCursor] = useState(null)
  const [historyFilter, setHistoryFilter] = useState('all')
  const [historySearch, setHistorySearch] = useState('')
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyLoadingOlder, setHistoryLoadingOlder] = useState(false)
  const [historyError, setHistoryError] = useState('')
  const [storyEvents, setStoryEvents] = useState([])
  const [storyOlderBefore, setStoryOlderBefore] = useState(null)
  const [storyLoading, setStoryLoading] = useState(false)
  const [storyLoadingOlder, setStoryLoadingOlder] = useState(false)
  const [storyError, setStoryError] = useState('')
  const [storyReset, setStoryReset] = useState(0)
  const [pendingFocusEvent, setPendingFocusEvent] = useState(null)
  const canvasRef = useRef(null)
  const viewportRef = useRef(null)
  const worldRef = useRef(null)
  const selectedRef = useRef(selectedId)
  const positionsRef = useRef({})
  const lastEventRef = useRef(null)
  const autoFocusRef = useRef(autoFocus)
  const lightningFlashRef = useRef(null)
  const storyCursorRef = useRef(0)
  const storyOlderBeforeRef = useRef(null)
  const storyLoadingRef = useRef(false)
  const storyLiveRequestRef = useRef(false)
  const storyOlderRequestRef = useRef(false)
  const storyScrollRef = useRef(null)
  const storyPendingPrependRef = useRef(null)
  const storyInitialScrollRef = useRef(false)
  const storyFollowLatestRef = useRef(true)
  const storyEpochRef = useRef(0)

  useEffect(() => { selectedRef.current = selectedId }, [selectedId])
  useEffect(() => { autoFocusRef.current = autoFocus }, [autoFocus])
  useEffect(() => {
    let active = true
    const refreshProviders = async () => {
      try {
        const response = await fetch(`${API}/api/providers`)
        const data = await response.json()
        if (response.ok && active) setProviderStatus(data.providers || [])
      } catch {
        if (active) setProviderStatus([])
      }
    }
    refreshProviders()
    const interval = window.setInterval(refreshProviders, 10000)
    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [])

  useEffect(() => {
    if (view !== 'history') return undefined
    let active = true
    const refresh = async () => {
      try {
        const response = await fetch(`${API}/api/events?limit=100`)
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || `History request failed (${response.status})`)
        if (!active) return
        setHistoryEvents(current => mergeEventPages(current, data.events))
        setHistoryTotal(data.total)
        setHistoryCursor(current => current ?? data.olderBefore)
        setHistoryError('')
      } catch (error) {
        if (active) setHistoryError(error.message || 'Could not load world history')
      } finally {
        if (active) setHistoryLoading(false)
      }
    }
    setHistoryLoading(true)
    refresh()
    const interval = window.setInterval(refresh, 3000)
    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [view])

  useEffect(() => {
    if (view !== 'world' || panel !== 'story') return undefined
    let active = true
    const epoch = storyEpochRef.current
    const loadBeginning = async () => {
      storyLoadingRef.current = true
      setStoryLoading(true)
      setStoryError('')
      try {
        const response = await fetch(`${API}/api/events?limit=100`)
        const data = await response.json()
        if (!response.ok) throw new Error(data.detail || `Story request failed (${response.status})`)
        if (!active || epoch !== storyEpochRef.current) return
        setStoryEvents([...data.events].reverse())
        storyCursorRef.current = data.events[0]?.id ?? 0
        storyOlderBeforeRef.current = data.olderBefore
        setStoryOlderBefore(data.olderBefore)
        storyInitialScrollRef.current = true
        storyFollowLatestRef.current = true
      } catch (error) {
        if (active) setStoryError(error.message || 'Could not load the world story')
      } finally {
        storyLoadingRef.current = false
        if (active) setStoryLoading(false)
      }
    }
    loadBeginning()
    return () => { active = false }
  }, [view, panel, storyReset])

  useEffect(() => {
    if (view !== 'world' || panel !== 'story') return undefined
    let active = true
    const refreshStory = async () => {
      const latestId = worldRef.current?.latestEventId ?? worldRef.current?.eventCount ?? 0
      if (storyLoadingRef.current || storyLiveRequestRef.current || latestId <= storyCursorRef.current) return
      storyLiveRequestRef.current = true
      const epoch = storyEpochRef.current
      try {
        let after = storyCursorRef.current
        while (active && epoch === storyEpochRef.current && after < latestId) {
          const response = await fetch(`${API}/api/events?after=${after}&limit=100`)
          const data = await response.json()
          if (!response.ok) throw new Error(data.detail || `Story request failed (${response.status})`)
          if (!active || epoch !== storyEpochRef.current) return
          const incoming = data.events.filter(event => event.id > after)
          if (!incoming.length) break
          setStoryEvents(current => mergeStoryEvents(current, incoming))
          after = incoming.at(-1).id
          storyCursorRef.current = after
        }
        if (active && epoch === storyEpochRef.current) setStoryError('')
      } catch (error) {
        if (active && epoch === storyEpochRef.current) setStoryError(error.message || 'Could not update the world story')
      } finally {
        storyLiveRequestRef.current = false
      }
    }
    refreshStory()
    const interval = window.setInterval(refreshStory, 1500)
    return () => {
      active = false
      window.clearInterval(interval)
    }
  }, [view, panel, storyReset])

  useLayoutEffect(() => {
    const element = storyScrollRef.current
    if (!element) return
    const prepend = storyPendingPrependRef.current
    if (prepend) {
      element.scrollTop = prepend.top + element.scrollHeight - prepend.height
      storyPendingPrependRef.current = null
    } else if (storyInitialScrollRef.current || storyFollowLatestRef.current) {
      element.scrollTop = element.scrollHeight
      storyInitialScrollRef.current = false
    }
  }, [storyEvents.length])

  const post = useCallback(async (path, body) => {
    try {
      const response = await fetch(`${API}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`)
      setMessage(path === '/api/world/save' ? 'World saved' : path === '/api/world/load' ? 'World loaded' : 'Done')
      window.setTimeout(() => setMessage(''), 2200)
    } catch (error) {
      setMessage(error.message || 'Backend is not reachable')
    }
  }, [])

  const focusEvent = useCallback(event => {
    if (event.person) {
      setSelectedId(event.person)
      setPanel('person')
    }
    if (event.pos && viewportRef.current && canvasRef.current) {
      const viewport = viewportRef.current
      const canvas = canvasRef.current
      const bounds = canvas.getBoundingClientRect()
      const x = bounds.width * (event.pos[0] + .5) / WIDTH
      const y = bounds.height * (event.pos[1] + .5) / HEIGHT
      viewport.scrollTo({
        left: Math.max(0, canvas.offsetLeft + x - viewport.clientWidth / 2),
        top: Math.max(0, canvas.offsetTop + y - viewport.clientHeight / 2),
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
      })
    }
    setCaption(event.text)
    window.setTimeout(() => setCaption(''), 4500)
  }, [])

  useEffect(() => {
    if (view === 'world' && pendingFocusEvent) {
      focusEvent(pendingFocusEvent)
      setPendingFocusEvent(null)
    }
  }, [view, pendingFocusEvent, focusEvent])

  useEffect(() => {
    let socket
    let reconnect
    let closed = false
    const connect = () => {
      socket = new WebSocket(API.replace(/^http/, 'ws') + '/ws')
      socket.onmessage = messageEvent => {
        const next = JSON.parse(messageEvent.data)
        const previous = worldRef.current
        const resetEvents = previous && (next.seed !== previous.seed || next.eventCount < previous.eventCount)
        if (resetEvents) {
          storyEpochRef.current += 1
          setHistoryEvents([])
          setHistoryTotal(0)
          setHistoryCursor(null)
          lastEventRef.current = 0
          setStoryEvents([])
          storyCursorRef.current = 0
          storyOlderBeforeRef.current = null
          setStoryOlderBefore(null)
          setStoryLoadingOlder(false)
          storyPendingPrependRef.current = null
          storyInitialScrollRef.current = true
          storyFollowLatestRef.current = true
          setStoryReset(value => value + 1)
        }
        const positions = {}
        const previousPositions = positionsRef.current
        for (const human of next.humans) {
          const old = previousPositions[human.id]
          positions[human.id] = {
            from: old?.to || human.pos,
            to: human.pos,
            at: performance.now(),
          }
        }
        positionsRef.current = positions
        worldRef.current = next
        setWorld(next)
        const newest = next.events?.at(-1)
        const eventKey = newest?.id ?? (newest && `${newest.tick}:${newest.kind}:${newest.text}`)
        const newEvents = previous?.latestEventId != null && !resetEvents
          ? next.events.filter(event => event.id > previous.latestEventId)
          : []
        if (previous && eventKey && eventKey !== lastEventRef.current) {
          const strike = newEvents.filter(event => event.kind === 'lightning').at(-1)
          if (strike?.pos) {
            lightningFlashRef.current = { pos: strike.pos, expires: performance.now() + 500 }
          }
          if (IMPORTANT_EVENTS.has(newest.kind)) {
            setCaption(newest.text)
            window.setTimeout(() => setCaption(''), 4500)
            if (autoFocusRef.current) focusEvent(newest)
          }
        }
        lastEventRef.current = eventKey
      }
      socket.onclose = () => {
        if (!closed) reconnect = window.setTimeout(connect, 1000)
      }
      socket.onerror = () => socket.close()
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(reconnect)
      socket?.close()
    }
  }, [focusEvent])

  useEffect(() => {
    let frame
    const render = now => {
      const ctx = canvasRef.current?.getContext('2d')
      const current = worldRef.current
      if (ctx && current) drawWorld(ctx, current, positionsRef.current, selectedRef.current, now, lightningFlashRef.current)
      frame = requestAnimationFrame(render)
    }
    frame = requestAnimationFrame(render)
    return () => cancelAnimationFrame(frame)
  }, [])

  const selected = world?.humans.find(human => human.id === selectedId)
  const loadOlderStory = async () => {
    const before = storyOlderBeforeRef.current
    if (!before || storyOlderRequestRef.current) return
    storyOlderRequestRef.current = true
    setStoryLoadingOlder(true)
    setStoryError('')
    const epoch = storyEpochRef.current
    try {
      const response = await fetch(`${API}/api/events?limit=100&before=${before}`)
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || `Story request failed (${response.status})`)
      if (epoch !== storyEpochRef.current) return
      const element = storyScrollRef.current
      storyPendingPrependRef.current = element
        ? { height: element.scrollHeight, top: element.scrollTop }
        : null
      setStoryEvents(current => mergeStoryEvents(current, data.events))
      storyOlderBeforeRef.current = data.olderBefore
      setStoryOlderBefore(data.olderBefore)
    } catch (error) {
      if (epoch === storyEpochRef.current) setStoryError(error.message || 'Could not load earlier story messages')
    } finally {
      storyOlderRequestRef.current = false
      if (epoch === storyEpochRef.current) setStoryLoadingOlder(false)
    }
  }
  const handleStoryScroll = event => {
    const element = event.currentTarget
    storyFollowLatestRef.current = element.scrollHeight - element.scrollTop - element.clientHeight < 40
    if (element.scrollTop < 32 && storyOlderBeforeRef.current && !storyOlderRequestRef.current) {
      loadOlderStory()
    }
  }
  const loadOlderEvents = async () => {
    if (!historyCursor || historyLoadingOlder) return
    setHistoryLoadingOlder(true)
    try {
      const response = await fetch(`${API}/api/events?limit=100&before=${historyCursor}`)
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || `History request failed (${response.status})`)
      setHistoryEvents(current => mergeEventPages(current, data.events))
      setHistoryCursor(data.olderBefore)
      setHistoryTotal(data.total)
      setHistoryError('')
    } catch (error) {
      setHistoryError(error.message || 'Could not load older events')
    } finally {
      setHistoryLoadingOlder(false)
    }
  }
  const openHistoryEvent = event => {
    setPendingFocusEvent(event)
    setPanel('story')
    setView('world')
  }
  const configureProvider = async provider => {
    const apiKey = window.prompt(`Enter API key for ${provider}`)
    if (apiKey === null) return
    const model = window.prompt(`Model for ${provider}`, providerStatus.find(item => item.provider === provider)?.model || '')
    if (model === null) return
    try {
      const response = await fetch(`${API}/api/providers/${provider}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ apiKey, model: model || null }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Could not configure provider')
      setMessage(`${provider} configured`)
      const statusResponse = await fetch(`${API}/api/providers`)
      if (statusResponse.ok) setProviderStatus((await statusResponse.json()).providers || [])
    } catch (error) {
      setMessage(error.message || 'Could not configure provider')
    }
  }
  const disconnectProvider = async provider => {
    if (!window.confirm(`Disconnect ${provider}?`)) return
    try {
      const response = await fetch(`${API}/api/providers/${provider}`, { method: 'DELETE' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Could not disconnect provider')
      setProviderStatus(current => current.map(item =>
        item.provider === provider ? { ...item, configured: false, model: null } : item
      ))
      setMessage(`${provider} disconnected`)
    } catch (error) {
      setMessage(error.message || 'Could not disconnect provider')
    }
  }
  const mapClick = event => {
    if (!world) return
    const bounds = event.currentTarget.getBoundingClientRect()
    const x = clamp(Math.floor((event.clientX - bounds.left) / bounds.width * WIDTH), 0, WIDTH - 1)
    const y = clamp(Math.floor((event.clientY - bounds.top) / bounds.height * HEIGHT), 0, HEIGHT - 1)
    if (tool === 'inspect') {
      const person = world.humans.find(human => Math.abs(human.pos[0] - x) <= 1 && Math.abs(human.pos[1] - y) <= 1)
      if (person) {
        setSelectedId(person.id)
        setPanel('person')
      }
      return
    }
    post('/api/actions', { kind: tool, x, y })
  }

  const createWorld = () => {
    if (!window.confirm('Start a new world? The current unsaved world will be replaced.')) return
    const seed = window.prompt('Seed for the new world', '7')
    if (seed !== null) post(`/api/world/create?seed=${encodeURIComponent(parseInt(seed, 10) || 0)}`)
  }

  if (!world) return <main className="connecting"><div className="brand-mark">C</div><p>Connecting to the living world…</p><small>Start the backend on port 8000 if it is offline.</small></main>

  const day = Math.floor(world.tick / 24)
  const personRows = ['health', 'hunger', 'thirst', 'energy', 'happiness', 'fear']
  const latestGenes = world.history.at(-1)?.genes || {}

  return (
    <div className={`app-shell ${observation ? 'observation-mode' : ''}`}>
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">C</div>
          <div><h1>PROJECT CIVILIZATION</h1><span>A WORLD THAT LIVES WITHOUT YOU</span></div>
        </div>
        <nav className="app-nav" aria-label="Main navigation">
          <button className={view === 'world' ? 'current' : ''} onClick={() => setView('world')}>World</button>
          <button className={view === 'history' ? 'current' : ''} onClick={() => setView('history')}>History <span>{world.eventCount}</span></button>
        </nav>
        <div className="world-status">
          <span className="status-dot" />
          <span>DAY {day + 1}</span><i />
          <span>{world.humans.length} LIVING</span><i />
          <span className="season-label">{world.season}</span><i />
          <span className="weather-label">{world.weather}</span>
        </div>
        <button className="icon-button top-play" onClick={() => post('/api/control', { running: !world.running, speed })} aria-label={world.running ? 'Pause simulation' : 'Play simulation'}>
          {world.running ? 'Ⅱ' : '▶'}
        </button>
      </header>

      {view === 'history' ? (
        <HistoryDashboard
          world={world}
          events={historyEvents}
          total={historyTotal}
          filter={historyFilter}
          search={historySearch}
          loading={historyLoading}
          loadingOlder={historyLoadingOlder}
          olderBefore={historyCursor}
          error={historyError}
          onFilter={setHistoryFilter}
          onSearch={setHistorySearch}
          onOlder={loadOlderEvents}
          onOpen={openHistoryEvent}
        />
      ) : (
      <main className="game-layout">
        <section className="world-column">
          <div className="world-heading">
            <div><span className="eyebrow">SEED {world.seed} · GENERATION {Math.max(1, ...world.humans.map(h => h.gen))}</span><h2>The living world</h2></div>
            <div className="world-actions">
              <button className={observation ? 'active' : ''} onClick={() => setObservation(!observation)}>◉ Observe</button>
              <button className={autoFocus ? 'active' : ''} onClick={() => setAutoFocus(!autoFocus)} title="Automatically focus on important events">◎ Auto focus</button>
            </div>
          </div>

          <div className="map-tools" aria-label="World tools">
            {[
              ['inspect', '↖', 'Observe'],
              ['fire', '♨', 'Fire'],
              ['extinguish', '⊗', 'Extinguish'],
              ['flood', '≈', 'Flood'],
              ['lightning', 'ϟ', 'Lightning'],
              ['water', '◒', 'Water'],
              ['forest', '♣', 'Forest'],
              ['food', '✦', 'Food'],
            ].map(([id, icon, label]) => (
              <button key={id} className={tool === id ? 'selected' : ''} onClick={() => setTool(id)} title={id === 'lightning' ? 'Lightning strikes only the tile you click' : id === 'extinguish' ? 'Stop a fire on the selected tile' : `${label}: select, then click the map`} aria-pressed={tool === id}>
                <span>{icon}</span>{label}
              </button>
            ))}
            <span className="tool-hint">{tool === 'inspect' ? 'Select a person' : tool === 'lightning' ? 'Local strike · one tile only' : tool === 'extinguish' ? 'Stop fire on one tile' : `Click a tile · ${tool}`}</span>
          </div>

          <div className="viewport" ref={viewportRef}>
            <canvas
              ref={canvasRef}
              className="world-canvas"
              width={WIDTH * TILE}
              height={HEIGHT * TILE}
              style={{ width: `${zoom * 100}%` }}
              onClick={mapClick}
              aria-label="Animated world map. Select a world action, then click a tile."
            />
            {caption && <div className="event-caption"><span>WORLD EVENT</span>{caption}</div>}
          </div>

          <div className="map-footer">
            <span><b className="legend-dot fire-dot" /> Fire</span>
            <span><b className="legend-dot water-dot" /> Floodwater</span>
            <span><b className="legend-dot rain-dot" /> Rain</span>
            <span><b className="legend-dot human-dot" /> People</span>
            <label className="zoom-control">ZOOM <input type="range" min="1" max="2.5" step=".25" value={zoom} onChange={e => setZoom(Number(e.target.value))} /></label>
            <span className="tick-count">TICK {world.tick.toLocaleString()}</span>
          </div>

          <div className="disaster-row">
            <span className="eyebrow">WORLD CONDITIONS</span>
            {[['clear', 'Clear weather'], ['storm', 'Storm'], ['drought', 'Drought'], ['disease', 'Disease']].map(([kind, label]) => (
              <button key={kind} className={world.weather === kind ? 'condition-active' : ''} onClick={() => post('/api/actions', { kind })}>{label}</button>
            ))}
            <label className="temperature-control">BASE TEMP {Math.round(world.baseTemp ?? world.temp)}°<input type="range" min="-10" max="50" value={world.baseTemp ?? world.temp} onChange={event => post('/api/actions', { kind: 'temperature', value: Number(event.target.value) })} aria-label="Base world temperature" /></label>
            <button onClick={() => post('/api/actions', { kind: 'human' })}>＋ Create human</button>
            <button onClick={createWorld}>New world</button>
          </div>
          <p className="climate-note">Seasons, humidity, rain, and evaporation change naturally. Water flows downhill, dries back to land, and blocks walking until a tile is dry. Pale wisps show evaporation. Weather controls override conditions temporarily.</p>
        </section>

        {!observation && (
          <aside className="side-column">
            <nav className="panel-tabs" aria-label="World information">
              {[
                ['person', 'Person'],
                ['people', 'People'],
                ['generations', 'Genes'],
                ['story', 'Story'],
                ['providers', 'AI'],
              ].map(([id, label]) => <button key={id} className={panel === id ? 'current' : ''} onClick={() => setPanel(id)}>{label}</button>)}
            </nav>

            {panel === 'person' && (selected ? (
              <div className="person-panel">
                <div className="person-card">
                  <div className="person-glyph">{selected.sex === 'F' ? '♀' : '♂'}</div>
                  <div><span className="eyebrow">PERSON {selected.id} · GEN {selected.gen}</span><h2>{selected.name}</h2><p>{selected.age < 4 ? 'Child' : selected.age < 18 ? 'Growing up' : 'Adult'} · {selected.action}</p></div>
                </div>
                <div className="mood-line"><span>EMOTIONAL STATE</span><b>{selected.fear > 55 ? 'AFRAID' : selected.anger > 60 ? 'ANGRY' : selected.happiness > 70 ? 'CONTENT' : selected.sadness > 60 ? 'GRIEVING' : 'STEADY'}</b></div>
                <div className="reason-panel"><span>WHY THIS ACTION</span><p>{selected.decision}</p></div>
                <div className="vitals">
                  {personRows.map(key => <div className="vital" key={key}><div><span>{key}</span><b>{Math.round(selected[key])}</b></div><meter max="100" value={selected[key]} className={`meter-${key}`} /></div>)}
                </div>
                <details className="detail-block"><summary>Relationships <span>{Object.keys(selected.rel).length}</span></summary>
                  {Object.entries(selected.rel).slice(0, 5).map(([id, relation]) => <p className="relation" key={id}>Person {id}<span>trust {Math.round(relation.trust)} · bond {Math.round(relation.friendship)}</span></p>)}
                  {!Object.keys(selected.rel).length && <p className="muted">No close connections yet.</p>}
                </details>
                <details className="detail-block"><summary>Memories <span>{selected.memories.length}</span></summary>
                  {selected.memories.slice(0, 5).map((memory, index) => <p className="memory" key={`${memory.tick}-${index}`}>{memory.text}</p>)}
                  {!selected.memories.length && <p className="muted">Their story is just beginning.</p>}
                </details>
                <details className="detail-block"><summary>Learning & inheritance</summary>
                  <p className="memory">Policy updates: {selected.updates} · last reward: {selected.reward.toFixed(2)}</p>
                  <p className="memory">Parents: {selected.parents.length ? selected.parents.join(', ') : 'Founder'}</p>
                  <p className="memory">Partner: {selected.partner_id ? `Person ${selected.partner_id}` : 'None'}</p>
                  <p className="memory">Stored food: {selected.food_store.toFixed(1)} · greed: {Math.round(selected.greed * 100)}%</p>
                  <p className="memory">Weight norms: {selected.weightNorm.map(value => value.toFixed(1)).join(' · ')}</p>
                </details>
                <button className="remove-button" onClick={() => post('/api/actions', { kind: 'remove', id: selected.id })}>Remove from world</button>
              </div>
            ) : <p className="empty-state">This person is no longer in the world. Choose another.</p>)}

            {panel === 'people' && (
              <div className="people-panel">
                <h2>People</h2><p className="muted">{world.humans.length} lives unfolding</p>
                <div className="people-list">{world.humans.map(person => <button key={person.id} className={selectedId === person.id ? 'person-row chosen' : 'person-row'} onClick={() => { setSelectedId(person.id); setPanel('person') }}>
                  <span className="mini-avatar">{person.sex === 'F' ? '♀' : '♂'}</span><span><b>{person.name}</b><small>Gen {person.gen} · {person.action}</small></span><i>{Math.floor(person.age)}</i>
                </button>)}</div>
              </div>
            )}

            {panel === 'generations' && (
              <div className="people-panel"><h2>Living inheritance</h2><p className="muted">{world.births} births · {world.deaths} deaths</p>
                {Object.entries(latestGenes).map(([name, value]) => <div className="gene-row" key={name}><span>{name}</span><div><i style={{ width: `${clamp(value * 100, 0, 100)}%` }} /></div><b>{Math.round(value * 100)}</b></div>)}
                <div className="generation-note"><span>FAMILY LINE</span><p>{selected?.name || 'Select a person'} {selected?.parents.length ? `· child of ${selected.parents.join(' & ')}` : '· founder generation'}</p></div>
              </div>
            )}

            {panel === 'providers' && (
              <div className="provider-panel">
                <h2>AI providers</h2>
                <p className="muted">Providers propose decisions. The simulation engine validates every action.</p>
                <div className="provider-list">
                  {providerStatus.map(provider => (
                    <section className="provider-row" key={provider.provider}>
                      <div>
                        <b>{provider.provider}</b>
                        <small className={provider.configured ? 'provider-connected' : ''}>
                          {provider.configured ? `Connected · ${provider.model || 'default model'}` : 'Not configured'}
                        </small>
                      </div>
                      <span>{provider.usage.calls} calls</span>
                      {provider.configured ? (
                        <button onClick={() => disconnectProvider(provider.provider)}>Disconnect</button>
                      ) : (
                        <button onClick={() => configureProvider(provider.provider)}>Configure</button>
                      )}
                    </section>
                  ))}
                </div>
                <div className="provider-usage">
                  {providerStatus.map(provider => (
                    <div key={provider.provider}>
                      <span>{provider.provider}</span>
                      <b>{provider.usage.input_tokens + provider.usage.output_tokens} tokens</b>
                      <small>{Math.round(provider.usage.average_latency_ms)} ms average</small>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {panel === 'story' && <WorldChronicle
              world={world}
              events={storyEvents}
              hasOlder={storyOlderBefore !== null}
              loading={storyLoading}
              loadingOlder={storyLoadingOlder}
              error={storyError}
              scrollRef={storyScrollRef}
              onScroll={handleStoryScroll}
              onOpen={event => focusEvent(event)}
            />}
            {message && <div className="toast" role="status">{message}</div>}
          </aside>
        )}
      </main>
      )}

      <footer className="control-bar">
        <div className="transport">
          <button className="play-button" onClick={() => post('/api/control', { running: !world.running, speed })}>{world.running ? 'Ⅱ' : '▶'} <span>{world.running ? 'PAUSE' : 'PLAY'}</span></button>
          <span className={`running-state ${world.running ? 'is-running' : ''}`}>{world.running ? 'WORLD IN MOTION' : 'WORLD PAUSED'}</span>
        </div>
        <div className="speed-controls"><span>SPEED</span>{[1, 2, 5, 10, 50, 100].map(value => <button key={value} className={speed === value ? 'speed-active' : ''} onClick={() => { setSpeed(value); post('/api/control', { running: world.running, speed: value }) }}>{value}×</button>)}</div>
        <div className="save-controls"><button onClick={() => post('/api/world/save')}>Save world</button><button onClick={() => post('/api/world/load')}>Load world</button><span className="population-count">✦ {world.humans.length} alive</span></div>
      </footer>
    </div>
  )
}

createRoot(document.getElementById('root')).render(<App />)
