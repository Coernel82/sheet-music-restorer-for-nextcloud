"""Standby waehrend der Notenerkennung ist keine Wartezeit"""
import os,tempfile,unittest,queue
from pathlib import Path
from unittest import mock
ORT=Path(tempfile.mkdtemp());os.environ.update(NOTEN_DB=str(ORT/"t.db"),NOTEN_ORDNER=str(ORT/"Noten"),NOTEN_SPRACHE="de")
import arbeiter
class Uhr:
    def __init__(self):self.t=1000.
    def time(self):return self.t
def lauf(schritte,frist=900):
    """schritte: je Abfrage vergangene Sekunden, danach kommt die Antwort"""
    u=Uhr();S=iter(schritte)
    class Q:
        def get(self,timeout):
            d=next(S,None)
            if d is None:return '{"ok": true}'
            u.t+=d;raise queue.Empty
    o=next(v for v in vars(arbeiter).values() if isinstance(v,type) and hasattr(v,"_antwort"));x=o.__new__(o);x.q=Q();x.aus=lambda:None
    with mock.patch.object(arbeiter,"time",u):return x._antwort(lambda:None,frist)
class T(unittest.TestCase):
    def test_standby(self):self.assertEqual(lauf([1]*20+[18600]+[1]*30),{"ok":True})
    def test_haenger_wird_erkannt(self):
        with self.assertRaises(TimeoutError):lauf([1]*2000)
    def test_haenger_nach_standby(self):
        with self.assertRaises(TimeoutError):lauf([1]*20+[18600]+[1]*2000)
if __name__=="__main__":unittest.main()
