"""REST adapters; no token is printed or included in errors."""
import hashlib
import base64
import json
import os
import time
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode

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

class GitHubImages:
    def __init__(self,target,transport=request):
        self.owner,self.repo,self.branch=target;self.transport=transport
        self.token=os.environ.get('FRB_IMAGE_GITHUB_TOKEN','').strip()
        if not self.token: raise ValueError('環境変数 FRB_IMAGE_GITHUB_TOKEN を設定してください')
        self.base=f'https://api.github.com/repos/{self.owner}/{self.repo}'
    def call(self,method,path='',payload=None): return self.transport('GitHub',method,self.base+path,self.token,payload)
    def validate(self):
        repo=self.call('GET')
        if repo.get('private') is not False or repo.get('visibility','public')!='public': raise ValueError('画像専用リポジトリは public である必要があります')
        self.call('GET','/branches/'+quote(self.branch,safe=''))
    def get(self,asset):
        try: return self.call('GET','/contents/'+asset.remote+'?'+urlencode({'ref':self.branch}))
        except ApiError as e:
            if e.status==404: return None
            raise
    @staticmethod
    def match(info,asset):
        expected=hashlib.sha1(f'blob {len(asset.content)}\0'.encode()+asset.content).hexdigest()
        if info.get('type')!='file' or info.get('sha')!=expected or info.get('size')!=len(asset.content):
            raise ValueError('同じハッシュ名に異なるデータが存在します。上書きしません')
    def ensure(self,asset):
        existing=self.get(asset)
        created=False
        if existing is None:
            try:
                # No sha field: creation only, never overwrite.
                self.call('PUT','/contents/'+asset.remote,{'message':'Add immutable image '+asset.digest,'content':base64.b64encode(asset.content).decode('ascii'),'branch':self.branch})
                created=True
            except ApiError as e:
                if e.status not in (409,422): raise
                # A concurrent uploader may have created the same asset.
            existing=self.get(asset)
            if existing is None: raise ValueError('公開画像を確認できません')
        self.match(existing,asset)
        # Check the public URL without credentials before posting the article.
        for attempt in range(4):
            try:
                actual=self.transport('Public image','GET',asset.url,raw=True)
                if hashlib.sha256(actual).hexdigest()!=asset.digest: raise ValueError('公開画像の内容が一致しません')
                return created
            except ApiError as e:
                if e.status not in (404, None) or attempt==3: raise
                time.sleep(1+attempt)
        raise RuntimeError('公開画像を確認できません')
