"""Phone alerts when the drive reviewer fails: a drive it rejected, or runs that stop before they finish.

Failures only. The text passes through a public service (ntfy.sh), so it never holds a route, a time, a place, an
identifier, a key or an address. The topic is secret: it lives only in Railway and is never printed.
"""
from __future__ import annotations
import json
import urllib.request

SERVER = "https://ntfy.sh"
STATE_KEY = "automated-ram-reviews/v1/alert-state.json"
UNFINISHED_RUNS = 3  # in a row, about 15 minutes; the crashes of 11/26-12/2 were gone after one or two runs
STORAGE_WAITS = (300, 300)  # seconds between three tries; Railway starts no other run meanwhile
KEPT = 50  # unsent alerts, and drives already told

REJECTED = {
    "recorded-source-not-verified": "its build ({build}) is not on the reviewer's list. It is reviewed by itself once the "
                                    "build is added, if that is within 14 days.",
    "mixed-recorded-source": "it holds more than one build ({build} is the second).",
    "no-build-named": "it does not name a build that can be checked.",
    "missing-source-header": "part of it does not say which build it was recorded on.",
    None: "the recording is damaged or out of order.",
}


def _fetch(request):
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read()


class Phone:
    """The ntfy topic the drive advisor already uses. Nothing here raises: an alert never stops a review."""
    def __init__(self, topic, *, fetch=_fetch):
        self.topic, self.fetch = topic, fetch

    def send(self, title, message):
        sent = False
        if self.topic:
            body = json.dumps({"topic": self.topic, "title": title, "message": message}).encode()
            try:
                self.fetch(urllib.request.Request(SERVER, data=body, headers={"Content-Type": "application/json"}))
                sent = True
            except Exception:
                pass  # the error can quote the request, so only the outcome is printed
        print("RAM_AUTO_ALERT " + json.dumps({"title": title, "sent": sent}, separators=(",", ":")), flush=True)
        return sent

    def told_recently(self, title):
        """Whether ntfy still holds this alert (it keeps them 12 hours): the only memory left without storage."""
        if not self.topic:
            return False
        try:
            lines = self.fetch(urllib.request.Request(f"{SERVER}/{self.topic}/json?poll=1&since=12h")).splitlines()
            return any(json.loads(line).get("title") == title for line in lines)
        except Exception:
            return False


def storage_unreachable(phone):
    title = "Drive reviewer has no storage"
    if not phone.told_recently(title):
        phone.send(title, "It cannot use the storage that holds the recordings, so no drives are reviewed until that is "
                          "fixed. The truck is not affected.")


def _clean(state):
    """The saved record with anything unexpected left out; the reviews matter more than the alert record."""
    state = state if isinstance(state, dict) else {}
    runs, pending, told = (state.get(key) for key in ("unfinishedRuns", "pending", "rejectedTold"))
    return {"unfinishedRuns": runs if type(runs) is int and runs >= 0 else 0,
            "failureTold": state.get("failureTold") is True,
            "pending": [a for a in pending if isinstance(a, dict) and {"title", "message"} <= a.keys()]
                       if isinstance(pending, list) else [],
            "rejectedTold": [t for t in told if isinstance(t, str)] if isinstance(told, list) else []}


class Alerts:
    """Counts a run as unfinished before it starts and clears that when it ends, so a run that is killed counts too."""
    def __init__(self, load, save, phone, *, sleep):
        self.load, self.save, self.phone, self.sleep = load, save, phone, sleep

    def start(self):
        for wait in (*STORAGE_WAITS, None):
            try:
                try:
                    self.state = _clean(self.load())
                except ValueError:  # not JSON
                    self.state = _clean(None)
                self.state["unfinishedRuns"] += 1
                self.save(self.state)
                break
            except Exception:
                if wait is None:
                    storage_unreachable(self.phone)
                    raise
                self.sleep(wait)
        if self.state["unfinishedRuns"] > UNFINISHED_RUNS and not self.state["failureTold"]:
            self.state["failureTold"] = self.phone.send(
                "Drive reviewer keeps failing",
                f"The last {UNFINISHED_RUNS} runs stopped before they finished, so drives may not be reviewed until that is "
                "fixed. The truck is not affected.")
            self.save(self.state)

    def drive_rejected(self, route_hash, problem, commit, segments):
        key = ":".join((route_hash, str(problem), str(commit)))
        if key in self.state["rejectedTold"]:
            return  # the same drive with more uploads
        self.state["rejectedTold"] = [*self.state["rejectedTold"], key][-KEPT:]
        if problem == "recorded-source-not-verified" and not commit:
            problem = "no-build-named"
        why = REJECTED[problem].format(build=(commit or "")[:7])
        self.state["pending"] = [*self.state["pending"], {
            "title": "Drive not reviewed", "message": f"A drive of about {segments} min was rejected: {why}"}][-KEPT:]

    def finish(self):
        unsent = [a for a in self.state["pending"] if not self.phone.send(a["title"], a["message"])]
        self.save({**self.state, "unfinishedRuns": 0, "failureTold": False, "pending": unsent})
