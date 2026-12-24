// node tests/model.test.js — exercises Model.js without the shell.
const fs = require("fs"), path = require("path"), assert = require("assert")
const src = fs.readFileSync(path.join(__dirname, "..", "Model.js"), "utf8").replace(".pragma library", "")
const M = new Function(src + "; return { isOpen, secondsToMidnight, parseState, isDue, secondsUntilDue, lastSlot, daysLeft, windowProgress, splitOrg, byState, sorted, unreadCount, stateAt, knockX, knockY, knockTilt, knockShrink }")()

let tests = 0
function test(name, fn) { fn(); tests++; console.log("ok -", name) }
const at = (y, m, d, h, mi) => new Date(y, m - 1, d, h, mi || 0).getTime() / 1000

const good = {
  id: "abc123def456", org: "Prefeitura de Guarulhos", uf: "SP", itPositions: ["Analista de TI"],
  otherPositions: 2, vacancies: 10, salary: "R$ 5.128,10", published: at(2026, 12, 22, 9),
  deadline: "2027-01-20", opens: "", url: "https://www.pciconcursos.com.br/noticias/x", unread: true
}

test("parses a good state", () => {
  const s = M.parseState(JSON.stringify({ lastSuccess: 5, error: "network", editais: [good] }))
  assert.strictEqual(s.editais.length, 1)
  assert.strictEqual(s.error, "network")
  assert.strictEqual(s.editais[0].unread, true)
})

test("drops foreign links, bad ids and empty positions", () => {
  const s = M.parseState(JSON.stringify({ editais: [
    Object.assign({}, good, { url: "https://example.invalid/x" }),
    Object.assign({}, good, { id: "../../etc" }),
    Object.assign({}, good, { itPositions: [] }),
    Object.assign({}, good, { url: "javascript:alert(1)" }),
    "junk", null
  ] }))
  assert.strictEqual(s.editais.length, 0)
})

test("bounds strings and fields, keeps markup as plain text", () => {
  const s = M.parseState(JSON.stringify({ error: "<b>", editais: [Object.assign({}, good, {
    org: "x".repeat(1000), uf: "ZZ", vacancies: -3, deadline: "amanhã", itPositions: ['<img src="https://example.invalid/t">']
  })] }))
  const e = s.editais[0]
  assert.ok(e.org.length <= 140)
  assert.strictEqual(e.uf, "BR")
  assert.strictEqual(e.vacancies, 0)
  assert.strictEqual(e.deadline, "")
  assert.strictEqual(s.error, "")
  assert.strictEqual(e.itPositions[0], '<img src="https://example.invalid/t">')  // shown with Text.PlainText
})

test("broken json is an empty state", () => {
  assert.deepStrictEqual(M.parseState("{oops").editais, [])
  assert.deepStrictEqual(M.parseState("").editais, [])
})

test("due after the slot, and catches up a missed day", () => {
  const y9 = at(2026, 12, 21, 9, 5)
  assert.strictEqual(M.isDue({ lastSuccess: y9, error: "" }, at(2026, 12, 22, 9, 1), 9), true)
  assert.strictEqual(M.isDue({ lastSuccess: y9, error: "" }, at(2026, 12, 22, 8, 59), 9), false)
  assert.strictEqual(M.isDue({ lastSuccess: at(2026, 12, 20, 9), error: "" }, at(2026, 12, 22, 7), 9), true)
})

test("seconds until due", () => {
  const now = at(2026, 12, 22, 10)
  assert.strictEqual(M.secondsUntilDue({ lastSuccess: at(2026, 12, 22, 9, 30), error: "" }, now, 9), 23 * 3600)
  assert.strictEqual(M.secondsUntilDue({ lastSuccess: 0, lastAttempt: now - 600, error: "network" }, now, 9), 3000)
  assert.strictEqual(M.secondsUntilDue({ lastSuccess: 0, error: "" }, now, 9), 0)
})

test("countdown helpers", () => {
  const now = at(2026, 12, 22, 12)
  assert.strictEqual(M.daysLeft("2026-12-25", now), 3)
  assert.strictEqual(M.daysLeft("2026-12-22", now), 0)
  assert.ok(M.windowProgress(at(2026, 12, 22, 9), "2027-01-20", now) < 0.05)
  assert.deepStrictEqual(M.splitOrg("IFSP - Instituto Federal"), { short: "IFSP", long: "Instituto Federal" })
})

test("new first, then soonest to close", () => {
  const now = at(2026, 12, 22, 12)
  const list = [
    { id: "a", unread: false, deadline: "2027-02-01", published: 1 },
    { id: "b", unread: false, deadline: "2026-12-28", published: 1 },
    { id: "c", unread: true, deadline: "2027-03-01", published: 1 }
  ]
  assert.deepStrictEqual(M.sorted(list, now).map(e => e.id), ["c", "b", "a"])
})

test("closed editais are hidden from midnight on", () => {
  const now = at(2026, 12, 22, 0, 30)
  assert.strictEqual(M.isOpen({ deadline: "2026-12-21" }, now), false)
  assert.strictEqual(M.isOpen({ deadline: "2026-12-22" }, now), true)
  assert.strictEqual(M.isOpen({ deadline: "" }, now), true)
  assert.strictEqual(M.secondsToMidnight(at(2026, 12, 22, 23, 59)), 61)
})

test("reopened survives parsing", () => {
  const s = M.parseState(JSON.stringify({ editais: [Object.assign({}, good, { reopened: true })] }))
  assert.strictEqual(s.editais[0].reopened, true)
})

test("tickets rest in the list and are gone on the map", () => {
  for (const i of [0, 1, 5, 40]) {
    assert.strictEqual(Math.abs(M.knockX(i, 0, 95)), 0)
    assert.strictEqual(M.knockY(i, 0, 600), 0)
    assert.strictEqual(Math.abs(M.knockTilt(i, 0)), 0)
    assert.strictEqual(M.knockShrink(i, 0), 1)
    assert.strictEqual(M.knockY(i, 1, 600), 600)
  }
  assert.ok(M.knockY(0, 0.5, 600) > M.knockY(1, 0.5, 600))
  assert.ok(M.knockX(0, 0.5, 95) < 0 && M.knockX(1, 0.5, 95) > 0)
})

console.log(tests + " tests passed")
