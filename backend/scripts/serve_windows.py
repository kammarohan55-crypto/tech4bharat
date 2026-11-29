"""Windows sign-in task. The supervisor uses only the standard library of the base Python."""

import argparse
import os
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def serve(port: int, supervisor_pid: int) -> None:
    import _winapi

    import uvicorn  # available in the project venv

    try:
        parent = _winapi.OpenProcess(_winapi.SYNCHRONIZE, False, supervisor_pid)
    except ProcessLookupError:
        return
    server = uvicorn.Server(uvicorn.Config("maaru.api.prod:app", host="127.0.0.1", port=port))

    def on_supervisor_exit():
        # A process handle remains tied to this instance even if Windows reuses its PID.
        _winapi.WaitForSingleObject(parent, _winapi.INFINITE)
        _winapi.CloseHandle(parent)
        server.should_exit = True

    threading.Thread(target=on_supervisor_exit, daemon=True).start()
    server.run()


def supervise(port: int) -> None:
    python = ROOT / "backend/.venv/Scripts/python.exe"
    while True:
        with subprocess.Popen(
            [str(python), __file__, "--supervisor-pid", str(os.getpid()), "--port", str(port)],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ) as worker:
            worker.wait()
        time.sleep(5)  # avoid a hot restart loop when a dependency or port is unavailable


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--supervisor-pid", type=int)
    args = parser.parse_args()
    if args.supervisor_pid is not None:
        serve(args.port, args.supervisor_pid)
    else:
        supervise(args.port)
