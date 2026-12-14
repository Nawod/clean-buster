"""Suggestions and Memory pages. They use the widgets and dialogs from gui.py."""
import ctypes
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QFrame, QHeaderView, QLabel, QProgressBar, QScrollArea,
    QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from cleanbuster import apps, engine, memory, suggest
from cleanbuster.gui import (
    C, LEVEL_RANK, LEVELS, SHORT, ConfirmDialog, InfoDialog, JobRunner, Page, ProgressRow, SortItem, ago, button, fmt,
    hbox, label, level_color, level_pixmap, svg_pixmap,
)

# ---------------------------------------------------------------- suggestions


def analyze(job, roots):
    """Runs every scan in one worker job. The results are handed to the other pages afterwards."""
    out = {}
    steps = [("junk", "Looking for junk", lambda: engine.scan_junk(job)),
             ("storage", "Looking through your files", lambda: engine.scan_storage(job, roots)),
             ("dups", "Comparing large files", lambda: suggest.find_duplicates(job, out["storage"]["items"])),
             ("apps", "Checking programs", lambda: apps.scan_apps(job)),
             ("memory", "Checking memory", lambda: memory.snapshot(job)),
             ("system", "Finishing", suggest.system_facts)]
    for n, (key, text, fn) in enumerate(steps):
        if job.cancelled:
            return None
        job.phase = f"Step {n + 1} of {len(steps)}: {text}"
        job.progress = {}
        out[key] = fn()
    return None if job.cancelled else out


