import unittest
from pipeline.dem import expected_grid, validate_grid
class GridTests(unittest.TestCase):
    def setUp(self):
        self.r={'west':70,'south':5,'east':140,'north':55}
        self.info={'size':[8400,6000],'geoTransform':[70,1/120,0,55,0,-1/120],
                   'coordinateSystem':{'wkt':'GEOGCRS["WGS 84",ID["EPSG",4326]]'},'bands':[{'type':'Float32'}]}
    def test_expected_shape(self):
        self.assertEqual(expected_grid(self.r,30),(8400,6000))
    def test_exact_extent(self):
        validate_grid(self.info,self.r,30)
    def test_compound_crs_matches_noaa(self):
        self.info['coordinateSystem']['wkt']='COMPOUNDCRS["WGS 84 + EGM2008 height",GEOGCRS["WGS 84"],VERTCRS["EGM2008 height"],ID["EPSG",9518]]'
        validate_grid(self.info,self.r,30)
    def test_compound_wrong_vertical_rejected(self):
        self.info['coordinateSystem']['wkt']='COMPOUNDCRS["WGS 84 + EGM96 height",GEOGCRS["WGS 84",ID["EPSG",4326]],VERTCRS["EGM96 height"],ID["EPSG",9707]]'
        with self.assertRaises(ValueError):validate_grid(self.info,self.r,30)
    def test_shifted_grid_rejected(self):
        self.info['geoTransform'][0]=70.5
        with self.assertRaises(ValueError):validate_grid(self.info,self.r,30)
    def test_wrong_size_rejected(self):
        self.info['size']=[8401,6000]
        with self.assertRaises(ValueError):validate_grid(self.info,self.r,30)
    def test_wrong_coordinate_system_rejected(self):
        self.info['coordinateSystem']['wkt']='PROJCRS["wrong"]'
        with self.assertRaises(ValueError):validate_grid(self.info,self.r,30)
    def test_non_grid_aligned_bounds_rejected(self):
        self.r['east']=140.001
        with self.assertRaises(ValueError):expected_grid(self.r,30)
if __name__=='__main__':unittest.main()
