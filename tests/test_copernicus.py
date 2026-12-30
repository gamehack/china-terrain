import unittest
from pipeline.copernicus import tile_id,parse_tile,select_tiles,validate_native_grid
class CopernicusTests(unittest.TestCase):
 def test_tile_names_and_halo(self):
  self.assertEqual(tile_id(27,86),'Copernicus_DSM_COG_30_N27_00_E086_00_DEM')
  self.assertEqual(parse_tile(tile_id(50,100)),(50,100))
  ids=[tile_id(4,69),tile_id(55,140),tile_id(56,140),tile_id(30,105)]
  self.assertEqual(set(select_tiles(ids)),set(ids)-{ids[2]})
 def test_native_angular_grid(self):
  from affine import Affine
  validate_native_grid(27,86,1200,1200,Affine(1/1200,0,86-1/2400,0,-1/1200,28+1/2400))
  validate_native_grid(50,100,800,1200,Affine(1/800,0,100-1/1600,0,-1/1200,51+1/2400))
  with self.assertRaises(ValueError):validate_native_grid(50,100,1200,1200,Affine(1/1200,0,100,0,-1/1200,51))
