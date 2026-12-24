.pragma library

// Pure helpers for the widget: no QML, so node can test them.

var DAY = 86400

function parseDay(iso) {
  var p = String(iso || "").split("-")
  if (p.length !== 3) return null
  var d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]))
  return isNaN(d.getTime()) ? null : d
}

function midnight(ts) {
  var d = new Date(ts * 1000)
  d.setHours(0, 0, 0, 0)
  return d
}

// Whole days from today to the last day of sign-up; negative once it closed.
function daysLeft(deadline, now) {
  var end = parseDay(deadline)
  if (!end) return -1
  return Math.round((end - midnight(now)) / (DAY * 1000))
}

// How far the sign-up window has run, 0 at publication and 1 on its last day.
function windowProgress(published, deadline, now) {
  var end = parseDay(deadline)
  if (!end) return 0
  var start = midnight(published).getTime()
  var stop = end.getTime() + DAY * 1000
  if (stop <= start) return 1
  return Math.max(0, Math.min(1, (now * 1000 - start) / (stop - start)))
}

// "IFSP - Instituto Federal ..." is shown as a short name and the rest.
function splitOrg(org) {
  var s = String(org || "")
  var i = s.indexOf(" - ")
  if (i > 0 && i <= 28) return { short: s.slice(0, i), long: s.slice(i + 3) }
  return { short: s, long: "" }
}

// The salary as a big whole part and small cents: "R$ 5.128" and ",10".
function splitSalary(salary) {
  var s = String(salary || "")
  var i = s.lastIndexOf(",")
  if (i < 0) return { whole: s, cents: "" }
  return { whole: s.slice(0, i), cents: s.slice(i) }
}

// Per state: how many editais, how many vacancies, and whether any is new.
// "BR" collects the nationwide ones.
function byState(editais) {
  var out = {}
  for (var i = 0; i < editais.length; i++) {
    var e = editais[i]
    var s = out[e.uf] || (out[e.uf] = { count: 0, vacancies: 0, fresh: false })
    s.count++
    s.vacancies += Number(e.vacancies) || 0
    if (e.unread) s.fresh = true
  }
  return out
}

function unreadCount(editais) {
  var n = 0
  for (var i = 0; i < editais.length; i++) if (editais[i].unread) n++
  return n
}

function totalVacancies(editais) {
  var n = 0
  for (var i = 0; i < editais.length; i++) n += Number(editais[i].vacancies) || 0
  return n
}

function closingThisWeek(editais, now) {
  var n = 0
  for (var i = 0; i < editais.length; i++) {
    var d = daysLeft(editais[i].deadline, now)
    if (d >= 0 && d <= 7) n++
  }
  return n
}

// New first, then the soonest to close.
function sorted(editais, now) {
  return editais.slice().sort(function(a, b) {
    if (a.unread !== b.unread) return a.unread ? -1 : 1
    if (a.unread) return b.published - a.published
    return daysLeft(a.deadline, now) - daysLeft(b.deadline, now)
  })
}

// Even-odd point in polygon, for picking a state under the pointer.
function stateAt(states, x, y) {
  for (var uf in states) {
    var rings = states[uf].rings
    for (var r = 0; r < rings.length; r++) {
      var ring = rings[r], inside = false
      for (var i = 0, j = ring.length - 1; i < ring.length; j = i++) {
        var xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1]
        if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside
      }
      if (inside) return uf
    }
  }
  return ""
}

// ---------------------------------------------------------------- state file

var URL_PREFIX = "https://www.pciconcursos.com.br/noticias/"
var UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO BR".split(" ")

function str(v, n) {
  if (typeof v !== "string") return ""
  v = v.replace(/[\u0000-\u001f\u007f]/g, " ").trim()
  return v.length > n ? v.slice(0, n - 1) + "…" : v
}
function num(v, max) {
  v = Number(v)
  return isFinite(v) && v >= 0 ? Math.min(Math.floor(v), max) : 0
}
function isoDay(v) { return typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "" }

function emptyState() { return { lastAttempt: 0, lastSuccess: 0, error: "", editais: [] } }

