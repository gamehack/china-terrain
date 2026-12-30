"""Loopback-only offline HTTP server for the 90m study (no remote fetches)."""
import argparse,json,math,mimetypes,re,shutil,sys,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,unquote,parse_qs
from pipeline.dem import ROOT
from pipeline.highres import TileCache,layer90,MAXZOOM
from pipeline.serve import resolve_request
TILE=re.compile(r'/terrain/(\d{1,2})/(\d{1,5})/(\d{1,5})\.terrain')
def create_server(dist,provider,port=8125):
    dist=Path(dist)
    class H(BaseHTTPRequestHandler):
        def do_HEAD(self):self.respond(False)
        def do_GET(self):self.respond(True)
        def respond(self,body):
            u=urlsplit(self.path);p=unquote(u.path)
            def send_bytes(b,mime='application/json',encoding=None,cache='no-cache'):
                self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control',cache);self.send_header('X-Content-Type-Options','nosniff')
                if encoding:self.send_header('Content-Encoding',encoding)
                self.end_headers()
                if body:
                    try:self.wfile.write(b)
                    except (BrokenPipeError,ConnectionResetError):pass
            if p=='/terrain/layer.json':send_bytes(json.dumps(layer90()).encode());return
            m=TILE.fullmatch(p)
            if m:
                z,x,y=map(int,m.groups())
                if z>MAXZOOM:self.send_error(404);return
                try:b=provider.get(z,x,y)
                except ValueError:self.send_error(404);return
                except FileNotFoundError:self.send_error(503,'Official source not yet verified');return
                except Exception as e:self.log_error('Terrain generation failed: %s',e);self.send_error(500,'Terrain generation failed');return
                send_bytes(b,'application/vnd.quantized-mesh','gzip','public, max-age=86400');return
            if p=='/api/elevation':
                try:
                    q=parse_qs(u.query,strict_parsing=True);lon=float(q['lon'][0]);lat=float(q['lat'][0]);assert set(q)=={'lon','lat'} and len(q['lon'])==len(q['lat'])==1 and math.isfinite(lon) and math.isfinite(lat)
                except (AssertionError,KeyError,ValueError):self.send_error(400,'Invalid coordinate');return
                try:v=provider.query(lon,lat)
                except FileNotFoundError:self.send_error(503,'Official source not yet verified');return
                except Exception as e:self.log_error('Elevation failure: %s',e);self.send_error(500);return
                send_bytes(json.dumps(v,allow_nan=False).encode());return
            if p.startswith('/terrain/') or p.startswith('/api/') or p.startswith('/elevation/'):self.send_error(404);return
            result=resolve_request(self.path,dist,ROOT/'data')
            if result is None:self.send_error(404);return
            path,encoding,mime=result
            self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Cache-Control','no-cache' if path.suffix=='.html' else 'public, max-age=86400');self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
            if body:
                try:
                    with path.open('rb') as f:shutil.copyfileobj(f,self.wfile)
                except (BrokenPipeError,ConnectionResetError):pass
    return ThreadingHTTPServer(('127.0.0.1',port),H)
class Provider:
    def __init__(self,cache):self.cache=cache
    def get(self,*args):return self.cache.get(*args)
    def query(self,lon,lat):return self.cache.hybrid.query(lon,lat)
def prewarm(cache,maxzoom=7):
    from pipeline.terrain import coverage_ranges
    rr=coverage_ranges(maxzoom);count=0;total=sum((r['endX']-r['startX']+1)*(r['endY']-r['startY']+1) for r in rr[5:]);start=__import__('time').monotonic()
    from pipeline.copernicus import atomic_json
    for z in range(5,maxzoom+1):
        r=rr[z]
        for y in range(r['startY'],r['endY']+1):
            for x in range(r['startX'],r['endX']+1):
                cache.get(z,x,y);count+=1
                if count%20==0:atomic_json(ROOT/'reports/terrain90-warm-progress.json',dict(state='warming',count=count,total=total,seconds=round(__import__('time').monotonic()-start,1),cache_bytes=cache.bytes))
    atomic_json(ROOT/'reports/terrain90-warm-progress.json',dict(state='complete',count=count,total=total,cache_bytes=cache.bytes,seconds=round(__import__('time').monotonic()-start,1)))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8125);p.add_argument('--prewarm',action='store_true');p.add_argument('--warm-level',type=int,default=7);a=p.parse_args()
    manifest=ROOT/'manifests/copernicus-verified.json'
    if not manifest.is_file():raise SystemExit('Complete verified source inventory before serving')
    m=json.loads(manifest.read_text());assert m['count']==2730 and not m['failed']
    cache=TileCache();
    if a.prewarm:prewarm(cache,a.warm_level);sys.exit(0)
    if not (ROOT/'web/dist/index.html').is_file():raise SystemExit('Build web first')
    with create_server(ROOT/'web/dist',Provider(cache),a.port) as server:
        print(f'China Terrain 90m running on http://127.0.0.1:{a.port}/',flush=True);server.serve_forever()
