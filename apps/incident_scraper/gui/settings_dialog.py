"""Settings dialog: portal credentials (password -> keyring only) + run options."""
from __future__ import annotations
import keyring
from PySide6.QtWidgets import (QDialog, QFormLayout, QLineEdit, QSpinBox, QCheckBox,
                               QPushButton, QHBoxLayout, QWidget, QFileDialog, QDialogButtonBox,
                               QDoubleSpinBox, QGroupBox, QVBoxLayout, QTableWidget,
                               QTableWidgetItem, QLabel, QMessageBox)

from .. import appconfig
from ..creds import KEYRING_SERVICE

# Beginner-friendly explanations shown by the "?" info button beside each weight,
# so someone who has never seen this can configure it from the popup alone.
_EFF_PREFACE = (
    "The effort score highlights people doing good resolution work (counted only on "
    "incidents whose status is Closed). A higher weight means this factor matters more "
    "in the ranking; the weights do not need to add up to 1.\n\n")
_SENT_PREFACE = (
    "Sentiment reads each incident's free text and rates its tone from -1 (very negative) "
    "to +1 (very positive), fully offline. Positive words (resolved, improved, great, "
    "thorough, quick) push it up; negative words (broken, delayed, failed, ignored, "
    "negligence) push it down; ALL-CAPS and '!' add emphasis.\n\n"
    "These weights only change how much EACH text field counts toward the incident's "
    "overall tone — they do NOT change which words are positive or negative. A field with "
    "no text is skipped and the remaining fields rebalance.\n\n")

_WEIGHT_TITLES = {
    "effort.quality": "Effort weight — Quality",
    "effort.volume": "Effort weight — Volume",
    "effort.recurrence": "Effort weight — Recurrence",
    "sentiment.description": "Sentiment weight — Description",
    "sentiment.initial_review": "Sentiment weight — Initial review",
    "sentiment.resolution": "Sentiment weight — Resolution",
    "sentiment.comments": "Sentiment weight — Comments",
    "reasons": "Fault reason weights",
}
_WEIGHT_HELP = {
    "effort.quality": _EFF_PREFACE + (
        "QUALITY rewards a thorough, well-written fix. It looks at the 'Resolution / "
        "Immediate Actions' text: longer, constructive write-ups that read positively "
        "(e.g. 'root cause fixed', 'added monitoring', 'PM now following up') score high; "
        "blank or one-line resolutions score low.\n\n"
        "Raise this to reward people who document their fixes properly."),
    "effort.volume": _EFF_PREFACE + (
        "VOLUME rewards throughput — simply how many incidents that person resolved (they "
        "are the 'Assigned To' or 'Updated By' on a Closed incident).\n\n"
        "Raise this to favour people who close a lot of incidents."),
    "effort.recurrence": _EFF_PREFACE + (
        "RECURRENCE rewards people who rarely cause problems. The fewer times a person "
        "appears in incidents' fault tables, the higher they score here.\n\n"
        "Raise this to reward people who do not generate repeat faults."),
    "sentiment.description": _SENT_PREFACE + (
        "This is the weight for the DESCRIPTION — the original problem statement. It is "
        "usually the most negative field, because it describes what went wrong."),
    "sentiment.initial_review": _SENT_PREFACE + (
        "This is the weight for INITIAL REVIEW RESULTS — the reviewer's first assessment "
        "of the incident."),
    "sentiment.resolution": _SENT_PREFACE + (
        "This is the weight for RESOLUTION / IMMEDIATE ACTIONS — what was done to fix it. "
        "Usually the most positive/constructive field, which is why its default weight is "
        "the highest."),
    "sentiment.comments": _SENT_PREFACE + (
        "This is the weight for the COMMENTS in the incident's fault table."),
    "reasons": (
        "These weights drive the 'Troublemakers' ranking. Every time a person is marked at "
        "fault, the reason's weight is added to their score — so a more serious reason "
        "should be a bigger number. For example, Negligence = 3 counts three times as much "
        "as an ordinary reason.\n\n"
        "How to use it:\n"
        "  - Add a row for each reason you want to weight.\n"
        "  - Type the reason EXACTLY as it appears in the portal's fault table "
        "(e.g. 'Negligence', 'Oversight').\n"
        "  - Set its number — bigger = counts more.\n\n"
        "Any reason you do not list here counts as 1.0."),
}

