import json, os, pathlib, subprocess, sys, tempfile, unittest
ORT = pathlib.Path(tempfile.mkdtemp())
os.environ.update(NOTEN_DB=str(ORT / "t.db"), NOTEN_ORDNER=str(ORT / "Noten"), NOTEN_AUFBEREITET=str(ORT / "auf"), NOTEN_SPRACHE="de")
import db, mcp_server as M


class Mcp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = db.verbinden()
        for i, t in ((1, "Mondlied"), (2, "Mondlied (V2)"), (3, "Weg")):
            c.execute("INSERT INTO stueck(id,schluessel,titel,ordner,art,seiten,vektor,status) VALUES(?,?,?,'Pop','pdf',2,0,?)", (i, f"Pop\\{t}.pdf", t, "fehlt" if i == 3 else "gelesen"))
        c.execute("INSERT INTO liedtext(stueck,titel,komponist,abschrift,sprache) VALUES(1,'Mondlied','Über, Jörg','Der Mond geht auf','de')")
        c.execute("INSERT INTO anfang VALUES(1,1,'67 67 69 67 72 71','0','3/4')")
        c.execute("INSERT INTO paar(id,a,b,urteil,grund) VALUES(7,1,2,'duplikat','gleich')")
        c.execute("INSERT INTO lied(id,stueck,seite,zeile,titel) VALUES(5,2,2,0,'Sternlied')")
        c.commit(); c.close()

    def ruf(self, name, **a):
        r = M.antwort(dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=a)))["result"]
        return r["content"][0]["text"] if r["isError"] else r["structuredContent"]

    def test_suche(self):
        for a in (dict(query="mond jörg"), dict(melody="d d e d g fis"), dict(meter="3/4", query="geht auf")):
            self.assertEqual([t["id"] for t in self.ruf("search_sheet_music", **a)["results"]], [1])
        self.assertEqual(self.ruf("search_sheet_music", melody="d d e d g fis", exact_key=True)["results"], [])
        t = self.ruf("search_sheet_music", query="sternlied")["results"][0]
        self.assertEqual((t["songbook"], t["page"]), ("Mondlied (V2)", 2))
        self.assertEqual(len(self.ruf("search_sheet_music", query="mondlied", limit=1)["results"]), 1)

    def test_fehleingaben(self):
        for name, a in (("search_sheet_music", {}), ("search_sheet_music", dict(melody="x y z")), ("search_sheet_music", dict(query=3)), ("search_sheet_music", dict(query="a", limit=0)),
                        ("search_sheet_music", dict(query="a", limit=True)), ("search_sheet_music", dict(foo=1)), ("get_piece", {}), ("get_piece", dict(id=3)), ("get_piece", dict(id=99)),
                        ("list_duplicates", dict(kind="x"))):
            self.assertIsInstance(self.ruf(name, **a), str, (name, a))

    def test_stueck_und_paare(self):
        s = self.ruf("get_piece", id=1)
        self.assertEqual((s["composer"], s["restored"], s["related"]), ("Über, Jörg", "no", [dict(id=2, title="Mondlied (V2)", kind="duplicate")]))
        self.assertEqual(self.ruf("get_piece", id=2)["songs"], [dict(title="Sternlied", page=2)])
        p = self.ruf("list_duplicates")
        self.assertEqual((p["total"], p["pairs"][0]["a"]["id"]), (1, 1))
        self.assertEqual(self.ruf("list_duplicates", kind="version"), dict(total=0, pairs=[]))
        self.assertEqual(self.ruf("get_status")["pieces"], 2)

    def test_nur_lesend(self):
        vorher = (ORT / "t.db").read_bytes()
        for t in M.WERKZEUGE:
            self.ruf(t[0], **(dict(id=1) if t[0] == "get_piece" else dict(query="mond") if t[0].startswith("search") else {}))
        self.assertEqual(vorher, (ORT / "t.db").read_bytes())

    def test_protokoll(self):
        zeilen = [json.dumps(dict(jsonrpc="2.0", id=1, method="initialize", params=dict(protocolVersion="2025-06-18"))), json.dumps(dict(jsonrpc="2.0", method="notifications/initialized")),
                  "kein json", "[]", json.dumps(dict(jsonrpc="2.0", id="b", method="tools/list")), json.dumps(dict(jsonrpc="2.0", id=3, method="gibtsnicht")),
                  json.dumps(dict(jsonrpc="2.0", id=4, method="tools/call", params=dict(name="get_piece", arguments=dict(id=1))))]
        env = {**os.environ, "PYTHONUTF8": "0"}                            # Umlaute auch ohne UTF-8-Schalter
        p = subprocess.run([sys.executable, M.__file__], input=("\n".join(zeilen) + "\n").encode(), capture_output=True, timeout=60, env=env, cwd=ORT)
        a = [json.loads(z) for z in p.stdout.decode("utf-8").splitlines()]
        self.assertEqual([x["id"] for x in a], [1, None, None, "b", 3, 4])
        self.assertEqual(a[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([t["name"] for t in a[3]["result"]["tools"]], list(M.RUF))
        self.assertEqual([x.get("error", {}).get("code") for x in a], [None, -32700, -32600, None, -32601, None])
        self.assertIn("Über", a[5]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
