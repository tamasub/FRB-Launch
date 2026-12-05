"""Legacy compatibility entry point; implementation is in the production location."""
from pathlib import Path
import runpy, sys
_target=Path(__file__).resolve().parents[3]/'src/blog/upgrade_document.py'
sys.path.insert(0,str(_target.parent))
if __name__=='__main__':
    runpy.run_path(str(_target),run_name='__main__')