class SettingsDialog(QDialog):
    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self._cfg = dict(cfg)
        self.info_buttons = {}
        form = QFormLayout(self)

        self.url_edit = QLineEdit(cfg.get("portal_url") or "")
        self.user_edit = QLineEdit(cfg.get("username") or "")
        self.pw_edit = QLineEdit()
        self.pw_edit.setEchoMode(QLineEdit.Password)
        self.pw_edit.setPlaceholderText("(leave blank to keep the saved password)")

        out_row = QWidget(); out_lay = QHBoxLayout(out_row); out_lay.setContentsMargins(0, 0, 0, 0)
        self.out_edit = QLineEdit(cfg.get("output_dir") or "output")
        browse = QPushButton("Browse…"); browse.clicked.connect(self._browse)
        out_lay.addWidget(self.out_edit); out_lay.addWidget(browse)

        self.workers_spin = QSpinBox(); self.workers_spin.setRange(1, 10)
        self.workers_spin.setValue(int(cfg.get("workers") or 4))
        self.pseudo_check = QCheckBox("Pseudonymize client names in outputs")
        self.pseudo_check.setChecked(bool(cfg.get("pseudonymize")))
        self.open_last_check = QCheckBox("Open last report on startup")
        self.open_last_check.setChecked(bool(cfg.get("open_last_on_startup")))

        form.addRow("Portal URL", self.url_edit)
        form.addRow("Username", self.user_edit)
        form.addRow("Password", self.pw_edit)
        form.addRow("Output folder", out_row)
        form.addRow("Workers", self.workers_spin)
        form.addRow("", self.pseudo_check)
        form.addRow("", self.open_last_check)

        def _spin(val):
            s = QDoubleSpinBox(); s.setRange(0.0, 1.0); s.setSingleStep(0.05)
            s.setDecimals(2); s.setValue(float(val)); return s

        eff = cfg.get("effort_weights") or {}
        self.effort_spins = {k: _spin(eff.get(k, d)) for k, d in
                             (("quality", 0.45), ("volume", 0.25), ("recurrence", 0.30))}
        snt = cfg.get("sentiment_weights") or {}
        self.sentiment_spins = {k: _spin(snt.get(k, d)) for k, d in
                                (("description", 0.25), ("initial_review", 0.20),
                                 ("resolution", 0.45), ("comments", 0.10))}

        def _info(key):
            b = QPushButton("?")
            b.setFixedWidth(26)
            b.setToolTip("Explain this weight")
            b.clicked.connect(lambda _=False, k=key: self._show_weight_help(k))
            self.info_buttons[key] = b
            return b

        def _weight_row(spin, key):
            w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(spin); h.addWidget(_info(key)); h.addStretch(1)
            return w

        box = QGroupBox("Analysis weights"); bl = QVBoxLayout(box)
        bl.addWidget(QLabel(
            "Effort score — how 'positive contributors' are ranked (resolvers of Closed "
            "incidents). quality = richness/tone of the resolution text; volume = how many "
            "they resolved; recurrence = fewer fault marks scores higher. Click ? for details."))
        ef = QFormLayout()
        for k, s in self.effort_spins.items():
            ef.addRow(k.replace("_", " "), _weight_row(s, f"effort.{k}"))
        bl.addLayout(ef)
        bl.addWidget(QLabel(
            "Sentiment — how much each text field counts toward an incident's sentiment. "
            "Empty fields are ignored and the rest are renormalised. Click ? for details."))
        sf = QFormLayout()
        for k, s in self.sentiment_spins.items():
            sf.addRow(k.replace("_", " "), _weight_row(s, f"sentiment.{k}"))
        bl.addLayout(sf)
        reason_lbl = QWidget(); rlh = QHBoxLayout(reason_lbl); rlh.setContentsMargins(0, 0, 0, 0)
        rlh.addWidget(QLabel(
            "Fault reason weights — how heavily each reason counts toward the troublemaker "
            "ranking. Any reason not listed counts as 1.0."))
        rlh.addWidget(_info("reasons")); rlh.addStretch(1)
        bl.addWidget(reason_lbl)
        self.reason_table = QTableWidget(0, 2)
        self.reason_table.setHorizontalHeaderLabels(["Reason", "Weight"])
        for r, (name, val) in enumerate(sorted((cfg.get("reason_weights") or {}).items())):
            self.reason_table.insertRow(r)
            self.reason_table.setItem(r, 0, QTableWidgetItem(str(name)))
            self.reason_table.setItem(r, 1, QTableWidgetItem(str(val)))
        bl.addWidget(self.reason_table)
        btns = QWidget(); bh = QHBoxLayout(btns); bh.setContentsMargins(0, 0, 0, 0)
        add_b = QPushButton("Add reason"); rm_b = QPushButton("Remove selected")
        add_b.clicked.connect(lambda: self.reason_table.insertRow(self.reason_table.rowCount()))
        rm_b.clicked.connect(lambda: self.reason_table.removeRow(self.reason_table.currentRow())
                             if self.reason_table.currentRow() >= 0 else None)
        bh.addWidget(add_b); bh.addWidget(rm_b); bh.addStretch(1)
        bl.addWidget(btns)
        form.addRow(box)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Select output folder", self.out_edit.text())
        if d:
            self.out_edit.setText(d)

    def _show_weight_help(self, key):
        QMessageBox.information(self, _WEIGHT_TITLES.get(key, "Weight"),
                                _WEIGHT_HELP.get(key, ""))

    def _reason_weights(self) -> dict:
        out = {}
        for r in range(self.reason_table.rowCount()):
            name = self.reason_table.item(r, 0)
            val = self.reason_table.item(r, 1)
            if name and name.text().strip():
                try:
                    out[name.text().strip()] = float(val.text()) if val and val.text() else 1.0
                except ValueError:
                    out[name.text().strip()] = 1.0
        return out

    def values(self) -> dict:
        return {
            "portal_url": self.url_edit.text().strip() or "https://portal.contoso.example",
            "username": self.user_edit.text().strip() or None,
            "output_dir": self.out_edit.text().strip() or "output",
            "workers": self.workers_spin.value(),
            "pseudonymize": self.pseudo_check.isChecked(),
            "open_last_on_startup": self.open_last_check.isChecked(),
            "effort_weights": {k: s.value() for k, s in self.effort_spins.items()},
            "sentiment_weights": {k: s.value() for k, s in self.sentiment_spins.items()},
            "reason_weights": self._reason_weights(),
        }

    def save(self):
        vals = self.values()
        appconfig.save(vals)
        pw = self.pw_edit.text()
        if pw and vals["username"]:
            keyring.set_password(KEYRING_SERVICE, vals["username"], pw)
        return vals

    def _on_save(self):
        self.save()
        self.accept()
