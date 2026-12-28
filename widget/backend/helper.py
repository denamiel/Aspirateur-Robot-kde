#!/usr/bin/python3
"""Interface locale JSON du plasmoïde. Aucun secret en sortie ; aucun accès cloud."""
import argparse
import json
import runpy
import sys

ACTIONS = ("start", "pause", "resume", "stop", "dock")

def handle(backend, action, *, manual_refresh=False):
    if action is not None and action not in ACTIONS:
        raise ValueError("Commande non reconnue.")
    result = backend["run_operation"](action,manual_refresh=True) if manual_refresh and action is None else backend["run_operation"](action)
    name, state, notice = result
    outcome = getattr(result, "outcome", "read" if action is None else "unconfirmed")
    # A legacy or ambiguous action result must never reactivate controls.
    valid = outcome in ("read", "observed", "already") and "phase" in state
    battery = state.get("batPct") if valid else None
    return {"ok": valid, "name": name, "status": backend["phase_label"](state) if valid else "État non vérifié",
            "battery": battery if type(battery) is int and 0 <= battery <= 100 else -1,
            "message": notice, "outcome": outcome}

def main(argv=None):
    parser = argparse.ArgumentParser(description="Interface du widget Aspirateur Robot KDE")
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--action", choices=ACTIONS, help="Commande explicitement choisie")
    group.add_argument("--automatic",action="store_true",help="Lecture périodique sans levée du verrou d’incertitude")
    group.add_argument("--manual-refresh",action="store_true",help="Actualisation explicite après vérification")
    args = parser.parse_args(argv)
    try:
        # Both the app/CLI and this helper enter the same locking backend.
        backend = runpy.run_path("/usr/bin/aspirateur-robot-kde")
        output = handle(backend, args.action,manual_refresh=args.manual_refresh)
    except Exception as exc:
        # Never disclose arbitrary exception messages (which could contain credentials).
        if "backend" in locals() and isinstance(exc, backend["RobotError"]):
            message = str(exc)
        else:
            message = "Connexion indisponible. Aucune relance automatique."
        not_sent_type = backend.get("OperationNotSent") if "backend" in locals() else None
        proved_not_sent = isinstance(not_sent_type, type) and isinstance(exc, not_sent_type)
        output = {"ok": False, "message": message, "outcome": "not_sent" if args.action is None or proved_not_sent else "unconfirmed"}
    print(json.dumps(output, ensure_ascii=False))
    return 0 if output.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
