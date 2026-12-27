#!/usr/bin/env python3
"""Panneau local Roomba i7. Aucun accès cloud, aucune commande automatique."""
import argparse, ipaddress, json, socket, ssl, struct, subprocess, sys, time
from datetime import datetime
import threading

ATTRS = ["application", "tress-roomba", "device", "roomba-i7"]
ACTIONS = {"start":"Démarrer", "pause":"Pause", "resume":"Reprendre", "stop":"Arrêter", "dock":"Retour à la base"}
PHASES = {"charge":"En charge", "run":"Nettoyage", "stop":"À l’arrêt", "pause":"En pause",
          "hmUsrDock":"Retour à la base", "hmMidMsn":"Retour pour recharge", "hmPostMsn":"Retour à la base",
          "stuck":"Bloqué", "idle":"En attente", "evac":"Vidage"}
ACTIVE = {"run", "resume"}
DOCKED = {"charge"}
RETURNING = {"hmUsrDock", "hmMidMsn", "hmPostMsn"}

class RobotError(Exception):
    pass

def get_credentials():
    try:
        p = subprocess.run(["secret-tool","lookup",*ATTRS], capture_output=True, timeout=15, check=True)
        d = json.loads(p.stdout)
        if not isinstance(d,dict) or not all(isinstance(d.get(k),str) and d[k] for k in ("blid","password","ip")):
            raise ValueError()
        return d
    except (OSError,ValueError,subprocess.SubprocessError):
        raise RobotError("Clé locale indisponible. Vérifie que le trousseau KDE est déverrouillé.") from None

def device_id(info):
    return info.get("robotid") or info.get("blid") or str(info.get("hostname","")).partition("-")[2]

def private_ipv4(address):
    ip=ipaddress.IPv4Address(address)
    return any(ip in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))

def discover(credentials):
    """Match the enrolled BLID, including when DHCP changes the local IP."""
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as d:
        d.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
        d.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        d.bind(("",5678))
        d.sendto(b"irobotmcs",("255.255.255.255",5678))
        if private_ipv4(credentials["ip"]):
            d.sendto(b"irobotmcs",(credentials["ip"],5678))
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            d.settimeout(max(.05,deadline-time.monotonic()))
            try: raw, peer=d.recvfrom(8192)
            except TimeoutError: break
            try:
                info=json.loads(raw)
                if (isinstance(info,dict) and private_ipv4(peer[0])
                    and device_id(info)==credentials["blid"]
                    and info.get("sku")==credentials.get("sku")):
                    return peer[0],str(info.get("robotname","Roomba"))
            except (ValueError,TypeError): continue
    raise RobotError("Roomba non détecté. Vérifie qu’il est connecté au même réseau local.")

def enc(value):
    return struct.pack("!H",len(value))+value

def packet(header,body):
    n=len(body); out=bytearray([header])
    while True:
        digit=n%128;n//=128;out.append(digit|(128 if n else 0))
        if not n:return bytes(out)+body

def exact(s,n):
    out=bytearray()
    while len(out)<n:
        part=s.recv(n-len(out))
        if not part:raise EOFError()
        out.extend(part)
    return bytes(out)

def receive(s):
    head=exact(s,1)[0]; n=0;m=1
    for _ in range(4):
        b=exact(s,1)[0];n+=(b&127)*m
        if not b&128:
            if n>2*1024*1024:raise RobotError("Message MQTT trop volumineux.")
            return head,exact(s,n)
        m*=128
    raise RobotError("Message MQTT invalide.")

def connect_frame(uid,pw):
    return packet(0x10,enc(b"MQTT")+b"\x04\xc2\x00\x1e"+enc(uid)+enc(uid)+enc(pw))

def command_frame(action, now=None):
    if action not in ACTIONS:raise RobotError("Commande non reconnue.")
    body=json.dumps({"command":action,"time":int(time.time() if now is None else now),"initiator":"localApp"},
                    separators=(",",":")).encode()
    return packet(0x30,enc(b"cmd")+body)

def collect_fields(data, state):
    if not isinstance(data,dict):return
    for k,v in data.items():
        if k=="batPct" and type(v) is int and 0<=v<=100:state[k]=v
        elif k in ("phase","cycle") and isinstance(v,str):state[k]=v
        elif k=="error" and type(v) is int:state[k]=v
        elif k=="binFull" and type(v) is bool:state[k]=v
        elif k=="bin" and isinstance(v,dict) and type(v.get("full")) is bool:state["binFull"]=v["full"]
        elif isinstance(v,dict):collect_fields(v,state)

