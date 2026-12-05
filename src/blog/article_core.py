"""Pure document preparation. No network or writes."""
import hashlib
import html
import json
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
import yaml
from markdown_it import MarkdownIt

MD = MarkdownIt('commonmark', {'html': True})
VAR = re.compile(r'%([A-Za-z0-9_-]+)%')
BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED = re.compile(r'^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)', re.I)
IMAGE = re.compile(r'(?<!\\)!\[([^\]\n]*)\]\(\s*(<[^>\n]+>|[^\s()]+)(?:[ \t]+"([^"\n]*)")?[ \t]*\)')

class UniqueLoader(yaml.SafeLoader):
    pass

def unique_mapping(loader, node):
    result = {}
    for k, v in node.value:
        key = loader.construct_object(k)
        if not isinstance(key, str) or key in result:
            raise ValueError('Front Matter のキーが重複または不正です')
        result[key] = loader.construct_object(v)
    return result
UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)

def parse_document(snapshot):
    raw = snapshot.get('body')
    if not isinstance(raw, str):
        raise ValueError('body がありません')
    raw = raw.replace('\r\n', '\n')
    m = re.match(r'\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)', raw, re.S)
    if not m:
        raise ValueError('Markdown 冒頭の Front Matter が必要です')
    props = yaml.load(m[1], Loader=UniqueLoader)
    if not isinstance(props, dict):
        raise ValueError('Front Matter が不正です')
    if 'qiita.publish' not in (props.get('actions') if isinstance(props.get('actions'),list) else []) and props.get('publish_target') != 'qiita':
        raise ValueError('publish_target: qiita を指定してください（他の投稿先は未対応）')
    if type(props.get('private')) is not bool:
        raise ValueError('private: true または false を明示してください')
    tags = props.get('tags')
    if not isinstance(tags, list) or not 1 <= len(tags) <= 5 or any(not isinstance(t,str) or not t.strip() for t in tags):
        raise ValueError('tags は1〜5件の文字列リストが必要です')
    if len(set(tags)) != len(tags):
        raise ValueError('タグが重複しています')
    article_id = props.get('qiita_id') or None
    if article_id is not None and (not isinstance(article_id,str) or not re.fullmatch(r'[0-9a-f]{20}',article_id)):
        raise ValueError('qiita_id はQiitaの記事IDを指定してください')
    return props, raw[m.end():], article_id

def scalar(value):
    if isinstance(value, bool): return str(value).lower()
    if isinstance(value,(str,int,float)): return str(value)
    raise ValueError('変数は文字列・数値・真偽値のみ利用できます')

def resolve(text, variables, stack=()):
    if len(stack) >= 32: raise ValueError('変数展開上限')
    def substitute(m):
        k=m[1]
        if k in stack or k not in variables: raise ValueError('未定義または循環変数: '+k)
        return resolve(scalar(variables[k]), variables, (*stack,k))
    return VAR.sub(substitute, str(text))

def storage_name(expr, variables):
    if not isinstance(expr,str) or not expr or BAD.search(VAR.sub('',expr)):
        raise ValueError('image_storage_id が不正です')
    def substitute(m):
        v=resolve(m[0],variables)
        if any(p in ('.','..') for p in re.split(r'[/\\]',v)):
            raise ValueError('image_storage_id が不正です')
        return BAD.sub('_',v)
    name=VAR.sub(substitute,expr)
    if VAR.search(expr):
        name=re.sub(r'[. ]+$',lambda m:'_'*len(m[0]),name)
        if RESERVED.search(name): name='_'+name
    if not name or len(name.encode('utf-16-le'))//2>180 or name in ('.','..') or BAD.search(name) or name.endswith(('.',' ')) or RESERVED.search(name):
        raise ValueError('image_storage_id が不正です')
    return name

def image_config(config, script_dir):
    import os
    explicit=config.get('forger_image_config')
    if explicit:
        candidates=[Path(explicit).expanduser()]
    else:
        launch=script_dir.parents[1] if len(script_dir.parents)>1 else None
        local=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'FRBLaunch' / 'UserConfig' / 'forger_image_roots.json'
        candidates=[local]+([launch/'config'/'forger_image_roots.json'] if launch else [])
    for p in candidates:
        if p.is_file():
            data=json.loads(p.read_text(encoding='utf-8-sig'))
            if not isinstance(data.get('image_roots',{}),dict): raise ValueError('画像ルート設定が不正です')
            return data
    return {'image_roots':{},'variables':{}}

def github_target(config):
    # Local Git inspection only: preview never contacts GitHub.
    from git_images import GitRepo
    return GitRepo(config).target()

