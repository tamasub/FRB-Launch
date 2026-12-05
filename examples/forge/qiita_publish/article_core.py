"""Compatibility import; use the single production implementation."""
from pathlib import Path
import sys
_path=Path(__file__).resolve().parents[3]/'src/blog'/Path(__file__).name
sys.path.insert(0,str(_path.parent))
__file__=str(_path)
exec(compile(_path.read_bytes(),str(_path),'exec'))