def read_state(s,seconds=8,until=None):
    state={};deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        s.settimeout(max(.05,min(3,deadline-time.monotonic())))
        try: h,b=receive(s)
        except TimeoutError: break
        if h>>4!=3 or len(b)<2:continue
        n=int.from_bytes(b[:2],"big");qos=(h>>1)&3;off=2+n+(2 if qos else 0)
        if off>len(b):continue
        if qos==1:s.sendall(packet(0x40,b[2+n:2+n+2]))
        try:collect_fields(json.loads(b[off:]),state)
        except (ValueError,UnicodeError):continue
        if until:
            if until(state):break
        elif "batPct" in state and "phase" in state:break
    return state

def confirms(action,state):
    p=state.get("phase")
    if action in ("start","resume"):return p in ACTIVE
    if action in ("pause","stop"):return p in {"stop","pause","idle"}
    if action=="dock":return p in RETURNING|DOCKED
    return False

def run_operation(action=None):
    """No mutation without an explicit action, no blind retransmission."""
    c=get_credentials()
    try:
        ip,name=discover(c)
        tls=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # Legacy i7 uses a self-signed certificate. LAN only; match enrolled BLID first.
        tls.check_hostname=False;tls.verify_mode=ssl.CERT_NONE
        with socket.create_connection((ip,8883),timeout=5) as raw:
            with tls.wrap_socket(raw,server_hostname=None) as s:
                s.settimeout(5);s.sendall(connect_frame(c["blid"].encode(),c["password"].encode()))
                h,b=receive(s)
                if h!=0x20 or len(b)!=2 or b[1]!=0:raise RobotError("Authentification refusée.")
                s.sendall(packet(0x82,b"\x00\x01"+enc(b"#")+b"\x00"))
                state=read_state(s);notice="État actualisé."
                if action:
                    if "phase" not in state:raise RobotError("État du robot inconnu. Aucune commande envoyée.")
                    if action=="dock" and state["phase"] in DOCKED|RETURNING:
                        notice="Le robot est déjà à la base ou en train d’y retourner."
                    else:
                        if action=="dock" and state["phase"] in ACTIVE:
                            s.sendall(command_frame("pause"))
                            paused=read_state(s,5,lambda x: confirms("pause",x))
                            state.update(paused)
                            if not confirms("pause",paused):
                                return name,state,"Pause envoyée, mais non confirmée. Retour non envoyé."
                        s.sendall(command_frame(action))
                        notice=f"{ACTIONS[action]} : commande envoyée, résultat non confirmé."
                        after=read_state(s,8,lambda x:confirms(action,x))
                        state.update(after)
                        if confirms(action,after):notice=f"{ACTIONS[action]} : nouvel état confirmé."
                s.sendall(b"\xe0\x00")
                return name,state,notice
    except RobotError:raise
    except (OSError,EOFError,ValueError,KeyError):
        raise RobotError("Connexion interrompue. Vérifie le Wi-Fi et ferme l’application iRobot si nécessaire. Si tu as demandé une action, ne la relance pas avant d’avoir vérifié l’état du robot.") from None

def phase_label(state):
    p=state.get("phase")
    return PHASES.get(p, "État non reçu" if p is None else f"État : {p}")

APP_ID = "aspirateur-robot-kde"

def configure_application(app):
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtGui import QIcon
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName("Aspirateur Robot KDE")
    app.setDesktopFileName(APP_ID)
    icon = QIcon.fromTheme(APP_ID)
    if icon.isNull() or icon.pixmap(32, 32).isNull():
        path = QStandardPaths.locate(QStandardPaths.StandardLocation.GenericDataLocation, f"icons/hicolor/scalable/apps/{APP_ID}.svg")
        if path:
            icon = QIcon(path)
    app.setWindowIcon(icon)

