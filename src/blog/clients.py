"""REST adapters; no token is printed or included in errors."""
import json
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

class ApiError(RuntimeError):
    def __init__(self, service, method, status):
        self.status=status
        super().__init__(f'{service} {method}: HTTP {status}' if status else f'{service} {method}: 通信に失敗しました（送信結果不明の場合があります）')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

OPENER=build_opener(NoRedirect())

def request(service,method,url,token=None,payload=None,raw=False):
    headers={'User-Agent':'FRB-Article-Publisher/0.1','Accept':'application/json'}
    if token: headers['Authorization']='Bearer '+token
    if service=='GitHub': headers.update({'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    data=None
    if payload is not None:
        data=json.dumps(payload,ensure_ascii=False,allow_nan=False).encode('utf8');headers['Content-Type']='application/json; charset=utf-8'
    try:
        with OPENER.open(Request(url,data=data,headers=headers,method=method),timeout=35) as response:
            content=response.read(25*1024*1024+1)
            if len(content)>25*1024*1024: raise RuntimeError('API応答が大きすぎます')
            return content if raw else json.loads(content.decode('utf8'))
    except HTTPError as e: raise ApiError(service,method,e.code) from None
    except (URLError,TimeoutError,OSError) as e: raise ApiError(service,method,None) from None

class Qiita:
    def __init__(self,config,transport=request):
        # Deliberately ignore QIITA_TOKEN environment variable (old tokens can override CLI login).
        p=Path(config.get('qiita_credentials') or Path.home()/'.config'/'qiita-cli'/'credentials.json').expanduser()
        cfg=json.loads(p.read_text(encoding='utf-8-sig'))
        cred=next((c for c in cfg['credentials'] if c['name']==cfg['default']),None)
        if not cred or not isinstance(cred.get('accessToken'),str) or not cred['accessToken'].strip(): raise ValueError('Qiita CLI の有効な既定認証情報がありません')
        self.token=cred['accessToken'].strip();self.transport=transport
    def call(self,method,path,payload=None): return self.transport('Qiita',method,'https://qiita.com/api/v2/'+path,self.token,payload)
    def user(self): return self.call('GET','authenticated_user')
    def get(self,article_id): return self.call('GET','items/'+article_id)
    def publish(self,plan): return self.call('PATCH' if plan.article_id else 'POST','items/'+plan.article_id if plan.article_id else 'items',plan.payload)

