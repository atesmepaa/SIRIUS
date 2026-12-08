#!/usr/bin/env python3
"""
Sirius — masaüstü evcil hayvanı. Taskbarın ve pencerelerin üstünde gezer,
oturur, koklar, uyur, havlar. Mevsime göre giyinir, gece uyur, saat başı
mola hatırlatır, bildirim gelince havlar.

  Sol tık        : havla / zıpla (uyuyorsa gerinerek uyanır)
  Sürükle-bırak  : tut, fırlat (yer çekimiyle düşer; pencerenin üstüne de konabilir)
  Sağ tık        : menü
  Tepsi ikonu    : göster/gizle, yanıma çağır, tüm ayarlar

Wayland'de (KDE Plasma varsayılanı) pencereler kendi konumlarını
belirleyemez; bu yüzden program otomatik olarak XWayland (xcb) ile açılır.
Pencere konumları ve imleç KDE'de küçük bir KWin betiği ile alınır.
"""
import argparse
import json
import math
import os
import random
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

# Wayland'de konumlandırma için XWayland kullan (--wayland ile kapatılabilir)
if "--wayland" not in sys.argv and os.environ.get("WAYLAND_DISPLAY"):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

from PyQt6.QtCore import (Qt, QTimer, QPoint, QPointF, QRect, QRectF, QObject, QProcess,
                          pyqtSignal, pyqtSlot, pyqtClassInfo)
from PyQt6.QtGui import (QPixmap, QPainter, QTransform, QCursor, QGuiApplication, QAction,
                         QActionGroup, QIcon, QColor, QFont, QFontMetrics, QPen, QPolygonF)
from PyQt6.QtWidgets import QApplication, QWidget, QMenu, QSystemTrayIcon

HERE = Path(__file__).resolve().parent
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "sirius-pet" / "settings.json"
OLD_CONFIG = CONFIG.parent.parent / "frenchie-pet" / "settings.json"
TICK_MS = 33          # ~30 fps
GRAVITY = 0.9         # px/tick² (ölçek 3 için)

SEASONS = {"winter": "Kış", "summer": "Yaz"}   # ilkbahar ve sonbaharda kıyafetsiz

DEFAULTS = {
    "seasonal": True,          # mevsim kıyafetleri
    "season": "auto",          # auto | winter | summer
    "window_walk": True,       # pencerelerin üstüne çıksın
    "day_night": True,         # gece uyusun, sabah gerinsin
    "night_start": 23, "night_end": 7,
    "break_reminder": True,    # saat başı mola
    "break_start": 9, "break_end": 23,
    "notify_bark": True,       # bildirimlere havla
}

DURATIONS = {
    "idle": (2, 5), "walk": (3, 9), "run": (1.5, 3.5), "sit": (4, 10),
    "sniff": (2, 4), "sleep": (20, 60),
}
NEXT = {
    "idle":  {"walk": 5, "sit": 2, "sniff": 2, "run": 1, "idle": 1},
    "walk":  {"idle": 3, "walk": 2, "sniff": 2, "sit": 2, "run": 1},
    "run":   {"idle": 3, "walk": 1, "sit": 1},
    "sit":   {"idle": 3, "walk": 2, "sleep": 2},
    "sniff": {"walk": 3, "idle": 2, "sit": 1},
    "stretch": {"idle": 2, "walk": 2},
}


def season_for(month):
    return {12: "winter", 1: "winter", 2: "winter",
            6: "summer", 7: "summer", 8: "summer"}.get(month)


def bypass_flags(managed=False):
    f = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
         | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
    if not managed:
        # Pencere yöneticisini atla: "Masaüstünü göster" gizleyemez, hep en üstte kalır
        f |= Qt.WindowType.X11BypassWindowManagerHint
    return f


