# Editais TI for Omarchy

Tells you when a Brazilian public exam (*concurso*) publishes an edital with IT
positions.

![Editais TI: the list of editais as tickets, and the map of Brazil](preview.png)

<sub>Preview with demo data: Guarulhos and IFSP are real editais; Vale do Sol and
the other lit states are made up.</sub>

Once a day the plugin reads the list of open concursos on
[PCI Concursos](https://www.pciconcursos.com.br/concursos/), keeps the editais that
are new since its last look, and checks whether any of their positions is in IT. Each
one that is gets a notification that opens its news page on PCI, where the edital is
linked.

## The panel

- **A map of Brazil** in the title, with the states that have open IT editais lit.
  Click it for map mode: every lit state carries its count, hovering a state shows
  its editais and vacancies, and clicking it narrows the list to that state.
  Nationwide editais (PCI's *Nacional* section: federal bodies, usually with
  vacancies or exams in several states) get a tag of their own off the coast.
- **An arched caption** with one fact at a time: how many editais are new, how many
  close this week, how many IT vacancies are open, when PCI was last read. Click it
  for the next one.
- **A ticket per edital**: the state's silhouette, the body, the IT position, the
  pay and the vacancies; a perforated stub counts down the days left to sign up on a
  ring that empties as the window runs out, and turns red in the last week. A new
  edital is stamped **NOVO**.
- **Coletar agora** checks PCI at once.

The bar icon shows how many editais you have not seen yet. Left click opens the
panel (closing it marks them seen), right click marks them seen.

## When it checks

Once a day, at 9:00 by default (the hour is a setting, and the daily check can be
turned off). If the computer was off at that hour, it checks as soon as the shell
starts again. After a failed check it waits an hour and tries again.

The first check only records what PCI already lists: you are told about the editais
published from then on.

## How an edital is judged

PCI's list names each concurso's positions, or says *Vários Cargos*; for those, the
plugin opens the news page (at most 40 a day, a little over a second apart) and reads
the positions it lists. Only position names are matched, never the whole page: words
like *dados*, *sistemas* or *desenvolvimento* appear in every edital whatever its area.

A position is IT when its name says so: *Tecnologia da Informação*, TI or TIC,
*Informática*, *Análise / Analista de Sistemas*, *Desenvolvimento de Sistemas*,
*Ciência da Computação*, *Engenharia de Software*, *Ciência de Dados*, *Banco de
Dados*, *Segurança da Informação*, *Cibersegurança*, *Redes de Computadores*,
*Infraestrutura de TI*, *Suporte em TI*, *Programador*, *Desenvolvedor*,
*Processamento de Dados*, *DevOps*, and similar. Teaching posts (*Professor*,
*Instrutor*, *Monitor*… of any subject) and exam subjects (*Noções de Informática*)
are not. Kept tickets are judged again whenever the plugin runs, so a better rule
fixes old ones too.

PCI gives one pay per edital, the highest of all its positions: when the edital has
other positions too, the ticket shows it as a ceiling (*até R$ …*).

An extended concurso shows up on PCI under a new link; the plugin recognises it and
moves the deadline on its ticket without notifying again. A concurso that reopens
after its sign-up closed is announced again, stamped **REABERTO**.

## What it keeps

Nothing downloaded is kept: no PDFs, no pages. In
`~/.local/state/omarchy-editais-ti/` (private to you) it keeps:

- `state.json`: the IT editais found, with read marks. A ticket leaves the panel at
  midnight after its last day of sign-up (one without a date, 30 days after it was
  found), or when you dismiss it with ×; a dismissed concurso does not come back,
  even reopened.
- `seen.json`: the links already judged, so nothing is judged twice. A link that
  leaves PCI's list is forgotten 30 days later.

## IPC

```bash
omarchy-shell io.github.rlimapro.editais-ti toggle    # open, close
omarchy-shell io.github.rlimapro.editais-ti map       # open on the map
omarchy-shell io.github.rlimapro.editais-ti refresh   # check PCI now
omarchy-shell io.github.rlimapro.editais-ti unread    # prints the count
```

The collector also runs on its own:

```bash
python3 -I bin/editais.py collect --force   # check now, notify
python3 -I bin/editais.py mark-read
```

## Tests

```bash
python3 -I -m unittest discover -s tests
node tests/model.test.js
```

## Requirements

Python 3 (standard library only), which Omarchy ships.

## Credits

`Arc.js` and `ArcText.qml` come from Omarchy's Elsewhen plugin (MIT). The state
outlines are simplified from [click_that_hood](https://github.com/codeforgermany/click_that_hood)'s
`brazil-states.geojson` (MIT, Code for America), originally CodeGeo's shapefiles of IBGE
data; `tools/simplify_brazil.py` regenerates them.

The plugin is not affiliated with PCI Concursos. It reads the public list the way a
visitor does, once a day.

## License

MIT
