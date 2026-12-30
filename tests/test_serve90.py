import json,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
from pipeline.serve90 import create_server
class Fake:
 def query(self,lon,lat):return {'centerLon':lon,'centerLat':lat,'orthometric':12.0,'source':'Copernicus GLO-90'}
 def get(self,z,x,y):
  if z>12:raise ValueError()
  return b'mesh'
class Serve90Tests(unittest.TestCase):
 def test_dynamic_tile_and_exact_query_routes(self):
  with tempfile.TemporaryDirectory() as tmp:
   d=Path(tmp);(d/'index.html').write_text('hello')
   s=create_server(d,Fake(),0);t=threading.Thread(target=s.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{s.server_address[1]}'
   op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
   try:
    with op.open(url+'/terrain/layer.json') as r:self.assertEqual(json.load(r)['maxzoom'],12)
    with op.open(url+'/terrain/12/6000/2500.terrain') as r:self.assertEqual(r.headers['Content-Encoding'],'gzip');self.assertEqual(r.read(),b'mesh')
    with op.open(url+'/api/elevation?lon=100&lat=35') as r:self.assertEqual(json.load(r)['orthometric'],12)
    for path,code in [('/terrain/13/6000/2500.terrain',404),('/api/elevation?lon=nan&lat=35',400),('/%2e%2e/secret',404)]:
     with self.assertRaises(urllib.error.HTTPError) as err:op.open(url+path)
     self.assertEqual(err.exception.code,code)
   finally:s.shutdown();s.server_close();t.join()
