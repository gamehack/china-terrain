"""Read-only, same-origin development/acceptance server. Loopback only."""
import argparse,mimetypes,re,shutil
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,unquote
from pipeline.dem import ROOT
def resolve_request(url,dist,data):
    path=unquote(urlsplit(url).path)
    if not path.startswith('/') or '\\' in path or '\x00' in path or '..' in path.split('/') or ':' in path:return None
    path=path.lstrip('/') or 'index.html'
    encoding=None
    if path.startswith('terrain/'):
        s=path.removeprefix('terrain/')
        if s!='layer.json' and not re.fullmatch(r'\d+/\d+/\d+\.terrain',s):return None
        base=data/'terrain';mime='application/vnd.quantized-mesh' if s.endswith('.terrain') else 'application/json'
        if s.endswith('.terrain'):encoding='gzip'
    elif path.startswith('elevation/'):
        s=path.removeprefix('elevation/')
        if s!='index.json' and not re.fullmatch(r'\d+/\d+\.bin',s):return None
        base=data/'elevation';mime='application/octet-stream' if s.endswith('.bin') else 'application/json'
        if s.endswith('.bin'):encoding='gzip'
    else:
        base=dist;s=path;mime=mimetypes.guess_type(path)[0] or 'application/octet-stream'
        if path.endswith('.wasm'):mime='application/wasm'
        if path.endswith('.js') or path.endswith('.mjs'):mime='text/javascript'
    target=base/s
    if not target.resolve().is_relative_to(base.resolve()) or not target.is_file():return None
    return target,encoding,mime
def create_server(dist,data,port=8120):
    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):self.respond(False)
        def do_GET(self):self.respond(True)
        def respond(self,body):
            result=resolve_request(self.path,dist,data)
            if result is None:self.send_error(404);return
            path,encoding,mime=result
            self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(path.stat().st_size))
            if encoding:self.send_header('Content-Encoding',encoding)
            self.send_header('Cache-Control','no-cache' if mime=='application/json' or path.suffix=='.html' else 'public, max-age=86400')
            self.send_header('X-Content-Type-Options','nosniff');self.end_headers()
            if body:
                try:
                    with path.open('rb') as f:shutil.copyfileobj(f,self.wfile)
                except (BrokenPipeError,ConnectionResetError):pass
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8120);a=p.parse_args()
    dist=ROOT/'web/dist';data=ROOT/'data'
    if not (dist/'index.html').is_file():raise SystemExit('Build web first')
    if not (data/'terrain/layer.json').is_file():raise SystemExit('Terrain generation not complete')
    with create_server(dist,data,a.port) as server:
        print(f'China Terrain running on http://127.0.0.1:{a.port}/',flush=True)
        server.serve_forever()
