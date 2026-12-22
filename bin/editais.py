#!/usr/bin/env python3
"""Editais TI collector: finds concursos with IT positions on PCI Concursos.

    editais.py collect [--force] [--hour H] [--lang L] [--no-notify]
    editais.py mark-read
    editais.py dismiss <id>

`collect` reads https://www.pciconcursos.com.br/concursos/ (concursos with
sign-up open, grouped by state), keeps the entries it has not seen before,
decides from their positions whether any is in IT (opening the news page when
the list only says "Vários Cargos"), and sends one notification per IT edital.
The first run only remembers what is already listed: it notifies from then on.
Without --force it runs only when due: the last success is older than the most
recent daily slot (so a slot missed while the computer was off runs at the next
start), and not within an hour of a failed attempt.

This program is the only writer of the state; every command takes a lock.
Nothing downloaded is executed or kept: only the fields below, bounded in size.

    ~/.local/state/omarchy-editais-ti/state.json   what the widget shows
    ~/.local/state/omarchy-editais-ti/seen.json    listing entries already judged
"""

import datetime as dt
import fcntl
import hashlib
import html
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request

LISTING_URL = "https://www.pciconcursos.com.br/concursos/"
URL_PREFIX = "https://www.pciconcursos.com.br/noticias/"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) EditaisTI/1.0 (Omarchy plugin)"
TIMEOUT = 20
MAX_LISTING_BYTES = 8 * 1024 * 1024
MAX_NEWS_BYTES = 2 * 1024 * 1024
MAX_NEWS_PER_RUN = 40
NEWS_PAUSE = 1.2
MIN_LISTING_ENTRIES = 40
MAX_EDITAIS = 200
SEEN_DAYS = 30
RETRY_AFTER = 3600
STATE_VERSION = 1

UFS = {
    "NACIONAL": "BR", "AC": "AC", "AL": "AL", "AM": "AM", "AP": "AP", "BA": "BA", "CE": "CE",
    "DF": "DF", "ES": "ES", "GO": "GO", "MA": "MA", "MG": "MG", "MS": "MS", "MT": "MT",
    "PA": "PA", "PB": "PB", "PE": "PE", "PI": "PI", "PR": "PR", "RJ": "RJ", "RN": "RN",
    "RO": "RO", "RR": "RR", "RS": "RS", "SC": "SC", "SE": "SE", "SP": "SP", "TO": "TO",
}


# ---------------------------------------------------------------- text

def clip(s, n=160):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def strip_tags(fragment):
    return html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))


def norm(s):
    """Lower case, no accents, single spaces: what the patterns match."""
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s.lower()).strip()


# ---------------------------------------------------------------- classifier

# Position names that mean IT. Matched against one position at a time, never
# against a whole page: words like "dados", "sistemas" or "desenvolvimento"
# appear in every edital whatever its area.
IT_PATTERNS = [
    r"tecnologia d[ae] informacao", r"tecnologia d[ae] comunicacao e informacao",
    r"\bti\b", r"\btic\b", r"informatica",
    r"analista de sistemas?", r"analise de sistemas?", r"analise e desenvolvimento de sistemas",
    r"desenvolv\w* (de )?(sistemas|software|aplicac)", r"sistemas de informac",
    r"ciencias? da computacao", r"engenh\w* (da |de )?(computacao|software|dados|redes)",
    r"ciencia de dados", r"cientista de dados", r"engenheiro de dados", r"analista de dados",
    r"banco de dados", r"\bdba\b", r"administrador de (redes|sistemas)",
    r"seguranca (da informacao|cibernetica|de redes)", r"ciberseguranca",
    r"redes de computadores", r"infraestrutura de (ti|redes|tecnologia)",
    r"suporte (tecnico )?(em |de |a )?(ti|informatica|sistemas|redes|tecnologia)",
    r"programador", r"programacao de computadores", r"desenvolvedor",
    r"processamento de dados", r"governanca de ti", r"\bdevops\b", r"\bsoftware\b",
    r"arquitet\w* de (software|solucoes|sistemas|dados|ti)",
    r"tecnico (em|de) (informatica|redes de computadores|sistemas|desenvolvimento de sistemas|tecnologia da informacao)",
    r"inteligencia artificial", r"tecnologo em (analise|redes|sistemas|gestao da tecnologia)",
]
IT_RE = re.compile("|".join(IT_PATTERNS))

