import unittest,tempfile,gzip,urllib.request,threading
from pathlib import Path
from pipeline.serve import resolve_request,create_server
class ServeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  root=Path(self.tmp.name);self.dist=root/'dist';self.data=root/'data'
  self.dist.mkdir();(self.dist/'index.html').write_text('OK')
  p=self.data/'terrain'/'0'/'1';p.mkdir(parents=True);(p/'0.terrain').write_bytes(gzip.compress(b'mesh'))
  (self.data/'terrain'/'layer.json').write_text('{}')
  (self.data/'terrain'/'build-signature.json').write_text('private')
  q=self.data/'elevation'/'0';q.mkdir(parents=True);(q/'1.bin').write_bytes(gzip.compress(b'height'))
 def tearDown(self):self.tmp.cleanup()
 def test_root_and_allowed_files(self):
  self.assertEqual(resolve_request('/',self.dist,self.data)[0],self.dist/'index.html')
  self.assertEqual(resolve_request('/terrain/0/1/0.terrain?extensions=octvertexnormals',self.dist,self.data)[1],'gzip')
  self.assertEqual(resolve_request('/elevation/0/1.bin',self.dist,self.data)[1],'gzip')
  self.assertIsNone(resolve_request('/terrain/build-signature.json',self.dist,self.data))
  self.assertIsNone(resolve_request('/terrain/0/1/0.terrain.partial',self.dist,self.data))
 def test_prevents_read_outside_roots(self):
  self.assertIsNone(resolve_request('/%2e%2e/data/terrain/build-signature.json',self.dist,self.data))
  self.assertIsNone(resolve_request('/data/terrain/build-signature.json',self.dist,self.data))
 def test_real_gzip_http(self):
  s=create_server(self.dist,self.data,port=0);thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start()
  try:
   with urllib.request.urlopen(f'http://127.0.0.1:{s.server_port}/terrain/0/1/0.terrain') as r:
    self.assertEqual(r.status,200);self.assertEqual(r.headers['Content-Encoding'],'gzip');self.assertEqual(gzip.decompress(r.read()),b'mesh')
  finally:s.shutdown();s.server_close();thread.join()
if __name__=='__main__':unittest.main()
