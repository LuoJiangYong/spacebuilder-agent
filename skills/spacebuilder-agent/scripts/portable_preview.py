"""Self-contained loopback reader. The producer embeds the exact member hashes."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser

MEMBERS = {}
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
        '.json': 'application/json', '.css': 'text/css', '.glb': 'model/gltf-binary'}


def verify_tree(root, members):
    files = set()
    dirs = {str(p) for k in members for p in Path(k).parents}
    for path in root.rglob('*'):
        name = path.relative_to(root)
        if path.is_symlink() or path.resolve() != path:
            raise ValueError('预览目录含有链接')
        if path.is_dir() and str(name) in dirs:
            continue
        if not path.is_file() or name.as_posix() not in members:
            raise ValueError('请移出未登记的文件或目录')
        files.add(name.as_posix())
    if files != members.keys():
        raise ValueError('预览缺件，请从可信副本恢复整个目录')


def checked(root, name, members):
    path = root / name
    if path.resolve() != path or path.stat().st_size > 48 * 1024**2:
        raise ValueError('文件路径或大小异常')
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != members[name]:
        raise ValueError('预览文件发生变化，请从可信副本恢复')
    return data


def verify(root, members):
    verify_tree(root, members)
    for name in members:
        checked(root, name, members)


def server(root, members, port=0):
    verify(root, members)

    class Viewer(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            host = '127.0.0.1:' + str(self.server.server_port)
            if (self.headers.get('Host') != host or self.headers.get('Origin', 'http://' + host) != 'http://' + host
                    or self.headers.get('Sec-Fetch-Site') == 'cross-site'):
                return self.send_error(403)
            name = 'index.html' if self.path == '/' else self.path[1:]
            mime = MIME.get(Path(name).suffix)
            if not mime or name not in members:
                return self.send_error(404)
            try:
                verify_tree(root, members)
                data = checked(root, name, members)
            except (OSError, ValueError):
                return self.send_error(409, 'Restore the original preview and reload')
            self.send_response(200)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        do_HEAD = do_GET

        def do_POST(self):
            self.send_error(405)

    return ThreadingHTTPServer(('127.0.0.1', port), Viewer)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()
    here = Path(__file__).resolve()
    try:
        if not MEMBERS:
            raise ValueError('请从已生成的独立预览目录打开')
        with server(here.parent, dict(MEMBERS, **{here.name: hashlib.sha256(here.read_bytes()).hexdigest()}),
                    args.port) as http:
            url = 'http://127.0.0.1:' + str(http.server_port) + '/'
            print(url, flush=True)
            if not args.quiet:
                webbrowser.open(url)
            print('请保留本窗口。按 Ctrl+C 关闭预览。', flush=True)
            http.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
