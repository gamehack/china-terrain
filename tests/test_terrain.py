import unittest,io,struct
import numpy as np
from pipeline.terrain import tile_bounds,coverage_ranges,axis_indices,interpolate_window,encode_grid,decode_mesh,atomic
class TerrainTests(unittest.TestCase):
 def test_roots_and_tms(self):
  self.assertEqual(tile_bounds(0,0,0),(-180,-90,0,90))
  self.assertEqual(tile_bounds(0,1,0),(0,-90,180,90))
  self.assertEqual(tile_bounds(1,2,0),(0,-90,90,0))
  with self.assertRaises(ValueError):tile_bounds(0,2,0)
 def test_aoi_parent_ranges(self):
  r=coverage_ranges(9)
  self.assertEqual(r[0],dict(startX=0,endX=1,startY=0,endY=0))
  self.assertEqual(r[4],dict(startX=0,endX=31,startY=0,endY=15))
  self.assertEqual(r[9],dict(startX=711,endX=910,startY=270,endY=412))
  for z in range(1,len(r)):
   child=r[z];parent=r[z-1]
   for a,b in [('startX','endX'),('startY','endY')]:
    self.assertGreaterEqual(child[a]//2,parent[a]);self.assertLessEqual(child[b]//2,parent[b])
 def test_wrap_and_clamp(self):
  a,b,f=axis_indices(np.array([-180.,180.]),-180,120,43200,wrap=True)
  np.testing.assert_equal(a,[43199,43199]);np.testing.assert_equal(b,[0,0]);np.testing.assert_allclose(f,.5)
  a,b,f=axis_indices(np.array([-90.,90.]),-90,120,21600,wrap=False)
  np.testing.assert_equal(a,[0,21599]);np.testing.assert_equal(b,[1,21599]);np.testing.assert_allclose(f,[0,0])
 def test_bilinear_center(self):
  a=np.array([[1.,3.],[5.,7.]])
  self.assertEqual(interpolate_window(a,np.array([0]),np.array([0]),np.array([.5]),np.array([.5]))[0,0],4)
 def test_mesh_roundtrip_and_edges(self):
  h=np.array([[10.,20.,30.],[40.,50.,60.],[70.,80.,90.]])
  mesh=decode_mesh(encode_grid((100,20,101,21),h))
  self.assertEqual(mesh['vertices'],9);self.assertEqual(mesh['triangles'],8)
  self.assertTrue(np.isfinite(mesh['height']).all())
  self.assertEqual([len(x) for x in mesh['edges']], [3]*4)
  self.assertAlmostEqual(float(mesh['height'].min()),10.);self.assertAlmostEqual(float(mesh['height'].max()),90.)
 def test_negative_and_flat(self):
  mesh=decode_mesh(encode_grid((100,20,101,21),np.full((3,3),-123.5)))
  np.testing.assert_allclose(mesh['height'],-123.5)
 def test_adjacent_native_mesh_edges(self):
  a=np.arange(9,dtype=float).reshape(3,3);b=a+2
  m=decode_mesh(encode_grid((100,20,101,21),a));n=decode_mesh(encode_grid((101,20,102,21),b))
  east=m['edges'][2];west=n['edges'][0]
  np.testing.assert_allclose(np.sort(m['height'][east]),np.sort(n['height'][west]),atol=.001)
 def test_horizon_is_scaled_not_ecef(self):
  m=decode_mesh(encode_grid((100.,20.,101.,21.),np.arange(9,dtype=float).reshape(3,3)))
  self.assertLess(np.linalg.norm(m['header'][9:12]),2)
  self.assertGreater(np.linalg.norm(m['header'][9:12]),.99)
 def test_root_poles_and_normals(self):
  m=decode_mesh(encode_grid(tile_bounds(0,1,0),np.zeros((65,65),dtype=float)))
  self.assertEqual(m['vertices'],4225)
  self.assertTrue(np.isfinite(m['header']).all())
  self.assertEqual([len(x) for x in m['edges']],[65]*4)
 def test_atomic_retry_windows_sharing_violation(self):
  import os,tempfile
  from pathlib import Path
  from unittest.mock import patch
  with tempfile.TemporaryDirectory() as tmp:
   dest=Path(tmp)/'progress.json'
   real=os.replace
   calls=0
   def locked_once(src,dst):
    nonlocal calls
    calls+=1
    if calls==1:raise PermissionError('simulated sharing violation')
    return real(src,dst)
   with patch('pipeline.terrain.os.replace',side_effect=locked_once):
    atomic(dest,b'{}')
   self.assertEqual(dest.read_bytes(),b'{}')
   self.assertEqual(calls,2)
if __name__=='__main__':unittest.main()
