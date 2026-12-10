"""Import shim (this release only): the production scripts in this folder sat beside code/utils.py and simply did
`from utils import *`. Here utils.py lives in <repo>/code/, so this one-file shim loads it and re-exports its names."""
import importlib.util as _ilu, sys as _sys
from pathlib import Path as _Path
_path = _Path(__file__).resolve().parents[1] / 'code' / 'utils.py'
_spec = _ilu.spec_from_file_location('disrupt_utils', _path)
_mod = _ilu.module_from_spec(_spec); _sys.modules.setdefault('disrupt_utils', _mod); _spec.loader.exec_module(_mod)
globals().update({k: v for k, v in vars(_mod).items() if not k.startswith('__')})