// The collector's state.json, checked field by field: anything malformed is
// dropped, strings are bounded, and only PCI news links survive.
function parseState(text) {
  var raw
  try { raw = JSON.parse(text || "") } catch (e) { return emptyState() }
  if (!raw || typeof raw !== "object") return emptyState()
  var out = emptyState()
  out.lastAttempt = num(raw.lastAttempt, 4e9)
  out.lastSuccess = num(raw.lastSuccess, 4e9)
  out.error = raw.error === "network" || raw.error === "parse" ? raw.error : ""
  var list = Array.isArray(raw.editais) ? raw.editais.slice(0, 200) : []
  for (var i = 0; i < list.length; i++) {
    var e = list[i]
    if (!e || typeof e !== "object") continue
    var url = str(e.url, 400)
    var id = str(e.id, 40)
    if (url.indexOf(URL_PREFIX) !== 0 || !/^[0-9a-f]{6,40}$/.test(id)) continue
    var positions = (Array.isArray(e.itPositions) ? e.itPositions : []).slice(0, 6)
      .map(function(p) { return str(p, 120) }).filter(function(p) { return p !== "" })
    if (positions.length === 0) continue
    out.editais.push({
      id: id,
      org: str(e.org, 140) || "?",
      uf: UFS.indexOf(e.uf) >= 0 ? e.uf : "BR",
      itPositions: positions,
      otherPositions: num(e.otherPositions, 999),
      vacancies: num(e.vacancies, 99999),
      reserve: e.reserve === true,
      salary: str(e.salary, 40),
      published: num(e.published, 4e9),
      opens: isoDay(e.opens),
      deadline: isoDay(e.deadline),
      suspended: e.suspended === true,
      url: url,
      unread: e.unread === true,
      reopened: e.reopened === true
    })
  }
  return out
}

// Sign-up still open (or with no date to tell). The collector drops closed
// editais when it runs; this hides them in between, from midnight on.
function isOpen(e, now) {
  return !e.deadline || daysLeft(e.deadline, now) >= 0
}

function secondsToMidnight(now) {
  var d = new Date(now * 1000)
  var next = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1, 0, 0, 1)
  return Math.max(1, Math.round(next.getTime() / 1000 - now))
}

// ---------------------------------------------------------------- schedule
// Mirrors is_due in bin/editais.py, which checks again under its lock.

var RETRY_AFTER = 3600

function lastSlot(now, hour) {
  var d = new Date(now * 1000)
  var slot = new Date(d.getFullYear(), d.getMonth(), d.getDate(), hour, 0, 0, 0)
  if (slot > d) slot.setDate(slot.getDate() - 1)
  return slot.getTime() / 1000
}

function isDue(state, now, hour) {
  if (state.lastSuccess >= lastSlot(now, hour)) return false
  if (state.error && now - state.lastAttempt < RETRY_AFTER) return false
  return true
}

// Seconds until the collector should next run: 0 now, else the next slot or
// the end of the retry pause, whichever applies.
function secondsUntilDue(state, now, hour) {
  if (isDue(state, now, hour)) return 0
  if (state.error && state.lastSuccess < lastSlot(now, hour)) return Math.max(1, state.lastAttempt + RETRY_AFTER - now)
  return Math.max(1, lastSlot(now, hour) + 86400 - now)
}

// ---------------------------------------------------------------- the knock
// The tickets clear the way for the map as the world clock's rows do for its
// globe: one after the other, to alternate sides, tilting and shrinking as
// they fall. `zoom` runs from 0, the list, to 1, the map.

var KNOCK_STAGGER = 0.09
var KNOCK_MAX_LEAD = 0.5
var KNOCK_TILT = 14
var KNOCK_SHRINK = 0.18

function knockAt(index, zoom) {
  var lead = Math.min(KNOCK_MAX_LEAD, index * KNOCK_STAGGER)
  return Math.max(0, Math.min(1, (zoom - lead) / (1 - lead)))
}
function knockSide(index) { return index % 2 === 0 ? -1 : 1 }
function knockX(index, zoom, throwX) { return knockAt(index, zoom) * knockSide(index) * throwX }
// Squared, so tickets accelerate as they fall.
function knockY(index, zoom, fall) { var p = knockAt(index, zoom); return p * p * fall }
function knockTilt(index, zoom) { return knockAt(index, zoom) * knockSide(index) * KNOCK_TILT }
function knockShrink(index, zoom) { return 1 - KNOCK_SHRINK * knockAt(index, zoom) }
