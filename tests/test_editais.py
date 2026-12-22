"""Tests for bin/editais.py. Run: python3 -I -m unittest discover -s tests"""

import importlib.util
import json
import os
import pathlib
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("editais", HERE.parent / "bin" / "editais.py")
ed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ed)

FIXTURES = HERE / "fixtures"


def listing(*entries):
    """A listing page in PCI's markup: (section, kind, url, org, cd, ce) tuples."""
    out, section = [], None
    for sec, kind, url, org, cd, ce in entries:
        if sec != section:
            out.append('<div id="%s" class="ua"><div class="uf">%s</div></div>' % (sec, sec))
            section = sec
        out.append(
            '<div class="%s" onclick="myClick(event)" data-url="%s" style="cursor:pointer;">'
            '<div class="ca"><a href="%s" title="%s" rel="bookmark">%s</a>'
            '<div class="cb"></div><div class="cc">&nbsp;</div>'
            '<div class="cd">%s</div><div class="ce"><span>%s</span></div>'
            '<div class="clear"></div></div>&nbsp;</div>' % (kind, url, url, org, org, cd, ce)
        )
    return "\n".join(out)


N = "https://www.pciconcursos.com.br/noticias/"


def entry(slug, org, positions, sec="SP", kind="na", vac="10 vagas até R$ 5.128,10", ce="20/01/2027"):
    return (sec, kind, N + slug, org, "%s<br><span>%s<br><span>Superior</span></span>" % (vac, positions), ce)


class Classifier(unittest.TestCase):
    # Positions from the user's own editais (BACEN, BNDES, DATAPREV, SERPRO,
    # UFC, TJ-CE, ANPD) and from PCI's list.
    IT = [
        "Analista de Tecnologia da Informação",
        "Analista – Área: Tecnologia da Informação",
        "Analista de Sistemas - Cibersegurança",
        "Análise de Sistemas - Desenvolvimento",
        "Analista de Sistemas e Software",
        "Técnico de Tecnologia da Informação",
        "Analista Judiciário - Apoio Especializado - Tecnologia da Informação",
        "Analista de TI",
        "Especialista - Ciência de Dados",
        "Analista de Negócio de TI",
        "Engenheiro de Software",
        "Desenvolvedor Full Stack",
        "Programador",
        "Técnico em Informática",
        "Analista em Tecnologia da Informação e Comunicação",
        "Suporte em Sistemas e Redes de Computadores",
        "Segurança da Informação",
        "Administrador de Banco de Dados",
        "Analista de Infraestrutura de TI",
        "Gestor em Políticas Públicas e Gestão Educacional Tecnologia da Informação/Banco de Dados",
    ]
    NOT_IT = [
        "Técnico de Desenvolvimento Infantil",
        "Agente de Desenvolvimento Infantil",
        "Instrutor de Informática",
        "Professor de Informática",
        "Professor de Educação Básica Informática",
        "Professor de Tecnologia da Informação",
        "Instrutor de Cursos Livres de Informática",
        "Monitor de Informática Educativa",
        "Analista Organizacional",
        "Assistente Administrativo",
        "Engenheiro de Segurança do Trabalho",
        "Técnico de Laboratório",
        "Professor de Educação Física",
        "Técnico em Enfermagem",
        "Agente Comunitário de Saúde",
        "Motorista",
        "Auditor-Fiscal da Receita Federal do Brasil",
        "Noções de Informática",
        "Conhecimentos básicos de informática",
    ]

    def test_it_positions(self):
        for p in self.IT:
            self.assertTrue(ed.is_it(p), p)

    def test_other_positions(self):
        for p in self.NOT_IT:
            self.assertFalse(ed.is_it(p), p)

    def test_many(self):
        self.assertTrue(ed.is_many("Vários Cargos"))
        self.assertTrue(ed.is_many(""))
        self.assertFalse(ed.is_many("Motorista"))

    def test_split_keeps_and(self):
        self.assertEqual(ed.split_positions("Técnico de Laboratório, Analista de Sistemas e Software"),
                         ["Técnico de Laboratório", "Analista de Sistemas e Software"])


