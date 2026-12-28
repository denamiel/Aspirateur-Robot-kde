#!/usr/bin/env python3
"""Panneau local Roomba i7. Aucun accès cloud, aucune commande automatique."""
import argparse, fcntl, hashlib, hmac, ipaddress, json, os, queue, secrets, socket, ssl, stat, struct, subprocess, sys, threading, time
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime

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

class OperationNotSent(RobotError):
    """The local operation could not start; no connection or command attempted."""

class OperationResult:
    # Keep the three-value iterable for an already-installed legacy widget.
    # On uncertainty, state contains no old phase or battery.
    def __init__(self, name, state, notice, outcome):
        self.name, self.state, self.notice, self.outcome = name, state, notice, outcome

    def __iter__(self):
        return iter((self.name, self.state, self.notice))


@contextmanager
def operation_lock(wait_seconds=2.0):
    # Separate from the legacy widget-only lock, so an old helper that loads
    # the new backend cannot deadlock on its own outer lock.
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    directory = fd = None
    try:
        directory = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise OperationNotSent("Répertoire de session non privé. Aucune connexion ouverte.")
        fd = os.open("aspirateur-robot-kde-operation.lock",
                     os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, 0o600, dir_fd=directory)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
            raise OperationNotSent("Verrou de session invalide. Aucune connexion ouverte.")
        # Wait only for the local lock, before discovery or any traffic.
        # There is no retry/replay of a command once it may have been sent.
        deadline = time.monotonic() + min(2.0, max(0.0, wait_seconds))
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise OperationNotSent("Une autre connexion Aspirateur Robot KDE est en cours. Aucune commande envoyée ; attends sa fin et actualise.") from None
                time.sleep(min(0.05, remaining))
    except OSError:
        if fd is not None: os.close(fd)
        if directory is not None: os.close(directory)
        raise OperationNotSent("Verrou de session indisponible. Aucune connexion ouverte.") from None
    except BaseException:
        if fd is not None: os.close(fd)
        if directory is not None: os.close(directory)
        raise
    try:
        yield
    finally:
        os.close(fd)
        os.close(directory)


def pin_filename(credentials):
    # Bind the pin to the enrolled robot rather than its changeable DHCP address.
    identity = json.dumps([credentials["blid"], credentials.get("sku")], separators=(",", ":")).encode()
    return hashlib.sha256(identity).hexdigest() + ".sha256"


def pin_directory(create=False):
    folder = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "aspirateur-robot-kde"
    if create:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        if not create: return None
        raise
    info = os.fstat(fd)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        os.close(fd)
        raise RobotError("Dossier d’empreinte TLS non privé.")
    return fd


def normalize_fingerprint(value):
    if not isinstance(value, str):
        raise RobotError("Empreinte TLS SHA-256 invalide.")
    value = value.strip().replace(":", "").lower()
    if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
        raise RobotError("Empreinte TLS SHA-256 invalide.")
    return value


