import concurrent.futures
import contextlib
import importlib.machinery
import importlib.util
from pathlib import Path
import socket
import sys
import time
import unittest
from unittest.mock import Mock, patch


loader = importlib.machinery.SourceFileLoader("yoho", str(Path(__file__).resolve().parents[1] / "yoho"))
spec = importlib.util.spec_from_loader(loader.name, loader)
yoho = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = yoho
loader.exec_module(yoho)


def catalog(nodes, *, profile="tun", snapshot=None):
    return yoho.Catalog("127.0.0.1:9090", "test", "selector", nodes, nodes[0], snapshot, profile)


class DashboardTests(unittest.TestCase):
    def test_offline_scan_publishes_fast_rows_while_slow_rows_are_pending(self):
        offline = catalog(("slow", "fast"))
        def probe(tester, node, cancel):
            if node == "slow":
                cancel.wait(2)
                return None
            return 21
        with patch.object(yoho, "open_scan_catalog", return_value=(offline, offline, Path("old"))), \
                patch.object(yoho, "probe_delay", side_effect=probe), \
                contextlib.closing(yoho.DashboardNodes(None, None)) as table:
            table.start("tun")
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                table.poll(time.monotonic(), set(), None, "inactive")
                if table.delays.get("fast") == 21:
                    break
                time.sleep(0.003)
            self.assertEqual(table.ranked, [(21, "fast"), (yoho.PENDING, "slow")])
            self.assertEqual(table.expected_snapshot, Path("old"))
            self.assertIn("1/2", table.summary)
            self.assertIn("slow", table.pending.values())

    def test_enter_uses_the_measured_offline_node_before_the_scan_finishes(self):
        offline = catalog(("slow", "fast"))
        screen = Mock()
        screen.getmaxyx.return_value = (24, 90)
        frame = {}
        screen.erase.side_effect = frame.clear
        screen.addnstr.side_effect = lambda row, col, text, width, attr: frame.update({row: text})
        deadline = time.monotonic() + 2

        def keypress():
            if "21 ms" in frame.get(8, "") and "Checking" in frame.get(9, ""):
                return 13
            if time.monotonic() >= deadline:
                return 27
            time.sleep(0.005)
            return -1

        def probe(tester, node, cancel):
            if node == "slow":
                cancel.wait(3)
                return None
            return 21

        screen.getch.side_effect = keypress
        snapshot = Path("previous")
        with patch.object(yoho, "active_profile", return_value="tun"), \
                patch.object(yoho, "open_scan_catalog", return_value=(offline, offline, snapshot)), \
                patch.object(yoho, "sample_connection", return_value=("inactive", "tun", None, {}, "—", None, "")), \
                patch.object(yoho, "probe_delay", side_effect=probe), \
                patch.object(yoho.curses, "set_escdelay"), patch.object(yoho.curses, "get_escdelay", return_value=100):
            self.assertEqual(yoho.dashboard(screen, initial_scan=True), ("pick-offline", "tun", "fast", snapshot))

    def test_background_schedule_prioritizes_visible_rows_and_backs_off_failures(self):
        with contextlib.closing(yoho.DashboardNodes(None, None)) as table:
            table.samples = {name: (0, 0) for name in ["a", "b", "c", "d", "other", "active"]}
            table.samples["timed out"] = (0, 3)
            visible = {"a", "b", "c", "d", "timed out"}
            self.assertEqual(table.background_nodes(61, visible, "active"), ["a", "b", "c", "other"])
            table.samples = {"timed out": (0, 3)}
            self.assertEqual(table.background_nodes(119, visible, None), [])
            self.assertEqual(table.background_nodes(120, visible, None), ["timed out"])

    def test_watch_reuses_auto_tester_and_releases_it_on_disconnect(self):
        live = catalog(("fast",), profile="tun-auto", snapshot=Path("first"))
        isolated = catalog(("fast",), profile="tun-auto", snapshot=live.snapshot)
        with patch.object(yoho, "service_state", side_effect=["active", "active", "inactive"]), \
                patch.object(yoho, "live_catalog", return_value=live), \
                patch.object(yoho, "offline_catalog", return_value=isolated) as open_probe, \
                patch.object(yoho, "probe_delay", return_value=32) as probe, \
                patch.object(isolated, "close") as close, contextlib.closing(yoho.ActiveNodeProbe()) as meter:
            for _ in range(2):
                self.assertIn("32 ms", yoho.bar_block(meter)["full_text"])
            self.assertIn("Offline", yoho.bar_block(meter)["full_text"])
            open_probe.assert_called_once()
            self.assertTrue(all(call.args[0] is isolated for call in probe.call_args_list))
            close.assert_called_once()

    def test_cancel_interrupts_an_in_flight_controller_response(self):
        cancel = yoho.ProbeCancellation()
        client, server = socket.socketpair()
        with client, server, patch.object(yoho.http.client.HTTPConnection, "connect",
                                          lambda conn: setattr(conn, "sock", client)), \
                concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            server.settimeout(1)
            job = pool.submit(yoho.probe_delay, catalog(("fast",)), "fast", cancel)
            request = server.recv(4096)
            self.assertIn(b"GET /proxies/fast/delay?", request)
            self.assertIn(b"Authorization: Bearer test", request)
            cancel.set()
            self.assertIsNone(job.result(timeout=0.5))


if __name__ == "__main__":
    unittest.main()