# Exam subjects and courses that mention computing without being the job.
NOT_IT_RE = re.compile(
    r"(nocoes|conhecimentos?|curso|cursos|certificado|certificacao)( basicos?)? (de|em) informatica"
    r"|informatica (basica|aplicada|educativa|instrumental)"
    r"|(instrutor|monitor|professor|oficineiro|educador|facilitador)\w* (de |em |da )?(\w+ )?informatica"
    r"|tecnico em informatica para internet"  # a school course, not a post
)

# Where a position's name starts, to pull names out of running text.
ROLE_WORDS = (
    r"(?:Analista|T[eé]cnico|Assistente|Especialista|Auxiliar|Agente|Engenheir[oa]|Programador|"
    r"Desenvolvedor|Professor|Tecn[oó]logo|Cientista|Administrador|Gestor|Perito|Auditor|"
    r"Oficial|Inspetor|Supervisor|Coordenador)"
)
ROLE_RE = re.compile(r"(" + ROLE_WORDS + r"[^,.;:()\n]{0,80})")
# "Analista de TI e Assistente Administrativo": two positions in running text.
NEXT_ROLE_RE = re.compile(r"\s+e\s+(?=" + ROLE_WORDS + r")")


# Teaching posts, whatever subject they teach.
TEACHING_RE = re.compile(r"^(professor|instrutor|monitor|educador|oficineiro|facilitador|docente|tutor)")


def is_it(position):
    if TEACHING_RE.match(norm(position)):
        return False
    n = NOT_IT_RE.sub(" ", norm(position))
    return bool(IT_RE.search(n))


def split_positions(text):
    """'A, B e C' from the listing into ['A', 'B', 'C']."""
    parts = re.split(r",\s*", text or "")
    return [clip(p, 120) for p in parts if p.strip()]


def is_many(text):
    n = norm(text)
    return n in ("varios cargos", "diversos cargos", "cargos diversos", "") or n.startswith("varios cargos")


def clean_position(p):
    p = re.sub(r"\(\s*\d[^)]*\)", "", p)          # "(30 vagas)"
    p = re.sub(r"\s+-\s+R\$.*$", "", p)            # " - R$ 1.234,00"
    p = re.sub(r":.*$", "", p)                     # "Cargo: requisitos"
    return clip(p.strip(" -–—"), 110)


# ---------------------------------------------------------------- listing

ENTRY_RE = re.compile(
    r'<div id="(?P<sec>[A-Z]+)" class="ua">'
    r'|<div class="(?P<kind>da|na|ea)"[^>]*data-url="(?P<url>[^"]+)"[^>]*>(?P<body>.*?)<div class="clear">',
    re.S,
)


def parse_money(first):
    """'10 vagas até R$ 5.128,10' -> (10, 'R$ 5.128,10', reserve)."""
    m = re.match(r"\s*([\d.]+)\s+vagas?", first, re.I)
    vacancies = int(m.group(1).replace(".", "")) if m else 0
    reserve = "reserva" in norm(first)
    s = re.search(r"R\$\s*[\d.]+(?:,\d{2})?(\s+por\s+[\w-]+)?", first)
    return vacancies, clip(s.group(0), 40) if s else "", reserve


def parse_deadline(ce):
    """The last day of sign-up, the first if it opens later, and whether suspended."""
    text = strip_tags(ce)
    dates = re.findall(r"(\d{2})/(\d{2})/(\d{4})", text)
    deadline = ""
    if dates:
        d, m, y = dates[-1]
        deadline = "%s-%s-%s" % (y, m, d)
    opens = ""
    # "25/01 a 24/02/2027" or "25 a 30/01/2027" or "10/01/2027 a 24/02/2027"
    r = re.search(r"(\d{2})(?:/(\d{2}))?(?:/(\d{4}))?\s+a\s+(\d{2})/(\d{2})/(\d{4})", text)
    if r and not re.search(r"prorrogad|reabert", norm(text)):
        d1, m1, y1, _, m2, y2 = r.groups()
        y = int(y1 or y2)
        m = int(m1 or m2)
        if not y1 and m > int(m2):
            y -= 1
        opens = "%04d-%02d-%s" % (y, m, d1)
    return deadline, opens, "suspens" in norm(text)