@dataclass(frozen=True)
class Asset:
    path: Path
    content: bytes
    digest: str
    remote: str
    url: str

@dataclass(frozen=True)
class Plan:
    payload: dict
    article_id: str | None
    assets: tuple


def build_asset(url, props, variables, roots, config):
    managed=re.fullmatch(r'%image_root%/%image_storage_id%/([^/\\]+\.png)',url,re.I)
    if managed:
        root=Path(resolve('%image_root%',variables))
        registered=[Path(r).resolve() for r in roots.values() if isinstance(r,str) and Path(r).is_absolute()]
        if not root.is_absolute() or root.resolve() not in registered:
            raise ValueError('未登録の image_root')
        name=unquote(managed[1]); folder=storage_name(props.get('image_storage_id'),variables)
        if BAD.search(name) or name in ('.','..') or name.endswith(('.',' ')) or RESERVED.search(name):
            raise ValueError('不正な画像ファイル名')
        candidate=root/folder/name
    else:
        resolved=unquote(resolve(url,variables))
        candidate=Path(resolved)
        if not candidate.is_absolute() or resolved.startswith(('//','\\\\')):
            raise ValueError('相対画像パスは未対応です。管理画像または登録ルート内の絶対パスを使用してください')
    # A hash reference points to the single authoritative local copy. If a
    # tracked copy was removed, reconstruct only exact bytes from HEAD.
    if not candidate.exists() and re.fullmatch(r'%image_root%/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{64}\.(?:png|jpg|gif|webp)',url):
        from git_images import GitRepo
        git=GitRepo(config);canonical=candidate.resolve()
        registered_root=Path(resolve('%image_root%',variables)).resolve()
        if registered_root in [Path(x).resolve() for x in roots.values()] and canonical.is_relative_to(git.root):
            relative=canonical.relative_to(git.root).as_posix()
            if git.safe_path(relative)==canonical:
                content=git.entry(git.head(),relative)
                if content is not None and hashlib.sha256(content).hexdigest()==canonical.stem and canonical.parts[-3:-1]==(canonical.stem[:2],canonical.stem[2:4]):
                    canonical.parent.mkdir(parents=True,exist_ok=True)
                    try:
                        with canonical.open('xb') as f:f.write(content)
                    except FileExistsError:pass
    path=candidate.resolve(strict=True)
    registered=[Path(r).resolve() for r in roots.values() if isinstance(r,str) and Path(r).is_absolute()]
    if not any(path!=r and path.is_relative_to(r) for r in registered) or not path.is_file():
        raise ValueError('登録済み画像ルートの外は公開できません')
    with path.open('rb') as f: content=f.read(10*1024*1024+1)
    if not content or len(content)>10*1024*1024: raise ValueError('画像は10MB以下にしてください')
    # Canonical extension derived from bytes, not the original filename.
    ext=('png' if content.startswith(b'\x89PNG\r\n\x1a\n') and content[12:16]==b'IHDR' else
         'jpg' if content.startswith(b'\xff\xd8\xff') else
         'gif' if content.startswith((b'GIF87a',b'GIF89a')) else
         'webp' if content[:4]==b'RIFF' and content[8:12]==b'WEBP' else None)
    if not ext: raise ValueError('PNG/JPEG/GIF/WebP のみ対応です')
    digest=hashlib.sha256(content).hexdigest()
    if re.fullmatch(r'%image_root%/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{64}\.(?:png|jpg|gif|webp)',url) and (path.stem!=digest or path.parts[-3:-1]!=(digest[:2],digest[2:4]) or path.suffix!='.'+ext):
        raise ValueError('ハッシュ画像の実体が一致しません')
    prefix=config.get('image_publish',{}).get('image_directory','')
    remote=f'{prefix}/{digest[:2]}/{digest[2:4]}/{digest}.{ext}'
    owner,repo,branch=github_target(config)
    return Asset(path,content,digest,remote,f'https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{remote}')

def protected_ranges(body):
    """Protect fenced/indented code, comments and inline code spans."""
    starts=[0]
    for m in re.finditer('\n',body): starts.append(m.end())
    starts.append(len(body))
    ranges=[]
    for t in MD.parse(body):
        if t.type in ('fence','code_block','html_block') and t.map:
            ranges.append((starts[t.map[0]],starts[t.map[1]]))
            if t.type=='fence' and t.info.strip().split()[:1]==['frb-table']:
                raise ValueError('frb-table は通常Markdown表に変換してから投稿してください')
            if t.type=='html_block' and re.search(r'<\s*(?:box|row|column|fieldset|diagram)\b',t.content,re.I):
                raise ValueError('Forger独自コンポーネントは通常Markdownに変換してください')
    ranges.sort()
    return ranges

