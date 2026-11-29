import unittest
from lunar_conjunctions import windows, minimum
class Geometry(unittest.TestCase):
    def test_window(self):
        def sample(t): return (abs(t-1000)/100,20,20,-12)
        a,b=windows(sample,0,2000)[0]
        self.assertAlmostEqual(a,500,delta=1)
        self.assertAlmostEqual(b,1500,delta=1)
        t,s=minimum(sample,a,b)
        self.assertAlmostEqual(t,1000,delta=1)
        self.assertLess(s,.01)
    def test_darkness(self):
        self.assertEqual(windows(lambda t:(1,20,20,0),0,2000),[])
    def test_endpoint(self):
        self.assertEqual(minimum(lambda t:(t,20,20,-12),0,100),(0,0))
if __name__=='__main__': unittest.main()