def parse_listing(page):
    entries = []
    section = ""
    for m in ENTRY_RE.finditer(page):
        if m.group("sec"):
            section = m.group("sec")
            continue
        url = html.unescape(m.group("url"))
        if not url.startswith(URL_PREFIX) or section not in UFS:
            continue
        body = m.group("body")
        a = re.search(r'<div class="ca"><a [^>]*title="([^"]*)"[^>]*>(.*?)</a>', body, re.S)
        cd = re.search(r'<div class="cd">(.*?)</div>', body, re.S)
        ce = re.search(r'<div class="ce">(.*?)</div>', body, re.S)
        if not a or not cd:
            continue
        parts = [strip_tags(p).strip() for p in re.split(r"<br\s*/?>", cd.group(1))]
        parts = [p for p in parts if p]
        first = parts[0] if parts else ""
        positions = parts[1] if len(parts) > 1 else ""
        level = parts[2] if len(parts) > 2 else ""
        vacancies, salary, reserve = parse_money(first)
        deadline, opens, suspended = parse_deadline(ce.group(1) if ce else "")
        entries.append({
            "url": url[:400],
            "title": clip(html.unescape(a.group(1)), 200),
            "org": clip(strip_tags(a.group(2)), 140),
            "uf": UFS[section],
            "positions": clip(positions, 600),
            "level": clip(level, 60),
            "vacancies": vacancies,
            "salary": salary,
            "reserve": reserve,
            "deadline": deadline,
            "opens": opens,
            "suspended": suspended,
            "update": m.group("kind") == "ea",
        })
    return entries


def signature(entry):
    """Same concurso under another URL (an extension, a reopening)."""
    key = norm(entry["org"]) + "|" + entry["uf"] + "|" + norm(entry["positions"])
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def edital_id(url):
    return hashlib.sha1(url.encode()).hexdigest()[:12]


# ---------------------------------------------------------------- news page

def parse_news(page):
    """Positions named in a news article and when it was published."""
    published = 0
    m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', page)
    if m:
        try:
            published = int(dt.datetime.fromisoformat(m.group(1)).timestamp())
        except ValueError:
            published = 0
    body = ""
    b = re.search(r'itemprop="articleBody">(.*?)</div>', page, re.S)
    if b:
        body = b.group(1)
    items = [clean_position(strip_tags(li)) for li in re.findall(r"<li[^>]*>(.*?)</li>", body, re.S)]
    items = [i for i in items if 2 < len(i) <= 110]
    text = strip_tags(body)
    found = []
    for i in items:
        if is_it(i):
            found.append(i)
    if not found:
        # No list, or no IT in it: look for position names in the text itself.
        for r in ROLE_RE.finditer(text):
            p = clean_position(NEXT_ROLE_RE.split(r.group(1))[0])
            if is_it(p):
                found.append(p)
    unique = []
    for p in found:
        if norm(p) not in [norm(u) for u in unique]:
            unique.append(p)
    others = max(0, len(items) - len(unique)) if items else 0
    return {"positions": unique[:6], "others": others, "published": published}


# ---------------------------------------------------------------- network

def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        if r.status != 200:
            raise urllib.error.HTTPError(url, r.status, "status", r.headers, None)
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("response too large")
    return data.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- storage

def state_dir():
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "omarchy-editais-ti")


def ensure_private_dir(path):
    if os.path.islink(path):
        raise SystemExit("editais-ti: refusing %s: is a symlink" % path)
    os.makedirs(path, mode=0o700, exist_ok=True)
    st = os.stat(path)
    if st.st_uid != os.getuid():
        raise SystemExit("editais-ti: refusing %s: not owned by you" % path)
    os.chmod(path, 0o700)