def prepare(snapshot, config, image_cfg):
    props,body,article_id=parse_document(snapshot)
    roots=image_cfg.get('image_roots',{})
    variables={**image_cfg.get('variables',{}),**roots,**props}
    if not isinstance(props.get('title'),str): raise ValueError('文書プロパティ title を指定してください')
    title=resolve(props['title'],variables).strip()
    if not title: raise ValueError('タイトルが空です')
    assets={}
    count=0
    def transform_plain(segment):
        nonlocal count
        out=[]; pos=0
        for m in IMAGE.finditer(segment):
            out.append(resolve(segment[pos:m.start()],variables))
            alt=resolve(m[1],variables); url=m[2]; url=url[1:-1] if url.startswith('<') else url
            resolved=url if url.startswith('%image_root%/%image_storage_id%/') else resolve(url,variables)
            if urlsplit(resolved).scheme.lower() in ('http','https'):
                parsed=urlsplit(resolved)
                if not parsed.hostname or parsed.username or parsed.password: raise ValueError('画像URLが不正です')
                public=resolved
            else:
                asset=build_asset(url,props,variables,roots,config)
                assets.setdefault(asset.digest,asset); public=asset.url
            width=re.search(r'(?:^|\s)frb-width=(\d+)(?:$|\s)',m[3] or '')
            if width:
                n=int(width[1]);
                if not 1<=n<=10000: raise ValueError('画像幅が不正です')
                out.append(f'<img src="{html.escape(public,quote=True)}" alt="{html.escape(alt,quote=True)}" width="{n}">')
            else:
                # Preserve normal Markdown image title and escape closing delimiter.
                alt=alt.replace(']',r'\]'); title_attr=' "'+resolve(m[3],variables)+'"' if m[3] else ''
                out.append(f'![{alt}](<{public}>{title_attr})')
            count+=1; pos=m.end()
        out.append(resolve(segment[pos:],variables)); return ''.join(out)
    def transform_text(segment):
        # Inline code and HTML comments are left exactly as entered.
        pattern=re.compile(r'<!--.*?-->|(?<!`)(`+)(?!`)([\s\S]*?)(?<!`)\1(?!`)',re.S)
        out=[];pos=0
        for m in pattern.finditer(segment):
            out.append(transform_plain(segment[pos:m.start()]));out.append(m[0]);pos=m.end()
        out.append(transform_plain(segment[pos:])); return ''.join(out)
    # Require image syntax recognized by CommonMark; unsupported reference-style
    # and complex local destinations fail before any network write.
    original_tokens=MD.parse(body)
    parsed_images=[c for t in original_tokens for c in (t.children or []) if c.type=='image']
    pieces=[];pos=0
    for start,end in protected_ranges(body):
        if start<pos: continue
        pieces.append(transform_text(body[pos:start]));pieces.append(body[start:end]);pos=end
    pieces.append(transform_text(body[pos:])); transformed=''.join(pieces)
    if count != len(parsed_images):
        raise ValueError('未対応の画像記法があります。通常の ![説明](URL) 形式にしてください')
    # Catch literal image-like content not parsed (e.g. unescaped spaces), and
    # raw HTML images that would bypass the planned uploads.
    for t in MD.parse(transformed):
        if t.type in ('fence','code_block'): continue
        for c in ([t]+(t.children or [])):
            if c.type=='image' and urlsplit(c.attrGet('src') or '').scheme not in ('http','https'):
                raise ValueError('公開URLに変換されていない画像があります')
            if c.type in ('html_block','html_inline'):
                if re.search(r'<\s*(?:box|row|column|fieldset|diagram)\b',c.content,re.I):
                    raise ValueError('Forger独自コンポーネントは通常Markdownに変換してください')
                for tag in re.findall(r'<img\b[^>]*>',c.content,re.I):
                    src=re.search(r'\bsrc\s*=\s*["\']([^"\']+)["\']',tag,re.I)
                    if not src or urlsplit(html.unescape(src[1])).scheme not in ('http','https') or re.search(r'\bsrcset\s*=',tag,re.I):
                        raise ValueError('HTML画像は公開URLのみ対応です')
            if c.type=='text' and re.search(r'!\[[^\]]*\]\(',c.content):
                raise ValueError('画像記法を確認してください')
    if not transformed.strip(): raise ValueError('本文が空です')
    payload={'title':title,'body':transformed,'private':props['private'],'tags':[{'name':t.strip(),'versions':[]} for t in props['tags']]}
    return Plan(payload,article_id,tuple(assets.values()))
