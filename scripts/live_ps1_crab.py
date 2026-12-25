"""Narrow live Pan-STARRS connection for Task 264's reference pilot."""
from base64 import b64decode
from email.message import Message
from io import BytesIO
import json
from pathlib import Path
import re
import socket
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.response import addinfourl

from live_hcv_v3 import serve

HOST = 'ps1images.stsci.edu'
LIST = '/cgi-bin/ps1filenames.py'
CUTOUT = '/cgi-bin/fitscut.cgi'
PATHS = {LIST, CUTOUT}
SOCK = '/live-ps1.sock'
LIMIT = 8 * 1024 * 1024
IMAGE_TIMEOUT = (8, 55)
STACK = re.compile(r'/rings\.v3\.skycell/1784/059/rings\.v3\.skycell\.1784\.059\.stk\.[grizy]\.unconv\.fits')
TYPES = {'jpg': 'image/jpeg', 'png': 'image/png', 'fits': 'application/fits'}


def allowed(path, query):
    if path not in PATHS or len(query) > 1600:
        return False
    try:
        parsed = parse_qs(query, strict_parsing=True, keep_blank_values=True, max_num_fields=9)
        if any(len(v) != 1 for v in parsed.values()):
            return False
        p = {k: v[0] for k, v in parsed.items()}
        if not (abs(float(p['ra']) - 83.63321) <= 0.001 and abs(float(p['dec']) - 22.01446) <= 0.001):
            return False
    except (ValueError, KeyError):
        return False

    def size_between(name, lo, hi):
        return bool(re.fullmatch(r'[0-9]{1,4}', p.get(name, ''))) and lo <= int(p[name]) <= hi

    if path == LIST:
        return (p.keys() <= {'ra', 'dec', 'filters', 'size', 'format'}
                and bool(re.fullmatch(r'[grizy]{1,5}', p.get('filters', '')))
                and ('size' not in p or size_between('size', 32, 2400))
                and p.get('format', 'fits') in TYPES)
    colors = set(p) & {'red', 'green', 'blue'}
    fmt = p.get('format')
    return (p.keys() <= {'ra', 'dec', 'size', 'output_size', 'format', 'red', 'green', 'blue'}
            and fmt in TYPES and colors in ({'red'}, {'red', 'green', 'blue'})
            and (fmt != 'fits' or colors == {'red'})
            and all(STACK.fullmatch(p[c]) for c in colors)
            and size_between('size', 32, 512 if fmt == 'fits' else 2400)
            and ('output_size' not in p or size_between('output_size', 32, 2400)))


def payload_ok(path, query, data):
    if path == LIST:
        fields = data.split(b'\n', 1)[0].lower().split()
        return {b'filename', b'filter'} <= set(fields)
    fmt = parse_qs(query)['format'][0]
    return data.startswith({'jpg': b'\xff\xd8\xff', 'png': b'\x89PNG\r\n\x1a\n',
                            'fits': b'SIMPLE  ='}[fmt])


def broker(sock, journal):
    return serve(sock, journal, host=HOST, validator=allowed, payload_ok=payload_ok,
                 limit=LIMIT, timeout=IMAGE_TIMEOUT)


class PS1NetworkUnavailable(OSError):
    pass


def install(socket_path=SOCK):
    if not Path(socket_path).is_socket():
        return
    import requests.adapters
    import requests.models
    import urllib.request
    import urllib3

    old_send = requests.adapters.HTTPAdapter.send
    old_open = urllib.request.OpenerDirector.open

    def routed(u, method):
        return (method, u.scheme, u.netloc) == ('GET', 'https', HOST) and u.path in PATHS

    def response(u):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(145)
            try:
                c.connect(str(socket_path))
                c.sendall(json.dumps(dict(path=u.path, query=u.query)).encode() + b'\n')
                with c.makefile('rb') as stream:
                    reply = json.loads(stream.readline(2 * LIMIT))
            except (OSError, ValueError) as exc:
                raise PS1NetworkUnavailable('PS1 live broker unavailable') from exc
        if reply['kind'] in ('upstream_transport_failure', 'upstream_service_failure'):
            raise PS1NetworkUnavailable(f"PS1: {reply['kind']} ({reply.get('status')})")
        body = b64decode(reply.get('body', ''), validate=True)
        if u.path == LIST:
            mime = 'text/plain'
        else:
            mime = TYPES.get(parse_qs(u.query).get('format', [None])[0], 'application/octet-stream')
        return reply['status'], body, mime

    def send(adapter, request, **kwargs):
        u = urlsplit(request.url)
        if not routed(u, request.method):
            return old_send(adapter, request, **kwargs)
        status, body, mime = response(u)
        result = requests.models.Response()
        result.status_code, result.url, result.request = status, request.url, request
        result.encoding, result.reason = 'utf-8', 'OK' if status == 200 else 'PS1 query rejected'
        result.headers['Content-Type'] = mime
        result.raw = urllib3.HTTPResponse(body=BytesIO(body), preload_content=False)
        return result

    def open_url(opener, fullurl, data=None, timeout=socket._GLOBAL_DEFAULT_TIMEOUT):
        target = fullurl.full_url if isinstance(fullurl, urllib.request.Request) else fullurl
        method = fullurl.get_method() if isinstance(fullurl, urllib.request.Request) else 'GET'
        u = urlsplit(target)
        if data is not None or not routed(u, method):
            return old_open(opener, fullurl, data, timeout)
        status, body, mime = response(u)
        headers = Message()
        headers['Content-Type'] = mime
        headers['Content-Length'] = str(len(body))
        if status >= 400:
            raise HTTPError(target, status, 'PS1 query rejected', headers, BytesIO(body))
        result = addinfourl(BytesIO(body), headers, target, status)
        result.msg = 'OK'
        return result

    requests.adapters.HTTPAdapter.send = send
    urllib.request.OpenerDirector.open = open_url
