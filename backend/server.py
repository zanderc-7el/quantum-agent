"""Loopback HTTP API, durable SSE snapshots, and the original frontend build."""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import secrets
import signal
import socket
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit

from .common import APIError, ROOT, checked_path, dumps
from .controller import Controller
from .process_text import api_error_payload, configure_api_streams

def configured_agent_port(root, override=None):
    local = checked_path(checked_path(root) / 'config' / 'runtime.local.json', parent=checked_path(root))
    settings = json.loads(local.read_text(encoding='utf-8-sig')) if local.is_file() else {}
    if not isinstance(settings, dict):
        raise ValueError('runtime.local.json must contain an object')
    value = override if override is not None else settings.get('agentPort', 8766)
    if type(value) is not int or value not in (8766, 8767):
        raise ValueError('agentPort must be 8766 or 8767 on 127.0.0.1')
    return value

def html_report(controller, report):
    from .human_reports import html_report as render
    return render(controller, report)

class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows SO_REUSEADDR permits a second live controller on the same port.
    # Keep Unix restart behavior, but require exclusive ownership on Windows.
    allow_reuse_address = not hasattr(socket, 'SO_EXCLUSIVEADDRUSE')

    def handle_error(self, request, client_address):
        # A desktop reload can close an idle keep-alive socket between requests.
        import sys
        _, error, trace = sys.exc_info()
        if isinstance(error, (ConnectionResetError, ConnectionAbortedError)):
            while trace and trace.tb_next:
                frame, following = trace.tb_frame, trace.tb_next.tb_frame
                if (frame.f_globals.get('__name__') == 'http.server' and frame.f_code.co_name == 'handle_one_request'
                        and following.f_globals.get('__name__') == 'socket' and following.f_code.co_name == 'readinto'):
                    return
                trace = trace.tb_next
        super().handle_error(request, client_address)

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, address, controller, *, console_root=None):
        self.controller = controller
        self.console_root = console_root
        self.console_runs = None
        self.console_lock = threading.Lock()
        self.session_token = secrets.token_urlsafe(32)
        self.live_series = None
        self.live_series_lock = threading.Lock()
        self.report_exports = None
        self.report_exports_lock = threading.Lock()
        self.science_service = None
        self.science_lock = threading.Lock()
        self.qutip_jobs = None
        self.publication_runs = None
        self.qutip_lock = threading.Lock()
        self.native_preview_service = None
        self.native_preview_lock = threading.Lock()
        super().__init__(address, Handler)
        self.allowed_hosts = {f'127.0.0.1:{self.server_address[1]}', f'localhost:{self.server_address[1]}'}

