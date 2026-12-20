import unittest
from shield_vio.ros2.live_stop_monitor import LiveStopMonitor
from test_stop_evidence import STOP, END, observations


class LiveStopTests(unittest.TestCase):
    def populated(self):
        monitor=LiveStopMonitor(STOP)
        for i,row in enumerate(observations()):
            monitor.stereo_sample(row,i*.1)
            monitor.command_echo(row['timestamp_ns'],(0.,)*6,i*.1)
        return monitor

    def test_requires_fresh_stereo_zero_echo_and_unique_sources(self):
        m=self.populated()
        self.assertTrue(m.check(END,2.,2.,True)['confirmed'])
        self.assertFalse(m.check(END,2.,2.,False)['confirmed'])
        self.assertFalse(m.check(END,3.,2.,True)['confirmed'])
        m.echoes.clear()
        self.assertFalse(m.check(END,2.,2.,True)['confirmed'])

    def test_nonzero_echo_and_replayed_stereo_latch(self):
        m=self.populated(); m.command_echo(END,(0.,0.,0.,0.,0.,.1),2.1)
        self.assertFalse(m.check(END,2.1,2.1,True)['confirmed'])
        m=self.populated(); m.stereo_sample(observations()[0],2.1)
        self.assertFalse(m.check(END,2.1,2.1,True)['confirmed'])
