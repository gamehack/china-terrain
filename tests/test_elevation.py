import unittest
import numpy as np
from pipeline.elevation import encode_block,decode_block,cell_at
class ElevationTests(unittest.TestCase):
 def test_cell_center_and_boundaries(self):
  self.assertEqual(cell_at(70,55),(0,0))
  self.assertEqual(cell_at(86.925,27.988),(2031,3241))
  self.assertIsNone(cell_at(140,20))
  self.assertIsNone(cell_at(90,5))
 def test_block_roundtrip(self):
  h=np.array([[-128.,5.2],[8000.,-2000.]],dtype='float32')
  n=np.array([[-66.,-11.],[30.,-8.]],dtype='float32')
  a,b=decode_block(encode_block(h,n));np.testing.assert_array_equal(a,h);np.testing.assert_array_equal(b,n)
 def test_rejects_wrong_shape(self):
  with self.assertRaises(ValueError):encode_block(np.zeros((2,2)),np.zeros((1,2)))
if __name__=='__main__':unittest.main()
