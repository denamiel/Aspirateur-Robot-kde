#!/usr/bin/python3
"""Interface locale JSON du plasmoïde. Aucun secret en sortie ; aucun accès cloud."""
import argparse
import fcntl
import json
import os
import runpy
import sys
import time

ACTIONS = ("start", "pause", "resume", "stop", "dock")

def handle(backend, action):
    if action is not None and action not in ACTIONS:
        raise ValueError("Commande non reconnue.")
    name, state, notice = backend["run_operation"](action)
    battery = state.get("batPct")
    return {"ok": "phase" in state, "name": name, "status": backend["phase_label"](state),
            "battery": battery if type(battery) is int and 0 <= battery <= 100 else -1,
            "message": notice}

def main(argv=None):
    parser = argparse.ArgumentParser(description="Interface du widget Aspirateur Robot KDE")
    parser.add_argument("--action", choices=ACTIONS, help="Commande explicitement choisie")
    args = parser.parse_args(argv)
    try:
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if not runtime or not os.path.isdir(runtime):
            raise RuntimeError("Session KDE indisponible.")
        lock = os.open(os.path.join(runtime, "aspirateur-robot-kde-widget.lock"),
                       os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            backend = runpy.run_path("/usr/bin/aspirateur-robot-kde")
            output = handle(backend, args.action)
        finally:
            os.close(lock)
    except BlockingIOError:
        output = {"ok": False, "message": "Une autre connexion du widget est en cours."}
    except Exception as exc:
        # Never disclose arbitrary exception messages (which could contain credentials).
        if "backend" in locals() and isinstance(exc, backend["RobotError"]):
            message = str(exc)
        else:
            message = "Connexion indisponible. Aucune relance automatique."
        output = {"ok": False, "message": message}
    print(json.dumps(output, ensure_ascii=False))
    return 0 if output.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
