import contextlib,json,socket,threading,unittest
from unittest.mock import patch,MagicMock
import roomba as r

def publish(data):
    return r.packet(0x30,r.enc(b"state")+json.dumps({"state":{"reported":data}}).encode())

class Tests(unittest.TestCase):
    def simulate(self,action,states,expect,auth=0):
        client,server=socket.socketpair();client.settimeout(4);server.settimeout(4)
        commands=[];errors=[]
        def robot():
            try:
                h,b=r.receive(server);self.assertEqual(h,0x10);self.assertIn(b"fake-id",b)
                server.sendall(r.packet(0x20,bytes([0,auth])))
                if auth:return
                h,b=r.receive(server);self.assertEqual(h,0x82)
                server.sendall(r.packet(0x90,b"\x00\x01\x00"))
                server.sendall(publish(states[0]))
                for state in states[1:]:
                    h,b=r.receive(server);self.assertEqual(h,0x30)
                    n=int.from_bytes(b[:2],"big");self.assertEqual(b[2:2+n],b"cmd")
                    commands.append(json.loads(b[2+n:])["command"]);server.sendall(publish(state))
                h,b=r.receive(server);self.assertEqual(h,0xe0)
            except Exception as e:errors.append(str(e))
            finally:server.close()
        t=threading.Thread(target=robot);t.start()
        connection={"blid":"fake-id","password":"fake-password","ip":"192.168.1.40","sku":"i7"}
        tls=MagicMock();tls.wrap_socket.return_value=client
        try:
            with patch.object(r,"operation_lock",side_effect=contextlib.nullcontext),patch.object(r,"read_pin",return_value="a"*64),patch.object(r,"pending_exists",return_value=False),patch.object(r,"mark_pending"),patch.object(r,"clear_pending"),patch.object(r,"peer_fingerprint",return_value="a"*64),patch.object(r,"get_credentials",return_value=connection),patch.object(r,"discover",return_value=("192.168.1.40","Aspirateur")),patch.object(r.ssl,"SSLContext",return_value=tls),patch.object(r.socket,"create_connection",return_value=client):
                if auth:
                    with self.assertRaises(r.RobotError):r.run_operation(action)
                else:
                    name,state,notice=r.run_operation(action);self.assertEqual(name,"Aspirateur");self.assertEqual(state["batPct"],100);self.assertIn("observé" if action and expect else "actualisé" if not action else "déjà",notice)
            t.join(6);self.assertFalse(t.is_alive());self.assertEqual(errors,[]);self.assertEqual(commands,expect)
        finally:client.close()
    def test_read_only(self):self.simulate(None,[{"batPct":100,"cleanMissionStatus":{"phase":"charge","cycle":"none","error":0}}],[])
    def test_start(self):self.simulate("start",[{"batPct":100,"phase":"charge"},{"batPct":100,"phase":"run"}],["start"])
    def test_pause(self):self.simulate("pause",[{"batPct":100,"phase":"run"},{"batPct":100,"phase":"stop"}],["pause"])
    def test_stop(self):self.simulate("stop",[{"batPct":100,"phase":"run"},{"batPct":100,"phase":"stop"}],["stop"])
    def test_resume(self):self.simulate("resume",[{"batPct":100,"phase":"stop"},{"batPct":100,"phase":"run"}],["resume"])
    def test_dock_pauses_first(self):self.simulate("dock",[{"batPct":100,"phase":"run"},{"batPct":100,"phase":"stop"},{"batPct":100,"phase":"hmUsrDock"}],["pause","dock"])
    def test_dock_already_home(self):self.simulate("dock",[{"batPct":100,"phase":"charge"}],[])
    def test_bad_password(self):self.simulate(None,[],[],auth=5)
    def test_unknown_action(self):
        with self.assertRaises(r.RobotError):r.command_frame("bogus")
    def test_local_scope(self):
        self.assertTrue(r.private_ipv4("192.168.99.42"));self.assertFalse(r.private_ipv4("8.8.8.8"))
        self.assertFalse(r.private_ipv4("127.0.0.1"))
    def test_state_parsing(self):
        state={};r.collect_fields({"state":{"reported":{"batPct":100,"bin":{"full":False},"cleanMissionStatus":{"phase":"charge","error":0}}}},state)
        self.assertEqual(state,{"batPct":100,"binFull":False,"phase":"charge","error":0})
if __name__=="__main__":unittest.main()
