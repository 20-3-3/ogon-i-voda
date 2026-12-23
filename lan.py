"""Serve the games and their room relay on a trusted LAN."""
import argparse
import ipaddress
from pathlib import Path

from aiohttp import web, WSMsgType

ROOT = Path(__file__).resolve().parent
GAMES = ('artilleriya', 'morskoy-boy', 'risuy', 'zabeg')
PUBLIC = {'index.html', 'manifest.webmanifest', 'games/index.html', 'games/manifest.webmanifest'}
for game in GAMES:
    PUBLIC.update(f'games/{game}/{file}' for file in ('index.html', 'manifest.webmanifest'))
for folder in ('games/icons', 'games/shared'):
    PUBLIC.update(file.relative_to(ROOT).as_posix() for file in (ROOT / folder).rglob('*')
                  if file.suffix in {'.js', '.css', '.woff', '.png'} and file.is_file())


async def asset(request):
    name = request.path[1:]
    if not name:
        name = 'index.html'
    if name.endswith('/'):
        name += 'index.html'
    if name not in PUBLIC:
        raise web.HTTPNotFound()
    path = ROOT / name
    if name == 'games/index.html':
        html = path.read_text(encoding='utf8').replace('<head>', '<head><meta name="local-room" content="lan">', 1)
        html = html.replace('data-g="check"', 'style="display:none" data-g="check"')
        return web.Response(text=html, content_type='text/html', headers={'Cache-Control': 'no-store'})
    return web.FileResponse(path)


def make_app():
    app = web.Application()
    rooms = {}

    async def relay(request):
        if request.headers.get('Origin') != 'http://' + request.host:
            raise web.HTTPForbidden()
        code, role = request.match_info['code'], request.match_info['role']
        ws = web.WebSocketResponse(heartbeat=10, max_msg_size=512 * 1024)
        await ws.prepare(request)
        peers = rooms.setdefault(code, {})
        if role == 'host' and 'host' in peers:
            await ws.close(code=4001, message=b'Room in use')
            return ws
        key = 'host' if role == 'host' else ws
        peers[key] = ws
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    break
                for dest, peer in list(peers.items()):
                    if (dest == 'host') == (role == 'host') or peer.closed:
                        continue
                    try:
                        await peer.send_str(msg.data)
                    except ConnectionError:
                        continue
        finally:
            del peers[key]
            if not peers:
                del rooms[code]
        return ws

    app.router.add_get(r'/room/{code:[0-9]{4}}/{role:host|guest}', relay)
    app.router.add_get('/{path:.*}', asset)
    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('address', type=ipaddress.IPv4Address, help='LAN IPv4 address of this computer')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    if not args.address.is_private or args.address.is_unspecified:
        parser.error('Use the private address of the Wi-Fi interface.')
    web.run_app(make_app(), host=str(args.address), port=args.port)