def read_json(path, fallback):
    try:
        if os.path.islink(path):
            return fallback
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else fallback
    except (OSError, ValueError):
        return fallback


def write_json(path, data):
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def empty_state():
    return {"version": STATE_VERSION, "lastAttempt": 0, "lastSuccess": 0, "error": "", "editais": []}


class Store:
    def __init__(self, directory):
        self.dir = directory
        ensure_private_dir(directory)
        self.lock_fd = os.open(os.path.join(directory, "lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)

    def __enter__(self):
        fcntl.flock(self.lock_fd, fcntl.LOCK_EX)
        self.state = read_json(os.path.join(self.dir, "state.json"), None)
        self.first_run = self.state is None
        if self.state is None or self.state.get("version") != STATE_VERSION:
            self.state = empty_state()
        if not isinstance(self.state.get("editais"), list):
            self.state["editais"] = []
        self.seen = read_json(os.path.join(self.dir, "seen.json"), {"urls": {}, "signatures": {}})
        for table in ("urls", "signatures", "it", "dismissed"):
            if not isinstance(self.seen.get(table), dict):
                self.seen[table] = {}
        # Judge kept cards again, so a better classifier fixes old ones too.
        kept = []
        for e in self.state["editais"]:
            positions = [p for p in e.get("itPositions", []) if is_it(p)]
            if not positions:
                self.seen.setdefault("it", {}).pop(e.get("signature"), None)
                continue
            e["otherPositions"] = e.get("otherPositions", 0) + len(e.get("itPositions", [])) - len(positions)
            e["itPositions"] = positions
            kept.append(e)
        self.state["editais"] = kept
        # Concursos judged IT before "it" was kept: their cards say so.
        for e in self.state["editais"]:
            if e.get("signature"):
                self.seen["it"].setdefault(e["signature"], int(time.time()))
        return self

    def save(self):
        write_json(os.path.join(self.dir, "seen.json"), self.seen)
        write_json(os.path.join(self.dir, "state.json"), self.state)

    def __exit__(self, *exc):
        fcntl.flock(self.lock_fd, fcntl.LOCK_UN)
        os.close(self.lock_fd)


# ---------------------------------------------------------------- schedule

def last_slot(now, hour):
    """The most recent daily check time at or before now."""
    t = dt.datetime.fromtimestamp(now)
    slot = t.replace(hour=hour, minute=0, second=0, microsecond=0)
    if slot > t:
        slot -= dt.timedelta(days=1)
    return slot.timestamp()


def is_due(state, now, hour):
    if state.get("lastSuccess", 0) >= last_slot(now, hour):
        return False
    if state.get("error") and now - state.get("lastAttempt", 0) < RETRY_AFTER:
        return False
    return True


def prune(state, seen, listed_urls, listed_sigs, now):
    today = dt.date.fromtimestamp(now).isoformat()
    kept = []
    for e in state["editais"]:
        if e.get("deadline") and e["deadline"] < today:
            continue                                  # sign-up closed
        if not e.get("deadline") and now - e.get("found", now) > SEEN_DAYS * 86400:
            continue                                  # suspended, and for a month
        kept.append(e)
    state["editais"] = kept[:MAX_EDITAIS]
    for key, listed in (("urls", listed_urls), ("signatures", listed_sigs), ("it", listed_sigs), ("dismissed", listed_sigs)):
        table = seen[key]
        for k in list(table):
            if k in listed:
                table[k] = now
            elif now - table[k] > SEEN_DAYS * 86400:
                del table[k]


# ---------------------------------------------------------------- notifications

MONTHS_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

WORDS = {
    "pt": {
        "vac": ("%d vaga", "%d vagas"), "until": "até %s", "reserve": "cadastro reserva",
        "many": "%d novos editais de TI", "national": "Nacional", "suspended": "suspenso",
        "reopened": "Reaberto",
    },
    "en": {
        "vac": ("%d vacancy", "%d vacancies"), "until": "until %s", "reserve": "reserve list",
        "many": "%d new IT editais", "national": "Nationwide", "suspended": "suspended",
        "reopened": "Reopened",
    },
}


def short_day(iso, lang):
    try:
        d = dt.date.fromisoformat(iso)
    except ValueError:
        return ""
    months = MONTHS_PT if lang == "pt" else MONTHS_EN
    return "%d %s" % (d.day, months[d.month - 1])


def notification_for(e, lang):
    w = WORDS[lang]
    place = w["national"] if e["uf"] == "BR" else e["uf"]
    head = clip("%s · %s" % (e["org"].split(" - ")[0], place), 90)
    facts = ([w["reopened"]] if e.get("reopened") else []) + [e["itPositions"][0]]
    if e.get("vacancies"):
        one, many = w["vac"]
        facts.append((one if e["vacancies"] == 1 else many) % e["vacancies"])
    elif e.get("reserve"):
        facts.append(w["reserve"])
    if e.get("deadline"):
        facts.append(w["until"] % short_day(e["deadline"], lang))
    elif e.get("suspended"):
        facts.append(w["suspended"])
    # The body is markup to the notification daemon: escape it.
    body = html.escape(clip(" · ".join(facts), 160), quote=False)
    return head, body


def notify(new, lang):
    if not new:
        return
    send = ["omarchy-notification-send", "--app-name", "Editais TI", "-g", "\U000F0A2D", "-u", "normal"]
    try:
        if len(new) > 3:
            head = WORDS[lang]["many"] % len(new)
            body = html.escape(clip(", ".join(e["org"].split(" - ")[0] for e in new), 160), quote=False)
            subprocess.run(send + [head, body, "--exec", "omarchy-shell", "io.github.rlimapro.editais-ti", "open"],
                           timeout=10, check=False)
            return
        for e in new:
            head, body = notification_for(e, lang)
            subprocess.run(send + [head, body, "--exec", "xdg-open", e["url"]], timeout=10, check=False)
    except (OSError, subprocess.SubprocessError) as err:
        print("editais-ti: notification failed: %s" % err, file=sys.stderr)


# ---------------------------------------------------------------- collect

def judge(entry, fetch_news):
    """The IT positions of a listing entry, or None when it needs a news page we could not read."""
    listed = split_positions(entry["positions"])
    if not is_many(entry["positions"]):
        it = [clean_position(p) for p in listed if is_it(p)]
        return {"positions": it, "others": max(0, len(listed) - len(it)), "published": 0}
    try:
        return parse_news(fetch_news(entry["url"]))
    except (OSError, ValueError, urllib.error.URLError):
        return None


def collect(store, now, fetch_listing, fetch_news, lang, notify_fn, pause=NEWS_PAUSE, min_entries=MIN_LISTING_ENTRIES):
    state, seen = store.state, store.seen
    state["lastAttempt"] = now
    try:
        page = fetch_listing()
    except (OSError, ValueError, urllib.error.URLError) as err:
        state["error"] = "network"
        print("editais-ti: could not read the listing: %s" % err, file=sys.stderr)
        return []
    entries = parse_listing(page)
    if len(entries) < min_entries:
        state["error"] = "parse"
        print("editais-ti: the listing has %d entries; its page may have changed" % len(entries), file=sys.stderr)
        return []

    listed_urls = {e["url"] for e in entries}
    listed_sigs = {signature(e) for e in entries}
    first = store.first_run or (not seen["urls"] and not state["editais"] and not state.get("lastSuccess"))
    new_editais = []
    fetched = 0
    today = dt.date.fromtimestamp(now).isoformat()

    for entry in entries:
        sig = signature(entry)
        if entry["url"] in seen["urls"]:
            continue
        if first:
            seen["urls"][entry["url"]] = now
            seen["signatures"][sig] = now
            continue
        reopening = False
        if sig in seen["signatures"]:
            # A concurso already judged, under a new link: an extension, or a
            # reopening after sign-up closed.
            open_again = entry["deadline"] >= today if entry["deadline"] else False
            card = next((e for e in state["editais"] if e.get("signature") == sig), None)
            if card is not None:
                seen["urls"][entry["url"]] = now
                closed = bool(card.get("deadline")) and card["deadline"] < today
                if entry["deadline"]:
                    card["deadline"] = entry["deadline"]
                if closed and open_again:
                    card.update(unread=True, reopened=True, found=now, url=entry["url"], opens="")
                    new_editais.append(card)
                continue                               # still open: just the new date
            if not (open_again and sig in seen["it"] and sig not in seen["dismissed"]):
                seen["urls"][entry["url"]] = now
                continue                               # not IT, dismissed, or not open
            reopening = True                           # its card left: build it again
        needs_news = is_many(entry["positions"])
        if needs_news and fetched >= MAX_NEWS_PER_RUN:
            continue                                   # judged next run
        if needs_news and fetched and pause:
            time.sleep(pause)
        verdict = judge(entry, fetch_news)
        if needs_news:
            fetched += 1
        if verdict is None:
            continue                                   # try again next run
        seen["urls"][entry["url"]] = now
        seen["signatures"][sig] = now
        if not verdict["positions"]:
            continue
        seen["it"][sig] = now
        published = verdict["published"]
        if not published:
            # The list does not say when; the news page does, and it is one read.
            try:
                if pause:
                    time.sleep(pause)
                published = parse_news(fetch_news(entry["url"]))["published"]
            except (OSError, ValueError, urllib.error.URLError):
                published = 0
        e = {
            "id": edital_id(entry["url"]),
            "signature": sig,
            "org": entry["org"],
            "uf": entry["uf"],
            "itPositions": verdict["positions"],
            "otherPositions": verdict["others"],
            "vacancies": entry["vacancies"],
            "reserve": entry["reserve"],
            "salary": entry["salary"],
            "level": entry["level"],
            "published": published if 0 < published <= now + 3600 else now,
            "found": now,
            "opens": entry["opens"],
            "deadline": entry["deadline"],
            "suspended": entry["suspended"],
            "url": entry["url"],
            "unread": True,
            "reopened": reopening,
        }
        new_editais.append(e)

    known = {e["id"] for e in state["editais"]}
    state["editais"] = [e for e in new_editais if e["id"] not in known] + state["editais"]
    # Reopened cards that were still kept move to the top with the new ones.
    fresh = [e for e in state["editais"] if e.get("unread")]
    state["editais"] = fresh + [e for e in state["editais"] if not e.get("unread")]
    prune(state, seen, listed_urls, listed_sigs, now)
    state["lastSuccess"] = now
    state["error"] = ""
    notify_fn(new_editais, lang)
    return new_editais


# ---------------------------------------------------------------- main

def arg(argv, name, default):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return default


def main(argv):
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    cmd = argv[0]
    with Store(state_dir()) as store:
        if cmd == "collect":
            now = int(time.time())
            hour = max(0, min(23, int(arg(argv, "--hour", "9") or 9)))
            lang = "pt" if str(arg(argv, "--lang", "pt")).startswith("pt") else "en"
            if "--force" not in argv and not store.first_run and not is_due(store.state, now, hour):
                return 0
            notify_fn = (lambda new, lang: None) if "--no-notify" in argv else notify
            new = collect(store, now,
                          lambda: fetch(LISTING_URL, MAX_LISTING_BYTES),
                          lambda url: fetch(url, MAX_NEWS_BYTES),
                          lang, notify_fn)
            store.save()
            print(json.dumps({"new": len(new), "error": store.state["error"]}))
            return 1 if store.state["error"] else 0
        if cmd == "mark-read":
            for e in store.state["editais"]:
                e["unread"] = False
            store.save()
            return 0
        if cmd == "dismiss" and len(argv) > 1:
            for e in store.state["editais"]:
                if e.get("id") == argv[1] and e.get("signature"):
                    store.seen["dismissed"][e["signature"]] = int(time.time())
            store.state["editais"] = [e for e in store.state["editais"] if e.get("id") != argv[1]]
            store.save()
            return 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