class Listing(unittest.TestCase):
    def test_sections_fields_and_formats(self):
        page = listing(
            entry("a", "Prefeitura de Guarulhos", "Analista de Tecnologia da Informação"),
            entry("b", "RFB - Receita Federal", "Auditor-Fiscal", sec="NACIONAL", ce="25/01 a<br>24/02/2027"),
            entry("c", "Prefeitura X", "Vários Cargos", sec="CE", vac="Cadastro reserva", ce="Suspenso"),
            entry("d", "Prefeitura Y", "Motorista", sec="CE", kind="ea", vac="Vagas até R$ 50,00 por hora-aula",
                  ce="Prorrogado até<br>10/01/2027"),
        )
        es = ed.parse_listing(page)
        self.assertEqual([e["uf"] for e in es], ["SP", "BR", "CE", "CE"])
        a, b, c, d = es
        self.assertEqual((a["vacancies"], a["salary"], a["deadline"], a["opens"]), (10, "R$ 5.128,10", "2027-01-20", ""))
        self.assertEqual((b["deadline"], b["opens"]), ("2027-02-24", "2027-01-25"))
        self.assertTrue(c["suspended"] and c["reserve"] and c["deadline"] == "")
        self.assertEqual((d["deadline"], d["opens"], d["update"]), ("2027-01-10", "", True))
        self.assertEqual(d["salary"], "R$ 50,00 por hora-aula")

    def test_opens_across_new_year(self):
        self.assertEqual(ed.parse_deadline("<span>28/12 a<br>15/01/2027</span>")[:2], ("2027-01-15", "2026-12-28"))
        self.assertEqual(ed.parse_deadline("<span>05 a<br>20/01/2027</span>")[:2], ("2027-01-20", "2027-01-05"))

    def test_foreign_urls_are_dropped(self):
        page = listing(("SP", "na", "https://example.invalid/x", "Org", "1 vaga<br><span>Programador</span>", "01/01/2027"))
        self.assertEqual(ed.parse_listing(page), [])

    def test_real_listing(self):
        page = (FIXTURES / "listing.html").read_text(encoding="utf-8")
        es = ed.parse_listing(page)
        self.assertGreater(len(es), 40)
        it = [e["org"] for e in es if not ed.is_many(e["positions"])
              and any(ed.is_it(p) for p in ed.split_positions(e["positions"]))]
        self.assertIn("Prefeitura de Guarulhos", it)


class News(unittest.TestCase):
    def test_list_items(self):
        page = ('<script>{"datePublished":"2026-12-18T08:48:54-03:00"}</script>'
                '<div itemprop="articleBody"><p>Cargos:</p><ul><li>Motorista (2 vagas)</li>'
                '<li>Técnico em Tecnologia da Informação (1 vaga)</li><li>Instrutor de Informática (1 vaga)</li>'
                '<li>Técnico de Desenvolvimento Infantil</li></ul></div>')
        v = ed.parse_news(page)
        self.assertEqual(v["positions"], ["Técnico em Tecnologia da Informação"])
        self.assertEqual(v["others"], 3)
        self.assertGreater(v["published"], 0)

    def test_running_text(self):
        page = ('<div itemprop="articleBody"><p>Há vagas para Analista de Tecnologia da Informação e '
                'Assistente Administrativo. A prova cobra noções de informática.</p></div>')
        self.assertEqual(ed.parse_news(page)["positions"], ["Analista de Tecnologia da Informação"])

    def test_real_pages(self):
        for f in sorted((FIXTURES / "news").glob("*.html")):
            expected = json.loads((f.with_suffix(".json")).read_text(encoding="utf-8"))
            self.assertEqual(ed.parse_news(f.read_text(encoding="utf-8"))["positions"], expected, f.name)


class Notifications(unittest.TestCase):
    def edital(self, **kw):
        e = {"org": "IFSP - Instituto Federal", "uf": "SP", "itPositions": ["Analista de TI"],
             "vacancies": 6, "reserve": False, "deadline": "2027-01-04", "suspended": False}
        e.update(kw)
        return e

    def test_text(self):
        head, body = ed.notification_for(self.edital(), "pt")
        self.assertEqual(head, "IFSP · SP")
        self.assertEqual(body, "Analista de TI · 6 vagas · até 4 jan")
        self.assertEqual(ed.notification_for(self.edital(uf="BR"), "en")[0], "IFSP · Nationwide")

    def test_markup_is_escaped(self):
        _, body = ed.notification_for(self.edital(itPositions=['<img src="https://example.invalid/t"> & <b>x</b>']), "pt")
        self.assertNotIn("<", body)
        self.assertIn("&lt;img", body)
        self.assertIn("&amp;", body)