# ==========================================================================
# Ayarlar
# ==========================================================================
class Settings(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        for path in (CONFIG, OLD_CONFIG):          # eski (frenchie-pet) ayarları da oku
            try:
                self.update(json.loads(path.read_text()))
                break
            except (OSError, ValueError):
                continue

    def save(self):
        try:
            CONFIG.parent.mkdir(parents=True, exist_ok=True)
            CONFIG.write_text(json.dumps(self, indent=2))
        except OSError as e:
            print("Ayarlar kaydedilemedi:", e, file=sys.stderr)


# ==========================================================================
# KWin köprüsü: imleç konumu + açık pencereler
# XWayland altında QCursor.pos() yalnızca imleç bir X11 penceresinin
# üstündeyken güncellenir ve diğer pencereleri hiç göremeyiz. KDE'de bu
# yüzden küçük bir KWin betiği yükleyip bilgileri D-Bus üzerinden alıyoruz.
# ==========================================================================
DBUS_NAME = "org.sirius.Pet"
KWIN_SCRIPT_NAME = "sirius-pet-bridge"
KWIN_JS = r"""
var FR = "%s";
var lastC = 0;
function vg() {
    var g = workspace.virtualScreenGeometry;
    return [g.x, g.y, g.width, g.height];
}
function sendCursor() {
    var now = Date.now();
    if (now - lastC < 12) return;
    lastC = now;
    var p = workspace.cursorPos;
    callDBus(FR, "/", FR, "cursor", p.x + "," + p.y + "," + vg().join(","));
}
function allWindows() {
    if (workspace.stackingOrder !== undefined) return workspace.stackingOrder;  // alttan üste
    if (workspace.windowList) return workspace.windowList();
    return workspace.clientList();
}
function onCurrentDesktop(w) {
    try {
        if (w.onAllDesktops) return true;
        var cd = workspace.currentDesktop;
        if (w.desktops !== undefined) {               // KWin 6
            for (var i = 0; i < w.desktops.length; i++)
                if (w.desktops[i].id === cd.id) return true;
            return false;
        }
        return w.desktop === cd;                      // KWin 5
    } catch (e) { return true; }
}
function sendWindows() {
    var out = [];
    var list = allWindows();
    for (var i = 0; i < list.length; i++) {
        var w = list[i];
        try {
            if (!w.normalWindow || w.minimized || w.fullScreen || w.deleted) continue;
            if (String(w.caption).indexOf("Sirius") === 0) continue;
            if (!onCurrentDesktop(w)) continue;
            var g = w.frameGeometry;
            out.push([String(w.internalId), g.x, g.y, g.width, g.height]);
        } catch (e) {}
    }
    callDBus(FR, "/", FR, "wins", JSON.stringify({vg: vg(), wins: out}));
}
function hook(w) {
    try { w.frameGeometryChanged.connect(sendWindows); } catch (e) {}
    try { w.minimizedChanged.connect(sendWindows); } catch (e) {}
    try { w.fullScreenChanged.connect(sendWindows); } catch (e) {}
}
var init = allWindows();
for (var i = 0; i < init.length; i++) hook(init[i]);
function added(w) { hook(w); sendWindows(); }
function activated() {
    callDBus(FR, "/", FR, "activated", "");
    sendWindows();
}
if (workspace.windowAdded !== undefined) {
    workspace.windowAdded.connect(added);
    workspace.windowRemoved.connect(sendWindows);
    workspace.windowActivated.connect(activated);
} else {
    workspace.clientAdded.connect(added);
    workspace.clientRemoved.connect(sendWindows);
    workspace.clientActivated.connect(activated);
    workspace.clientMinimized.connect(sendWindows);
    workspace.clientUnminimized.connect(sendWindows);
}
try { workspace.stackingOrderChanged.connect(sendWindows); } catch (e) {}
try { workspace.currentDesktopChanged.connect(sendWindows); } catch (e) {}
workspace.cursorPosChanged.connect(sendCursor);
sendCursor();
sendWindows();
""" % DBUS_NAME


@pyqtClassInfo("D-Bus Interface", DBUS_NAME)
class KWinBridge(QObject):
    windowsChanged = pyqtSignal()
    activatedChanged = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.cursor_pos = None
        self.win_list = []          # [(id, x, y, w, h)] alttan üste, Qt koordinatları
        self.active = False
        if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", ""):
            try:
                self._setup()
            except Exception as e:
                print("KWin köprüsü başlatılamadı:", e, file=sys.stderr)

    def _setup(self):
        from PyQt6.QtDBus import QDBusConnection, QDBusInterface
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected():
            raise RuntimeError("D-Bus oturum veriyoluna bağlanılamadı")
        if not bus.registerService(DBUS_NAME):
            raise RuntimeError("D-Bus adı alınamadı (Sirius zaten çalışıyor olabilir)")
        bus.registerObject("/", self, QDBusConnection.RegisterOption.ExportAllSlots)

        js = Path(tempfile.gettempdir()) / f"{KWIN_SCRIPT_NAME}-{os.getuid()}.js"
        js.write_text(KWIN_JS)
        self.scripting = QDBusInterface("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", bus)
        self.scripting.call("unloadScript", KWIN_SCRIPT_NAME)
        for old in ("frenchie-pet-cursor", "frenchie-pet-bridge"):    # eski sürüm kalıntıları
            self.scripting.call("unloadScript", old)
        reply = self.scripting.call("loadScript", str(js), KWIN_SCRIPT_NAME)
        args = reply.arguments()
        if not args or not isinstance(args[0], int) or args[0] < 0:
            raise RuntimeError("KWin betiği yüklenemedi: %s" % reply.errorMessage())
        sid = args[0]
        for path in (f"/Scripting/Script{sid}", f"/{sid}"):          # Plasma 6 / 5
            r = QDBusInterface("org.kde.KWin", path, "org.kde.kwin.Script", bus).call("run")
            if not r.errorName():
                break
        self.scripting.call("start")
        self.active = True

    def _mapper(self, gx, gy, gw, gh):
        # KWin mantıksal koordinatlarını Qt (XWayland) koordinatlarına çevir
        vg = QGuiApplication.primaryScreen().virtualGeometry()
        sx = vg.width() / gw if gw else 1.0
        sy = vg.height() / gh if gh else 1.0
        return lambda x, y: (vg.x() + (x - gx) * sx, vg.y() + (y - gy) * sy), sx, sy

    @pyqtSlot(str)
    def cursor(self, data):
        try:
            x, y, gx, gy, gw, gh = (float(v) for v in data.split(","))
        except ValueError:
            return
        m, _, _ = self._mapper(gx, gy, gw, gh)
        qx, qy = m(x, y)
        self.cursor_pos = QPoint(int(qx), int(qy))

    @pyqtSlot(str)
    def wins(self, data):
        try:
            d = json.loads(data)
            m, sx, sy = self._mapper(*d["vg"])
            out = []
            for wid, x, y, w, h in d["wins"]:
                qx, qy = m(x, y)
                out.append((wid, qx, qy, w * sx, h * sy))
        except (ValueError, KeyError, TypeError):
            return
        self.win_list = out
        self.windowsChanged.emit()

    @pyqtSlot(str)
    def activated(self, _):
        self.activatedChanged.emit()

    def pos(self):
        if self.active and self.cursor_pos is not None:
            return self.cursor_pos
        return QCursor.pos()

    def shutdown(self):
        if self.active and hasattr(self, "scripting"):
            self.scripting.call("unloadScript", KWIN_SCRIPT_NAME)
            self.active = False


# ==========================================================================
# Bildirim dinleyici (dbus-monitor ile org.freedesktop.Notifications.Notify)
# ==========================================================================
class NotifyWatcher(QObject):
    notified = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.last = 0.0
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(self._read)
        exe = shutil.which("dbus-monitor")
        if exe:
            self.proc.start(exe, ["--session",
                                  "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"])
        else:
            print("dbus-monitor bulunamadı; bildirimlere havlama kapalı.", file=sys.stderr)

    def _read(self):
        data = bytes(self.proc.readAllStandardOutput()).decode(errors="ignore")
        if "member=Notify" in data and time.monotonic() - self.last > 3:
            self.last = time.monotonic()
            self.notified.emit()

    def stop(self):
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(500)


# ==========================================================================
# Konuşma balonu ve kapı
# ==========================================================================
class Bubble(QWidget):
    clicked = pyqtSignal()

    def __init__(self, scale, managed):
        super().__init__()
        self.setWindowFlags(bypass_flags(managed))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Sirius-bubble")
        self.s = max(2, scale)
        self.font = QFont()
        self.font.setBold(True)
        self.font.setPixelSize(5 * self.s)
        self.text = ""

    def show_text(self, text):
        self.text = text
        fm = QFontMetrics(self.font)
        r = fm.boundingRect(QRect(0, 0, 1000, 1000), Qt.AlignmentFlag.AlignCenter, text)
        pad, tail = 5 * self.s, 4 * self.s
        self.setFixedSize(r.width() + 2 * pad, r.height() + 2 * pad + tail)
        self.show()
        self.raise_()

    def place(self, cx, bottom):
        scr = QGuiApplication.screenAt(QPoint(int(cx), int(bottom))) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        x = int(min(max(cx - self.width() / 2, g.left()), g.right() - self.width()))
        self.move(x, int(bottom - self.height()))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        s, tail = self.s, 4 * self.s
        body = QRect(s, s, self.width() - 2 * s, self.height() - tail - 2 * s)
        p.setPen(QPen(QColor(16, 16, 22), s))
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(body, 2 * s, 2 * s)
        cx = self.width() / 2
        tri = QPolygonF([QPointF(cx - 3 * s, body.bottom() - s / 2),
                         QPointF(cx + 3 * s, body.bottom() - s / 2),
                         QPointF(cx, body.bottom() + tail - s)])
        p.drawPolygon(tri)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRect(QRectF(cx - 3 * s + s, body.bottom() - 2 * s, 4 * s, 2 * s))
        p.setPen(QColor(16, 16, 22))
        p.setFont(self.font)
        p.drawText(body, Qt.AlignmentFlag.AlignCenter, self.text)
        p.end()

    def mousePressEvent(self, _):
        self.clicked.emit()


class Door(QWidget):
    clicked = pyqtSignal()

    def __init__(self, scale, managed):
        super().__init__()
        self.setWindowFlags(bypass_flags(managed))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Sirius-door")
        src = QPixmap(str(HERE / "door.png"))
        self.pix = src.scaled(src.width() * scale, src.height() * scale,
                              Qt.AspectRatioMode.IgnoreAspectRatio,
                              Qt.TransformationMode.FastTransformation)
        self.setFixedSize(self.pix.size())

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pix)
        p.end()

    def mousePressEvent(self, _):
        self.clicked.emit()


