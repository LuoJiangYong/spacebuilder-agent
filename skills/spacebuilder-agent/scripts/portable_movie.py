"""Serve sealed local movies with the same range handling in both readers."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import webbrowser

MEMBERS = {}
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
        '.json': 'application/json', '.css': 'text/css', '.png': 'image/png', '.mp4': 'video/mp4'}


def reply(handler, stream, mime):
    size = stream.seek(0, 2)
    start, end = 0, size-1
    requested = handler.headers.get('Range')
    if requested:
        match = re.fullmatch(r'bytes=([0-9]{1,12})-([0-9]{0,12})', requested)
        if match:
            start = int(match[1])
            end = min(end, int(match[2])) if match[2] else end
        if not match or start > end:
            handler.send_response(416)
            handler.send_header('Content-Range', f'bytes */{size}')
            handler.send_header('Content-Length', '0')
            handler.end_headers()
            return
    left = end-start+1
    handler.send_response(206 if requested else 200)
    handler.send_header('Content-Type', mime)
    handler.send_header('Content-Length', str(left))
    handler.send_header('Accept-Ranges', 'bytes')
    if requested:
        handler.send_header('Content-Range', f'bytes {start}-{end}/{size}')
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('X-Content-Type-Options', 'nosniff')
    handler.send_header('Referrer-Policy', 'no-referrer')
    handler.send_header('Content-Security-Policy', "frame-ancestors 'none'")
    handler.end_headers()
    stream.seek(start)
    while left and handler.command != 'HEAD':
        data = stream.read(min(left, 1 << 20))
        if not data:
            break
        handler.wfile.write(data)
        left -= len(data)


def checked(root, members, name, handler=None):
    path = root / name
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 256 * 1024**2:
        raise ValueError('请从可信副本恢复整个目录')
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != members[name]:
            raise ValueError('文件发生变化，请从可信副本恢复')
        if handler:
            reply(handler, stream, MIME[path.suffix])


def inventory(root, members):
    if {p.name for p in root.iterdir()} != members.keys():
        raise ValueError('请核对缺件或额外文件')


def server(root, members, port=0):
    inventory(root, members)
    for name in members:
        checked(root, members, name)

    class Viewer(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            host = '127.0.0.1:' + str(self.server.server_port)
            if (self.headers.get('Host') != host or self.headers.get('Origin', 'http://' + host) != 'http://' + host
                    or self.headers.get('Sec-Fetch-Site') == 'cross-site'):
                return self.send_error(403)
            name = 'index.html' if self.path == '/' else self.path[1:]
            if name not in members or Path(name).suffix not in MIME:
                return self.send_error(404)
            try:
                inventory(root, members)
                checked(root, members, name, self)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True
            except (OSError, ValueError):
                self.send_error(409, 'Restore the original movie package and reload')

        do_HEAD = do_GET

        def do_POST(self):
            self.send_error(405)

    return ThreadingHTTPServer(('127.0.0.1', port), Viewer)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args()
    here = Path(__file__).resolve()
    try:
        if not MEMBERS:
            raise ValueError('请打开打包后的漫游目录')
        with server(here.parent, dict(MEMBERS, **{here.name: hashlib.sha256(here.read_bytes()).hexdigest()})) as http:
            url = 'http://127.0.0.1:' + str(http.server_port) + '/'
            print(url, flush=True)
            if not args.quiet:
                webbrowser.open(url)
            print('请保留本窗口。按 Ctrl+C 关闭漫游。', flush=True)
            http.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