class Schedule(unittest.TestCase):
    def at(self, y, m, d, h, mi=0):
        return time.mktime((y, m, d, h, mi, 0, 0, 0, -1))

    def test_due(self):
        nine_yesterday = self.at(2026, 12, 21, 9, 5)
        self.assertTrue(ed.is_due({"lastSuccess": nine_yesterday}, self.at(2026, 12, 22, 9, 1), 9))
        self.assertFalse(ed.is_due({"lastSuccess": nine_yesterday}, self.at(2026, 12, 22, 8, 59), 9))
        # Off all of yesterday, on at 7: yesterday's slot was missed, run now.
        self.assertTrue(ed.is_due({"lastSuccess": self.at(2026, 12, 20, 9)}, self.at(2026, 12, 22, 7), 9))
        self.assertFalse(ed.is_due({"lastSuccess": self.at(2026, 12, 22, 9, 30)}, self.at(2026, 12, 22, 23), 9))

    def test_retry_waits_an_hour(self):
        s = {"lastSuccess": 0, "error": "network", "lastAttempt": self.at(2026, 12, 22, 9)}
        self.assertFalse(ed.is_due(s, self.at(2026, 12, 22, 9, 30), 9))
        self.assertTrue(ed.is_due(s, self.at(2026, 12, 22, 10, 1), 9))


