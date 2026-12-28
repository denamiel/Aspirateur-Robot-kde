import unittest
from helper import handle
class Tests(unittest.TestCase):
    def test_read_only(self):
        calls=[]
        backend={"run_operation":lambda a:(calls.append(a) or ("Robot",{"phase":"charge","batPct":100},"ok")), "phase_label":lambda s:"En charge"}
        self.assertEqual(handle(backend,None)["battery"],100)
        self.assertEqual(calls,[None])
    def test_explicit_commands(self):
        calls=[]
        backend={"run_operation":lambda a:(calls.append(a) or ("Robot",{"phase":"run"},"ok")), "phase_label":lambda s:"Nettoyage"}
        for action in ("start","pause","resume","stop","dock"):handle(backend,action)
        self.assertEqual(calls,["start","pause","resume","stop","dock"])
        with self.assertRaises(ValueError):handle(backend,"invalid")
        self.assertEqual(len(calls),5)
    def test_uncertain_action_never_reactivates_controls(self):
        class Result:
            outcome="unconfirmed"
            def __iter__(self):return iter(("Robot",{"phase":"run","batPct":80},"non confirmé"))
        backend={"run_operation":lambda a:Result(),"phase_label":lambda s:"Nettoyage"}
        out=handle(backend,"pause")
        self.assertFalse(out["ok"]);self.assertEqual(out["battery"],-1);self.assertEqual(out["status"],"État non vérifié")
    def test_legacy_result_never_reactivates_controls_after_command(self):
        backend={"run_operation":lambda a:("Robot",{"phase":"run","batPct":80},"non confirmé"),"phase_label":lambda s:"Nettoyage"}
        self.assertFalse(handle(backend,"pause")["ok"])
    def test_state_unknown(self):
        b={"run_operation":lambda a:("Robot",{},"incertain"),"phase_label":lambda s:"Inconnu"}
        self.assertFalse(handle(b,None)["ok"])
        self.assertEqual(handle(b,None)["battery"],-1)
if __name__=="__main__":unittest.main()
