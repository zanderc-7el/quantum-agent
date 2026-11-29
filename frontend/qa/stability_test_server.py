"""TEST_ONLY R10 browser fixture. Local temporary SQLite; no controller or devices.

Uses the candidate's actual read-only stability report renderer. Every HTTP route
is explicitly local; unsupported writes are rejected, never forwarded.
"""
import argparse
from contextlib import closing
import json
import mimetypes
from pathlib import Path
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

FRONTEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FRONTEND.parent))
from tests.test_stability_reports import StabilityReports
from backend import stability_reports

MARKER = 'TEST_ONLY · 合成三轮数据 · 临时数据库 · 未连接仪器 · 禁止执行'
BANNER = '<div style="position:sticky;top:0;z-index:99999;padding:10px;background:#751721;color:#fff;text-align:center;font:bold 14px sans-serif">'+MARKER+'</div>'

def make_fixture():
    fixture = StabilityReports()
    fixture.setUp()
    schedules = []
    workflows = []
    with closing(sqlite3.connect(fixture.path)) as db, db:
        db.execute('CREATE TABLE config_versions(id TEXT,payload TEXT)')
        db.execute('INSERT INTO config_versions VALUES(?,?)', ('dep-a', json.dumps({'name':'TEST_ONLY 接线'})))
    for chip, name in [('a', '甲'), ('b', '乙')]:
        origin = 'TEST_ONLY-source-'+chip
        version = 'TEST_ONLY-chip-'+chip
        schedule = fixture.add('TEST_ONLY-schedule-'+chip, version, origin)
        schedule.update(name='TEST_ONLY 芯片'+name+' 三轮', intervalSeconds=10800,
                        maxRounds=3, spanHz=2e6, points=101, createdAt='2026-11-25T15:00:00Z', nextDueAt=None)
        workflow = dict(id=origin, name='TEST_ONLY 芯片'+name+' 来源任务', machine='TEST_ONLY 隔离环境',
            target='Q11', resourceIds=['Q11'], chipVersionId=version, deploymentVersionId='dep-a',
            mode='real', status='paused', engineState='paused', revision=1, progress=0,
            currentNodeId=None, nodes=[], events=[], policy='threshold', coverage='main',
            createdAt='2026-11-25T15:00:00Z', updatedAt='2026-11-25T18:00:00Z')
        with closing(sqlite3.connect(fixture.path)) as db, db:
            db.execute('UPDATE platform_stability SET payload=? WHERE id=?',(json.dumps(schedule),schedule['id']))
            db.execute('INSERT INTO config_versions VALUES(?,?)',(version,json.dumps({'name':'TEST_ONLY 芯片'+name})))
            db.execute('INSERT INTO platform_workflows VALUES(?,?)',(origin,json.dumps(workflow)))
        schedules.append(schedule)
        workflows.append(workflow)
    return fixture, schedules, workflows

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--ready', type=Path, default=FRONTEND/'qa-artifacts/r10-test-only/server.json')
    args = parser.parse_args()
    fixture, schedules, workflows = make_fixture()
    writes = []
    reads = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def send(self, value, status=200, kind='application/json; charset=utf-8', headers=None):
            data = value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type',kind)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            for key, value in (headers or {}).items():self.send_header(key,value)
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            url=urlparse(self.path); p=unquote(url.path)
            if p=='/test-only/state':
                return self.send({'mode':MARKER,'writes':writes,'reads':reads,'database':str(fixture.path)})
            if p.startswith('/api/'):
                reads.append(self.path)
                if p=='/api/events':
                    return self.send(('retry: 60000\nevent: snapshot\ndata: '+json.dumps({'version':1,'seq':1,'workflows':workflows})+'\n\n').encode(),kind='text/event-stream')
                if p=='/api/stability/report':
                    query=parse_qs(url.query)
                    html=query.pop('format',[])==['html']; download=query.pop('download',[])==['1']
                    try:
                        report=stability_reports.snapshot(fixture.path,query)
                        if not html:return self.send(report)
                        content=stability_reports.render_html(report).decode().replace('<h1>',BANNER+'<h1>',1)
                        headers={'Content-Disposition':'attachment; filename="TEST_ONLY-stability.html"'} if download else {}
                        return self.send(content.encode(),kind='text/html; charset=utf-8',headers=headers)
                    except Exception as e:return self.send({'error':{'code':'TEST_ONLY_REPORT','message':str(e)}},400)
                fixtures={
                    '/api/session':{'token':'TEST_ONLY-session','actor':{'id':'TEST_ONLY','displayName':'TEST_ONLY 隔离验收','role':'leader'}},
                    '/api/health':{'status':'ok','projectId':'TEST_ONLY-r10','projectRoot':'TEST_ONLY temporary fixture','agent':{'configured':False},'hardware':{},'version':'TEST_ONLY'},
                    '/api/catalog':{'blueprint':{'version':'TEST_ONLY','nodes':[],'edges':[]},'resources':[],'rules':[],'stages':[],'capabilities':{}},
                    '/api/account/status':{'provider':'ziyor','configured':False,'authenticated':False,'modelConnection':{'provider':'codex_cli','active':False,'verified':False},'capabilities':{}},
                    '/api/workflows':workflows, '/api/chips':[], '/api/deployments':[], '/api/chip-imports':[],
                    '/api/campaigns':[], '/api/attention-items':[], '/api/science/records':{'records':[],'hasMore':False,'nextCursor':None},
                    '/api/science/overview':{'records':[],'counts':{},'temperature':{'status':'unavailable','value':None}},
                    '/api/stability':{'schedules':schedules},
                }
                fixtures.update({'/api/workflows/'+w['id']:w for w in workflows})
                if p in fixtures:return self.send(fixtures[p])
                return self.send({'error':{'code':'TEST_ONLY_ROUTE','message':'No local fixture: '+p}},404)
            relative='index.html' if p=='/' else p.lstrip('/')
            file=(FRONTEND/'dist'/relative).resolve()
            if not file.is_relative_to((FRONTEND/'dist').resolve()) or not file.is_file():return self.send({},404)
            data=file.read_bytes()
            if file.suffix=='.html':data=data.decode().replace('<body>','<body>'+BANNER).replace('<title>','<title>TEST_ONLY R10 · ').encode()
            return self.send(data,kind=mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))) or b'{}')
            writes.append({'path':self.path,'body':body})
            if self.path!='/api/stability/schedules':return self.send({'error':{'code':'TEST_ONLY_NO_EXECUTION','message':MARKER}},403)
            try:
                interval,rounds,span,points=[body[k] for k in ('intervalSeconds','maxRounds','spanHz','points')]
                assert 60<=interval<=30*86400 and 1<=rounds<=1000 and int(rounds)==rounds
                assert 1000<=span<=1e8 and 3<=points<=161 and int(points)==points
                source=next(w for w in workflows if w['id']==body['sourceWorkflowId'])
            except Exception:return self.send({'error':{'code':'TEST_ONLY_BOUNDS','message':'Invalid isolated schedule'}},400)
            result=dict(body,id='TEST_ONLY-draft-'+str(len(writes)),revision=1,state='draft',rounds=[],
                chipVersionId=source['chipVersionId'],name='TEST_ONLY 未执行草稿',createdAt='2026-11-26T00:00:00Z')
            schedules.append(result)
            return self.send(result)
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    args.ready.parent.mkdir(parents=True,exist_ok=True)
    info={'mode':MARKER,'url':f'http://127.0.0.1:{server.server_port}/#science','pid':__import__('os').getpid(),'database':str(fixture.path),'candidate':str(FRONTEND)}
    args.ready.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(info,ensure_ascii=False),flush=True)
    try:server.serve_forever()
    finally:server.server_close();fixture.tearDown()

if __name__=='__main__':main()
