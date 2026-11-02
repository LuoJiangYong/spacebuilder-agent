"""Fault injection only: fail the actual builder launch once; all native reads remain real."""
import runpy
import subprocess
import sys
from pathlib import Path

script=Path(sys.argv[1]).resolve();args=sys.argv[2:];original=subprocess.run
def injected(command,*a,**kw):
    if any(str(c).endswith('build_space.py') for c in command) and '--base' in command:
        return subprocess.CompletedProcess(command,1,stdout='INJECTED_BUILDER_FAILURE',stderr='')
    return original(command,*a,**kw)
subprocess.run=injected;sys.path.insert(0,str(script.parent));sys.argv=[str(script),*args]
runpy.run_path(str(script),run_name='__main__')
