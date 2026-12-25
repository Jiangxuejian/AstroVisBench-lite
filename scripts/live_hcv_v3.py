"""Give the operator's reference Task 219 a narrow, auditable live HCV connection."""
from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import socket
from socketserver import StreamRequestHandler, ThreadingUnixStreamServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

HOST = 'catalogs.mast.stsci.edu'
BASE = '/api/v0.1/hsc/v3/'
PATHS = {BASE + 'hcvsummary.csv', BASE + 'hcv.csv'}
SOCK = '/live-hcv.sock'
LIMIT = 1024 * 1024


def allowed(path, query):
    """Allow only bounded CSV requests used by the pinned v3 reference."""
    if path not in PATHS or len(query) > 1024:
        return False
    try:
        parsed = parse_qs(query, strict_parsing=True, keep_blank_values=True, max_num_fields=6)
    except ValueError:
        return False
    if any(len(v) != 1 for v in parsed.values()):
        return False
    p = {k: v[0] for k, v in parsed.items()}
    if path.endswith('hcvsummary.csv'):
        size = p.get('pagesize', '')
        return (set(p) == {'VarQualFlag', 'sort_by', 'pagesize'}
                and bool(re.fullmatch(r'[A-Za-z-]{5}', p['VarQualFlag']))
                and p['sort_by'].lower() in ('mad.desc', 'mad.asc')
                and size.isascii() and size.isdigit() and 1 <= int(size) <= 5)
    return (set(p) == {'MatchID', 'Filter'}
            and bool(re.fullmatch(r'[0-9]{1,20}', p['MatchID']))
            and bool(re.fullmatch(r'[A-Za-z0-9_+/-]{1,48}', p['Filter'])))


def serve(sock, journal, *, host=HOST, validator=allowed, payload_ok=None, limit=LIMIT, timeout=(8, 28)):
    import requests
    if payload_ok is None:
        def payload_ok(path, query, data):
            return data.lower().startswith(b'matchid,filter,')

    class Handler(StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(5)
            request = json.loads(self.rfile.readline(2048))
            path, query = request.get('path', ''), request.get('query', '')
            if not isinstance(path, str) or not isinstance(query, str) or not validator(path, query):
                self.wfile.write(b'{"kind":"request_rejected","status":400}\n')
                return

            def record(attempt, kind, status=None, data=None, **details):
                entry = dict(endpoint='https://'+host+path, attempt=attempt, kind=kind, status=status,
                             **details)
                if data is not None:
                    entry.update(bytes=len(data), sha256=sha256(data).hexdigest())
                with journal.open('a') as log:
                    log.write(json.dumps(entry)+'\n')
                return entry

            def fetch():
                for attempt in (1, 2):
                    try:
                        with requests.Session() as session:
                            session.trust_env = False
                            response = session.get('https://'+host+path+'?'+query,
                                                   timeout=timeout, stream=True, allow_redirects=False)
                            with response:
                                code = response.status_code
                                if code != 200:
                                    kind = ('request_rejected' if code in (400, 422)
                                            else 'upstream_service_failure')
                                    result = record(attempt, kind, code)
                                    if code in (408, 429, 500, 502, 503, 504) and attempt == 1:
                                        continue
                                    return result
                                payload = bytearray()
                                for block in response.iter_content(65536):
                                    payload.extend(block)
                                    if len(payload) > limit:
                                        return record(attempt, 'upstream_service_failure', code,
                                                      reason='response exceeded safety bound')
                                data = bytes(payload)
                                if not payload_ok(path, query, data):
                                    return record(attempt, 'upstream_service_failure', code,
                                                  reason='unexpected upstream payload')
                                result = record(attempt, 'live_ok', code, data)
                                return dict(result, body=b64encode(data).decode('ascii'))
                    except requests.RequestException as exc:
                        result = record(attempt, 'upstream_transport_failure', error=type(exc).__name__)
                        if attempt == 2:
                            return result

            reply = fetch()
            self.wfile.write(json.dumps(reply).encode() + b'\n')

    server = ThreadingUnixStreamServer(str(sock), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    return server


def install(socket_path=SOCK):
    """Kernel hook; no DNS or Internet access is added to the notebook sandbox."""
    if not Path(socket_path).is_socket():
        return
    import requests.adapters
    import requests.models
    import urllib3

    class HCVNetworkUnavailable(OSError):
        pass

    previous = requests.adapters.HTTPAdapter.send

    def send(adapter, request, **kwargs):
        u = urlsplit(request.url)
        if (request.method, u.scheme, u.netloc) != ('GET', 'https', HOST) or u.path not in PATHS:
            return previous(adapter, request, **kwargs)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(100)
            try:
                connection.connect(str(socket_path))
                connection.sendall(json.dumps(dict(path=u.path, query=u.query)).encode() + b'\n')
                with connection.makefile('rb') as stream:
                    reply = json.loads(stream.readline(2 * LIMIT))
            except (OSError, ValueError) as exc:
                raise HCVNetworkUnavailable('HCV live broker unavailable') from exc
        if reply['kind'] in ('upstream_transport_failure', 'upstream_service_failure'):
            raise HCVNetworkUnavailable(f"HCV: {reply['kind']} ({reply.get('status')})")
        result = requests.models.Response()
        result.status_code = reply.get('status', 400)
        result.url, result.request = request.url, request
        result.reason = 'OK' if result.status_code == 200 else 'HCV rejected the query'
        result.encoding = 'utf-8'
        result.headers['Content-Type'] = 'text/csv'
        data = b64decode(reply.get('body', ''), validate=True)
        result.raw = urllib3.HTTPResponse(body=BytesIO(data), preload_content=False)
        return result

    requests.adapters.HTTPAdapter.send = send
