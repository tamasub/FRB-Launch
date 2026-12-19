"""Publish immutable images through the user's existing local Git repository.

Sync all approved non-ignored repository changes. Never force push, reset,
clean, stash, merge or pull. Git errors do not print URLs/credentials.
"""
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import time
import sys
from clients import request, ApiError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from context_menu_actions import git_commit_preview, commit_tracked_changes, git_repository_env
from process_runner import run_internal_process

SUBJECT = 'FRB: publish article and images'

class GitError(RuntimeError):
    pass

class GitRepo:
    def __init__(self, config):
        cfg = config.get('image_publish', {})
        path = Path(cfg.get('repository_path', '')).expanduser()
        self.prefix = cfg.get('image_directory', '')
        self.remote = cfg.get('remote', '')
        self.branch = cfg.get('branch', '')
        if not path.is_absolute() or not path.is_dir():
            raise ValueError('image_publish.repository_path に既存Gitルートを指定してください')
        self.root = path.resolve()
        # Restrict to simple repository-relative path components and one branch.
        if not isinstance(self.prefix, str) or not re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*', self.prefix):
            raise ValueError('image_publish.image_directory が不正です')
        if not all(isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*',x) and '..' not in x and not x.endswith(('.', '.lock')) for x in (self.remote,self.branch)):
            raise ValueError('image_publish.remote / branch が不正です')
        if Path(self.text('rev-parse','--show-toplevel')).resolve() != self.root:
            raise ValueError('repository_path はGit管理ルートそのものを指定してください')

    def run(self, *args, data=None, allowed=(0,)):
        env=git_repository_env()
        try:
            result=run_internal_process(['git','-C',str(self.root),'-c','core.quotePath=false',*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=120)
        except FileNotFoundError:
            raise GitError('git が見つかりません。既存Git環境のPATHを確認してください') from None
        except subprocess.TimeoutExpired:
            raise GitError('Git処理がタイムアウトしました。Gitの状態を確認してください') from None
        if result.returncode not in allowed:
            raise GitError(f'git {args[0]} に失敗しました (exit {result.returncode})。Gitの状態・認証・除外設定を確認してください')
        return result

    def text(self,*args):
        return self.run(*args).stdout.decode('utf-8').strip()

    def target(self):
        # Resolve both fetch and push URL, including URL rewrite configuration.
        def parse(url):
            m=re.fullmatch(r'(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9_-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?',url)
            if not m: raise ValueError('origin のURLは認証情報を含まないGitHub HTTPS/SSH URLにしてください')
            return m.groups()
        fetch=self.text('remote','get-url','--all',self.remote).splitlines()
        push=self.text('remote','get-url','--push','--all',self.remote).splitlines()
        if len(fetch)!=1 or len(push)!=1 or parse(fetch[0])!=parse(push[0]):
            raise ValueError('Gitのfetch/push先が一致していません')
        return (*parse(fetch[0]),self.branch)

    def head(self):
        return self.text('rev-parse','HEAD')

    def check_state(self):
        if self.text('symbolic-ref','--short','HEAD')!=self.branch:
            raise GitError('指定ブランチをチェックアウトしてください（自動切替しません）')
        for name in ('MERGE_HEAD','CHERRY_PICK_HEAD','REVERT_HEAD','rebase-merge','rebase-apply','sequencer','BISECT_LOG'):
            p=Path(self.text('rev-parse','--git-path',name))
            if not p.is_absolute(): p=self.root/p
            if p.exists(): raise GitError('Gitのマージ・リベース等が進行中です。投稿を中止します')
        if self.run('ls-files','-u','-z').stdout:
            raise GitError('未解決のGit競合があります')

    def fetch_head(self):
        self.run('fetch','--no-tags','--no-recurse-submodules',self.remote,'refs/heads/'+self.branch)
        return self.text('rev-parse','FETCH_HEAD')

    def entry(self, commit, path):
        raw=self.run('ls-tree','-z',commit,'--',path).stdout
        if not raw: return None
        meta, name=raw.rstrip(b'\0').split(b'\t',1)
        mode,kind,oid=meta.split(b' ')
        if name.decode('utf-8')!=path or kind!=b'blob' or mode!=b'100644':
            raise GitError('画像収録先が通常ファイルではありません: '+path)
        return self.run('cat-file','blob',oid.decode('ascii')).stdout

    def index_entry(self,path):
        raw=self.run('ls-files','--stage','-z','--',path).stdout
        if not raw: return None
        meta,name=raw.rstrip(b'\0').split(b'\t',1)
        mode,oid,stage=meta.split(b' ')
        if name.decode('utf-8')!=path or mode!=b'100644' or stage!=b'0':
            raise GitError('画像のステージ状態が不正です: '+path)
        return self.run('cat-file','blob',oid.decode('ascii')).stdout

    def safe_path(self,path):
        rel=PurePosixPath(path)
        if not re.fullmatch(re.escape(self.prefix)+r'/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{64}\.(?:png|jpg|gif|webp)',path):
            raise GitError('画像収録先が不正です')
        p=self.root
        for part in rel.parts:
            p=p/part
            if p.is_symlink() or p.resolve()!=p:
                raise GitError('画像収録先にリンク・ジャンクションがあります: '+path)
        return p

    def status_paths(self):
        raw=self.run('status','--porcelain=v1','-z','--no-renames','--untracked-files=all').stdout
        paths={}
        for record in raw.split(b'\0'):
            if not record: continue
            status,path=record[:2].decode('ascii'),record[3:].decode('utf-8')
            paths[path]=status
        return paths

    def worktree_fingerprint(self, paths):
        """Fingerprint content, not just filenames, without following symlinks."""
        files={}
        for name,status in sorted(paths.items()):
            p=self.root/name
            if p.is_symlink():
                value='link:'+os.readlink(p)
            elif p.is_file():
                digest=hashlib.sha256()
                with p.open('rb') as f:
                    for block in iter(lambda:f.read(1024*1024),b''): digest.update(block)
                value=digest.hexdigest()+':'+str(p.stat().st_mode)
            elif not p.exists(): value='missing'
            else: raise GitError('ディレクトリ・サブモジュールの変更は自動同期できません: '+name)
            files[name]=[status,value]
        return files

    def pending_paths(self,base,head):
        # Include intermediate additions/deletions, even if net diff is empty.
        paths=set()
        for commit in self.text('rev-list',base+'..'+head).splitlines():
            raw=self.run('diff-tree','--root','-m','--no-commit-id','-r','--no-renames','--name-only','-z',commit).stdout
            paths.update(x.decode('utf-8') for x in raw.split(b'\0') if x)
        return sorted(paths)

    def snapshot(self):
        self.check_state()
        base=self.fetch_head();head=self.head()
        if self.run('merge-base','--is-ancestor',base,head,allowed=(0,1)).returncode:
            raise GitError('リモート側に未取得の変更があります。自動Pullせず投稿を中止します')
        preview=git_commit_preview({'enabled':True,'repository_path':str(self.root),'include_untracked':True},allow_empty=True)
        paths=self.status_paths()
        return dict(base=base,head=head,changes=preview['changes'],files=self.worktree_fingerprint(paths),
                    index=hashlib.sha256(self.run('ls-files','--stage','-z').stdout).hexdigest(),
                    pending=self.pending_paths(base,head),target=list(self.target()),root=str(self.root))

class GitImages:
    def __init__(self,config,transport=request):
        self.git=GitRepo(config);self.target=self.git.target();self.transport=transport

    def validate(self):
        self.git.check_state()
        owner,repo,_=self.target
        # Anonymous metadata lookup: no extra GitHub credential is needed.
        info=self.transport('GitHub','GET',f'https://api.github.com/repos/{owner}/{repo}')
        if info.get('private') is not False or info.get('visibility','public')!='public':
            raise ValueError('画像公開先のGitHubリポジトリはpublicである必要があります')

    def verify_public(self,asset):
        for attempt in range(4):
            try:
                actual=self.transport('Public image','GET',asset.url,raw=True)
                if hashlib.sha256(actual).hexdigest()!=asset.digest:
                    raise ValueError('公開画像の内容が一致しません')
                return
            except ApiError as e:
                if e.status not in (404,None) or attempt==3: raise
                time.sleep(1+attempt)

    def preview(self,assets):
        g=self.git
        if g.target()!=self.target: raise GitError('Git公開先が変更されました')
        g.check_state();head=g.head();new=[];repairs=[]
        owner,repo,branch=self.target
        for a in assets:
            path=a.remote
            if a.url!=f'https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}' or hashlib.sha256(a.content).hexdigest()!=a.digest:
                raise GitError('画像・公開先が一致しません')
            p=g.safe_path(path);committed=g.entry(head,path);index=g.index_entry(path)
            if committed is not None and committed!=a.content:
                raise GitError('同じハッシュ名に異なるデータがあります。上書きしません: '+path)
            if index is not None and index!=a.content:
                raise GitError('画像のステージ内容が異なります。上書きしません: '+path)
            if p.exists() and (not p.is_file() or p.read_bytes()!=a.content):
                raise GitError('収録先に異なるデータがあります。上書きしません: '+path)
            if committed is not None:
                if not p.is_file(): repairs.append((p,a.content))
            else:
                new.append(path)
        # Missing tracked copies are deterministic local materialization, not a Git write.
        # Validate every asset before restoring any, never overwrite existing bytes.
        for p,content in repairs:
            p.parent.mkdir(parents=True,exist_ok=True)
            try:
                with p.open('xb') as f: f.write(content)
            except FileExistsError:
                if not p.is_file() or p.read_bytes()!=content: raise GitError('収録先が処理中に変更されました')
        state=g.snapshot()
        if state['head']!=head: raise GitError('画像確認中にGit HEADが変わりました。再実行してください')
        # Protect previously published immutable images not used by this article.
        # Never silently propagate their deletion or overwrite via full sync.
        managed=re.compile(re.escape(g.prefix)+r'/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{64}\.(?:png|jpg|gif|webp)')
        referenced={a.remote for a in assets}
        excluded=[]
        for path in sorted(set(state['files'])|set(state['pending'])):
            if not managed.fullmatch(path): continue
            published=g.entry(state['base'],path)
            if published is None and path not in referenced:
                # Unrelated unpublished images stay local even when visible or
                # staged normally. Existing unpushed commits cannot be split
                # safely without rewriting history: stop rather than leak them.
                if path in state['pending']:
                    raise GitError('本文外の未公開画像が既存の未同期コミットに含まれています。履歴を変更せず投稿を中止します: '+path)
                excluded.append(path)
            if published is not None:
                p=g.safe_path(path)
                if not p.is_file() or p.read_bytes()!=published:
                    raise GitError('公開済み画像の削除・変更は通常同期できません: '+path)
        state['new']=sorted(new)
        state['excluded_images']=excluded
        if excluded:
            # NUL-based status paths already captured in the approved snapshot;
            # display the actual selected set (including rename sides separately).
            state['changes']=[f'{value[0]} {path}' for path,value in state['files'].items() if path not in excluded]
        return state

    def ensure_all(self,assets,*,approved,message=SUBJECT):
        g=self.git
        # No writes until the complete approved snapshot matches again.
        state=self.preview(assets)
        if state!=approved: raise GitError('確認後にGitの変更内容が変わりました。再実行してください')
        planned={a.remote:a for a in assets};new=state['new']
        for path in new:
            p=g.safe_path(path);p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():
                with p.open('xb') as f: f.write(planned[path].content)
            elif p.read_bytes()!=planned[path].content:
                raise GitError('画像収録先が処理中に変更されました: '+path)
        # Ensure only the planned image additions appeared during copying.
        current=g.status_paths();other={p:v for p,v in current.items() if p not in new}
        if g.worktree_fingerprint(other)!={p:v for p,v in state['files'].items() if p not in new} or g.head()!=state['head'] or hashlib.sha256(g.run('ls-files','--stage','-z').stdout).hexdigest()!=state['index']:
            raise GitError('確認後にGitの変更内容が変わりました。再実行してください')
        head=state['head'];base=state['base'];excluded=set(state['excluded_images'])
        selected=(set(state['files'])|set(new))-excluded
        staged_tree=None
        # Only explicitly approved image paths bypass ignore. Other drafts stay ignored.
        for path in new:
            g.run('add','-f','--',path)
        if current or new:
            # Reuse Launch's full repository Add / Commit operation.
            def check_staged():
                nonlocal staged_tree
                if g.head()!=state['head'] or g.target()!=self.target:
                    raise GitError('Git状態が変わりました。コミットしません')
                raw=g.run('diff','--cached','--name-only','--no-renames','-z').stdout
                staged={p.decode('utf8') for p in raw.split(b'\0') if p}
                if not (staged-excluded).issubset(selected):
                    raise GitError('未承認ファイルがステージされています。コミットしません')
                # Worktree bytes of every approved non-image file must still match.
                actual=g.worktree_fingerprint({p:v[0] for p,v in state['files'].items() if p not in new})
                if actual!={p:v for p,v in state['files'].items() if p not in new}:
                    raise GitError('確認後にファイル内容が変わりました。コミットしません')
                for path,a in planned.items():
                    if g.index_entry(path)!=a.content:
                        raise GitError('Gitのフィルター等で画像内容が変わりました。コミットしません: '+path)
                if excluded:
                    # --only re-reads selected worktree paths; record the
                    # checked index tree and compare the commit before Push.
                    staged_tree=g.text('write-tree')
            committed=commit_tracked_changes(g.root,message,include_untracked=True,allow_empty=True,before_commit=check_staged,
                                             selected_paths=selected if excluded else None)
            head=g.head()
            parents=g.text('rev-list','--parents','-n','1',head).split()
            if committed and parents != [head,state['head']]: raise GitError('コミット履歴が変化しました。Pushしません')
            raw=g.run('diff','--name-only','--no-renames','-z',state['head'],head).stdout
            changed={p.decode('utf-8') for p in raw.split(b'\0') if p}
            if not changed.issubset(selected):
                raise GitError('未承認のファイルがコミットに含まれています。Pushしません')
            if committed and staged_tree is not None:
                raw=g.run('diff','--name-only','--no-renames','-z',staged_tree,head).stdout
                if not {p.decode('utf-8') for p in raw.split(b'\0') if p}.issubset(excluded):
                    raise GitError('確認済みステージ内容とコミット内容が異なります。Pushしません')
        for path,a in planned.items():
            if g.entry(head,path)!=a.content:
                raise GitError('Gitのフィルター等で画像内容が変わりました。Pushしません: '+path)
        if head!=base:
            g.check_state()
            if g.head()!=head or g.target()!=self.target or g.fetch_head()!=base:
                raise GitError('Gitの状態が処理中に変更されました。Pushしません')
            g.run('push','--no-follow-tags','--recurse-submodules=no',g.remote,head+':refs/heads/'+g.branch)
        for a in assets: self.verify_public(a)
        return set(new)