class Handler(BaseHTTPRequestHandler):
    server_version = 'QcalLocal/1'
    protocol_version = 'HTTP/1.1'
    maximum_body_bytes = 1024 * 1024
    body_read_timeout = 2.0

    @property
    def controller(self):
        return self.server.controller

    def _report_exports(self):
        with self.server.report_exports_lock:
            if self.server.report_exports is None:
                self.server.report_exports = self.controller.report_exports
            return self.server.report_exports

    def _science(self):
        with self.server.science_lock:
            if self.server.science_service is None:
                from .science_service import ScienceService
                self.server.science_service = ScienceService(self.controller)
            return self.server.science_service

    def _qutip(self):
        with self.server.qutip_lock:
            if self.server.qutip_jobs is None:
                from .qutip_jobs import QutipJobs
                self.server.qutip_jobs = QutipJobs(self.controller.root,
                    readout_loader=lambda record_id: self._science().get('/records/' + record_id, {}))
            return self.server.qutip_jobs

    def _publication_runs(self):
        with self.server.qutip_lock:
            if self.server.publication_runs is None:
                from .qutip_publication_runs import PublicationRuns
                self.server.publication_runs = PublicationRuns(self.controller.root)
            return self.server.publication_runs

    def _native_preview(self):
        with self.server.native_preview_lock:
            if self.server.native_preview_service is None:
                from .native_preview import NativePreviewService
                self.server.native_preview_service = NativePreviewService(self.controller)
            return self.server.native_preview_service

    def _console_runs(self):
        with self.server.console_lock:
            if self.server.console_runs is None:
                from .console_runs import ConsoleRuns
                self.server.console_runs = ConsoleRuns(self.server.console_root or self.controller.root)
            return self.server.console_runs

    def _console_journeys(self):
        from .console_journey import SingleQubitReplays
        return SingleQubitReplays(self._console_runs())
    def _static(self, root, path, entry):
        static_root = root / 'frontend' / 'dist'
        static = checked_path(static_root / (path.lstrip('/') or entry), parent=static_root)
        if not static.is_file() and '.' not in Path(path).name:
            static = static_root / entry
        if not static.is_file():
            raise APIError('NOT_FOUND', '前端尚未构建或文件不存在', 404)
        mime = {'.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html'}.get(static.suffix, mimetypes.guess_type(static.name)[0] or 'application/octet-stream')
        return self._send(static.read_bytes(), content_type=mime + ('; charset=utf-8' if mime.startswith('text/') else ''))

    def log_message(self, fmt, *args):
        # Never print bodies, model prompts, credentials or the local session token.
        sys.stderr.write('%s %s\n' % (self.log_date_time_string(), fmt % args))

    def _host(self):
        if self.headers.get('Host') not in self.server.allowed_hosts:
            raise APIError('INVALID_HOST', '仅允许本机地址访问', 403)

    def _auth(self):
        self._host()
        origin = self.headers.get('Origin')
        if origin and origin not in {f'http://{host}' for host in self.server.allowed_hosts} | {'http://127.0.0.1:5173', 'http://localhost:5173'}:
            raise APIError('CROSS_ORIGIN', '拒绝跨来源写操作', 403)
        if self.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise APIError('CROSS_ORIGIN', '拒绝跨站写操作', 403)
        if not secrets.compare_digest(self.headers.get('X-Qcal-Token', ''), self.server.session_token):
            raise APIError('INVALID_SESSION', '本地会话已变更，请刷新页面', 401)

    def _body_length(self, allow_empty=False):
        """Only unambiguous, bounded request framing can remain on keep-alive."""
        def reject(code, message, status=400):
            self.close_connection = True
            raise APIError(code, message, status)
        if self.headers.get_all('Transfer-Encoding'):
            reject('UNSUPPORTED_TRANSFER_ENCODING', '不支持分块或其它传输编码')
        expect = self.headers.get('Expect')
        if expect is not None and expect.lower() != '100-continue':
            reject('UNSUPPORTED_EXPECTATION', '不支持该请求 Expect 设置', 417)
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) > 1:
            reject('INVALID_BODY', '请求长度不明确')
        raw = lengths[0].strip() if lengths else '0'
        if not re.fullmatch(r'[0-9]+', raw):
            reject('INVALID_BODY', '请求长度无效')
        canonical = raw.lstrip('0') or '0'
        import_request = self.command == 'POST' and urlsplit(self.path).path == '/api/chip-imports'
        maximum = 96 * 1024 * 1024 if import_request else self.maximum_body_bytes
        if len(canonical) > len(str(maximum)) or int(canonical) > maximum:
            reject('INVALID_BODY', '请求正文最多为 1048576 字节', 413)
        length = int(canonical)
        if not allow_empty and length == 0:
            reject('INVALID_BODY', '请求正文必须为 1–1048576 字节', 413)
        return length

    def _read_body_bytes(self, *, retain=True, allow_empty=False):
        length = self._body_length(allow_empty=allow_empty)
        remaining, chunks = length, []
        deadline = time.monotonic() + (15.0 if self.command == 'POST' and urlsplit(self.path).path == '/api/chip-imports' else self.body_read_timeout)
        previous_timeout = self.connection.gettimeout()
        try:
            while remaining:
                timeout = deadline - time.monotonic()
                if timeout <= 0:
                    raise TimeoutError()
                self.connection.settimeout(timeout)
                # read1 makes at most one raw read. A per-read timeout alone
                # would otherwise allow a slow sender to reset the wait forever.
                chunk = self.rfile.read1(min(remaining, 64 * 1024))
                if not chunk:
                    self.close_connection = True
                    raise APIError('INCOMPLETE_BODY', '请求正文未完整接收')
                remaining -= len(chunk)
                if retain:
                    chunks.append(chunk)
        except TimeoutError:
            self.close_connection = True
            raise APIError('REQUEST_BODY_TIMEOUT', '请求正文接收超时', 408) from None
        except OSError:
            self.close_connection = True
            raise
        finally:
            try:
                self.connection.settimeout(previous_timeout)
            except OSError:
                pass
        return b''.join(chunks)

    def handle_expect_100(self):
        # BaseHTTPRequestHandler calls this before _write(). Do not wait for a
        # body whose sender is waiting for our 100-continue acknowledgement.
        try:
            self._auth()
            self._body_length()
        except APIError as exc:
            self.close_connection = True
            self._error(exc)
            return False
        self.send_response_only(100)
        self.end_headers()
        return True

    def _body(self):
        raw = self._read_body_bytes()
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise APIError('INVALID_JSON', '请求不是有效 JSON')
        if not isinstance(body, dict):
            raise APIError('INVALID_BODY', '请求必须为对象')
        return body

    def _send(self, body, status=200, content_type='application/json; charset=utf-8', headers=None):
        if not isinstance(body, bytes):
            body = dumps(body).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'same-origin')
        if self.close_connection:
            self.send_header('Connection', 'close')
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _error(self, exc):
        try:
            if isinstance(exc, APIError):
                self._send({'error': api_error_payload(exc)}, exc.status)
            else:
                self.close_connection = True
                self._send({'error': {'code': 'INTERNAL_ERROR', 'message': str(exc)}}, 500)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True

    def do_GET(self):
        try:
            self._host()
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            query = parse_qs(parsed.query)
            if path == '/api/session':
                return self._send({'token': self.server.session_token, 'actor': {'id': 'local-operator', 'displayName': '现场操作员', 'role': 'leader'}})
            if path == '/api/science/console/catalog':
                from .console_runs import catalog
                return self._send(catalog())
            if path == '/api/science/console/journeys':
                return self._send(self._console_journeys().list())
            journey = re.fullmatch(r'/api/science/console/journeys/(seq-[0-9a-f]{32})', path)
            if journey:
                return self._send(self._console_journeys().get(journey[1]))
            if path == '/api/science/console/runs':
                return self._send(self._console_runs().list())
            console_run = re.fullmatch(r'/api/science/console/runs/(lab-[0-9a-f]{32})(?:/points/([0-9]{1,6}))?', path)
            if console_run:
                runs = self._console_runs()
                if console_run[2] is None:
                    return self._send(runs.get(console_run[1]))
                return self._send(runs.point(console_run[1], int(console_run[2])))
            if self.server.console_root is not None:
                if path.startswith('/api/'):
                    raise APIError('NOT_FOUND', '独立操作台仅提供虚拟实验接口。', 404)
                return self._static(self.server.console_root, path, 'experiment-console.html')
            if path == '/api/health':
                return self._send(self.controller.health())
            if path == '/api/science/leeq/catalog':
                from .leeq_station import catalog
                return self._send(catalog())
            if path == '/api/surface-code/baseline':
                from .surface_code import baseline
                return self._send(baseline(self.controller.root))
            if path == '/api/science/qutip/publications':
                from .qutip_publications import catalog
                return self._send(catalog(self.controller.root))
            latest = re.fullmatch(r'/api/science/qutip/publications/curves/([A-Za-z0-9_.-]+)/calculations/latest', path)
            if latest:
                return self._send({'run': self._publication_runs().latest(latest[1])})
            calculation = re.fullmatch(r'/api/science/qutip/publications/calculations/(qpr-[0-9a-f]{32})', path)
            if calculation:
                return self._send(self._publication_runs().get(calculation[1]))
            publication = re.fullmatch(r'/api/science/qutip/publications/curves/([A-Za-z0-9_.-]+)', path)
            if publication:
                from .qutip_publications import measured_detail
                return self._send(measured_detail(self.controller.root, publication[1]))
            grid = re.fullmatch(r'/api/science/qutip/publications/grids/([A-Za-z0-9_.-]+)', path)
            if grid:
                from .qutip_publications import measured_grid
                return self._send(measured_grid(self.controller.root, grid[1]))
            if path == '/api/science/qutip/sources':
                return self._send(self._qutip().sources())
            if path == '/api/science/qutip/overlays':
                from .qutip_archive_overlays import catalog
                return self._send(catalog(self.controller.root))
            overlay = re.fullmatch(r'/api/science/qutip/overlays/([A-Za-z0-9_.-]+)', path)
            if overlay:
                from .qutip_archive_overlays import detail
                return self._send(detail(self.controller.root, overlay[1]))
            if path == '/api/science/qutip/jobs':
                return self._send(self._qutip().list())
            qutip = re.fullmatch(r'/api/science/qutip/jobs/(qt-[0-9a-f]{32})(/export)?', path)
            if qutip:
                job = self._qutip().get(qutip[1])
                if not qutip[2]:
                    return self._send(job)
                from .qutip_report import export
                payload, mime, ext = export(job, query.get('format', ['html']))
                return self._send(payload, content_type=mime, headers={
                    'Content-Disposition': f'attachment; filename="{job["id"]}.{ext}"',
                    'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'",
                })
            if path.startswith('/api/science/'):
                return self._send(self._science().get(path[len('/api/science'):], query))
            if path == '/api/stability':
                return self._send({'schedules': self.controller.stability.list()})
            if path == '/api/stability/report':
                from .stability_reports import snapshot, render_html
                report = snapshot(self.controller.store.path, query)
                if query.get('format') == ['html']:
                    headers = {'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'"}
                    if query.get('download') == ['1']:
                        headers['Content-Disposition'] = 'attachment; filename="stability-report.html"'
                    return self._send(render_html(report), content_type='text/html; charset=utf-8', headers=headers)
                return self._send(report)
            match = re.fullmatch(r'/api/stability/schedules/([^/]+)', path)
            if match:
                return self._send(self.controller.stability.get(match[1]))
            match = re.fullmatch(r'/api/account/(status|models)', path)
            if match:
                return self._send(self.controller.account(match[1]))
            if path == '/api/catalog':
                if 'executionProfile' in query:
                    if query.get('executionProfile') not in (['science-v3'],['science-v3-irb'],['science-flux'],['science-shape-repeat5']) or any(len(values) != 1 for values in query.values()):
                        raise APIError('UNKNOWN_ADAPTER', '请选择唯一的科学执行配置')
                    result = self.controller.science_catalog(
                        chip_version_id=query.get('chipVersionId', [None])[0],
                        deployment_version_id=query.get('deploymentVersionId', [None])[0],
                        resource_id=query.get('resourceId', [None])[0],
                        **({'execution_profile':query['executionProfile'][0]} if query['executionProfile']!=['science-v3'] else {}),
                        **({'source_workflow_id':query['sourceWorkflowId'][0]} if 'sourceWorkflowId' in query else {}),
                        **({'bias_deployment_version_id':query['biasDeploymentVersionId'][0]} if 'biasDeploymentVersionId' in query else {}))
                    return self._send(result)
                result = self.controller.catalog.describe(self.controller.adapter.capabilities(), self.controller._bounds())
                result['configuredResources'] = self.controller.workspace.chips.resources()
                return self._send(result)
            if path == '/api/resources':
                return self._send(self.controller.workspace.chips.resources())
            match = re.fullmatch(r'/api/(chips|deployments|chip-imports|campaigns|conversations|attention-items)(?:/([^/]+))?', path)
            if match:
                group, id = match.groups()
                workspace = self.controller.workspace
                methods = {'chips': (workspace.chips.list_chips, workspace.chips.get_chip),
                    'deployments': (workspace.chips.list_deployments, workspace.chips.get_deployment),
                    'chip-imports': (workspace.imports.list, workspace.imports.get),
                    'campaigns': (workspace.list_campaigns, workspace.get_campaign),
                    'conversations': (workspace.list_conversations, workspace.get_conversation),
                    'attention-items': (workspace.attention_items, None)}
                listing, getter = methods[group]
                if id and getter is None:
                    raise APIError('NOT_FOUND', '接口不存在', 404)
                return self._send(getter(id) if id else listing())
            if path == '/api/knowledge':
                return self._send(self.controller.knowledge())
            if path == '/api/workflows':
                return self._send(self.controller.present_workflows(self.controller.list()))
            if path == '/api/archive/status':
                return self._send(self.controller.archive_status())
            if path == '/api/archive':
                try:
                    limit = int(query.get('limit', ['30'])[0])
                except ValueError:
                    raise APIError('INVALID_LIMIT', '每页记录数量无效')
                return self._send(self.controller.archive_list(
                    workflow_id=query.get('workflowId', [None])[0], limit=limit,
                    cursor=query.get('cursor', [None])[0]))
            match = re.fullmatch(r'/api/archive/([^/]+)', path)
            if match:
                return self._send(self.controller.archive_item(match[1]))
            match = re.fullmatch(r'/api/report-exports/([^/]+)(/file)?', path)
            if match:
                service = self._report_exports()
                if match[2]:
                    file, mime = service.file(match[1])
                    return self._send(file.read_bytes(), content_type=mime,
                                      headers={'Content-Disposition': 'attachment; filename="quantum-report.pptx"'})
                return self._send(service.get(match[1]))
            match = re.fullmatch(r'/api/workflows/([^/]+)/report-exports', path)
            if match:
                return self._send(self._report_exports().list(match[1]))
            if path == '/api/events':
                return self._events(query)
            match = re.fullmatch(r'/api/workflows/([^/]+)/station-routes', path)
            if match:
                from .station_routes import station_routes
                return self._send(station_routes(self.controller, match[1]))
            match = re.fullmatch(r'/api/workflows/([^/]+)', path)
            if match:
                return self._send(self.controller.present_workflows([self.controller.get(match[1])])[0])
            match = re.fullmatch(r'/api/workflows/([^/]+)/nodes/([^/]+)/historical-evidence', path)
            if match:
                from .historical_measurements import search
                if set(query)-{'revision','limit'} or len(query.get('revision',[]))!=1 or any(len(v)!=1 for v in query.values()):
                    raise APIError('BAD_HISTORY_QUERY', '历史查询须绑定当前决策版本')
                try:
                    revision, limit = int(query['revision'][0]), int(query.get('limit',['2'])[0])
                except ValueError:
                    raise APIError('BAD_HISTORY_QUERY', '历史查询版本或条数无效')
                return self._send(search(self.controller.root, self.controller.store.path, match[1], match[2], revision, limit))
            match = re.fullmatch(r'/api/workflows/([^/]+)/nodes/([^/]+)', path)
            if match:
                return self._send(self.controller.present_detail(match[1], self.controller.detail(match[1], match[2])))
            match = re.fullmatch(r'/api/workflows/([^/]+)/rb-diagnostic', path)
            if match:
                return self._send(self.controller.inspect_rb_diagnostic(match[1]))
            match = re.fullmatch(r'/api/workflows/([^/]+)/nodes/([^/]+)/live-series', path)
            if match:
                workflow = self.controller.get(match[1])
                node = next((n for n in workflow['nodes'] if n['id'] == match[2]), None)
                if node is None:
                    raise APIError('NOT_FOUND', '节点不存在', 404)
                try:
                    cursor = int(query.get('after', ['0'])[0])
                except ValueError:
                    raise APIError('INVALID_CURSOR', '采集点游标无效')
                if cursor < 0:
                    raise APIError('INVALID_CURSOR', '采集点游标无效')
                with self.controller.store.connect() as rt:
                    row = rt.db.execute('SELECT operation_id FROM platform_effects WHERE workflow_id=? AND attempt_id=? ORDER BY rowid DESC LIMIT 1',
                                        (workflow['id'], node.get('latestAttemptId'))).fetchone()
                if workflow['mode'] != 'real' or not row or not str(workflow.get('adapterId', '')).startswith('arclight'):
                    return self._send({'operationId': None, 'cursor': 0, 'points': [], 'pending': True,
                                       'source': 'live_acquired_points', 'quality': 'unverified'})
                operation = row[0]
                if query.get('operationId', [''])[0] != operation:
                    cursor = 0
                with self.server.live_series_lock:
                    if self.server.live_series is None:
                        from .live_series import LiveSeries
                        self.server.live_series = LiveSeries(self.controller.root, self.controller.profile['python'])
                    reader = self.server.live_series
                return self._send(reader.read(operation, after=cursor, limit=256))
            match = re.fullmatch(r'/api/workflows/([^/]+)/report', path)
            if match:
                report = self.controller.report(match[1])
                if query.get('format') == ['html']:
                    return self._send(html_report(self.controller, report), content_type='text/html; charset=utf-8')
                return self._send(report, headers={'Content-Disposition': 'attachment; filename="qcal-report.json"'})
            match = re.fullmatch(r'/api/artifacts/([^/]+)', path)
            if match:
                artifact, metadata = self.controller.artifact(match[1])
                kind = metadata.get('kind')
                mime = (mimetypes.guess_type(artifact.name)[0] or 'image/png') if kind == 'image' else 'application/octet-stream'
                return self._send(artifact.read_bytes(), content_type=mime,
                                  headers={} if kind == 'image' else {'Content-Disposition': 'attachment; filename="artifact' + artifact.suffix + '"'})
            if path.startswith('/api/'):
                raise APIError('NOT_FOUND', '接口不存在', 404)
            return self._static(self.controller.root, path, 'index.html')
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as exc:
            self._error(exc)

    def _events(self, query):
        try:
            after = int(self.headers.get('Last-Event-ID') or query.get('after', ['0'])[0])
            if after < 0:
                raise ValueError()
        except ValueError:
            raise APIError('INVALID_CURSOR', '事件游标必须为非负整数')
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        self.send_header('Cache-Control', 'no-cache, no-transform')
        self.send_header('Connection', 'close')
        self.send_header('X-Accel-Buffering', 'no')
        self.end_headers()
        first = True
        while not self.controller.stop_event.is_set():
            snapshot = self.controller.snapshot()
            if first or snapshot['seq'] > after:
                snapshot['workflows'] = self.controller.present_workflows(snapshot['workflows'])
                self.wfile.write(f"id: {snapshot['seq']}\nevent: snapshot\ndata: {dumps(snapshot)}\n\n".encode('utf-8'))
                after, first = snapshot['seq'], False
            else:
                self.wfile.write(b': heartbeat\n\n')
            self.wfile.flush()
            with self.controller.store.changed:
                # Recheck under the condition lock so a commit between flush()
                # and wait() cannot be lost until the next heartbeat.
                latest = self.controller.snapshot()['seq']
                if latest <= after and not self.controller.stop_event.is_set():
                    self.controller.store.changed.wait(timeout=10)
        self.close_connection = True

    def do_POST(self):
        self._write('POST')

    def do_PATCH(self):
        self._write('PATCH')

    def _write(self, method):
        try:
            try:
                self._auth()
            except APIError as exc:
                # Authentication still precedes every dispatch. Consume only a
                # trusted bounded body, without parsing it, before replying so
                # neither keep-alive nor a normal close leaves unread JSON.
                try:
                    self._read_body_bytes(retain=False, allow_empty=True)
                except (APIError, OSError):
                    self.close_connection = True
                return self._error(exc)
            path = unquote(urlsplit(self.path).path)
            body = self._body()
            schematic = re.fullmatch(r'/api/science/console/runs/(lab-[0-9a-f]{32})/points/([0-9]{1,6})/bloch', path)
            if method == 'POST' and schematic:
                from .console_schematic import model_track
                return self._send(model_track(self._console_runs(), schematic[1], int(schematic[2])))
            if method == 'POST' and path == '/api/science/console/journeys':
                return self._send(self._console_journeys().create(body), 201)
            advance = re.fullmatch(r'/api/science/console/journeys/(seq-[0-9a-f]{32})/steps', path)
            if method == 'POST' and advance:
                return self._send(self._console_journeys().advance(advance[1],body.get('index')))
            if method == 'POST' and path == '/api/science/console/runs':
                return self._send(self._console_runs().create(body), 201)
            if self.server.console_root is not None:
                raise APIError('NOT_FOUND', '独立操作台仅提供虚拟实验接口。', 404)
            if method == 'POST' and path.startswith('/api/surface-code/'):
                from .surface_code import calculate
                return self._send(calculate(self.controller.root, path.removeprefix('/api/surface-code/'), body))
            match = re.fullmatch(r'/api/(chips|deployments|chip-imports|campaigns|conversations|attention-items)(?:/([^/]+))?(?:/(publish|analyze|actions|messages))?', path)
            if match:
                group, id, operation = match.groups()
                ws = self.controller.workspace
                if not id and method == 'POST':
                    create = {'chips':ws.chips.save_chip, 'deployments':ws.chips.save_deployment,
                        'chip-imports':ws.imports.create, 'campaigns':ws.create_campaign,
                        'conversations':ws.create_conversation}.get(group)
                    if create:
                        return self._send(create(body), 201)
                if id and method == 'POST':
                    fn = {('chips','publish'):ws.chips.publish_chip, ('deployments','publish'):ws.chips.publish_deployment,
                        ('chip-imports','analyze'):ws.imports.analyze, ('campaigns','actions'):ws.campaign_action,
                        ('conversations','messages'):ws.message, ('attention-items','actions'):ws.attention_action}.get((group,operation))
                    if fn:
                        return self._send(fn(id,body))
                if id and not operation and method == 'PATCH':
                    if group == 'chip-imports':
                        return self._send(ws.imports.update(id,body))
                    if group in ('chips','deployments'):
                        fn = ws.chips.save_chip if group == 'chips' else ws.chips.save_deployment
                        return self._send(fn({**body,'id':id}))
                raise APIError('NOT_FOUND', '接口不存在', 404)
            match = re.fullmatch(r'/api/account/(send-code|login|connect|logout|test)', path)
            if match and method == 'POST':
                return self._send(self.controller.account(match[1], body))
            if path == '/api/simulation/topology-runs' and method == 'POST':
                launch = getattr(self.controller.workspace, 'launch_topology', None)
                if launch is None:
                    raise APIError('NOT_FOUND', '当前环境不提供拓扑模拟测试', 404)
                return self._send(launch(body), 201)
            if path == '/api/workflows/smart-start' and method == 'POST':
                from .smart_q11_launch import launch
                return self._send(self.controller.present_workflows([launch(self.controller, body)])[0], 201)
            if path == '/api/workflows' and method == 'POST':
                return self._send(self.controller.present_workflows([self.controller.create(body)])[0], 201)
            if method == 'POST' and path in ('/api/science/leeq/simulate', '/api/science/leeq/point'):
                from .leeq_station import calculate
                return self._send(calculate(body, detail=path.endswith('/point')))
            if path == '/api/science/qutip/jobs' and method == 'POST':
                return self._send(self._qutip().create(body), 202)
            calculation = re.fullmatch(r'/api/science/qutip/publications/curves/([A-Za-z0-9_.-]+)/calculations', path)
            if calculation and method == 'POST':
                return self._send(self._publication_runs().create(calculation[1], body), 202)
            qutip_action = re.fullmatch(r'/api/science/qutip/jobs/(qt-[0-9a-f]{32})/(cancel|retry|mask)', path)
            if qutip_action and method == 'POST':
                return self._send(self._qutip().action(qutip_action[1], qutip_action[2], body))
            if path.startswith('/api/science/'):
                return self._send(self._science().write(path[len('/api/science'):], body, method))
            if path == '/api/native-preview' and method == 'POST':
                return self._send(self._native_preview().preview(body))
            if path == '/api/stability/schedules' and method == 'POST':
                return self._send(self.controller.stability.create(body), 201)
            match = re.fullmatch(r'/api/stability/schedules/([^/]+)/actions', path)
            if match and method == 'POST':
                return self._send(self.controller.stability.action(match[1], body))
            if path == '/api/chat' and method == 'POST':
                return self._send(self.controller.chat(body))
            match = re.fullmatch(r'/api/workflows/([^/]+)/report-exports', path)
            if match and method == 'POST':
                return self._send(self._report_exports().create(match[1], body), 202)
            match = re.fullmatch(r'/api/knowledge/candidates/([^/]+)/publish', path)
            if match and method == 'POST':
                return self._send(self.controller.publish_experience(match[1], body.get('operationId')))
            if path == '/api/system/shutdown' and method == 'POST':
                exports = self.controller._report_exports_service or self.server.report_exports
                if exports is not None and exports.has_active():
                    raise APIError('REPORT_EXPORT_ACTIVE', 'PPT仍在生成，请完成后关闭服务', 409)
                with self.controller.store.transaction() as rt:
                    active = any(w['status'] in ('queued', 'running') or w.get('engineState') in ('deciding', 'decision_queued')
                                 for w in self.controller.store.workflows(rt))
                    unresolved = rt.db.execute("SELECT 1 FROM platform_leases LIMIT 1").fetchone() or rt.db.execute(
                        "SELECT 1 FROM platform_effects WHERE state IN ('pending','unknown') LIMIT 1").fetchone()
                    if active or unresolved:
                        raise APIError('SHUTDOWN_CHECKPOINT_REQUIRED', '任务仍在执行或回执待核查；到无活动采集的检查点后才能关闭服务', 409)
                    self.controller.stop_event.set()
                self._send({'status': 'stopping_at_checkpoint'}, 202)
                self.controller.wake.set()
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            match = re.fullmatch(r'/api/workflows/([^/]+)/actions', path)
            if match and method == 'POST':
                return self._send(self.controller.present_workflows([self.controller.action(match[1], body)])[0])
            match = re.fullmatch(r'/api/workflows/([^/]+)/policy', path)
            if match and method == 'PATCH':
                return self._send(self.controller.present_workflows([self.controller.set_policy(match[1], body)])[0])
            match = re.fullmatch(r'/api/workflows/([^/]+)/budget', path)
            if match and method == 'PATCH':
                return self._send(self.controller.present_workflows([self.controller.set_budget(match[1], body)])[0])
            match = re.fullmatch(r'/api/workflows/([^/]+)/readout-withdrawal', path)
            if match and method == 'POST':
                return self._send(self.controller.present_workflows([self.controller.withdraw_readout_candidate(match[1], body)])[0])
            match = re.fullmatch(r'/api/workflows/([^/]+)/supplemental-acceptance', path)
            if match and method == 'POST':
                return self._send(self.controller.present_workflows([self.controller.install_supplemental_acceptance(match[1], body)])[0])
            match = re.fullmatch(r'/api/workflows/([^/]+)/nodes/([^/]+)/pulse-preview', path)
            if match and method == 'POST':
                return self._send(self.controller.pulse_preview(match[1], match[2], body))
            match = re.fullmatch(r'/api/workflows/([^/]+)/nodes/([^/]+)/execution-version', path)
            if match and method == 'POST':
                return self._send(self.controller.present_workflows([self.controller.select_execution_version(match[1], match[2], body)])[0])
            match = re.fullmatch(r'/api/workflows/([^/]+)/nodes/([^/]+)/parameters', path)
            if match and method == 'PATCH':
                return self._send(self.controller.present_workflows([self.controller.set_parameters(match[1], match[2], body)])[0])
            raise APIError('NOT_FOUND', '接口不存在', 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True
        except Exception as exc:
            self._error(exc)

def main(controller_type=None):
    configure_api_streams()
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--console-only', action='store_true', help='Start the virtual experiment console without the platform controller')
    parser.add_argument('--agent-port', type=int, choices=(8766, 8767))
    args = parser.parse_args()
    try:
        agent_port = None if args.console_only else configured_agent_port(args.root, args.agent_port)
    except (ValueError, APIError) as exc:
        parser.error(str(exc))
    # Claim the endpoint before opening/recovering the shared database or
    # starting an experiment worker. A duplicate launcher must have no effects.
    address = ('127.0.0.1', args.port)
    server = Server(address, None, console_root=args.root) if args.console_only else Server(address, None)
    controller = None
    try:
        if args.console_only:
            print(f'Virtual experiment console: http://127.0.0.1:{server.server_port}', flush=True)
        else:
            controller = (controller_type or Controller)(args.root, brain_url=f'http://127.0.0.1:{agent_port}')
            server.controller = controller
            print(f'Quantum control platform: http://127.0.0.1:{args.port}', flush=True)
        server.serve_forever(poll_interval=.5)
    except KeyboardInterrupt:
        pass
    finally:
        if server.qutip_jobs is not None:
            server.qutip_jobs.close()
        if server.publication_runs is not None:
            server.publication_runs.close()
        if controller is not None:
            controller.close()
        if server.report_exports is not None:
            server.report_exports.shutdown()
        server.server_close()

if __name__ == '__main__':
    main()