class Collect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "state")
        self.sent = []
        self.news = {}
        self.page = ""

    def tearDown(self):
        self.tmp.cleanup()

    def run_collect(self, now, page=None):
        if page is not None:
            self.page = page
        with ed.Store(self.dir) as store:
            new = ed.collect(store, now, lambda: self.page, lambda url: self.news.get(url, ""),
                             "pt", lambda n, lang: self.sent.extend(n), pause=0, min_entries=1)
            store.save()
            return new, dict(store.state)

    def test_first_run_is_a_baseline(self):
        now = int(time.time())
        new, state = self.run_collect(now, listing(entry("a", "Org A", "Analista de TI")))
        self.assertEqual((new, state["editais"], self.sent), ([], [], []))
        self.assertEqual(state["lastSuccess"], now)
        mode = os.stat(os.path.join(self.dir, "state.json")).st_mode & 0o777
        self.assertEqual(mode, 0o600)

    def test_new_it_edital_notifies_once(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        page = listing(entry("a", "Org A", "Motorista"), entry("b", "Org B", "Programador, Motorista"),
                       entry("c", "Org C", "Vários Cargos", sec="CE"), entry("d", "Org D", "Gari"))
        self.news[N + "c"] = '<div itemprop="articleBody"><ul><li>Analista de Sistemas</li><li>Gari</li></ul></div>'
        new, state = self.run_collect(now + 86400, page)
        self.assertEqual([e["org"] for e in new], ["Org B", "Org C"])
        self.assertEqual(new[0]["itPositions"], ["Programador"])
        self.assertEqual(new[0]["otherPositions"], 1)
        self.assertTrue(all(e["unread"] for e in state["editais"]))
        new, _ = self.run_collect(now + 2 * 86400)
        self.assertEqual(new, [])
        self.assertEqual(len(self.sent), 2)

    def test_unreadable_news_is_retried(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        page = listing(entry("a", "Org A", "Motorista"), entry("c", "Org C", "Vários Cargos"))
        def broken(url):
            raise OSError("offline")
        with ed.Store(self.dir) as store:
            ed.collect(store, now + 1, lambda: page, broken, "pt", lambda n, l: None, pause=0, min_entries=1)
            store.save()
        self.news[N + "c"] = '<div itemprop="articleBody"><ul><li>Programador</li></ul></div>'
        new, _ = self.run_collect(now + 2, page)
        self.assertEqual([e["org"] for e in new], ["Org C"])

    def test_extension_updates_quietly(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        self.run_collect(now + 1, listing(entry("a", "Org A", "Motorista"), entry("b", "Org B", "Programador")))
        page = listing(entry("a", "Org A", "Motorista"), entry("b", "Org B", "Programador"),
                       entry("b-prorroga", "Org B", "Programador", kind="ea", ce="Prorrogado até<br>30/01/2027"))
        new, state = self.run_collect(now + 2, page)
        self.assertEqual(new, [])
        self.assertEqual(state["editais"][0]["deadline"], "2027-01-30")
        self.assertEqual(len(self.sent), 1)

    def test_errors(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        with ed.Store(self.dir) as store:
            def down():
                raise OSError("offline")
            ed.collect(store, now + 5, down, lambda u: "", "pt", lambda n, l: None, pause=0, min_entries=1)
            self.assertEqual(store.state["error"], "network")
            self.assertEqual(store.state["lastSuccess"], now)
            ed.collect(store, now + 6, lambda: "<html>new layout</html>", lambda u: "", "pt",
                       lambda n, l: None, pause=0, min_entries=1)
            self.assertEqual(store.state["error"], "parse")

    def today_plus(self, now, days):
        import datetime as dt
        d = dt.date.fromtimestamp(now) + dt.timedelta(days=days)
        return d.strftime("%d/%m/%Y")

    def test_reopened_after_its_card_left(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        self.run_collect(now + 1, listing(entry("a", "Org A", "Motorista"),
                                          entry("b", "Org B", "Programador", ce=self.today_plus(now, 3))))
        # Sign-up closes; the card leaves at the next run.
        later = now + 5 * 86400
        _, state = self.run_collect(later, listing(entry("a", "Org A", "Motorista"),
                                                   entry("b", "Org B", "Programador", ce=self.today_plus(now, 3))))
        self.assertEqual(state["editais"], [])
        page = listing(entry("a", "Org A", "Motorista"),
                       entry("b-reaberto", "Org B", "Programador", kind="ea",
                             ce="Reaberto até<br>" + self.today_plus(later, 10)))
        new, state = self.run_collect(later + 60, page)
        self.assertEqual([e["org"] for e in new], ["Org B"])
        self.assertTrue(new[0]["reopened"] and new[0]["unread"])
        self.assertEqual(new[0]["url"], N + "b-reaberto")
        self.assertIn("Reaberto", ed.notification_for(new[0], "pt")[1])
        self.assertEqual(len(self.sent), 2)

    def test_reopened_before_its_card_left(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        yesterday = self.today_plus(now, -1)
        # Found on a run whose prune comes after; force a closed card in place.
        self.run_collect(now + 1, listing(entry("a", "Org A", "Motorista"), entry("b", "Org B", "Programador")))
        with ed.Store(self.dir) as store:
            store.state["editais"][0]["deadline"] = "%s-%s-%s" % tuple(reversed(yesterday.split("/")))
            store.state["editais"][0]["unread"] = False
            store.save()
        page = listing(entry("a", "Org A", "Motorista"), entry("b", "Org B", "Programador"),
                       entry("b-reaberto", "Org B", "Programador", kind="ea",
                             ce="Reaberto até<br>" + self.today_plus(now, 10)))
        new, state = self.run_collect(now + 2, page)
        self.assertEqual(len(new), 1)
        self.assertTrue(state["editais"][0]["reopened"] and state["editais"][0]["unread"])

    def test_dismissed_stays_away(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        _, state = self.run_collect(now + 1, listing(entry("a", "Org A", "Motorista"), entry("b", "Org B", "Programador")))
        old_home = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = self.tmp.name
        try:
            os.rename(self.dir, os.path.join(self.tmp.name, "omarchy-editais-ti"))
            self.dir = os.path.join(self.tmp.name, "omarchy-editais-ti")
            ed.main(["dismiss", state["editais"][0]["id"]])
        finally:
            if old_home is None:
                del os.environ["XDG_STATE_HOME"]
            else:
                os.environ["XDG_STATE_HOME"] = old_home
        page = listing(entry("a", "Org A", "Motorista"),
                       entry("b-reaberto", "Org B", "Programador", kind="ea",
                             ce="Reaberto até<br>" + self.today_plus(now, 10)))
        new, state = self.run_collect(now + 2, page)
        self.assertEqual((new, state["editais"]), ([], []))

    def test_kept_cards_are_judged_again(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        self.run_collect(now + 1, listing(entry("a", "Org A", "Motorista"),
                                          entry("b", "Org B", "Programador"), entry("c", "Org C", "Programador")))
        with ed.Store(self.dir) as store:
            store.state["editais"][0]["itPositions"] = ["Professor de Educação Básica Informática", "Programador"]
            store.state["editais"][1]["itPositions"] = ["Instrutor de Informática"]
            store.save()
        with ed.Store(self.dir) as store:
            self.assertEqual([e["itPositions"] for e in store.state["editais"]], [["Programador"]])
            self.assertEqual(store.state["editais"][0]["otherPositions"], 1)

    def test_closed_editais_leave(self):
        now = int(time.time())
        self.run_collect(now, listing(entry("a", "Org A", "Motorista")))
        self.run_collect(now, listing(entry("a", "Org A", "Motorista"), entry("b", "Org B", "Programador", ce="01/01/2020")))
        _, state = self.run_collect(now + 1)
        self.assertEqual(state["editais"], [])


if __name__ == "__main__":
    unittest.main()
