"""Die Note in einer Tempoangabe ist kein Buchstabe: python -m unittest test_metronom"""
import unittest,schrift
def zeile(*t):
    x=100;W=[]
    for s in t:b=14*len(s);W.append((s,x,200,b,30,90.,(1,1,1)));x+=b+20
    return W
class Metronom(unittest.TestCase):
    def rest(self,*t):return [w[0] for w in schrift.ohne_notenwert(zeile(*t))]
    def test_note(self):self.assertEqual(self.rest('Moderately','slow','J.','=','63'),['Moderately','slow','='])
    def test_gleich_am_wort(self):self.assertEqual(self.rest('Slowly','d=','69'),['Slowly'])
    def test_gleich_an_zahl(self):self.assertEqual(self.rest('Slowly','J','=69'),['Slowly'])
    def test_beide_seiten(self):self.assertEqual(self.rest('(J','=','J.)'),['='])
    def test_text_bleibt(self):self.assertEqual(self.rest('I','do','it','2','me'),['I','do','it','2','me'])
    def test_silbe_o(self):self.assertEqual(self.rest('mem','-','o','-','ry'),['mem','-','o','-','ry'])
if __name__=='__main__':unittest.main()
