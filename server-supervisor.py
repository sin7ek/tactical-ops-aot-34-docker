#!/usr/bin/env python3
"""Supervise the engine and optional LAN editor without Docker socket access."""
import os
import signal
import subprocess
import sys
import time

def main():
    if len(sys.argv)<4:
        raise SystemExit('usage: supervisor SYSTEM INI ENGINE [ARGS...]')
    system, ini = sys.argv[1:3]
    requested = False
    def stop(signum, frame):
        nonlocal requested
        requested = True
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGUSR1):
        signal.signal(sig,stop)
    editor_env = dict(os.environ, WEBADMIN_SUPERVISOR_PID=str(os.getpid()))
    engine_env = dict(os.environ)
    for k in ('WEBADMIN_USER','WEBADMIN_PASSWORD','WEBADMIN_SUPERVISOR_PID'):
        engine_env.pop(k,None)
    engine = subprocess.Popen(sys.argv[3:],env=engine_env)
    editor = None
    try:
        editor = subprocess.Popen([sys.executable,'/opt/webadmin-config.py','serve',
                                   '--system',system,'--ini',ini],env=editor_env)
        while not requested and engine.poll() is None:
            time.sleep(.2)
        if requested:
            print('Controlled server shutdown requested',flush=True)
        return 0 if requested else (engine.returncode or 0)
    finally:
        if editor is not None and editor.poll() is None:
            editor.terminate()
        if engine.poll() is None:
            engine.terminate()
            try:
                engine.wait(timeout=7)
            except subprocess.TimeoutExpired:
                engine.kill()
                engine.wait()
        if editor is not None:
            try:
                editor.wait(timeout=1)
            except subprocess.TimeoutExpired:
                editor.kill()
                editor.wait()

if __name__ == '__main__':
    sys.exit(main())
