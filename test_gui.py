"""Exercise the actual Qt panel, with only a simulated backend."""
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication,QMessageBox
import roomba

class TestPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def wait_idle(self,panel):
        deadline=time.monotonic()+4
        while panel.thread is not None and time.monotonic()<deadline:
            self.app.processEvents()
            time.sleep(.01)
        self.assertIsNone(panel.thread)

    def test_native_buttons_require_manual_refresh_after_unknown_result(self):
        calls=[]
        def run(action=None,*,manual_refresh=False):
            calls.append((action,manual_refresh))
            if action:
                return roomba.OperationResult("Robot",{},"Résultat non confirmé. Actualise manuellement.","unconfirmed")
            return roomba.OperationResult("Robot",{"phase":"run","batPct":80},"État actualisé.","read")
        with patch.object(roomba,"run_operation",side_effect=run),patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            panel=roomba.create_panel();panel.show()
            try:
                self.wait_idle(panel)
                self.assertTrue(panel.buttons["pause"].isEnabled())
                self.assertEqual(calls,[(None,False)])
                panel.buttons["pause"].click()
                self.wait_idle(panel)
                self.assertFalse(panel.buttons["pause"].isEnabled())
                self.assertTrue(panel.refresh.isEnabled())
                self.assertIn("non confirmé",panel.message.text())
                self.assertEqual(panel.status.text(),"État non vérifié")
                self.assertEqual(calls,[(None,False),("pause",True)])
                panel.refresh.click()
                self.wait_idle(panel)
                self.assertTrue(panel.buttons["pause"].isEnabled())
                self.assertEqual(calls,[(None,False),("pause",True),(None,True)])
            finally:
                self.wait_idle(panel);panel.close()

if __name__=="__main__":unittest.main()
