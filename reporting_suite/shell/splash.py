"""Animated startup splash: logo fragments assemble, banner rises, fade out."""
import json
import logging
import random
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import (QAbstractAnimation, QEasingCurve, QParallelAnimationGroup, QPauseAnimation,
                            QPoint, QPropertyAnimation, QSequentialAnimationGroup, Qt)
from PySide6.QtGui import QColor, QGuiApplication, QPixmap
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect,
                               QGraphicsOpacityEffect, QLabel, QVBoxLayout, QWidget)

from reporting_suite import PRODUCT_NAME, SUITE_VERSION, credit
from reporting_suite.shell import tamper
from reporting_suite.shell.theme import PALETTE

ASSEMBLE_MS, BANNER_MS, HOLD_MS, FADE_MS = 1400, 600, 500, 400
TOTAL_MS = ASSEMBLE_MS + BANNER_MS + HOLD_MS + FADE_MS   # 2900
STAGGER_MS = 40
SIZE = (560, 380)
MARGIN = 24                      # room around the card for the soft shadow
BANNER_H = 92
SPLASH_DIR = Path(__file__).resolve().parents[1] / "assets" / "splash"


def _opacity(widget: QWidget, value: float) -> QGraphicsOpacityEffect:
    eff = QGraphicsOpacityEffect(widget)
    eff.setOpacity(value)
    widget.setGraphicsEffect(eff)
    return eff


class AnimatedSplash(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(*SIZE)
        self._on_finished: Optional[Callable[[], None]] = None
        self._anim: Optional[QSequentialAnimationGroup] = None
        self._fired = False
        self._started = False

        card = QFrame(self)
        card.setObjectName("splashCard")
        card.setGeometry(MARGIN, MARGIN, SIZE[0] - 2 * MARGIN, SIZE[1] - 2 * MARGIN)
        card.setStyleSheet("#splashCard { background: white; border-radius: 18px; }")
        shadow = QGraphicsDropShadowEffect(card)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 5)
        shadow.setColor(QColor(30, 37, 54, 90))
        card.setGraphicsEffect(shadow)
        # Children live in a plain overlay, not in the shadowed card, so the
        # shadow effect never has to re-render the animating children.
        card = QWidget(self)
        card.setGeometry(MARGIN, MARGIN, SIZE[0] - 2 * MARGIN, SIZE[1] - 2 * MARGIN)
        self._card = card

        man = json.loads((SPLASH_DIR / "manifest.json").read_text())
        self._lx = (card.width() - man["w"]) // 2
        self._ly = 52
        rng = random.Random(7)
        self._frags = []
        for f in man["frags"]:
            lab = QLabel(card)
            pm = QPixmap(str(SPLASH_DIR / f["file"]))
            pm.setDevicePixelRatio(man.get("scale", 1))
            lab.setPixmap(pm)
            lab.resize(pm.deviceIndependentSize().toSize())
            home = QPoint(self._lx + f["x"], self._ly + f["y"])
            start = home + QPoint(rng.randint(-260, 260), rng.randint(-180, 180))
            lab.move(start)
            eff = _opacity(lab, 0.0)
            self._frags.append((lab, eff, start, home))

        banner = QFrame(card)
        banner.setObjectName("splashBanner")
        bw = card.width() - 2 * 28
        self._banner_rest = QPoint(28, card.height() - BANNER_H - 26)
        banner.setGeometry(self._banner_rest.x(), self._banner_rest.y() + 30,
                           bw, BANNER_H)
        banner.setStyleSheet(
            f"#splashBanner {{ background: {PALETTE['brand']}; border-radius: 12px; }}"
            "#splashBanner QLabel { color: white; background: transparent; }")
        lay = QVBoxLayout(banner)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(2)
        for text, css in ((PRODUCT_NAME, "font-size: 14pt; font-weight: 600;"),
                          (f"v{SUITE_VERSION}", "font-size: 10pt;"),
                          (credit.CREDIT, "font-size: 9pt; color: #dfe5f5;")):
            lab = QLabel(text)
            lab.setAlignment(Qt.AlignCenter)
            lab.setStyleSheet(css)
            lay.addWidget(lab)
        self._banner = banner
        self._banner_eff = _opacity(banner, 0.0)

    # -- animation ------------------------------------------------------
    def _build(self) -> QSequentialAnimationGroup:
        n = len(self._frags)
        dur = ASSEMBLE_MS - STAGGER_MS * (n - 1)
        assemble = QParallelAnimationGroup()
        for i, (lab, eff, start, home) in enumerate(self._frags):
            seq = QSequentialAnimationGroup()
            seq.addPause(STAGGER_MS * i)
            par = QParallelAnimationGroup()
            mv = QPropertyAnimation(lab, b"pos")
            mv.setDuration(dur)
            mv.setStartValue(start)
            mv.setEndValue(home)
            mv.setEasingCurve(QEasingCurve.OutCubic)
            fd = QPropertyAnimation(eff, b"opacity")
            fd.setDuration(dur)
            fd.setStartValue(0.0)
            fd.setEndValue(1.0)
            fd.setEasingCurve(QEasingCurve.OutCubic)
            par.addAnimation(mv)
            par.addAnimation(fd)
            seq.addAnimation(par)
            assemble.addAnimation(seq)

        rest = self._banner_rest
        banner = QParallelAnimationGroup()
        slide = QPropertyAnimation(self._banner, b"pos")
        slide.setDuration(BANNER_MS)
        slide.setStartValue(QPoint(rest.x(), rest.y() + 30))
        slide.setEndValue(rest)
        slide.setEasingCurve(QEasingCurve.OutCubic)
        fade_in = QPropertyAnimation(self._banner_eff, b"opacity")
        fade_in.setDuration(BANNER_MS)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.OutCubic)
        banner.addAnimation(slide)
        banner.addAnimation(fade_in)

        out = QPropertyAnimation(self, b"windowOpacity")
        out.setDuration(FADE_MS)
        out.setStartValue(1.0)
        out.setEndValue(0.0)

        total = QSequentialAnimationGroup(self)
        total.addAnimation(assemble)
        total.addAnimation(banner)
        total.addAnimation(QPauseAnimation(HOLD_MS))
        total.addAnimation(out)
        total.stateChanged.connect(self._on_state)
        return total

    def start(self, on_finished: Callable[[], None]) -> None:
        if self._started:
            return
        self._on_finished = on_finished
        if not tamper.check_or_quit(self, site="splash"):
            return                      # tamper module shows the notice and exits
        scr = QGuiApplication.primaryScreen()
        if scr is not None:
            g = scr.availableGeometry()
            self.move(g.center().x() - self.width() // 2,
                      g.center().y() - self.height() // 2)
        self._started = True
        self.setWindowOpacity(1.0)
        self.show()
        self._anim = self._build()
        self._anim.start()

    def _on_state(self, new, old) -> None:
        if new == QAbstractAnimation.Stopped:
            self._finish()

    def closeEvent(self, event) -> None:
        if self._started and not self._fired:
            if self._anim is not None:
                self._anim.blockSignals(True)
                self._anim.stop()
            self._finish()
        super().closeEvent(event)

    def _finish(self) -> None:
        """Run on_finished exactly once (never on the tamper path), then close."""
        if self._fired or not self._started:
            return
        self._fired = True
        # Callback first: closing the only window would otherwise quit the app.
        try:
            if self._on_finished:
                self._on_finished()
        except Exception:                       # noqa: BLE001 - the splash must never stick
            logging.getLogger("reporting_suite").exception("Splash on_finished callback failed")
        finally:
            self.close()
