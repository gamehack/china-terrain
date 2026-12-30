import unittest
import numpy as np
from pipeline.highres import NativeSampler,source_row
from pipeline.copernicus import width_for_lat
class HighresTests(unittest.TestCase):
 def infinite_tile(self,lat,lon):
  w=width_for_lat(lat);x=lon+np.arange(w)/w;y=lat+1-np.arange(1200)/1200
  return (100*x[None,:]+40*y[:,None]-10000).astype('float32')
 def test_pixel_point_row_ownership(self):
  self.assertEqual(source_row(50*1200),(49,0));self.assertEqual(source_row(50*1200+1),(50,1199))
 def test_bilinear_on_both_sides_of_degree_and_50N(self):
  s=NativeSampler(self.infinite_tile,lambda x,y:np.zeros((len(y),len(x))))
  x=np.array([100.9997,101.,101.0003]);y=np.array([49.9997,50.,50.0003]);expected=100*x[None,:]+40*y[:,None]-10000
  np.testing.assert_allclose(s.grid(x,y),expected,atol=0.001)
 def test_nearest_point_and_missing_sea(self):
  s=NativeSampler(lambda lat,lon:self.infinite_tile(lat,lon) if lon==101 else None,lambda x,y:np.full((len(y),len(x)),-12.))
  q=s.point(101.55555,50.2222)
  self.assertEqual(q['source'],'Copernicus GLO-90');self.assertEqual(q['spacing_lon_arcsec'],4.5)
  self.assertAlmostEqual(q['orthometric'],100*q['centerLon']+40*q['centerLat']-10000,places=3)
  self.assertIsNone(s.point(100.5,50.5))
 def test_tile_edge_and_parent_samples_identical(self):
  from pipeline.terrain import coordinates,tile_bounds
  s=NativeSampler(self.infinite_tile,lambda x,y:np.zeros((len(y),len(x))))
  x,y=coordinates((100.5,49.5,101.,50.),65);X,Y=coordinates((101.,49.5,101.5,50.),65)
  np.testing.assert_array_equal(s.grid(x,y)[:,-1],s.grid(X,Y)[:,0])
  xx,yy=coordinates((100.5,49.5,100.75,49.75),65)
  np.testing.assert_array_equal(s.grid(x,y)[:33,:33],s.grid(xx,yy)[::2,::2])

def test_coarse_inside_aoi_shares_same_samples_as_fine():
    from pipeline.highres import Hybrid
    from pipeline.terrain import coordinates
    import numpy as np
    class SyntheticEtopo:
        def sample(self,x,y,geoid=False):return np.full((len(y),len(x)),2. if geoid else 10.)
    class Native:
        def grid(self,x,y):return 100+np.asarray(x)[None,:]*2+np.asarray(y)[:,None]*3
    h=Hybrid.__new__(Hybrid);h.eto=SyntheticEtopo();h.native=Native()
    x,y=coordinates((69.,4.,72.,7.),65);original=np.full((65,65),12.)
    coarse=h.blend(original,x,y)
    fine=h.grid((69.,4.,70.5,5.5),65)
    np.testing.assert_array_equal(coarse[:33,:33],fine[::2,::2])
    assert coarse[0,0]==12 and coarse[-1,-1]>100

def test_coastal_render_replaces_only_exact_zero_native_surface_and_keeps_raw_query():
    from pipeline.highres import NativeSampler
    def tile(lat,lon):
        if lon!=122:return None
        a=np.zeros((1200,1200),np.float32);a[:,0]=-120
        return a
    def fallback(x,y):return np.full((len(y),len(x)),-80.)
    s=NativeSampler(tile,fallback,coastal_bathymetry=True)
    xs=np.array([122.,122.5,122.9999,123.,123.001]);ys=np.array([31.3])
    np.testing.assert_allclose(s.grid(xs,ys)[0],[-120,-80,-80,-80,-80],atol=1e-8)
    assert s.point(122.5,31.3)['orthometric']==0
    assert s.point(122.,31.3)['orthometric']==-120
