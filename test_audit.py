"""Regression tests for the real operation entry point; all peers and secrets are fixtures."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

import roomba as r
sys.path.insert(0, str(Path(__file__).parent / "widget/backend"))
import helper

CREDENTIALS={"blid":"fake-id","password":"fixture-only-password","ip":"192.168.1.40","sku":"i7"}
INITIAL={"batPct":80,"phase":"run","cycle":"clean"}

def publish(data,retained=False):
    return r.packet(0x31 if retained else 0x30,r.enc(b"state")+json.dumps({"state":{"reported":data}}).encode())


class Peer:
    """Real TLS over an isolated socket pair (no network socket or physical robot)."""
    def __init__(self,cert,key,initial=INITIAL,replies=(),close_after_action=False):
        self.cert,self.key=cert,key
        self.initial=initial
        self.replies=list(replies)
        self.close_after_action=close_after_action
        self.mqtt_bytes=False
        self.commands=[]
        self.errors=[]
        self.client,self.server=socket.socketpair()
        self.thread=threading.Thread(target=self.serve)

    def serve(self):
        try:
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.cert,self.key)
            with context.wrap_socket(self.server,server_side=True) as s:
                s.settimeout(6)
                try: head,body=r.receive(s)
                except EOFError:return
                assert head==0x10
                self.mqtt_bytes=True
                assert CREDENTIALS["password"].encode() in body
                s.sendall(r.packet(0x20,b"\x00\x00"))
                head,body=r.receive(s);assert head==0x82
                s.sendall(r.packet(0x90,b"\x00\x01\x00"))
                s.sendall(publish(self.initial))
                while True:
                    try: head,body=r.receive(s)
                    except EOFError: return
                    if head==0xe0:return
                    assert head==0x30
                    length=int.from_bytes(body[:2],"big")
                    assert body[2:2+length]==b"cmd"
                    self.commands.append(json.loads(body[2+length:])["command"])
                    if self.close_after_action:return
                    if self.replies:
                        for state, retained in self.replies.pop(0):
                            s.sendall(publish(state,retained))
        except (BrokenPipeError,ConnectionResetError) as e:
            # Closing immediately after the TLS handshake can race with a TLS session ticket.
            if self.mqtt_bytes: self.errors.append(repr(e))
        except Exception as e:self.errors.append(repr(e))

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self,*_):
        self.client.close()
        self.thread.join(8)
        assert not self.thread.is_alive()
        assert not self.errors,self.errors


class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.certs=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.certs.cleanup)
        cls.keys=[]
        for i in range(2):
            cert=Path(cls.certs.name)/f"peer{i}.pem"
            key=Path(cls.certs.name)/f"key{i}.pem"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj",f"/CN=fixture-{i}","-keyout",str(key),"-out",str(cert)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            cert_der=ssl.PEM_cert_to_DER_cert(cert.read_text())
            digest=hashlib.sha256(cert_der).hexdigest()
            cls.keys.append((str(cert),str(key),digest))

    def setUp(self):
        self.runtime=tempfile.TemporaryDirectory()
        self.addCleanup(self.runtime.cleanup)
        self.env=patch.dict(os.environ,{"XDG_CONFIG_HOME":self.runtime.name,"XDG_RUNTIME_DIR":self.runtime.name})
        self.env.start();self.addCleanup(self.env.stop)
        self.creds=patch.object(r,"get_credentials",return_value=dict(CREDENTIALS))
        self.creds.start();self.addCleanup(self.creds.stop)
        self.discover=patch.object(r,"discover",return_value=("192.168.1.40","Robot"))
        self.discover.start();self.addCleanup(self.discover.stop)

    def peer(self,index=0,**kwargs):
        cert,key,_=self.keys[index]
        return Peer(cert,key,**kwargs)

    def pin(self,index=0):
        r.write_pin(CREDENTIALS,self.keys[index][2])

    def operation(self,peer,action=None,short=False,manual_refresh=False):
        real_read=r.read_state
        def read(s,seconds=8,until=None,*,fresh_only=False):
            return real_read(s,min(seconds,.25) if short and fresh_only else seconds,until,fresh_only=fresh_only)
        with peer,patch.object(r.socket,"create_connection",return_value=peer.client),patch.object(r,"read_state",side_effect=read):
            result=r.run_operation(action,manual_refresh=manual_refresh)
        return result

    def test_missing_pin_blocks_before_discovery_and_tcp(self):
        with patch.object(r,"discover") as discover,patch.object(r.socket,"create_connection") as connect:
            with self.assertRaisesRegex(r.RobotError,"Empreinte TLS non enregistrée"):r.run_operation()
            discover.assert_not_called();connect.assert_not_called()

    def test_unknown_certificate_never_receives_mqtt_password(self):
        self.pin()
        peer=self.peer(1)
        with peer,patch.object(r.socket,"create_connection",return_value=peer.client):
            with self.assertRaisesRegex(r.RobotError,"Certificat TLS différent"):r.run_operation("start")
        self.assertFalse(peer.mqtt_bytes)
        self.assertEqual(peer.commands,[])

    def test_known_certificate_authenticates_and_can_read(self):
        self.pin()
        peer=self.peer()
        result=self.operation(peer)
        self.assertEqual(result.outcome,"read")
        self.assertEqual(result.state["phase"],"run")
        self.assertTrue(peer.mqtt_bytes)
        self.assertEqual(peer.commands,[])

    def test_inspection_and_enrollment_never_send_password(self):
        peer=self.peer()
        with peer,patch.object(r.socket,"create_connection",return_value=peer.client):
            self.assertEqual(r.inspect_or_enroll(),self.keys[0][2])
        self.assertFalse(peer.mqtt_bytes);self.assertIsNone(r.read_pin(CREDENTIALS))
        peer=self.peer()
        with peer,patch.object(r.socket,"create_connection",return_value=peer.client):
            with self.assertRaisesRegex(r.RobotError,"ne correspond pas"):r.inspect_or_enroll(self.keys[1][2])
        self.assertFalse(peer.mqtt_bytes);self.assertIsNone(r.read_pin(CREDENTIALS))
        peer=self.peer()
        with peer,patch.object(r.socket,"create_connection",return_value=peer.client):
            self.assertEqual(r.inspect_or_enroll(self.keys[0][2]),self.keys[0][2])
        self.assertFalse(peer.mqtt_bytes)
        self.assertEqual(r.read_pin(CREDENTIALS),self.keys[0][2])
        # DHCP changes do not change the enrolled identity.
        self.assertEqual(r.read_pin(dict(CREDENTIALS,ip="192.168.1.99")),self.keys[0][2])

    def test_replacement_requires_explicit_confirmation_and_match(self):
        self.pin()
        with patch.object(r.socket,"create_connection") as connect:
            with self.assertRaisesRegex(r.RobotError,"remplacer-empreinte"):r.inspect_or_enroll(self.keys[1][2])
            connect.assert_not_called()
        peer=self.peer(0)
        with peer,patch.object(r.socket,"create_connection",return_value=peer.client):
            with self.assertRaisesRegex(r.RobotError,"ne correspond pas"):r.inspect_or_enroll(self.keys[1][2],replace=True)
        self.assertEqual(r.read_pin(CREDENTIALS),self.keys[0][2]);self.assertFalse(peer.mqtt_bytes)
        peer=self.peer(1)
        with peer,patch.object(r.socket,"create_connection",return_value=peer.client):
            r.inspect_or_enroll(self.keys[1][2],replace=True)
        self.assertEqual(r.read_pin(CREDENTIALS),self.keys[1][2]);self.assertFalse(peer.mqtt_bytes)

    def test_pin_permissions_and_symlink_fail_closed(self):
        self.pin()
        file=Path(self.runtime.name)/"aspirateur-robot-kde"/r.pin_filename(CREDENTIALS)
        self.assertEqual(file.stat().st_mode & 0o777,0o600)
        file.chmod(0o644)
        with self.assertRaises(r.RobotError):r.read_pin(CREDENTIALS)
        file.unlink();file.symlink_to("/dev/null")
        with self.assertRaises(r.RobotError):r.read_pin(CREDENTIALS)

    def test_retained_target_does_not_confirm_command(self):
        self.pin()
        peer=self.peer(replies=[[({"phase":"stop"},True)]])
        result=self.operation(peer,"pause",short=True)
        self.assertEqual(peer.commands,["pause"])
        self.assertEqual(result.outcome,"unconfirmed");self.assertEqual(result.state,{})
        self.assertIn("actualise manuellement",result.notice)
        response=helper.handle({"run_operation":lambda _:result,"phase_label":r.phase_label},"pause")
        self.assertFalse(response["ok"]);self.assertEqual(response["battery"],-1);self.assertEqual(response["outcome"],"unconfirmed")

    def test_no_update_after_write_uncertain_no_retry(self):
        self.pin();peer=self.peer()
        result=self.operation(peer,"pause",short=True)
        self.assertEqual(result.outcome,"unconfirmed")
        self.assertEqual(result.state,{})
        self.assertEqual(peer.commands,["pause"])
        self.assertTrue(r.pending_exists(CREDENTIALS))

    def test_early_eof_after_write_is_uncertain(self):
        self.pin();peer=self.peer(close_after_action=True)
        result=self.operation(peer,"pause")
        self.assertEqual(peer.commands,["pause"]);self.assertEqual(result.outcome,"unconfirmed")

    def test_fresh_transition_observed_not_claimed_as_ack(self):
        self.pin();peer=self.peer(replies=[[({"phase":"stop"},False)]])
        result=self.operation(peer,"pause")
        self.assertEqual(result.outcome,"observed");self.assertEqual(result.state["phase"],"stop")
        self.assertIn("pas d’accusé MQTT",result.notice)
        self.assertEqual(peer.commands,["pause"])

    def test_no_duplicate_if_start_already_running(self):
        self.pin();peer=self.peer()
        result=self.operation(peer,"start")
        self.assertEqual(result.outcome,"already");self.assertEqual(peer.commands,[])

    def test_dock_not_sent_after_ambiguous_pause(self):
        self.pin();peer=self.peer()
        result=self.operation(peer,"dock",short=True)
        self.assertEqual(result.outcome,"unconfirmed")
        self.assertIn("Retour à la base non envoyé",result.notice)
        self.assertEqual(peer.commands,["pause"])

    def test_dock_pause_observed_then_dock_once(self):
        self.pin();peer=self.peer(replies=[[({"phase":"stop"},False)],[({"phase":"hmUsrDock"},False)]])
        result=self.operation(peer,"dock")
        self.assertEqual(result.outcome,"observed");self.assertEqual(peer.commands,["pause","dock"])

    def test_same_stop_phase_not_proof_of_ending_paused_mission(self):
        self.pin();peer=self.peer(initial={"phase":"stop","cycle":"clean","batPct":80},replies=[[({"phase":"stop","cycle":"clean"},False)]])
        result=self.operation(peer,"stop",short=True)
        self.assertEqual(peer.commands,["stop"]);self.assertEqual(result.outcome,"unconfirmed")

    def test_pending_survives_process_exit_and_requires_manual_refresh_from_either_ui(self):
        self.pin()
        with r.operation_lock():r.mark_pending(CREDENTIALS,"start")
        with patch.object(r.socket,"create_connection") as connect:
            result=r.run_operation("start")
            self.assertEqual(result.outcome,"unconfirmed")
            self.assertEqual(r.run_operation().outcome,"unconfirmed")
            connect.assert_not_called()
        self.assertTrue(r.pending_exists(CREDENTIALS))
        peer=self.peer()
        result=self.operation(peer,manual_refresh=True)
        self.assertEqual(result.outcome,"read")
        self.assertFalse(r.pending_exists(CREDENTIALS))
        peer=self.peer()
        result=self.operation(peer,"start")
        self.assertEqual(result.outcome,"already");self.assertEqual(peer.commands,[])

    def test_crash_after_marker_releases_operation_lock_but_not_pending(self):
        self.pin()
        script="import roomba, os, json; c=json.loads(os.environ['FIXTURE_CREDENTIALS'])\nwith roomba.operation_lock():\n roomba.mark_pending(c,'pause'); os._exit(23)"
        proc=subprocess.run([sys.executable,"-B","-c",script],env=dict(os.environ,FIXTURE_CREDENTIALS=json.dumps(CREDENTIALS)))
        self.assertEqual(proc.returncode,23)
        with r.operation_lock(): self.assertTrue(r.pending_exists(CREDENTIALS))
        with patch.object(r.socket,"create_connection") as connect:
            self.assertEqual(r.run_operation("pause").outcome,"unconfirmed")
            connect.assert_not_called()

    def test_desired_or_historical_phase_never_used_as_reported_state(self):
        state={}
        r.collect_fields({"state":{"desired":{"phase":"stop"},"reported":{"history":{"phase":"stop"},"cleanMissionStatus":{"phase":"run"}}}},state)
        self.assertEqual(state,{"phase":"run"})
        state={}
        r.collect_fields({"state":{"desired":{"phase":"stop"}}},state)
        self.assertEqual(state,{})
        state={}
        r.collect_fields({"history":{"phase":"stop"}},state)
        self.assertEqual(state,{})

    def test_cli_status_cannot_clear_pending_but_explicit_manual_read_can(self):
        self.pin()
        r.mark_pending(CREDENTIALS,"pause")
        with patch.object(sys,"argv",["aspirateur-robot-kde","--status"]),patch.object(r.socket,"create_connection") as connect,contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(r.main(),1);connect.assert_not_called()
        self.assertTrue(r.pending_exists(CREDENTIALS))
        peer=self.peer()
        with peer,patch.object(sys,"argv",["aspirateur-robot-kde","--actualiser-manuellement"]),patch.object(r.socket,"create_connection",return_value=peer.client),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(r.main(),0)
        self.assertEqual(peer.commands,[]);self.assertFalse(r.pending_exists(CREDENTIALS))

    def test_default_widget_helper_read_never_clears_pending(self):
        self.pin();r.mark_pending(CREDENTIALS,"pause")
        backend={"run_operation":r.run_operation,"phase_label":r.phase_label,"RobotError":r.RobotError}
        stream=io.StringIO()
        with patch.object(helper.runpy,"run_path",return_value=backend),patch.object(r.socket,"create_connection") as connect,contextlib.redirect_stdout(stream):
            self.assertEqual(helper.main([]),1);connect.assert_not_called()
        self.assertTrue(r.pending_exists(CREDENTIALS))
        self.assertEqual(json.loads(stream.getvalue())["outcome"],"unconfirmed")

    def test_partial_write_attempt_never_repeated(self):
        class Failing:
            attempts=0
            def settimeout(self,_):pass
            def sendall(self,_):
                self.attempts+=1
                raise BrokenPipeError()
        s=Failing()
        self.assertIsNone(r.attempt_command(s,"start",{"phase":"charge"}))
        self.assertEqual(s.attempts,1)

    def test_lock_is_shared_across_processes_and_actual_widget_helper(self):
        script="from roomba import operation_lock; import sys\nwith operation_lock():\n print('locked',flush=True); sys.stdin.readline()"
        proc=subprocess.Popen([sys.executable,"-B","-c",script],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(),"locked")
            with patch.object(r,"get_credentials") as credentials:
                with self.assertRaisesRegex(r.RobotError,"autre connexion"):r.run_operation()
                credentials.assert_not_called()
                stream=io.StringIO()
                backend={"run_operation":r.run_operation,"phase_label":r.phase_label,"RobotError":r.RobotError,"OperationNotSent":r.OperationNotSent}
                with patch.object(helper.runpy,"run_path",return_value=backend),contextlib.redirect_stdout(stream):
                    self.assertEqual(helper.main(["--action","pause"]),1)
                output=json.loads(stream.getvalue())
                self.assertIn("autre connexion",output["message"])
                self.assertEqual(output["outcome"],"not_sent")
                credentials.assert_not_called()
        finally:
            proc.communicate(input="release\n",timeout=5)
        self.assertEqual(proc.returncode,0)
        with r.operation_lock():pass  # reusable after previous process exits

    def test_short_competing_operation_releases_lock_before_deadline(self):
        script="from roomba import operation_lock; import time\nwith operation_lock():\n print('locked',flush=True); time.sleep(.35)"
        proc=subprocess.Popen([sys.executable,"-B","-c",script],stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(),"locked")
            with r.operation_lock(): pass
        finally:
            proc.communicate(timeout=5)
        self.assertEqual(proc.returncode,0)

    def test_legacy_widget_lock_does_not_deadlock_new_backend(self):
        import fcntl
        with open(Path(self.runtime.name)/"aspirateur-robot-kde-widget.lock","w") as old:
            fcntl.flock(old,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with r.operation_lock():pass

if __name__=="__main__":unittest.main()