# ==========================================================================
# Sirius
# ==========================================================================
class Sirius(QWidget):
    def __init__(self, args):
        super().__init__()
        self.args = args
        self.scale = args.scale
        self.m = self.scale / 3          # hız çarpanı
        self.sink = self.scale           # pencere kenarına 1 piksel bas
        self.settings = Settings()

        self.setWindowFlags(bypass_flags(args.managed))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Sirius")

        self._load_sprites()
        self.setFixedSize(self.fw, self.fh)

        # durum
        self.facing = 1
        self.state = "idle"
        self.anim = "idle"
        self.frame = 0
        self.anim_acc = 0.0
        self.state_ticks = 0
        self.vx = self.vy = 0.0
        self.airborne = False
        self.thrown = False
        self.dragging = False
        self.press_pos = None
        self.drag_off = QPoint()
        self.last_global = QPoint()
        self.drag_vel = (0, 0)
        self.follow = False
        self.zoomie_turns = 0
        self.plat = None                 # üstünde durduğu pencere kenarı
        self.platforms = []
        self.ignore_plat = None
        self.climb = None
        self.after_land = "idle"
        self.reminding = None            # None | "go" | "wait"
        self.last_remind = None

        # yardımcılar
        self.bridge = KWinBridge()
        self.bridge.windowsChanged.connect(self._rebuild_platforms)
        self.bridge.activatedChanged.connect(self._on_activated)
        self.menu_guard = QTimer(self)
        self.menu_guard.timeout.connect(self._guard_menu)
        self.notifier = NotifyWatcher()
        self.notifier.notified.connect(self.on_notification)
        self.bubble = Bubble(self.scale, args.managed)
        self.bubble.clicked.connect(self.end_reminder)
        self.door = Door(self.scale, args.managed)
        self.door.clicked.connect(self.end_reminder)
        app = QApplication.instance()
        app.aboutToQuit.connect(self.bridge.shutdown)
        app.aboutToQuit.connect(self.notifier.stop)

        self.screen_geo = QGuiApplication.primaryScreen().availableGeometry()
        self.x = float(self.screen_geo.left() + random.randint(0, max(1, self.screen_geo.width() - self.fw)))
        self.y = float(self.ground_y())

        self.season = None
        self.apply_season()
        self._build_actions()
        self._build_tray()

        if self.is_night():
            self.set_state("sleep")
        else:
            self.set_state("idle")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(TICK_MS)
        self.raise_timer = QTimer(self)
        self.raise_timer.timeout.connect(self._raise_all)
        self.raise_timer.start(5000)
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.check_clock)
        self.clock_timer.start(15000)

        self.move(int(self.x), int(self.y))
        self.show()

    # ------------------------------------------------------------ sprite
    def _load_sheet(self, path, meta):
        sheet = QPixmap(str(path))
        if sheet.isNull():
            return None
        w, h = meta["frame_w"], meta["frame_h"]
        flip = QTransform().scale(-1, 1)
        anims = {}
        for name, a in meta["animations"].items():
            frames = []
            for i in range(a["frames"]):
                fr = sheet.copy(QRect(i * w, a["row"] * h, w, h)).scaled(
                    self.fw, self.fh, Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.FastTransformation)
                frames.append({1: fr, -1: fr.transformed(flip)})
            anims[name] = {"frames": frames, "fps": a["fps"]}
        icon = sheet.copy(QRect(14, meta["animations"]["idle"]["row"] * h, 26, 26))
        return anims, icon

    def _load_sprites(self):
        meta = json.loads((HERE / "sprites.json").read_text())
        self.fw, self.fh = meta["frame_w"] * self.scale, meta["frame_h"] * self.scale
        self.sheets = {}
        base = self._load_sheet(HERE / "spritesheet.png", meta)
        if base is None:
            sys.exit("spritesheet.png yüklenemedi — önce make_sprites.py çalıştır.")
        self.sheets[None] = base
        for s in SEASONS:
            got = self._load_sheet(HERE / f"spritesheet_{s}.png", meta)
            if got:
                self.sheets[s] = got
        self.anims = base[0]

    def wanted_season(self):
        if not self.settings["seasonal"]:
            return None
        s = self.settings["season"]
        if s == "auto":
            s = season_for(datetime.now().month)
        return s if s in self.sheets else None

    def apply_season(self):
        s = self.wanted_season()
        if s == self.season and hasattr(self, "tray"):
            return
        self.season = s
        self.anims = self.sheets[s][0]
        self.frame %= len(self.anims[self.anim]["frames"])
        self._update_frame()
        if hasattr(self, "tray"):
            self.tray.setIcon(self._icon())

    def _icon(self):
        pm = self.sheets[self.season][1]
        return QIcon(pm.scaled(64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.FastTransformation))

    def current_pixmap(self):
        return self.anims[self.anim]["frames"][self.frame][self.facing]

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(0, 0, self.current_pixmap())
        p.end()

    def _update_frame(self):
        self.setMask(self.current_pixmap().mask())   # şeffaf yerler tıklamayı geçirir
        self.update()

    # ------------------------------------------------------------ geometri
    def floor_y(self):
        return self.screen_geo.bottom() - self.fh + 1 + self.args.ground_offset

    def ground_y(self):
        if self.plat:
            return self.plat["y"] - self.fh + self.sink
        return self.floor_y()

    def scr_min_x(self):
        return self.screen_geo.left()

    def scr_max_x(self):
        return self.screen_geo.right() - self.fw + 1

    def min_x(self):
        if self.plat:
            return self.plat["x0"] - self.fw * 0.3
        return self.scr_min_x()

    def max_x(self):
        if self.plat:
            return self.plat["x1"] - self.fw * 0.7
        return self.scr_max_x()

    def center_x(self):
        return self.x + self.fw / 2

    def refresh_screen(self):
        c = QPoint(int(self.center_x()), int(self.y + self.fh / 2))
        scr = QGuiApplication.screenAt(c) or QGuiApplication.primaryScreen()
        self.screen_geo = scr.availableGeometry()

    # ------------------------------------------------------------ pencere platformları
    def windows_enabled(self):
        return self.settings["window_walk"] and self.bridge.active

    def _rebuild_platforms(self):
        plats = []
        if self.windows_enabled():
            screens = [s.availableGeometry() for s in QGuiApplication.screens()]
            wins = self.bridge.win_list
            for i, (wid, x, y, w, h) in enumerate(wins):
                if w < self.fw or h < 60:
                    continue
                scr = next((g for g in screens if g.top() <= y <= g.bottom()
                            and x < g.right() and x + w > g.left()), None)
                if scr is None or y - self.fh * 0.8 < scr.top() or y > scr.bottom() - 40:
                    continue
                segs = [(max(x, scr.left()), min(x + w, scr.right() + 1))]
                for (_, ax, ay, aw, ah) in wins[i + 1:]:       # üstteki pencereler örtüyor mu
                    if ay - 2 <= y <= ay + ah:
                        segs = self._subtract(segs, ax, ax + aw)
                for s0, s1 in segs:
                    if s1 - s0 >= self.fw * 0.9:
                        plats.append({"id": wid, "y": y, "x0": s0, "x1": s1, "wx": x})
        self.platforms = plats
        self._sync_platform()

    @staticmethod
    def _subtract(segs, a0, a1):
        out = []
        for s0, s1 in segs:
            if a1 <= s0 or a0 >= s1:
                out.append((s0, s1))
                continue
            if a0 > s0:
                out.append((s0, a0))
            if a1 < s1:
                out.append((a1, s1))
        return out

    def _sync_platform(self):
        """Üstünde durduğu pencere taşındı/kapandı/örtüldü mü?"""
        if self.plat is None or self.dragging or self.airborne:
            return
        old = self.plat
        for p in self.platforms:
            if p["id"] != old["id"]:
                continue
            c = self.center_x() + (p["wx"] - old["wx"])
            if p["x0"] <= c <= p["x1"]:
                self.x += p["wx"] - old["wx"]
                self.plat = p
                self.y = self.ground_y()
                self.move(int(self.x), int(self.y))
                return
        self._fall()                     # pencere gitti -> düş

    def _fall(self):
        self.plat = None
        self.airborne = True
        self.thrown = False
        self.vx = self.vy = 0.0
        self.after_land = "idle"
        self.state = "fall"
        self.set_anim("held")

    def _climb_candidates(self):
        feet = self.y + self.fh - self.sink
        cur = self.plat["id"] if self.plat else None
        return [p for p in self.platforms
                if p["id"] != cur and p["y"] < feet - 40 * self.m
                and self.screen_geo.contains(QPoint(int((p["x0"] + p["x1"]) / 2), int(p["y"])))]

    def start_climb(self):
        cands = self._climb_candidates()
        if not cands:
            self.set_state("walk")
            return
        c = random.choice(cands)
        margin = min(self.fw * 0.6, (c["x1"] - c["x0"]) / 2 - 1)
        tx = random.uniform(c["x0"] + margin, c["x1"] - margin) - self.fw / 2
        self.climb = {"id": c["id"], "rel": tx - c["wx"]}
        self.state = "climb"
        self.state_ticks = int(10000 / TICK_MS)
        self.set_anim("walk")

    def _climb_step(self):
        c = self.climb
        target = None
        for p in self.platforms:
            if p["id"] == c["id"]:
                tx = p["wx"] + c["rel"]
                if p["x0"] <= tx + self.fw / 2 <= p["x1"]:
                    target = (p, tx)
                    break
        self.state_ticks -= 1
        if target is None or self.state_ticks <= 0:
            self.climb = None
            self.set_state("idle")
            return
        p, tx = target
        dist = tx - self.x
        if abs(dist) < 300 * self.m:
            self._launch_to(p, tx)
            return
        self.facing = 1 if dist > 0 else -1
        self.x += 4.5 * self.m * self.facing
        self.x = min(max(self.x, self.min_x()), self.max_x())
        self.set_anim("run")

    def _launch_to(self, p, tx):
        ty = p["y"] - self.fh + self.sink
        g = GRAVITY * self.m
        h = (self.y - ty) + 40 * self.m
        vy0 = -math.sqrt(2 * g * max(h, 1))
        disc = vy0 * vy0 + 2 * g * (ty - self.y)
        t = (-vy0 + math.sqrt(max(disc, 0))) / g
        self.ignore_plat = self.plat["id"] if self.plat else None
        self.plat = None
        self.vx = (tx - self.x) / max(t, 1)
        self.vy = vy0
        self.facing = 1 if self.vx >= 0 else -1
        self.airborne = True
        self.thrown = False
        self.climb = None
        self.after_land = random.choices(["sleep", "sit", "idle", "sniff"], [4, 2, 2, 1])[0]
        self.state = "jump"
        self.set_anim("jump")

    def _hop_down(self):
        if not self.plat:
            return
        # yakın kenara doğru atla
        mid = (self.plat["x0"] + self.plat["x1"]) / 2
        self.facing = 1 if self.center_x() > mid else -1
        self.ignore_plat = self.plat["id"]
        self.plat = None
        self.airborne = True
        self.thrown = False
        self.vx = 3.5 * self.m * self.facing
        self.vy = -6.0 * self.m
        self.after_land = "idle"
        self.state = "jump"
        self.set_anim("jump")

    # ------------------------------------------------------------ zaman
    def is_night(self):
        if not self.settings["day_night"]:
            return False
        h = datetime.now().hour
        s, e = self.settings["night_start"], self.settings["night_end"]
        return h >= s or h < e if s > e else s <= h < e

    def check_clock(self):
        self.apply_season()
        now = datetime.now()
        st = self.settings
        if (st["break_reminder"] and now.minute == 0 and self.isVisible()
                and self.last_remind != (now.date(), now.hour)
                and st["break_start"] <= now.hour < st["break_end"] and not self.is_night()):
            self.last_remind = (now.date(), now.hour)
            self.start_reminder()

    # ------------------------------------------------------------ durumlar
    def set_anim(self, name):
        if name != self.anim:
            self.anim, self.frame, self.anim_acc = name, 0, 0.0
            self._update_frame()

    def anim_seconds(self, name, loops=1):
        a = self.anims[name]
        return len(a["frames"]) / a["fps"] * loops

    def set_state(self, state, seconds=None):
        self.state = state
        if seconds is None:
            lo, hi = DURATIONS.get(state, (1, 2))
            seconds = random.uniform(lo, hi)
            if state == "sleep" and self.is_night():
                seconds *= 4
        self.state_ticks = int(seconds * 1000 / TICK_MS)
        if state in ("walk", "run") and random.random() < 0.4:
            self.facing *= -1
        if state == "run":
            self.zoomie_turns = random.randint(1, 3)
        if state == "sleep" and "sleep_sploot" in self.anims and random.random() < 0.45:
            self.set_anim("sleep_sploot")         # yüzüstü, arka bacaklar geriye uzanmış
        else:
            self.set_anim(state)

    def choose_next(self):
        opts = dict(NEXT.get(self.state, {"idle": 1}))
        if self.windows_enabled():
            if self.plat is None:
                if self.state in ("idle", "walk", "sit", "sniff") and self._climb_candidates():
                    opts["climb"] = 2
            else:
                opts["sleep"] = opts.get("sleep", 0) + 3
                opts["descend"] = 1.5
                opts.pop("run", None)
        if self.is_night():
            opts["sleep"] = opts.get("sleep", 0) + 10
        names, weights = zip(*opts.items())
        pick = random.choices(names, weights)[0]
        if pick == "climb":
            self.start_climb()
        elif pick == "descend":
            self._hop_down()
        else:
            self.set_state(pick)

    def wake(self, stretch=True):
        if stretch:
            self.set_state("stretch", self.anim_seconds("stretch"))
        else:
            self.set_state("idle")

    def bark(self):
        self.set_state("bark", self.anim_seconds("bark", 2))

    def jump(self):
        self.vy = -9.0 * self.m
        self.vx = 0.0
        self.ignore_plat = None
        self.plat = None
        self.airborne = True
        self.thrown = False
        self.after_land = "idle"
        self.state = "jump"
        self.set_anim("jump")

    def on_notification(self):
        if (not self.settings["notify_bark"] or not self.isVisible() or self.dragging
                or self.airborne or self.reminding):
            return
        self.set_state("alert", self.anim_seconds("alert"))

    # ------------------------------------------------------------ mola hatırlatıcı
    def start_reminder(self):
        if not self.isVisible():
            self.show_pet(True)
        self.reminding = "go"
        self.remind_ticks = int(90000 / TICK_MS)        # en fazla 90 sn
        if self.plat and not self.airborne:
            self._hop_down()
        g = self.screen_geo
        self.door.move(g.right() - self.door.width() - 4 * self.scale,
                       g.bottom() - self.door.height() + 1 + self.args.ground_offset)
        self.door.show()
        self.door.raise_()

    def _remind_step(self):
        self.remind_ticks -= 1
        if self.remind_ticks <= 0:
            self.end_reminder()
            return
        target = self.door.x() - self.fw + 7 * self.scale
        dist = target - self.x
        if self.reminding == "go":
            if abs(dist) > 3:
                self.facing = 1 if dist > 0 else -1
                fast = abs(dist) > 150 * self.m
                self.x += min((8.0 if fast else 3.0) * self.m, abs(dist)) * self.facing
                self.state = "run" if fast else "walk"
                self.set_anim(self.state)
                return
            self.x, self.facing = target, 1
            self.reminding = "wait"
            self.bubble.show_text("Mola zamanı!\nBiraz yürüyelim mi? 🐾")
            self.remind_ticks = int(30000 / TICK_MS)
            self.remind_bark = 0
        # kapının önünde: otur, ara ara havla
        self.remind_bark -= 1
        if self.remind_bark <= 0:
            self.set_state("alert", self.anim_seconds("alert"))
            self.remind_bark = int(5000 / TICK_MS)
        elif self.state == "alert":
            self.state_ticks -= 1
            if self.state_ticks <= 0:
                self.state = "sit"
                self.set_anim("sit")

    def end_reminder(self):
        if not self.reminding:
            return
        self.reminding = None
        self.bubble.hide()
        self.door.hide()
        if not self.airborne:
            self.set_state("idle")

    # ------------------------------------------------------------ döngü
    def tick(self):
        if not self.isVisible():
            return
        if not self.dragging:
            if self.airborne:
                self._physics()
            else:
                self._behave()

        a = self.anims[self.anim]
        if self.anim == "jump":
            new = 1 if self.airborne and self.vy < 6 * self.m else 0
            if new != self.frame:
                self.frame = new
                self._update_frame()
        else:
            self.anim_acc += TICK_MS
            step = 1000 / a["fps"]
            if self.anim_acc >= step:
                self.anim_acc -= step
                self.frame = (self.frame + 1) % len(a["frames"])
                self._update_frame()

        self.move(int(self.x), int(self.y))
        if self.bubble.isVisible():
            self.bubble.place(self.center_x() + 6 * self.scale * self.facing, self.y + 2 * self.scale)

    def _physics(self):
        m = self.m
        old_feet = self.y + self.fh - self.sink
        self.vy += GRAVITY * m
        self.x += self.vx
        self.y += self.vy
        if self.thrown:
            self.vx *= 0.985
        if self.x < self.scr_min_x():
            self.x, self.vx = self.scr_min_x(), abs(self.vx) * 0.6
        elif self.x > self.scr_max_x():
            self.x, self.vx = self.scr_max_x(), -abs(self.vx) * 0.6
        if abs(self.vx) > 0.5:
            self.facing = 1 if self.vx > 0 else -1
        if self.vy > 0:
            new_feet = self.y + self.fh - self.sink
            c = self.center_x()
            for p in self.platforms:
                if p["id"] == self.ignore_plat:
                    continue
                pad = self.fw * 0.15
                if old_feet <= p["y"] <= new_feet and p["x0"] + pad <= c <= p["x1"] - pad:
                    self._land(p)
                    return
        if self.y >= self.floor_y():
            self._land(None)

    def _land(self, p):
        self.plat = p
        self.airborne = False
        self.thrown = False
        self.vx = self.vy = 0.0
        self.ignore_plat = None
        self.y = self.ground_y()
        nxt, self.after_land = self.after_land, "idle"
        if self.reminding:
            self.state = "walk"
            return
        self.set_state(nxt)

    def _behave(self):
        self.y = self.ground_y()
        if self.reminding:
            self._remind_step()
            return
        if self.follow:
            self._follow_cursor()
            return
        s = self.state
        if s == "climb":
            self._climb_step()
            return

        if s in ("walk", "run"):
            speed = (1.3 if s == "walk" else 4.5) * self.m
            self.x += speed * self.facing
            if self.x <= self.min_x() or self.x >= self.max_x():
                if self.plat and random.random() < 0.5:
                    self._hop_down()
                    return
                self.x = min(max(self.x, self.min_x()), self.max_x())
                self.facing *= -1
            if s == "run" and self.zoomie_turns and random.random() < 0.02:
                self.facing *= -1
                self.zoomie_turns -= 1

        self.state_ticks -= 1
        if self.state_ticks <= 0:
            if s == "sleep":
                self.wake(stretch=True)
            elif s in ("bark", "alert", "jump", "fall"):
                self.set_state("idle")
            else:
                self.choose_next()

    def _follow_cursor(self):
        if self.plat:
            self._hop_down()
            return
        if self.state in ("bark", "alert", "stretch"):
            self.state_ticks -= 1
            if self.state_ticks <= 0:
                self.state = "sit"
                self.set_anim("sit")
            return
        m = self.m
        target = self.bridge.pos().x() - self.fw // 2
        target = min(max(target, self.scr_min_x()), self.scr_max_x())
        dist = target - self.x
        ad = abs(dist)
        if self.state == "run":
            mode = "run" if ad > 70 * m else ("walk" if ad > 6 * m else "sit")
        elif self.state == "walk":
            mode = "run" if ad > 140 * m else ("walk" if ad > 6 * m else "sit")
        else:
            mode = "run" if ad > 140 * m else ("walk" if ad > 30 * m else "sit")
        if mode == "sit":
            if self.state != "sit":
                self.state = "sit"
                self.set_anim("sit")
            return
        speed = (9.0 if mode == "run" else 3.2) * m
        self.facing = 1 if dist > 0 else -1
        self.x += min(speed, ad) * self.facing
        if self.state != mode:
            self.state = mode
            self.set_anim(mode)

    # ------------------------------------------------------------ fare
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.press_pos = e.globalPosition().toPoint()
            self.last_global = self.press_pos
            self.drag_off = self.press_pos - QPoint(int(self.x), int(self.y))
        elif e.button() == Qt.MouseButton.RightButton:
            self.open_menu(e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.press_pos is None:
            return
        g = e.globalPosition().toPoint()
        if not self.dragging and (g - self.press_pos).manhattanLength() > 6:
            self.dragging = True
            self.airborne = False
            self.plat = None
            self.climb = None
            self.state = "held"
            self.set_anim("held")
        if self.dragging:
            d = g - self.last_global
            self.drag_vel = (d.x(), d.y())
            self.last_global = g
            p = g - self.drag_off
            self.x, self.y = float(p.x()), float(p.y())
            if d.x():
                self.facing = 1 if d.x() > 0 else -1
            self.move(p)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.press_pos is None:
            return
        self.press_pos = None
        if self.dragging:
            self.dragging = False
            self.refresh_screen()
            lim = 25 * self.m
            self.vx = max(-lim, min(lim, self.drag_vel[0] * 1.2))
            self.vy = max(-lim, min(lim, self.drag_vel[1] * 1.2))
            self.airborne = True
            self.thrown = True
            self.ignore_plat = None
            self.after_land = "idle"
            self.state = "fall"
            self.set_anim("held")
            return
        if self.reminding:
            self.end_reminder()
            self.jump()
        elif self.state == "sleep":
            self.wake(stretch=True)
        elif not self.airborne:
            self.bark() if random.random() < 0.5 else self.jump()

    # ------------------------------------------------------------ menüler ve tepsi
    def _toggle(self, key, label, extra=None):
        a = QAction(label, self)
        a.setCheckable(True)
        a.setChecked(bool(self.settings[key]))

        def changed(v):
            self.settings[key] = v
            self.settings.save()
            if extra:
                extra()
        a.toggled.connect(changed)
        return a

    def _build_actions(self):
        A = self.actions_ = {}
        A["show"] = QAction("Gizle", self)
        A["show"].triggered.connect(lambda: self.show_pet(not self.isVisible()))
        A["call"] = QAction("Yanıma çağır", self)
        A["call"].triggered.connect(self.call_to_cursor)
        A["follow"] = QAction("Peşimden gel", self)
        A["follow"].setCheckable(True)
        A["follow"].toggled.connect(self.set_follow)
        A["quit"] = QAction("Çıkış", self)
        A["quit"].triggered.connect(QApplication.instance().quit)

        A["seasonal"] = self._toggle("seasonal", "Mevsim kıyafetleri", self.apply_season)
        self.season_menu = QMenu("Mevsim")
        grp = QActionGroup(self)
        for key, label in [("auto", "Otomatik (kışın şapka, yazın gözlük)")] + list(SEASONS.items()):
            a = QAction(label, self)
            a.setCheckable(True)
            a.setChecked(self.settings["season"] == key)
            a.triggered.connect(lambda _=False, k=key: self._set_season(k))
            grp.addAction(a)
            self.season_menu.addAction(a)
        A["windows"] = self._toggle("window_walk", "Pencerelerin üstüne çıksın",
                                    self._windows_toggled)
        if not self.bridge.active:
            A["windows"].setEnabled(False)
            A["windows"].setText("Pencerelerin üstüne çıksın (yalnızca KDE)")
        A["daynight"] = self._toggle("day_night", "Gece uyusun, sabah gerinsin")
        A["break"] = self._toggle("break_reminder", "Saat başı mola hatırlat")
        A["break_test"] = QAction("Mola hatırlatıcısını şimdi dene", self)
        A["break_test"].triggered.connect(self.start_reminder)
        A["notify"] = self._toggle("notify_bark", "Bildirimlere havlasın")

        # Ayarlar alt menüsü (hem tepside hem sağ tıkta)
        st = self.settings_menu = QMenu("Ayarlar")
        st.addAction(A["seasonal"])
        st.addMenu(self.season_menu)
        st.addSeparator()
        for k in ("windows", "daynight", "break", "notify"):
            st.addAction(A[k])
        st.addSeparator()
        st.addAction(A["break_test"])

        # sağ tık menüsü
        pm = self.pet_menu = QMenu()
        for label, fn in [("Otur", lambda: self.set_state("sit")),
                          ("Uyu", lambda: self.set_state("sleep")),
                          ("Kokla", lambda: self.set_state("sniff")),
                          ("Zoomies!", lambda: self.set_state("run", 4)),
                          ("Havla", self.bark),
                          ("Bir pencereye çık", self._climb_now)]:
            a = pm.addAction(label)
            a.triggered.connect(fn)
        pm.addSeparator()
        pm.addAction(A["follow"])
        pm.addMenu(self.settings_menu)
        pm.addSeparator()
        pm.addAction(A["show"])
        pm.addAction(A["quit"])

    # Wayland notu: XWayland menüleri, Wayland pencerelerine/masaüstüne yapılan
    # tıklamaları göremez ve açık kalır. Bu yüzden: başka bir pencere/masaüstü
    # etkinleşince hemen, imleç menüden uzakta kalınca da kısa süre sonra kapat.
    def open_menu(self, pos):
        self.menu_opened = time.monotonic()
        self.menu_away = 0
        self.pet_menu.popup(pos)
        self.menu_guard.start(100)

    def _menus(self):
        return [m for m in (self.season_menu, self.settings_menu, self.pet_menu) if m.isVisible()]

    def close_menus(self):
        for m in self._menus():
            m.hide()
        self.menu_guard.stop()

    def _guard_menu(self):
        vis = self._menus()
        if not vis:
            self.menu_guard.stop()
            return
        pos = self.bridge.pos()
        near = any(m.geometry().adjusted(-12, -12, 12, 12).contains(pos) for m in vis) \
            or self.geometry().contains(pos)
        self.menu_away = 0 if near else self.menu_away + 100
        if self.menu_away >= 1200:
            self.close_menus()

    def _on_activated(self):
        if self._menus() and time.monotonic() - getattr(self, "menu_opened", 0) > 0.3:
            self.close_menus()

    def _build_tray(self):
        self.tray = QSystemTrayIcon(self._icon(), self)
        self.tray.setToolTip("Sirius")
        m = self.tray_menu = QMenu()
        A = self.actions_
        m.addAction(A["show"])
        m.addAction(A["call"])
        m.addAction(A["follow"])
        m.addSeparator()
        m.addMenu(self.settings_menu)
        m.addSeparator()
        m.addAction(A["quit"])
        self.tray.setContextMenu(m)
        self.tray.activated.connect(self._tray_clicked)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _tray_clicked(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show_pet(not self.isVisible())

    def _set_season(self, key):
        self.settings["season"] = key
        self.settings.save()
        if not self.settings["seasonal"]:
            self.actions_["seasonal"].setChecked(True)   # apply_season'ı da çağırır
        else:
            self.apply_season()

    def _windows_toggled(self):
        self._rebuild_platforms()
        if not self.windows_enabled() and self.plat:
            self._fall()

    def _climb_now(self):
        if self.windows_enabled() and self._climb_candidates() and not self.airborne:
            self.start_climb()

    def show_pet(self, visible):
        if visible:
            self.show()
            self.raise_()
            self.actions_["show"].setText("Gizle")
        else:
            self.end_reminder()
            self.hide()
            self.actions_["show"].setText("Göster")

    def call_to_cursor(self):
        pos = self.bridge.pos()
        scr = QGuiApplication.screenAt(pos) or QGuiApplication.primaryScreen()
        self.screen_geo = scr.availableGeometry()
        self.x = float(min(max(pos.x() - self.fw / 2, self.scr_min_x()), self.scr_max_x()))
        self.y = float(max(pos.y() - self.fh - 30 * self.m, self.screen_geo.top()))
        self.plat = None
        self.ignore_plat = None
        self.vx = self.vy = 0.0
        self.airborne = True
        self.thrown = False
        self.after_land = "sit"
        self.state = "fall"
        self.set_anim("held")
        self.show_pet(True)
        self.move(int(self.x), int(self.y))

    def set_follow(self, on):
        self.follow = on
        if self.state == "sleep" or not on:
            self.set_state("idle")

    def _raise_all(self):
        if self.door.isVisible():
            self.door.raise_()
        if self.isVisible():
            self.raise_()
        if self.bubble.isVisible():
            self.bubble.raise_()


def main():
    ap = argparse.ArgumentParser(description="Sirius — masaüstü evcil hayvanı")
    ap.add_argument("--scale", type=int, default=3, help="piksel büyütme (varsayılan 3)")
    ap.add_argument("--ground-offset", type=int, default=0,
                    help="Sirius'u taskbara göre aşağı(+)/yukarı(-) kaydır (px)")
    ap.add_argument("--managed", action="store_true",
                    help="pencere yöneticisi yönetsin (Masaüstünü göster Sirius'u da gizler)")
    ap.add_argument("--bypass-wm", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--wayland", action="store_true",
                    help="XWayland yerine yerel Wayland kullan (konumlandırma çalışmayabilir)")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("sirius-pet")
    app.setApplicationDisplayName("Sirius")
    pet = Sirius(args)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
