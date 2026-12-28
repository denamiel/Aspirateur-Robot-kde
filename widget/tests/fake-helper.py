#!/usr/bin/python3
"""Only installed in a disposable CI test container, never packaged."""
import json,os,sys
args=sys.argv[1:]
with open(os.environ["ASPIRATEUR_TEST_LOG"],"a") as log:
    log.write(json.dumps(args)+"\n")
if args[:1]==["--action"]:
    if args[1:]==["stop"]:
        print(json.dumps({"ok":False,"outcome":"not_sent","message":"Connexion occupée, aucune commande envoyée."}))
        sys.exit(1)
    print(json.dumps({"ok":False,"name":"Robot test","status":"État non vérifié","battery":-1,"outcome":"unconfirmed","message":"Commande non confirmée. Actualise manuellement."}))
    sys.exit(1)
print(json.dumps({"ok":True,"name":"Robot test","status":"Nettoyage","battery":80,"outcome":"read","message":"État actualisé."}))
