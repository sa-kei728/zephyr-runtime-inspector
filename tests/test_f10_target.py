"""F10-1, F10-2, and F10-5 with real firmware: the demo app on native_sim."""

import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

from host_cli import Backend
from zephyr_target import build, needs_zephyr, reserved_port, start_target

APP = Path(__file__).resolve().parent.parent / "target" / "app"
WAKEUPS = {"source": "stats", "name": "demo", "field": "wakeups"}


def ms(text):
    return round(datetime.fromisoformat(text).timestamp() * 1000)


@needs_zephyr
class HistoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        with reserved_port() as cls.port:
            cls.executable = build(
                "native_sim", APP, cls.folder / "build", "-DCONFIG_ZRI_AGENT_BEAT_INTERVAL_MS=200",
                f"-DCONFIG_ZRI_AGENT_TCP_PORT={cls.port}",
            )  # fmt: skip

    def start_backend(self):
        return Backend(self, self.port, "--elf", self.executable, "--history", self.folder / "history.sqlite")

    def wakeups(self, backend, run, show="value"):
        """Return the values over the whole run. They must be exact, so there is a point for each look."""
        name = next(v for v in run["values"] if {**v, **WAKEUPS} == v)
        query = {"run": run["run"], "from_ms": ms(run["start"]), "to_ms": ms(run["end"]), "points": 5000, "show": show}
        status, answer = backend.get(f"history/points?{urlencode({**query, **name})}")
        self.assertEqual(status, 200, answer)
        return answer["points"]

    def test_history(self):
        target = start_target(self, self.executable, self.port)
        backend = self.start_backend()
        backend.wait_for("target", lambda target: (target["uptime_ms"] or 0) >= 3000)
        now = backend.get("metrics")[1]
        run = backend.wait_for("history/run?run=1", lambda run: ms(run["end"]) >= ms(now["updated"]))
        self.assertAlmostEqual(run["interval_ms"], 200, delta=60)
        self.assertEqual(run["gaps"], [])
        points = self.wakeups(backend, run)
        self.assertGreater(len(points), 5)
        self.assertEqual([p["starts_segment"] for p in points], [True] + [False] * (len(points) - 1))

        [demo] = [item for item in now["sources"]["stats"]["items"] if item["name"] == "demo"]
        shown = {value["name"]: value["value"] for value in demo["values"]}["wakeups"]
        [then] = [p for p in points if abs(p["time_ms"] - ms(now["updated"])) <= 1]
        self.assertEqual((then["low"], then["high"]), (shown, shown))

        # Another zri serve goes on with the same run, because the Target has not stopped.
        backend.process.kill()
        backend.process.wait()
        backend = self.start_backend()
        backend.wait_for("history", lambda history: history["runs"][0]["goes_on"])
        run = backend.wait_for("history/run?run=1", lambda run: run["gaps"])
        self.assertEqual([gap["reason"] for gap in run["gaps"]], ["stopped"])
        self.assertEqual(sum(p["starts_segment"] for p in self.wakeups(backend, run)), 2)

        # The Target starts again.
        backend.wait_for("target", lambda target: target["uptime_ms"] >= 6000)
        target.kill()
        target.wait()
        again = subprocess.Popen([self.executable], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(again.wait)
        self.addCleanup(again.kill)
        runs = backend.wait_for("history", lambda history: len(history["runs"]) == 2)["runs"]
        self.assertEqual([(run["run"], run["goes_on"]) for run in runs], [(2, True), (1, False)])
        second = backend.wait_for("history/run?run=2", lambda run: run["interval_ms"])
        self.assertEqual(second["gaps"], [])
        self.assertLess(self.wakeups(backend, second)[0]["low"], self.wakeups(backend, run)[-1]["low"])


if __name__ == "__main__":
    unittest.main()