class SuggestPage(Page):
    def __init__(self, win):
        super().__init__(win, "Suggestions", "Checks junk, files, programs and memory, then lists what is worth doing, "
                                             "biggest first. Every step still asks before it changes anything.")
        self.scan_btn = button("Analyze my PC", "primary", self.scan)
        self.head_actions.addWidget(self.scan_btn)
        self.progress = ProgressRow(cancellable=True)
        self.progress.stop.clicked.connect(lambda: self.runner and self.runner.cancel())
        self.lay.addWidget(self.progress)
        self.empty = label("Click Analyze my PC to get suggestions. It takes a few minutes.", "Sub")
        self.empty.setAlignment(Qt.AlignCenter)
        self.lay.addWidget(self.empty, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.lay.addWidget(self.scroll, 1)
        self.scroll.hide()
        self.data = None
        self.items = []
        self.runner = None

    def scan(self):
        if self.win.busy():
            return self.win.toast("Another scan is running", "Wait until it is finished, then try again.", True)
        self.scan_btn.setEnabled(False)
        self.progress.start(busy=True)
        self.runner = JobRunner(self, "analyze", analyze, engine.local_roots())
        self.runner.progress.connect(self._progress)
        self.runner.finished.connect(self._done)

    def _progress(self, p):
        detail = f"{p['files']:,} files" if p.get("files") else p.get("label", "")
        self.progress.set(getattr(self.runner.job, "phase", "") + (f"  ·  {detail}" if detail else ""))

    def _done(self, job):
        self.runner = None
        self.scan_btn.setEnabled(True)
        self.progress.hide()
        if job.status == "error":
            return self.win.toast("Analysis failed", job.error, True)
        if not job.result:
            return self.win.toast("Analysis stopped", "No suggestions were made.")
        self.scan_btn.setText("Analyze again")
        self.load(job.result)

    def load(self, data):
        self.data = data
        self.win.load_results(data)
        self.render()

    def render(self):
        d = self.data
        self.items = suggest.build(d["junk"], d["storage"], d["apps"], d["dups"], d["memory"], d["system"])
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(10)
        for s in self.items:
            v.addWidget(self._card(s))
        if not self.items:
            v.addWidget(label("Nothing to suggest. Your PC looks tidy.", "Sub"))
        v.addStretch(1)
        self.scroll.setWidget(inner)
        self.empty.hide()
        self.scroll.show()
        self.win.set_badge("suggest", str(len(self.items)) if self.items else "")

    def _card(self, s):
        card = QFrame()
        card.setObjectName("DriveCard")
        ic = QLabel()
        ic.setPixmap(level_pixmap(s["impact"]["level"], 22))
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(s["title"], "H2"))
        reason = label(s["reason"], "Sub", wrap=True)
        reason.setTextFormat(Qt.PlainText)
        text.addWidget(reason)
        mem = s["extra"].get("memory")
        size = label(fmt(s["size"]) if s["size"] else f"{fmt(mem)} memory" if mem else "", "H2")
        size.setMinimumWidth(120)
        size.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        info = button("", "link", lambda: self.info(s))
        info.setIcon(QIcon(svg_pixmap("info", C["muted"], 20)))
        info.setToolTip("What happens if I do this?")
        info.setAccessibleName("What happens if I do this?")
        act = button(s["button"], None, lambda: self.act(s))
        act.setMinimumWidth(110)
        row = hbox(ic, text, size, info, act, spacing=14, margins=(16, 12, 16, 12))
        row.setStretch(1, 1)
        card.setLayout(row)
        return card

    def info(self, s):
        facts = [("Space", fmt(s["size"]))] if s["size"] else []
        InfoDialog(self, s["title"], s["impact"], facts, action="do this").exec()

    def act(self, s):
        win, ids = self.win, s["extra"].get("ids", [])
        target = s["target"]
        if target == "junk":
            win.go("junk")
            win.junk.select_ids(ids)
        elif target == "dups":
            self.compare()
        elif target == "files":
            win.go("large")
            win.large.show_only(set(ids), "suggested files from Downloads")
        elif target == "old":
            win.old.show_stale()
            win.go("old")
        elif target in ("apps", "memory"):
            win.go(target)
        elif target == "storagesense":
            os.startfile("ms-settings:storagesense")
        elif target == "hibernate":
            self.hibernate_off(s)

    def compare(self):
        """Read the possible copies completely, then show the confirmed ones."""
        if self.win.busy():
            return self.win.toast("Another scan is running", "Wait until it is finished, then try again.", True)
        if self.data.get("verified"):
            return self._show_copies()
        self.scan_btn.setEnabled(False)
        self.progress.start(busy=False)
        self.runner = JobRunner(self, "compare", suggest.verify_duplicates, self.win.storage["items"], self.data["dups"])
        self.runner.progress.connect(lambda p: p.get("total") and self.progress.set(
            f"Comparing files completely: {fmt(p['read'])} of {fmt(p['total'])}", p["read"] // 2 ** 20, p["total"] // 2 ** 20))
        self.runner.finished.connect(self._compared)

    def _compared(self, job):
        self.runner = None
        self.scan_btn.setEnabled(True)
        self.progress.hide()
        if job.status == "error":
            return self.win.toast("Comparing failed", job.error, True)
        self.data["verified"] = job.status == "done"
        if job.status == "done":
            self.data["dups"] = job.result
            self.render()
        else:
            self.win.toast("Comparing stopped", "Showing the copies that were confirmed so far.")
        self.win.set_copies(job.result)
        self._show_copies()

    def _show_copies(self):
        ids = {x for g in self.win.copies for x in g}
        if not ids:
            return self.win.toast("No exact copies", "The files looked alike, but their content is different.")
        self.win.go("large")
        self.win.large.show_only(ids, "exact copies. Files in the same set have identical content, so keep one of each set")

    def hibernate_off(self, s):
        if not ConfirmDialog(self, "Turn off hibernation?",
                             "Windows will ask for administrator permission, then remove the hibernation file. "
                             "You can turn it on again later with: powercfg /hibernate on",
                             [("hiberfil.sys", fmt(s["size"]))],
                             warn="Hibernate and Fast Startup stop working. Sleep keeps working.", ok_text="Turn off").ask():
            return
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "powercfg.exe", "/hibernate off", None, 0)
        if rc <= 32:
            return self.win.toast("Nothing changed", "Administrator permission was declined.", True)
        QTimer.singleShot(3000, self._hibernate_check)

    def _hibernate_check(self):
        before = self.data["system"]["hiberfil"]
        self.data["system"] = suggest.system_facts()
        if self.data["system"]["hiberfil"]:
            return self.win.toast("Hibernation is still on", "Windows did not remove the file.", True)
        self.win.add_freed(before)
        self.win.toast("Hibernation is off", f"Freed {fmt(before)}.")
        self.win.overview.refresh()
        self.render()


# ---------------------------------------------------------------- memory

STATES = {"leftover": "Likely leftover", "open": "Open", "background": "In the background", "protected": "Protected"}
STATE_RANK = {"leftover": 0, "background": 1, "open": 2, "protected": 3}


def process_impact(g):
    """What closing a group of processes does."""
    if g["protected"]:
        return dict(level="risky", title=g["protected"],
                    effects=["Clean Buster does not close this, because Windows, a driver or this app needs it."])
    if g["state"] == "leftover":
        return dict(level="safe", title="Still running after the program that started it closed", effects=[
            "Nothing that is running now appears to use it: it has no window, does no work and accepts no connections.",
            "If you started it yourself on purpose, start it again afterwards."])
    effects = []
    if g["by"]:
        who = " and ".join(g["by"])
        effects.append(f"{who} started this and uses it. Features of {who} stop working until you restart it.")
    if g["ports"]:
        effects.append("It accepts connections (port " + ", ".join(map(str, g["ports"][:4])) + "), so a browser page, "
                       "tool or another device may be using it.")
    if g["state"] == "open":
        effects += ["It has an open window. The program may ask you to save first.",
                    "Anything you did not save is lost if you force it to close."]
    else:
        effects.append("It has no open window. Background work such as sync, notifications or a VPN connection stops.")
    return dict(level="caution", title=STATES[g["state"]], effects=effects + ["You can simply start it again."])


class Table(QTableWidget):
    def __init__(self, cols, widths):
        super().__init__(0, len(cols))
        self.setHorizontalHeaderLabels(cols)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(40)
        self.setShowGrid(False)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        h = self.horizontalHeader()
        h.setHighlightSections(False)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i, w in enumerate(widths):
            if w:
                self.setColumnWidth(i, w)
            else:
                h.setSectionResizeMode(i, QHeaderView.Stretch)


class MemoryPage(Page):
    def __init__(self, win):
        super().__init__(win, "Memory", "Running programs, leftover background processes and apps that start with Windows. "
                                        "Closing what you do not use frees memory straight away.")
        self.scan_btn = button("Refresh", "primary", self.scan)
        self.head_actions.addWidget(self.scan_btn)
        self.bar = QProgressBar()
        self.bar_text = label("", "Sub")
        self.lay.addWidget(self.bar)
        self.lay.addWidget(self.bar_text)
        self.progress = ProgressRow()
        self.lay.addWidget(self.progress)

        self.views = QStackedWidget()
        group = QButtonGroup(self)
        tabs = []
        for i, text in enumerate(("Running programs", "Startup apps")):
            b = button(text, "tab", lambda _=False, n=i: self._show(n))
            b.setCheckable(True)
            b.setChecked(i == 0)
            group.addButton(b)
            tabs.append(b)
        self.f_show = QComboBox()
        for text, key in (("Programs you can close", "closable"), ("Likely leftovers only", "leftover"), ("Everything", "all")):
            self.f_show.addItem(text, key)
        self.f_show.currentIndexChanged.connect(self.render)
        self.lay.addLayout(hbox(*tabs, "stretch", self.f_show))
        self.table = Table(["Program", "Impact", "Status", "Processes", "CPU", "Running since", "Memory"],
                           [0, 118, 150, 90, 70, 130, 100])
        self.table.setSortingEnabled(True)
        self.table.itemChanged.connect(lambda it: it.column() == 0 and self.update_selection())
        self.table.cellClicked.connect(lambda row, col: col == 1 and self.info(row))
        self.startup = Table(["App", "Status", "Starts for", "Command", "Change"], [230, 110, 120, 0, 130])
        self.views.addWidget(self.table)
        self.views.addWidget(self.startup)
        self.lay.addWidget(self.views, 1)
        self.add_action_bar("Close selected…")
        self.sel_btn.clicked.connect(self.close_selected)
        self.sel_clear.clicked.connect(self.clear)
        self.data = None
        self.runner = None

    def _show(self, n):
        self.views.setCurrentIndex(n)
        self.f_show.setVisible(n == 0)
        self.action_bar.setVisible(n == 0)

    # running programs
    def scan(self):
        if self.runner:
            return
        self.scan_btn.setEnabled(False)
        self.progress.start(busy=True)
        self.progress.text.setText("Checking running programs…")
        self.runner = JobRunner(self, "memory", memory.snapshot)
        self.runner.finished.connect(self._scanned)

    def _scanned(self, job):
        self.runner = None
        self.scan_btn.setEnabled(True)
        self.progress.hide()
        if job.status == "error":
            return self.win.toast("Could not read running programs", job.error, True)
        self.load(job.result)

    def load(self, data):
        self.data = data
        pct = int(data["used"] / data["total"] * 1000)
        self.bar.setRange(0, 1000)
        self.bar.setValue(pct)
        self.bar.setProperty("hot", "true" if pct > 850 else "false")
        self.bar.style().unpolish(self.bar)
        self.bar.style().polish(self.bar)
        self.bar_text.setText(f"{fmt(data['used'])} of {fmt(data['total'])} in use  ·  {fmt(data['available'])} available")
        self.win.set_badge("memory", f"{pct // 10}%")
        left = sum(g["state"] == "leftover" for g in data["groups"])
        self.win.overview.card_status["memory"].setText(
            f"{pct // 10}% in use" + (f"  ·  {left} likely leftover{'s' if left != 1 else ''}" if left else ""))
        self.render()
        self.render_startup()

    def render(self):
        if not self.data:
            return
        mode = self.f_show.currentData()
        rows = [g for g in self.data["groups"] if mode == "all" or g["state"] == "leftover"
                or mode == "closable" and not g["protected"]]
        t = self.table
        t.blockSignals(True)
        t.setSortingEnabled(False)
        t.setRowCount(len(rows))
        for r, g in enumerate(rows):
            g["impact"] = imp = process_impact(g)
            lvl = imp["level"]
            name = g["name"] + (f"  (used by {', '.join(g['by'])})" if g["by"] else "")
            cells = [(name or g["detail"] or "Unknown", name.lower()), (SHORT[lvl], LEVEL_RANK[lvl]),
                     (STATES[g["state"]], STATE_RANK[g["state"]]), (str(g["count"]), g["count"]),
                     (f"{g['cpu']:.0f}%", g["cpu"]), (ago(g["started"]), g["started"]), (fmt(g["mem"]), g["mem"])]
            for c, (text, key) in enumerate(cells):
                it = SortItem(text, key)
                if c == 0:
                    it.setData(Qt.UserRole, g["id"])
                    it.setToolTip(g["detail"] + ("\n" + g["exe"] if g["exe"] else ""))
                    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | (Qt.NoItemFlags if g["protected"] else Qt.ItemIsUserCheckable))
                    if not g["protected"]:
                        it.setCheckState(Qt.Unchecked)
                if c == 1:
                    it.setIcon(QIcon(level_pixmap(lvl)))
                    it.setForeground(level_color(lvl))
                    it.setToolTip("Click to see what closing it does")
                if c == 2 and g["state"] == "leftover":
                    it.setForeground(QColor(C["accent"]))
                elif c in (2, 3, 4, 5):
                    it.setForeground(QColor(C["muted"]))
                if c in (3, 4, 6):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, c, it)
        t.setSortingEnabled(True)
        t.sortByColumn(6, Qt.DescendingOrder)
        t.blockSignals(False)
        self.update_selection()

    def _group(self, row):
        gid = self.table.item(row, 0).data(Qt.UserRole)
        return next(g for g in self.data["groups"] if g["id"] == gid)

    def info(self, row):
        g = self._group(row)
        facts = [("Memory", fmt(g["mem"])), ("Processes", g["count"]), ("Running since", ago(g["started"])),
                 ("Command" if g["state"] == "leftover" else "Program file", g["detail"]), ("Location", g["exe"] or "Unknown")]
        InfoDialog(self, g["name"], g["impact"], facts, action="close it").exec()

    def selected(self):
        return [self._group(r) for r in range(self.table.rowCount())
                if self.table.item(r, 0) and self.table.item(r, 0).checkState() == Qt.Checked
                and self.table.item(r, 0).flags() & Qt.ItemIsUserCheckable] if self.data else []

    def clear(self):
        for r in range(self.table.rowCount()):
            if self.table.item(r, 0).flags() & Qt.ItemIsUserCheckable:
                self.table.item(r, 0).setCheckState(Qt.Unchecked)

    def update_selection(self):
        sel = self.selected()
        self.sel_label.setText(f"{len(sel)} selected  ·  using {fmt(sum(g['mem'] for g in sel))}" if sel
                               else "Nothing selected  ·  tick programs to close them")
        self.sel_btn.setEnabled(bool(sel) and not self.runner)

    def close_selected(self):
        sel = self.selected()
        if not sel or self.runner:
            return
        used = sorted({x for g in sel for x in g["by"]})
        if not ConfirmDialog(self, f"Close {len(sel)} program{'s' if len(sel) != 1 else ''}?",
                             "Clean Buster asks each program to close, the same as clicking its X. Save your work first. "
                             "Programs that stay open are listed next, and you decide about them then.",
                             [(g["name"], fmt(g["mem"])) for g in sel],
                             warn=f"{' and '.join(used)} uses some of these and may stop working properly." if used else "",
                             ok_text="Close programs").ask():
            return
        self._run(memory.close, sel, self._closed)

    def _run(self, fn, groups, then):
        self.sel_btn.setEnabled(False)
        self.scan_btn.setEnabled(False)
        self.progress.start(busy=True)
        self.progress.text.setText("Closing programs…")
        self.runner = JobRunner(self, "close", fn, [g["id"] for g in groups])

        def done(job):
            self.runner = None
            self.progress.hide()
            self.scan_btn.setEnabled(True)
            if job.status == "error":
                self.win.toast("Could not close programs", job.error, True)
                return self.scan()
            then(job.result, groups)

        self.runner.finished.connect(done)

    def _closed(self, res, groups):
        left = [g for g in groups if g["id"] in res["still"]]
        if left and ConfirmDialog(
                self, f"Force {len(left)} program{'s' if len(left) != 1 else ''} to close?",
                "These are still running. Some have no window that could be closed, others may be waiting for you to save. "
                "Forcing them ends them at once.",
                [(g["name"], f"{res['still'][g['id']]} running") for g in left],
                warn="Unsaved work in these programs is lost.", ok_text="Force close",
                ack="I have saved my work in these programs").ask():
            return self._run(memory.kill, left, lambda r, gs: self._finish(r, gs, res["freed"], len(groups)))
        self._finish(res, left, 0, len(groups))

    def _finish(self, res, groups, freed, total):
        still = len(res["still"])
        self.win.toast(f"Closed {total - still} of {total} program{'s' if total != 1 else ''}",
                       f"About {fmt(res['freed'] + freed)} of memory is available again." +
                       (f" {still} still running." if still else ""), still == total)
        self.scan()

    # startup apps
    def render_startup(self):
        items = memory.startup_items()
        t = self.startup
        t.setRowCount(len(items))
        for r, s in enumerate(items):
            for c, text in enumerate([s["name"], "On" if s["enabled"] else "Off",
                                      "All users" if s["machine"] else "You", s["command"]]):
                it = QTableWidgetItem(text)
                it.setToolTip(text)
                if c:
                    it.setForeground(QColor(C["accent"] if c == 1 and s["enabled"] else C["muted"]))
                t.setItem(r, c, it)
            t.removeCellWidget(r, 4)
            if s["locked"]:
                it = QTableWidgetItem("Needs admin" if s["locked"] == "Needs admin" else "Keep on")
                it.setToolTip(s["locked"])
                it.setForeground(QColor(C["faint"]))
                t.setItem(r, 4, it)
            else:
                t.setItem(r, 4, QTableWidgetItem(""))
                t.setCellWidget(r, 4, button("Turn off" if s["enabled"] else "Turn on", "link",
                                             lambda _=False, s=s: self.toggle_startup(s)))

    def toggle_startup(self, s):
        ok, msg = memory.set_startup(s["id"], not s["enabled"])
        self.win.toast(f"{s['name']} is {'off' if s['enabled'] else 'on'}" if ok else "Nothing changed", msg, not ok)
        QTimer.singleShot(0, self.render_startup)  # not while the clicked button is still handling its click
