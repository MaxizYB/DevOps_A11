"""Single-worker asynchronous classroom job API, bound to loopback by default."""
import argparse
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import threading
import uuid
from urllib.parse import unquote
from a11_devops.common.paths import ROOT
from a11_devops.common.artifacts import save
from a11_devops.common.contracts import validate_request
from a11_devops.orchestration.reference import execute
from a11_devops.common.deployment import metadata

class Store:
    def __init__(self, root, *, executor=None, validator=None, finished=None):
        self.root=root;root.mkdir(parents=True,exist_ok=True)
        self.executor=executor;self.validator=validator;self.finished=finished
        self.lock=threading.Lock();self.pool=ThreadPoolExecutor(max_workers=1)
        self.jobs={};self.keys={}
        for p in root.glob('job-*/state.json'):
            state=json.loads(p.read_text())
            if state['status'] in ('QUEUED','RUNNING'):
                state.update(status='FAILED',finished_at=datetime.now(timezone.utc).isoformat(),
                             error={'code':'SERVER_RESTARTED','message':'Resubmit with a new key'})
                save(p,state)
            self.jobs[state['job_id']]=state
            self.keys[state['idempotency_key']]=(state['request_hash'],state['job_id'])
    def submit(self, request, key):
        if not isinstance(key,str) or not key or len(key)>128:raise ValueError('idempotency_key required, max 128 characters')
        (self.validator or validate_request)(request)
        digest=hashlib.sha256(json.dumps(request,sort_keys=True).encode()).hexdigest()
        with self.lock:
            if key in self.keys:
                old,jid=self.keys[key]
                if old!=digest:raise ValueError('IDEMPOTENCY_CONFLICT')
                return dict(self.jobs[jid])
            jid='job-'+uuid.uuid4().hex
            trace_id='trace-'+uuid.uuid4().hex
            state={'schema_version':'e11e12-1','job_id':jid,'trace_id':trace_id,'status':'QUEUED',
                   'queued_at':datetime.now(timezone.utc).isoformat(),'started_at':None,'finished_at':None,
                   'idempotency_key':key,'request_hash':digest}
            self.jobs[jid]=state;self.keys[key]=(digest,jid);save(self.root/jid/'state.json',state)
            self.pool.submit(self.work,jid,request,trace_id)
            return dict(state)
    def get(self, job_id):
        with self.lock:
            state = self.jobs.get(job_id)
            return deepcopy(state) if state is not None else None
    def work(self,jid,request,trace_id):
        state=self.jobs[jid]
        with self.lock:
            state['status']='RUNNING';state['started_at']=datetime.now(timezone.utc).isoformat()
            save(self.root/jid/'state.json',state)
        try:r=(self.executor or execute)(request,self.root/jid/'evidence',jid,trace_id)
        except Exception as ex:r={'status':'FAILED','error':{'code':'WORKER_FAILED','message':str(ex)}}
        with self.lock:
            state.update({k:r[k] for k in ('status','error') if k in r})
            state['finished_at']=datetime.now(timezone.utc).isoformat()
            save(self.root/jid/'state.json',state)
        if self.finished:
            self.finished(dict(state))

def make_server(host, port, store, deployed, *, metrics=None):
    class Handler(BaseHTTPRequestHandler):
        def reply(self,code,obj):
            data=json.dumps(obj,ensure_ascii=False).encode();self.send_response(code);self.send_header('Content-Type','application/json; charset=utf-8');self.end_headers();self.wfile.write(data)
        def do_POST(self):
            if self.path!='/v1/jobs':return self.reply(404,{'error':'NOT_FOUND'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=65536:raise ValueError('Request size must be 1..65536')
                body=json.loads(self.rfile.read(size))
                if not isinstance(body,dict) or set(body)!={'input','idempotency_key'}:
                    raise ValueError('Body must contain only input and idempotency_key')
                state=store.submit(body['input'],body['idempotency_key']);self.reply(202,state)
            except (ValueError,KeyError,TypeError) as ex:
                message = str(ex)
                self.reply(409 if message == 'IDEMPOTENCY_CONFLICT' else 400,
                           {'error': message, 'code': 'IDEMPOTENCY_CONFLICT' if message == 'IDEMPOTENCY_CONFLICT' else 'REQUEST_1001'})
        def do_GET(self):
            if self.path=='/health':return self.reply(200,{'status':'ok','schema_version':'e11e12-1', 'deployment':deployed})
            if self.path=='/metrics' and metrics is not None:
                data=metrics().encode()
                self.send_response(200)
                self.send_header('Content-Type','text/plain; version=0.0.4; charset=utf-8')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            parts=self.path.split('?')[0].strip('/').split('/')
            if len(parts)<3 or parts[:2]!=['v1','jobs'] or parts[2] not in store.jobs:return self.reply(404,{'error':'NOT_FOUND'})
            jid=parts[2];state=store.get(jid);out=store.root/jid/'evidence'
            if len(parts)==3:return self.reply(200,state)
            if parts[3:]==['artifacts']:
                if not (out/'result.json').exists():return self.reply(409,{'error':'RESULT_NOT_READY'})
                return self.reply(200,json.loads((out/'result.json').read_text()))
            if len(parts)>=5 and parts[3]=='files':
                if not (out/'result.json').exists():return self.reply(409,{'error':'RESULT_NOT_READY'})
                manifest=json.loads((out/'result.json').read_text()).get('artifacts',[])
                name=unquote('/'.join(parts[4:]));path=(out/name).resolve()
                allowed={item['uri'].split('/',3)[-1] for item in manifest if item.get('uri','').startswith(f'artifact://{jid}/')}
                if name not in allowed or not path.is_relative_to(out.resolve()) or '.git' in path.parts or not path.is_file():return self.reply(404,{'error':'NOT_FOUND'})
                data=path.read_bytes();self.send_response(200);self.send_header('Content-Type','application/octet-stream');self.send_header('X-Content-SHA256',hashlib.sha256(data).hexdigest());self.end_headers();self.wfile.write(data);return
            self.reply(404,{'error':'NOT_FOUND'})
    return ThreadingHTTPServer((host,port),Handler)

def serve(host='127.0.0.1',port=8080):
    with make_server(host,port,Store(ROOT/'work/api-jobs'),metadata()) as http:
        http.serve_forever()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=8080);a=p.parse_args();serve(a.host,a.port)