def read_pin(credentials):
    directory = fd = None
    try:
        directory = pin_directory()
        if directory is None: return None
        try:
            fd = os.open(pin_filename(credentials), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            return None
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 128:
            raise RobotError("Fichier d’empreinte TLS non privé ou invalide.")
        return normalize_fingerprint(os.read(fd, 128).decode("ascii"))
    except (OSError, UnicodeError):
        raise RobotError("Empreinte TLS enregistrée illisible. Aucune connexion ouverte.") from None
    finally:
        if fd is not None: os.close(fd)
        if directory is not None: os.close(directory)


def write_pin(credentials, fingerprint, *, replace=False):
    fingerprint = normalize_fingerprint(fingerprint)
    directory = fd = None
    temporary = ".pin-" + secrets.token_hex(16)
    try:
        directory = pin_directory(create=True)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                     0o600, dir_fd=directory)
        data = (fingerprint + "\n").encode("ascii")
        if os.write(fd, data) != len(data): raise OSError("short write")
        os.fsync(fd)
        os.close(fd); fd = None
        filename = pin_filename(credentials)
        if replace:
            os.replace(temporary, filename, src_dir_fd=directory, dst_dir_fd=directory)
        else:
            # Publish a new pin atomically, never replacing an existing one.
            os.link(temporary, filename, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        os.fsync(directory)
    except OSError:
        raise RobotError("Impossible d’enregistrer l’empreinte TLS. Vérifie les permissions, puis réessaie.") from None
    finally:
        if fd is not None: os.close(fd)
        if directory is not None:
            try: os.unlink(temporary, dir_fd=directory)
            except OSError: pass
            finally: os.close(directory)


def pending_filename(credentials):
    return pin_filename(credentials).replace(".sha256",".pending")


def pending_exists(credentials):
    directory=fd=None
    try:
        directory=pin_directory()
        if directory is None:return False
        try:
            fd=os.open(pending_filename(credentials),os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK,dir_fd=directory)
        except FileNotFoundError:return False
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o600:
            raise RobotError("Marqueur de commande non vérifiée invalide. Aucune commande envoyée.")
        return True
    except OSError:
        raise RobotError("Impossible de vérifier le marqueur de commande. Aucune commande envoyée.") from None
    finally:
        if fd is not None:os.close(fd)
        if directory is not None:os.close(directory)


def mark_pending(credentials,action):
    # Persist before any attempted mutation, including if the helper or host dies.
    # O_EXCL prevents replacement of a previous unresolved attempt.
    directory=fd=None
    try:
        directory=pin_directory(create=True)
        fd=os.open(pending_filename(credentials),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=directory)
        data=(action+"\n").encode("ascii")
        if os.write(fd,data)!=len(data):raise OSError("short write")
        os.fsync(fd)
        os.fsync(directory)
    except OSError:
        raise RobotError("Impossible d’enregistrer la tentative de commande. Aucune nouvelle commande envoyée ; actualise manuellement.") from None
    finally:
        if fd is not None:os.close(fd)
        if directory is not None:os.close(directory)


def clear_pending(credentials):
    # Called only under operation_lock after a compatible fresh observation,
    # or an explicit read of the currently authenticated robot.
    if not pending_exists(credentials):return
    directory=None
    try:
        directory=pin_directory()
        os.unlink(pending_filename(credentials),dir_fd=directory)
        os.fsync(directory)
    except OSError:
        raise RobotError("Impossible de libérer le marqueur de commande. Actualise manuellement.") from None
    finally:
        if directory is not None:os.close(directory)


def peer_fingerprint(s):
    cert = s.getpeercert(binary_form=True)
    if not cert:
        raise RobotError("Certificat TLS du robot absent. Aucune clé envoyée.")
    return hashlib.sha256(cert).hexdigest()


@contextmanager
def robot_tls(ip):
    if not private_ipv4(ip):
        raise RobotError("Adresse du robot hors réseau local autorisé.")
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    # This device's certificate is self-signed. The TLS handshake alone
    # does not authenticate it: the caller must check the independently
    # enrolled exact DER certificate hash before sending MQTT credentials.
    tls.check_hostname=False
    tls.verify_mode=ssl.CERT_NONE
    with socket.create_connection((ip,8883),timeout=5) as raw:
        with tls.wrap_socket(raw,server_hostname=None) as s:
            s.settimeout(5)
            yield s


def inspect_or_enroll(fingerprint=None, *, replace=False):
    # There is intentionally no CONNECT or MQTT write on this path.
    expected = normalize_fingerprint(fingerprint) if fingerprint is not None else None
    try:
        with operation_lock():
            credentials=get_credentials()
            old=read_pin(credentials) if expected is not None else None
            if old is not None and old != expected and not replace:
                raise RobotError("Une empreinte est déjà enregistrée. Le renouvellement exige --remplacer-empreinte.")
            ip,_=discover(credentials)
            with robot_tls(ip) as s:
                observed=peer_fingerprint(s)
                if expected is None: return observed
                if not hmac.compare_digest(observed,expected):
                    raise RobotError("L’empreinte présentée ne correspond pas à celle vérifiée. Aucune clé envoyée.")
            if old != expected:
                write_pin(credentials,expected,replace=old is not None)
            return expected
    except (OSError,EOFError,ValueError,KeyError):
        raise RobotError("Impossible de lire le certificat du robot. Aucune clé ni commande envoyée.") from None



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
                    return peer[0],str(info.get("robotname","Roomba"))[:80]
            except (ValueError,TypeError): continue
    raise RobotError("Roomba non détecté. Vérifie qu’il est connecté au même réseau local.")

def enc(value):
    return struct.pack("!H",len(value))+value

def packet(header,body):
    n=len(body); out=bytearray([header])
    while True:
        digit=n%128;n//=128;out.append(digit|(128 if n else 0))
        if not n:return bytes(out)+body

def exact(s,n,deadline=None):
    out=bytearray()
    while len(out)<n:
        if deadline is not None:
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError()
            s.settimeout(remaining)
        part=s.recv(n-len(out))
        if not part:raise EOFError()
        out.extend(part)
    return bytes(out)


def receive(s,deadline=None):
    head=exact(s,1,deadline)[0]; n=0;m=1
    for _ in range(4):
        b=exact(s,1,deadline)[0];n+=(b&127)*m
        if not b&128:
            if n>2*1024*1024:raise RobotError("Message MQTT trop volumineux.")
            return head,exact(s,n,deadline)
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
    # Accept the live reported shadow or the direct reported fields, not
    # desired state, historical missions or arbitrary nested JSON.
    if "state" in data:
        data=data["state"]
        if not isinstance(data,dict):return
        if "reported" in data:
            data=data["reported"]
        elif "desired" in data:return
    elif "reported" in data:
        data=data["reported"]
    if not isinstance(data,dict):return
    battery=data.get("batPct")
    if type(battery) is int and 0<=battery<=100:state["batPct"]=battery
    if type(data.get("binFull")) is bool:state["binFull"]=data["binFull"]
    elif isinstance(data.get("bin"),dict) and type(data["bin"].get("full")) is bool:
        state["binFull"]=data["bin"]["full"]
    mission=data.get("cleanMissionStatus",data)
    if not isinstance(mission,dict):return
    for key in ("phase","cycle"):
        value=mission.get(key)
        if isinstance(value,str) and 0<len(value)<=64:state[key]=value
    if type(mission.get("error")) is int:state["error"]=mission["error"]


def read_state(s,seconds=8,until=None,*,fresh_only=False):
    state={};deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        # For post-command observation, allow the full bounded observation
        # period; a short quiet interval does not prove command failure.
        read_deadline=deadline if until else min(deadline,time.monotonic()+3)
        try: h,b=receive(s,read_deadline)
        except TimeoutError: break
        if h>>4!=3 or len(b)<2:continue
        n=int.from_bytes(b[:2],"big");qos=(h>>1)&3;off=2+n+(2 if qos else 0)
        if not n or qos not in (0,1) or off>len(b):continue
        if qos==1:
            remaining=deadline-time.monotonic()
            if remaining<=0: break
            s.settimeout(remaining)
            s.sendall(packet(0x40,b[2+n:2+n+2]))
        # Retained updates belong to the subscription's initial snapshot,
        # not a fresh observation after sending a command.
        if fresh_only and h&1: continue
        if b[2:2+n]==b"cmd": continue
        try:collect_fields(json.loads(b[off:]),state)
        except (ValueError,UnicodeError):continue
        if until:
            if until(state):break
        elif "batPct" in state and "phase" in state:break
    return state


def confirms(action,state):
    p=state.get("phase")
    if action in ("start","resume"):return p in ACTIVE
    if action=="pause":return p in {"stop","pause"}
    if action=="stop":return p in {"stop","idle"}
    if action=="dock":return p in RETURNING|DOCKED
    return False


def already_satisfied(action,state):
    p=state.get("phase")
    if action in ("start","resume"):return p in ACTIVE
    if action=="pause":return p in {"stop","pause","idle","charge"}
    if action=="stop":return p in {"idle","charge"} or (p=="stop" and state.get("cycle")=="none")
    if action=="dock":return p in RETURNING|DOCKED
    return False


def observed_transition(action,before,after):
    if not confirms(action,after): return False
    if before.get("phase") != after.get("phase"): return True
    # i7 can report 'stop' for a paused mission as well as a stopped one.
    # A same-phase observation is not evidence of stopping it.
    return action=="stop" and before.get("cycle") not in (None,"none") and after.get("cycle")=="none"


def attempt_command(s,action,before,seconds=8):
    # QoS 0 has no broker PUBACK and no application-level correlation ID.
    # The attempted write (even a partial write) is NEVER retried.
    frame=command_frame(action)
    try:
        s.settimeout(5)
        s.sendall(frame)
        after=read_state(s,seconds,lambda data: observed_transition(action,before,data),fresh_only=True)
    except (RobotError,OSError,EOFError,ValueError):
        return None
    if not observed_transition(action,before,after): return None
    return after


def uncertain(name,action,*,dock_not_sent=False):
    text=f"{ACTIONS[action]} : envoi tenté, résultat non confirmé. Vérifie le robot puis actualise manuellement ; aucune relance automatique."
    if dock_not_sent: text="Pause : envoi tenté, résultat non confirmé. Retour à la base non envoyé. Vérifie le robot puis actualise manuellement."
    return OperationResult(name,{},text,"unconfirmed")


def run_operation(action=None,*,manual_refresh=False):
    # Shared local operation: no unauthenticated MQTT, no automatic replay.
    if action is not None and action not in ACTIONS:
        raise RobotError("Commande non reconnue. Aucune connexion ouverte.")
    with operation_lock():
        c=get_credentials()
        pin=read_pin(c)
        if pin is None:
            raise RobotError("Empreinte TLS non enregistrée. Consulte « --empreinte-tls » et la procédure d’enregistrement vérifié ; aucune clé envoyée.")
        unresolved=pending_exists(c)
        if unresolved and (action is not None or not manual_refresh):
            return OperationResult("Aspirateur",{},"Une commande précédente reste non confirmée. Vérifie le robot puis actualise manuellement ; aucune nouvelle commande envoyée.","unconfirmed")
        attempted=None
        name="Aspirateur"
        try:
            ip,name=discover(c)
            with robot_tls(ip) as s:
                if not hmac.compare_digest(peer_fingerprint(s),pin):
                    raise RobotError("Certificat TLS différent de l’empreinte enregistrée. Aucune clé ni commande envoyée. Vérifie l’identité du robot avant renouvellement.")
                s.sendall(connect_frame(c["blid"].encode(),c["password"].encode()))
                h,b=receive(s,time.monotonic()+5)
                if h!=0x20 or len(b)!=2 or b[1]!=0:raise RobotError("Authentification refusée.")
                s.settimeout(5)
                s.sendall(packet(0x82,b"\x00\x01"+enc(b"#")+b"\x00"))
                try:
                    state=read_state(s)
                    if "phase" not in state:
                        raise RobotError("État du robot inconnu. Aucune commande envoyée.")
                    if action is None:
                        if unresolved and manual_refresh:clear_pending(c)
                        return OperationResult(name,state,"État actualisé.","read")
                    if already_satisfied(action,state):
                        return OperationResult(name,state,f"{ACTIONS[action]} : état déjà compatible ; aucune commande envoyée.","already")
                    if action=="dock" and state["phase"] in ACTIVE:
                        mark_pending(c,"pause")
                        attempted="pause"
                        paused=attempt_command(s,"pause",state,5)
                        if paused is None:return uncertain(name,"pause",dock_not_sent=True)
                        clear_pending(c)
                        attempted=None
                        state.update(paused)
                    mark_pending(c,action)
                    attempted=action
                    after=attempt_command(s,action,state,8)
                    if after is None:return uncertain(name,action)
                    clear_pending(c)
                    state.update(after)
                    return OperationResult(name,state,f"{ACTIONS[action]} : nouvel état observé après envoi (pas d’accusé MQTT de la commande).","observed")
                finally:
                    # Closing after a proven observation must not turn that
                    # observation into an ambiguous command failure.
                    try:
                        s.settimeout(1)
                        s.sendall(b"\xe0\x00")
                    except (OSError,EOFError):pass
        except RobotError:
            if attempted is not None: return uncertain(name,attempted,dock_not_sent=action=="dock" and attempted=="pause")
            raise
        except (OSError,EOFError,ValueError,KeyError):
            if attempted is not None: return uncertain(name,attempted,dock_not_sent=action=="dock" and attempted=="pause")
            raise RobotError("Connexion interrompue avant l’envoi d’une commande ; actualise l’état. Aucune relance automatique.") from None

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

def create_panel():
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication,QWidget,QLabel,QPushButton,QProgressBar,QGridLayout,QVBoxLayout,QHBoxLayout,QMessageBox
    except ImportError:
        print("PySide6 est nécessaire au panneau KDE. Installe le paquet Fedora python3-pyside6.",file=sys.stderr)
        raise
    class Panel(QWidget):
        def __init__(self):
            super().__init__();self.setWindowTitle("Aspirateur Robot KDE");self.resize(510,290)
            self.state={};self.thread=None;self.results=None
            self.poll=QTimer(self);self.poll.setInterval(25);self.poll.timeout.connect(self.finished)
            l=QVBoxLayout(self);l.setSpacing(12);l.setContentsMargins(20,18,20,16)
            heading=QHBoxLayout();title=QLabel("Roomba i7");f=title.font();f.setPointSize(f.pointSize()+7);f.setBold(True);title.setFont(f)
            heading.addWidget(title);heading.addStretch();self.refresh=QPushButton("Actualiser");self.refresh.setIcon(QIcon.fromTheme("view-refresh"));heading.addWidget(self.refresh);l.addLayout(heading)
            self.status=QLabel("Aucune mesure pour l’instant");self.status.setTextFormat(Qt.TextFormat.PlainText);self.status.setWordWrap(True);l.addWidget(self.status)
            row=QHBoxLayout();row.addWidget(QLabel("Batterie"));self.bat=QProgressBar();self.bat.setRange(0,100);self.bat.reset();row.addWidget(self.bat,1);l.addLayout(row)
            self.details=QLabel("Bac et défauts : non renseignés");self.details.setWordWrap(True);l.addWidget(self.details)
            grid=QGridLayout();self.buttons={}
            icons={"start":"media-playback-start","pause":"media-playback-pause","resume":"media-playback-start","stop":"media-playback-stop","dock":"go-home"}
            for i,(action,label) in enumerate(ACTIONS.items()):
                b=QPushButton(label);b.setIcon(QIcon.fromTheme(icons[action]));b.setMinimumHeight(36)
                b.clicked.connect(lambda checked=False,a=action:self.request(a));grid.addWidget(b,i//2,i%2,1,2 if action=="dock" else 1);self.buttons[action]=b
            l.addLayout(grid);self.message=QLabel("Connexion locale • Aucun nettoyage automatique");self.message.setWordWrap(True);l.addWidget(self.message)
            l.addStretch();self.refresh.clicked.connect(lambda:self.request())
            self.enable();self.request(manual_refresh=False)
        def enable(self):
            busy=self.thread is not None
            self.refresh.setEnabled(not busy)
            valid="phase" in self.state
            for b in self.buttons.values():b.setEnabled(not busy and valid)
        def request(self,action=None,*,manual_refresh=True):
            if self.thread is not None:return
            if action and QMessageBox.question(self,"Confirmer l’action",f"{ACTIONS[action]} le Roomba ?",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            self.message.setText("Connexion au robot…")
            # The worker owns no QObject. It only returns a plain Python
            # result; QTimer consumes it after the thread has fully exited.
            results=queue.Queue(maxsize=1)
            self.results=results
            def work():
                try:results.put(("result",run_operation(action,manual_refresh=manual_refresh)))
                except RobotError as e:results.put(("error",str(e)))
                except Exception:results.put(("error","Erreur inattendue. Aucune relance automatique."))
            self.thread=threading.Thread(target=work,name="aspirateur-operation")
            self.thread.start();self.poll.start();self.enable()
        def result(self,r):
            name,self.state,notice=r
            self.status.setText(f"{name} · {phase_label(self.state)}" if r.outcome!="unconfirmed" else "État non vérifié")
            if "batPct" in self.state:self.bat.setValue(self.state["batPct"])
            else:self.bat.reset()
            err=self.state.get("error");binfull=self.state.get("binFull")
            self.details.setText("Bac : "+("plein" if binfull else "non plein" if binfull is False else "non renseigné")+"  •  "+("Défaut : aucun" if err==0 else f"Code défaut : {err}" if err is not None else "Défaut : non renseigné"))
            self.message.setText(notice+"  "+datetime.now().strftime("%H:%M:%S"))
        def error(self,message):
            self.state={};self.bat.reset();self.status.setText("État non vérifié");self.details.setText("—");self.message.setText(message)
        def finished(self):
            if self.thread is None or self.thread.is_alive():return
            self.thread.join()
            self.poll.stop()
            results=self.results
            self.thread=None;self.results=None
            try:
                kind,value=results.get_nowait()
                if kind=="result":self.result(value)
                else:self.error(value)
            except queue.Empty:
                self.error("Connexion interrompue. Aucune relance automatique.")
            finally:self.enable()
        def closeEvent(self,event):
            if self.thread is not None:
                self.message.setText("Attends la fin de la connexion avant de fermer.");event.ignore()
            else:event.accept()
    return Panel()


def gui():
    try:
        from PySide6.QtWidgets import QApplication
        app=QApplication(sys.argv);configure_application(app);p=create_panel();p.show();return app.exec()
    except ImportError:
        print("PySide6 est nécessaire au panneau KDE. Installe le paquet Fedora python3-pyside6.",file=sys.stderr)
        return 2

def main():
    parser=argparse.ArgumentParser(description="Panneau local Roomba i7")
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--status",action="store_true",help="Lire l’état sans interface ni commande ; ne lève pas une incertitude")
    group.add_argument("--actualiser-manuellement",action="store_true",help="Après vérification physique, relire l’état et lever une incertitude précédente")
    group.add_argument("--empreinte-tls",action="store_true",help="Afficher l’empreinte présentée sans envoyer la clé MQTT")
    group.add_argument("--enregistrer-empreinte",metavar="SHA256",help="Enregistrer une empreinte préalablement vérifiée par une voie indépendante")
    parser.add_argument("--remplacer-empreinte",action="store_true",help="Autoriser explicitement le renouvellement d’une empreinte existante")
    args=parser.parse_args()
    if args.remplacer_empreinte and args.enregistrer_empreinte is None: parser.error("--remplacer-empreinte exige --enregistrer-empreinte")
    if args.empreinte_tls or args.enregistrer_empreinte is not None:
        try:
            digest=inspect_or_enroll(args.enregistrer_empreinte,replace=args.remplacer_empreinte)
            if args.empreinte_tls:
                print("Empreinte SHA-256 présentée (non vérifiée indépendamment) :",digest)
                print("Aucune clé ni commande envoyée. Vérifie l’origine du certificat avant de l’enregistrer.")
            else:print("Empreinte TLS vérifiée par comparaison et enregistrée. Aucune clé ni commande envoyée.")
            return 0
        except RobotError as e:print(e,file=sys.stderr);return 1
    if args.status or args.actualiser_manuellement:
        try:
            result=run_operation(manual_refresh=args.actualiser_manuellement)
            name,state,notice=result
            if result.outcome=="unconfirmed": print(notice,file=sys.stderr); return 1
            print(json.dumps({"nom":name,"etat":phase_label(state),"donnees":state},ensure_ascii=False));return 0
        except RobotError as e:print(e,file=sys.stderr);return 1
    return gui()
if __name__=="__main__":sys.exit(main())
