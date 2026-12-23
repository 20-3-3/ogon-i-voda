"""Run with Python Playwright and Chromium. No external services required."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import shutil
import subprocess
import sys
import socket
import time

from playwright.sync_api import sync_playwright


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def __init__(self, *args):
        super().__init__(*args, directory=str(Path(__file__).resolve().parents[1]))


def read_qr(page, role):
    page.wait_for_function("role => document.querySelector('[data-r='+role+']').width > 10", arg=role)
    page.add_script_tag(url="shared/vendor/jsQR.js")
    return page.locator(f'[data-r="{role}"]').evaluate("""cv => {
        const {width:w, height:h} = cv;
        return jsQR(cv.getContext('2d').getImageData(0,0,w,h).data,w,h).data;
    }""")


def pair(host, guest, blocked):
    for p in (host, guest):
        p.click('[data-a=go]')
        p.click('[data-r=nearbtn]')
    host.click('[data-r=nhost]')
    if blocked:
        host.wait_for_function("Party._near().err.includes('адрес')")
        assert not host.evaluate("Party._near().offer")
        print("No address warning OK")
        return
    guest.fill('[data-r=npaste]', read_qr(host, "qr"))
    guest.click('[data-r=npgo]')
    host.fill('[data-r=hpaste]', read_qr(guest, "nqr"))
    host.click('[data-r=hpgo]')
    for p in (host, guest):
        p.wait_for_function("Party.players.length === 2 && Party.status().nearby")
        p.click('[data-r=hidebtn]')


def qr_test(browser, simulated=False, blocked=False):
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}/games/'
    errors = []
    context = browser.new_context()
    if simulated:
        context.add_init_script(path=Path(__file__).with_name('rtc-double.js'))
    pages = [context.new_page() for _ in range(2)]
    for p in pages:
        p.set_default_timeout(10000)
        p.on('pageerror', lambda err: print(err) or errors.append(str(err)))
        p.add_init_script("""const send = RTCDataChannel.prototype.send;
            RTCDataChannel.prototype.send = function(data) {
              if (!window.drop) send.call(this, data);
            };""")
        p.goto(url)
        p.wait_for_function("document.querySelector('#offlineStatus').textContent.includes('✓')")
    server.shutdown()
    server.server_close()
    for p in pages:
        p.reload()
        p.wait_for_function("typeof Party !== 'undefined'")
    host, guest = pages
    assert host.evaluate("""async () => {
      localStorage.setItem('party.tok.hub.1234', 'session');
      localStorage.setItem('mb:prog', '{}');
      const data = SaveAll.collect();
      const saved = await SaveAll.unpack(await SaveAll.pack(data));
      return !data.d['party.tok.hub.1234'] && saved.d['mb:prog'] === '{}';
    }""")
    pair(host, guest, blocked)
    if blocked:
        assert not errors, errors
        return
    print("Offline QR pairing OK", "(simulated RTC)" if simulated else "(native RTC)")
    games(pages)
    for p in pages:
        p.evaluate("drop = true")
    host.wait_for_timeout(5000)
    guest.evaluate("frames[0].Duo.set({test:'recovered'})")
    host.evaluate("frames[0].Duo.set({test:'back'})")
    for p in pages:
        p.evaluate("drop = false")
    host.wait_for_function("frames[0].Duo.partner()?.test === 'recovered'")
    guest.wait_for_function("frames[0].Duo.partner()?.test === 'back'")
    print("Recovered after packet loss")
    assert not errors, errors


def games(pages):
    for game in ['ogon-i-voda', 'artilleriya', 'morskoy-boy', 'risuy', 'zabeg']:
        for p in pages:
            p.evaluate("id => __hub.open(id)", game)
            p.wait_for_function("() => frames[0]?.Duo && frames[0].document.readyState === 'complete'")
            p.evaluate("() => { frames[0].Duo.pair(); }")
        for i, p in enumerate(pages):
            p.wait_for_function("frames[0].Duo.linked()")
            p.evaluate("v => frames[0].Duo.set({test:v})", game + str(i))
        for i, p in enumerate(pages):
            p.wait_for_function("v => frames[0].Duo.partner()?.test === v", arg=game + str(1-i))
        print(game, "OK")


def lan_test(browser):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen([sys.executable, str(Path(__file__).resolve().parents[1] / 'lan.py'),
                               '127.0.0.1', '--port', str(port)])
    try:
        pages = []
        for attempt in range(100):
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.1):
                    break
            except OSError:
                time.sleep(.05)
        pages = [browser.new_page() for _ in range(2)]
        errors = []
        for p in pages:
            p.set_default_timeout(10000)
            p.on('pageerror', lambda err: print(err) or errors.append(str(err)))
            p.on('websocket', lambda ws: errors.append(ws.url) if not ws.url.startswith('ws://127.0.0.1:') else None)
            p.add_init_script('''window.sockets = [];
                window.WebSocket = class extends WebSocket {
                    constructor(...args) { super(...args); sockets.push(this); }
                };''')
            p.goto(f'http://127.0.0.1:{port}/games/')
            p.click('[data-a=go]')
        host, guest = pages
        host.click('[data-r=new]')
        host.wait_for_function("Party.status().relays.includes('Wi-Fi:ok')")
        guest.fill('[data-r=in]', host.evaluate("Party.code"))
        guest.click('[data-r=go]')
        for p in pages:
            p.wait_for_function("Party.players.length === 2")
            p.click('[data-r=hidebtn]')
        print('LAN pairing OK')
        games(pages)
        guest.evaluate("sockets[0].close()")
        guest.wait_for_function("sockets.length > 1 && sockets[1].readyState === 1")
        guest.evaluate("frames[0].Duo.set({test:'reconnected'})")
        host.wait_for_function("frames[0].Duo.partner()?.test === 'reconnected'")
        print('LAN reconnection OK')
        third = browser.new_page()
        pages.append(third)
        third.goto(f'http://127.0.0.1:{port}/games/')
        third.click('[data-a=go]')
        third.fill('[data-r=in]', host.evaluate("Party.code"))
        third.click('[data-r=go]')
        third.wait_for_function("Party.players.length === 3")
        third.evaluate("Party.on('msg', (k,d,from) => { if (k==='test') window.got=[d,from] })")
        guest.evaluate("Party.send('test','hello',2)")
        third.wait_for_function("window.got?.[0] === 'hello' && got[1] === 1")
        print('Three-player forwarding OK')
        assert not errors, errors
    finally:
        for p in pages:
            p.close()
        server.terminate()
        server.wait()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'),
                                      args=['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'])
        lan_test(browser)
        qr_test(browser, simulated=True)
        qr_test(browser, blocked='--expect-blocked-udp' in sys.argv)