def gui():
    try:
        from PySide6.QtCore import Qt, QObject, Signal, QThread, Slot
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication,QWidget,QLabel,QPushButton,QProgressBar,QGridLayout,QVBoxLayout,QHBoxLayout,QMessageBox
    except ImportError:
        print("PySide6 est nécessaire au panneau KDE. Installe le paquet Fedora python3-pyside6.",file=sys.stderr)
        return 2
    class Worker(QObject):
        done=Signal(object);failed=Signal(str)
        def __init__(self,action):super().__init__();self.action=action
        @Slot()
        def work(self):
            try:self.done.emit(run_operation(self.action))
            except RobotError as e:self.failed.emit(str(e))
            except Exception:self.failed.emit("Erreur inattendue. Aucune relance automatique.")
    class Panel(QWidget):
        def __init__(self):
            super().__init__();self.setWindowTitle("Aspirateur Robot KDE");self.resize(510,290)
            self.state={};self.thread=None;self.worker=None
            l=QVBoxLayout(self);l.setSpacing(12);l.setContentsMargins(20,18,20,16)
            heading=QHBoxLayout();title=QLabel("Roomba i7");f=title.font();f.setPointSize(f.pointSize()+7);f.setBold(True);title.setFont(f)
            heading.addWidget(title);heading.addStretch();self.refresh=QPushButton("Actualiser");self.refresh.setIcon(QIcon.fromTheme("view-refresh"));heading.addWidget(self.refresh);l.addLayout(heading)
            self.status=QLabel("Aucune mesure pour l’instant");self.status.setWordWrap(True);l.addWidget(self.status)
            row=QHBoxLayout();row.addWidget(QLabel("Batterie"));self.bat=QProgressBar();self.bat.setRange(0,100);self.bat.reset();row.addWidget(self.bat,1);l.addLayout(row)
            self.details=QLabel("Bac et défauts : non renseignés");self.details.setWordWrap(True);l.addWidget(self.details)
            grid=QGridLayout();self.buttons={}
            icons={"start":"media-playback-start","pause":"media-playback-pause","resume":"media-playback-start","stop":"media-playback-stop","dock":"go-home"}
            for i,(action,label) in enumerate(ACTIONS.items()):
                b=QPushButton(label);b.setIcon(QIcon.fromTheme(icons[action]));b.setMinimumHeight(36)
                b.clicked.connect(lambda checked=False,a=action:self.request(a));grid.addWidget(b,i//2,i%2,1,2 if action=="dock" else 1);self.buttons[action]=b
            l.addLayout(grid);self.message=QLabel("Connexion locale • Aucun nettoyage automatique");self.message.setWordWrap(True);l.addWidget(self.message)
            l.addStretch();self.refresh.clicked.connect(lambda:self.request())
            self.enable();self.request()
        def enable(self):
            busy=self.thread is not None
            self.refresh.setEnabled(not busy)
            valid="phase" in self.state
            for b in self.buttons.values():b.setEnabled(not busy and valid)
        def request(self,action=None):
            if self.thread is not None:return
            if action and QMessageBox.question(self,"Confirmer l’action",f"{ACTIONS[action]} le Roomba ?",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            self.message.setText("Connexion au robot…");self.thread=QThread();self.worker=Worker(action);self.worker.moveToThread(self.thread)
            self.thread.started.connect(self.worker.work);self.worker.done.connect(self.result);self.worker.failed.connect(self.error)
            self.worker.done.connect(self.thread.quit);self.worker.failed.connect(self.thread.quit)
            self.thread.finished.connect(self.worker.deleteLater);self.thread.finished.connect(self.finished)
            self.thread.start();self.enable()
        @Slot(object)
        def result(self,r):
            name,self.state,notice=r
            self.status.setText(f"{name} · {phase_label(self.state)}")
            if "batPct" in self.state:self.bat.setValue(self.state["batPct"])
            else:self.bat.reset()
            err=self.state.get("error");binfull=self.state.get("binFull")
            self.details.setText("Bac : "+("plein" if binfull else "non plein" if binfull is False else "non renseigné")+"  •  "+("Défaut : aucun" if err==0 else f"Code défaut : {err}" if err is not None else "Défaut : non renseigné"))
            self.message.setText(notice+"  "+datetime.now().strftime("%H:%M:%S"))
        @Slot(str)
        def error(self,message):
            self.state={};self.bat.reset();self.status.setText("État non vérifié");self.details.setText("—");self.message.setText(message)
        @Slot()
        def finished(self):
            t=self.thread;self.thread=None;self.worker=None;t.deleteLater();self.enable()
        def closeEvent(self,event):
            if self.thread is not None:
                self.message.setText("Attends la fin de la connexion avant de fermer.");event.ignore()
            else:event.accept()
    app=QApplication(sys.argv);configure_application(app);p=Panel();p.show();return app.exec()

def main():
    parser=argparse.ArgumentParser(description="Panneau local Roomba i7")
    parser.add_argument("--status",action="store_true",help="Lire l’état sans interface et sans commande")
    args=parser.parse_args()
    if args.status:
        try:
            name,state,notice=run_operation()
            print(json.dumps({"nom":name,"etat":phase_label(state),"donnees":state},ensure_ascii=False));return 0
        except RobotError as e:print(e,file=sys.stderr);return 1
    return gui()
if __name__=="__main__":sys.exit(main())
