"""Bounded subprocess and fixture commit helpers."""
import subprocess

def run(cmd, cwd):
    p=subprocess.run(cmd,cwd=cwd,text=True,capture_output=True,timeout=30)
    if p.returncode: raise ValueError('COMMAND_FAILED '+repr(cmd)+'\n'+p.stdout+p.stderr)
    return p.stdout

def commit(p, msg):
    run(['git','add','.'],p); run(['git','commit','-m',msg],p)
    return run(['git','rev-parse','HEAD'],p).strip()
