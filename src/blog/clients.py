"""REST adapters; no token is printed or included in errors."""
import json
import re
import unicodedata
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

class ApiError(RuntimeError):
    def __init__(self, service, method, status, detail=''):
        self.status=status
        message=f'{service} {method}: HTTP {status}' if status else f'{service} {method}: 通信に失敗しました（送信結果不明の場合があります）'
        super().__init__(message+('\n'+detail if detail else ''))


def qiita_error_detail(error, token):
    """Read only Qiita's documented JSON error fields, never dump the body."""
    try:
        content=error.read(8193)
        if len(content)>8192: return ''
        data=json.loads(content.decode('utf8'))
        if not isinstance(data,dict): return ''
    except Exception:
        # A malformed response or read failure must not hide the HTTP status.
        return ''
    def clean(value):
        if not isinstance(value,str): return ''
        if token: value=value.replace(token,'[REDACTED]')
        value=re.sub(r'(?i)\bBearer\s+[^\s,;]+','Bearer [REDACTED]',value)
        value=' '.join(''.join(' ' if unicodedata.category(c).startswith('C') else c for c in value).split())
        return value[:600]+('…' if len(value)>600 else '')
    kind=clean(data.get('type'));message=clean(data.get('message'))
    items=[]
    if re.fullmatch(r'[A-Za-z0-9_-]{1,80}',kind): items.append('Qiita error type: '+kind)
    if message: items.append('Qiita error message: '+message)
    return '\n'.join(items)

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
    except HTTPError as e:
        detail=qiita_error_detail(e,token) if service=='Qiita' else ''
        try: e.close()
        except Exception: pass
        raise ApiError(service,method,e.code,detail) from None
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

