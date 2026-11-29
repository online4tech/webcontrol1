# -*- coding: utf-8 -*-
# Online Web Control - Enigma2 plugin
# بوابة لوحة الويب (بورت 7070): أخضر = فتح، أحمر = قفل، مع عرض الحالة والـ IP والـ PORT.
from __future__ import print_function
import os
import signal
import socket
import subprocess
import threading
import time

from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from enigma import eTimer

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(PLUGIN_DIR, "assets")
SERVER = os.path.join(PLUGIN_DIR, "online_web_control.py")
PORT = 7070
PID_FILE = "/tmp/online_web_control.pid"

GITHUB_RAW_BASE = "https://raw.githubusercontent.com/online4tech/webcontrol1/main/"
BRAND_BANNER_URL = GITHUB_RAW_BASE + "assets/o4t-logo-plugin.png"
BRAND_ICON_URL = GITHUB_RAW_BASE + "assets/o4t-icon.png"
BRAND_BANNER_PATH = os.path.join(ASSETS_DIR, "o4t-logo-plugin.png")
BRAND_ICON_PATH = os.path.join(ASSETS_DIR, "o4t-icon.png")
PLUGIN_ICON = os.path.join(PLUGIN_DIR, "plugin.png")
BRAND_SYNC_FLAG = os.path.join(ASSETS_DIR, ".o4t_brand_v2")

try:
    with open(os.path.join(PLUGIN_DIR, "VERSION")) as _f:
        VERSION = _f.read().strip()
except Exception:
    VERSION = ""


def _download_file(url, dest_path, timeout=20):
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": "Online4Tech-Enigma2-Plugin"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read(5 * 1024 * 1024)
        if not data:
            return False
        folder = os.path.dirname(dest_path)
        if folder and not os.path.exists(folder):
            os.makedirs(folder, exist_ok=True)
        tmp_path = dest_path + ".tmp"
        with open(tmp_path, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, dest_path)
        return True
    except Exception as error:
        print("[OnlineWebControl] Asset download failed (%s): %s" % (url, error))
        return False


def _install_menu_icon(src_icon):
    """Install the O4T icon as plugin.png (resized if Pillow is available)."""
    try:
        if not os.path.isfile(src_icon) or os.path.getsize(src_icon) == 0:
            return False
        tmp_icon = PLUGIN_ICON + ".tmp"
        try:
            from PIL import Image
            img = Image.open(src_icon).convert("RGBA")
            img.thumbnail((128, 128), Image.LANCZOS)
            img.save(tmp_icon, "PNG")
        except Exception:
            with open(src_icon, "rb") as src_f, open(tmp_icon, "wb") as dst_f:
                dst_f.write(src_f.read())
        os.chmod(tmp_icon, 0o644)
        os.replace(tmp_icon, PLUGIN_ICON)
        return True
    except Exception as error:
        print("[OnlineWebControl] Menu icon install failed: %s" % error)
        return False


def sync_brand_assets(force=False):
    """Download O4T banner and icon once from GitHub and cache them locally on the receiver."""
    try:
        if not os.path.exists(ASSETS_DIR):
            os.makedirs(ASSETS_DIR, exist_ok=True)
        ok_banner = os.path.isfile(BRAND_BANNER_PATH) and os.path.getsize(BRAND_BANNER_PATH) > 0
        ok_icon = os.path.isfile(BRAND_ICON_PATH) and os.path.getsize(BRAND_ICON_PATH) > 0

        if force or not ok_banner:
            ok_banner = _download_file(BRAND_BANNER_URL, BRAND_BANNER_PATH) or ok_banner
        if force or not ok_icon:
            ok_icon = _download_file(BRAND_ICON_URL, BRAND_ICON_PATH) or ok_icon

        if ok_icon:
            _install_menu_icon(BRAND_ICON_PATH)

        if ok_banner and ok_icon and (force or not os.path.isfile(BRAND_SYNC_FLAG)):
            try:
                with open(BRAND_SYNC_FLAG, "w") as flag_f:
                    flag_f.write("ok\\n")
            except Exception:
                pass
    except Exception as error:
        print("[OnlineWebControl] Brand sync error: %s" % error)


def get_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        pass
    try:
        out = subprocess.Popen("hostname -I", shell=True, stdout=subprocess.PIPE).communicate()[0]
        out = out.decode("utf-8", "ignore").split()
        if out:
            return out[0]
    except Exception:
        pass
    return "127.0.0.1"


def is_running():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.6)
    try:
        s.connect(("127.0.0.1", PORT))
        return True
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def start_server():
    if is_running():
        return
    py = "python3" if os.system("which python3 >/dev/null 2>&1") == 0 else "python"
    try:
        devnull = open(os.devnull, "wb")
        p = subprocess.Popen([py, SERVER], stdout=devnull, stderr=devnull,
                             close_fds=True, preexec_fn=os.setsid)
        with open(PID_FILE, "w") as f:
            f.write(str(p.pid))
    except Exception:
        pass


def stop_server():
    try:
        if os.path.exists(PID_FILE):
            with open(PID_FILE) as f:
                pid = int(f.read().strip())
            os.kill(pid, signal.SIGTERM)
            os.remove(PID_FILE)
    except Exception:
        pass
    os.system("pkill -f online_web_control.py >/dev/null 2>&1")


def _show_result(session, message, timeout=6):
    try:
        from Screens.MessageBox import MessageBox
        session.open(MessageBox, message, MessageBox.TYPE_INFO, timeout=timeout)
    except Exception as error:
        print("[OnlineWebControl] %s" % error)


def _restart_gui(session):
    """Restart only the Enigma2 GUI through Enigma2's native quit/restart flow."""
    try:
        from Screens.Standby import TryQuitMainloop
        session.open(TryQuitMainloop, 3)
    except Exception as error:
        print("[OnlineWebControl] Native GUI restart failed: %s" % error)
        _show_result(
            session,
            "تم التحديث بنجاح، لكن تعذر طلب إعادة تشغيل الواجهة تلقائيًا.\n%s" % error,
            timeout=12
        )


def update_plugin(session):
    """Fetch and safely install the latest plugin files from the official GitHub repo."""
    import tempfile
    import shutil
    import urllib.request

    base = GITHUB_RAW_BASE
    files = {
        "plugin.py": "plugin/plugin.py",
        "online_web_control.py": "plugin/online_web_control.py",
        "__init__.py": "plugin/__init__.py",
        "VERSION": "VERSION",
        "assets/o4t-main-logo.png": "assets/o4t-main-logo.png",
        "assets/o4t-logo-plugin.png": "assets/o4t-logo-plugin.png",
        "assets/o4t-icon.png": "assets/o4t-icon.png",
    }
    temp_dir = None
    backups = {}
    changed = []
    try:
        temp_dir = tempfile.mkdtemp(prefix="online4tech-update-")
        for local_name, remote_path in files.items():
            request = urllib.request.Request(
                base + remote_path,
                headers={"User-Agent": "Online4Tech-Enigma2-Plugin"}
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                data = response.read()
            if not data:
                raise Exception("الملف فارغ: " + remote_path)
            target = os.path.join(temp_dir, local_name)
            parent = os.path.dirname(target)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)
            with open(target, "wb") as handle:
                handle.write(data)

        # Validate Python files before touching the installed plugin.
        for name in ("plugin.py", "online_web_control.py", "__init__.py"):
            path = os.path.join(temp_dir, name)
            with open(path, "rb") as handle:
                source = handle.read().decode("utf-8")
            compile(source, name, "exec")

        with open(os.path.join(temp_dir, "VERSION"), "r") as handle:
            remote_version = handle.read().strip() or "غير محدد"

        # Keep a rollback copy of every existing file.
        for name in files:
            destination = os.path.join(PLUGIN_DIR, name)
            if os.path.exists(destination):
                backup = destination + ".online4tech-backup"
                shutil.copy2(destination, backup)
                backups[destination] = backup

        stop_server()
        for name in files:
            source = os.path.join(temp_dir, name)
            destination = os.path.join(PLUGIN_DIR, name)
            parent = os.path.dirname(destination)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)
            staged = destination + ".online4tech-new"
            shutil.copyfile(source, staged)
            os.chmod(staged, 0o644)
            os.rename(staged, destination)
            changed.append(destination)

        # Refresh brand banner & menu icon from GitHub (non-fatal if offline).
        sync_brand_assets(force=True)

        # Launch the updated web panel, then restart only Enigma2's GUI.
        start_server()
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
            temp_dir = None
        for backup in backups.values():
            try:
                os.remove(backup)
            except Exception:
                pass
        print("[OnlineWebControl] Updated successfully to version %s; restarting Enigma2 GUI." % remote_version)
        _restart_gui(session)
        return
    except Exception as error:
        # Restore all files already replaced if any step failed.
        for destination in reversed(changed):
            backup = backups.get(destination)
            try:
                if backup and os.path.exists(backup):
                    shutil.copy2(backup, destination)
            except Exception:
                pass
        try:
            start_server()
        except Exception:
            pass
        _show_result(session, "فشل التحديث ولم يكتمل تثبيت الملفات:\n%s" % error, timeout=10)
    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)


DEBUG_LOG = "/tmp/owc_debug.log"


def _dbg(where):
    """Write the last Python error to /tmp/owc_debug.log (for troubleshooting)."""
    try:
        import traceback
        with open(DEBUG_LOG, "a") as fh:
            fh.write("== %s ==\n%s\n" % (where, traceback.format_exc()))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Clean flat UI (same look as the PrimeCam screen): solid dark cards only, no
# transparency, so every text stays sharp on top of live video.
# Layers: bg=0, card edge=1, colored highlight=2, card fill=3, text/dots=4.
# ---------------------------------------------------------------------------
SK_W, SK_H = 1100, 620
BG, CARD, WELL, EDGE = "#070D1C", "#111A31", "#0A1226", "#25314D"
DIM, SOFT, CYAN = "#8A96B4", "#B8C4DE", "#42D7FF"
GLOW = ("#0F2749", "#0E2444", "#0D2140", "#0C1D3A", "#0A1932", "#09142A")   # soft top glow
STATES = ("open", "closed", "wait")
ST_TXT = {"open": "#3DE0A8", "closed": "#FF8FA3", "wait": "#FFC857"}        # big status text
ST_EDGE = {"open": "#1FA97C", "closed": "#C0455F", "wait": "#C99A2E"}       # pill / chip border
ST_PILL = {"open": "#7DF2CB", "closed": "#FFA9B9", "wait": "#FFD98A"}       # pill text
BTN_DOT = {"green": "#22D39A", "red": "#FF5C7A", "yellow": "#FFC93C", "blue": "#4C8DFF"}


def _lbl(x, y, w, h, color, z):
    return '<eLabel position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="%d" />\n' % (x, y, w, h, color, z)


def _named(name, x, y, w, h, color, z):
    return '<widget name="%s" position="%d,%d" size="%d,%d" backgroundColor="%s" zPosition="%d" />\n' % (
        name, x, y, w, h, color, z)


def _box(x, y, w, h, fill=CARD, inset=1, hl=(), z=1):
    """Flat card: 1px edge (z), optional colored highlight edges (z+1, shown/hidden), solid fill (z+2).
    Boxes sitting on top of another card pass z=4 so they are drawn above that card's fill."""
    out = _lbl(x, y, w, h, EDGE, z)
    for name, color in hl:
        out += _named(name, x, y, w, h, color, z + 1)
    return out + _lbl(x + inset, y + inset, w - 2 * inset, h - 2 * inset, fill, z + 2)


def _txt(name, x, y, w, h, font, color, halign="center", valign="center", z=4):
    return ('<widget name="%s" position="%d,%d" size="%d,%d" font="Regular;%d" halign="%s" valign="%s" '
            'foregroundColor="%s" transparent="1" zPosition="%d" />\n') % (
                name, x, y, w, h, font, halign, valign, color, z)


def _logo_ok():
    return os.path.isfile(BRAND_BANNER_PATH) and os.path.getsize(BRAND_BANNER_PATH) > 0


def _logo_block():
    """Official logo (330x108) at the top-left, or a text fallback."""
    if _logo_ok():
        return ('<ePixmap position="30,16" size="330,108" pixmap="%s" alphatest="blend" zPosition="4" />\n'
                % BRAND_BANNER_PATH)
    return (_txt("brand", 30, 36, 480, 50, 34, "#FFFFFF", halign="left") +
            _txt("tagline", 30, 88, 480, 34, 22, CYAN, halign="left"))


def _frame(title):
    s = ('<screen name="%s" position="center,center" size="%d,%d" title="Online4Tech Control Center" '
         'flags="wfNoBorder" backgroundColor="%s">\n') % (title, SK_W, SK_H, BG)
    s += _lbl(0, 0, SK_W, SK_H, BG, 0)
    for i, c in enumerate(GLOW):
        s += _lbl(0, 4 + i * 22, SK_W, 22, c, 0)
    half = SK_W // 2
    s += _lbl(0, 0, half, 4, "#00C8F0", 1) + _lbl(half, 0, half, 4, "#1E88E5", 1)
    s += _lbl(0, SK_H - 5, half, 5, "#1E88E5", 1) + _lbl(half, SK_H - 5, half, 5, "#00C8F0", 1)
    return s + _logo_block()


def _main_skin():
    s = _frame("OnlineWebControlScreen")

    # --- top-right status pill ---
    s += _box(870, 42, 200, 44, fill=WELL, inset=2,
              hl=[("pb_" + st, ST_EDGE[st]) for st in STATES])
    for st in STATES:
        s += _txt("pt_" + st, 870, 42, 200, 44, 22, ST_PILL[st])

    # --- left: big status + what the plugin is ---
    for st in STATES:
        s += _txt("st_" + st, 30, 150, 520, 76, 56, ST_TXT[st])
    s += _txt("card_sub", 30, 228, 520, 30, 20, SOFT)
    s += _txt("role", 30, 272, 520, 28, 21, CYAN)
    s += _txt("role2", 30, 302, 520, 26, 17, DIM)

    # --- right card: link to the web panel ---
    s += _box(580, 148, 490, 176)
    s += _txt("link_label", 580, 158, 490, 22, 14, DIM)
    s += _box(600, 186, 450, 64, fill=WELL, z=4)
    s += _txt("url", 600, 186, 450, 64, 30, "#FFFFFF", z=7)
    s += _box(660, 264, 330, 40, fill=WELL, inset=2, z=4,
              hl=[("cb_" + st, ST_EDGE[st]) for st in STATES])
    s += _txt("chip", 660, 264, 330, 40, 17, "#FFFFFF", z=7)

    # --- three info tiles: IP / PORT / VERSION ---
    tiles = ((30, "ip", "#FFFFFF"), (382, "port", CYAN), (734, "ver", "#FFFFFF"))
    for x, key, color in tiles:
        s += _box(x, 346, 336, 78)
        s += _txt(key + "_label", x, 354, 336, 20, 14, DIM)
        s += _txt(key + "_value", x, 376, 336, 44, 34, color)

    # --- four color buttons ---
    xs = {"green": 30, "red": 294, "yellow": 558, "blue": 822}
    for name in ("green", "red", "yellow", "blue"):
        x = xs[name]
        hl = [] if name == "blue" else [("hl_" + name, BTN_DOT[name])]
        s += _box(x, 450, 248, 62, inset=2, hl=hl)
        s += _lbl(x + 22, 474, 14, 14, BTN_DOT[name], 4)
        s += _txt(name, x, 450, 248, 62, 26, "#FFFFFF")
        if name in ("green", "red"):
            s += _txt(name + "_off", x, 450, 248, 62, 22, "#6C7894")

    s += _txt("hint", 30, 530, 1040, 28, 18, "#9DBFD8")
    s += _txt("footer", 30, 580, 1040, 22, 13, "#4E7899")
    return s + "</screen>"


def _help_skin():
    s = _frame("OnlineWebControlHelp")
    s += _box(30, 146, 1040, 384)
    s += _txt("h1", 56, 156, 988, 34, 26, CYAN, halign="right")
    s += _txt("b1", 56, 194, 988, 110, 22, "#FFFFFF", halign="right", valign="top")
    s += _txt("h2", 56, 312, 988, 34, 26, CYAN, halign="right")
    s += _txt("b2", 56, 350, 988, 110, 22, "#FFFFFF", halign="right", valign="top")
    s += _txt("note", 56, 466, 988, 56, 18, DIM, halign="right", valign="top")
    s += _txt("hint", 30, 540, 1040, 28, 18, "#9DBFD8")
    s += _txt("footer", 30, 580, 1040, 22, 13, "#4E7899")
    return s + "</screen>"


def _ver_tuple(text):
    try:
        return tuple(int(x) for x in str(text).strip().split("."))
    except Exception:
        return (0,)


def get_remote_version():
    """Latest released version number from GitHub (None if offline)."""
    try:
        import urllib.request
        req = urllib.request.Request(GITHUB_RAW_BASE + "VERSION", headers={"User-Agent": "Online4Tech-Enigma2-Plugin"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.read().decode("utf-8").strip() or None
    except Exception:
        return None


WEB_STAMP = os.path.join(PLUGIN_DIR, ".web_update_ts")
WEB_OFF_FLAG = os.path.join(PLUGIN_DIR, ".no_auto_web_update")
WEB_INTERVAL = 6 * 3600


def auto_update_web(force=False):
    """Silently refresh the web panel (online_web_control.py) from GitHub, no plugin update needed.
    Checked at most every 6 hours; create the file .no_auto_web_update in the plugin folder to disable."""
    try:
        if os.path.exists(WEB_OFF_FLAG):
            return False
        if not force:
            try:
                with open(WEB_STAMP) as fh:
                    if time.time() - float(fh.read().strip()) < WEB_INTERVAL:
                        return False
            except Exception:
                pass
        import urllib.request
        req = urllib.request.Request(GITHUB_RAW_BASE + "plugin/online_web_control.py",
                                     headers={"User-Agent": "Online4Tech-Enigma2-Plugin"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = resp.read()
        with open(WEB_STAMP, "w") as fh:
            fh.write(str(time.time()))
        if not data or b"ThreadingHTTPServer" not in data:
            return False
        with open(SERVER, "rb") as fh:
            current = fh.read()
        if data == current:
            return False
        compile(data.decode("utf-8"), "online_web_control.py", "exec")   # reject broken files
        tmp = SERVER + ".new"
        with open(tmp, "wb") as fh:
            fh.write(data)
        try:
            with open(SERVER + ".bak", "wb") as fh:
                fh.write(current)
        except Exception:
            pass
        os.replace(tmp, SERVER)
        if is_running():
            stop_server()
            time.sleep(1.5)
            start_server()
        return True
    except Exception as error:
        print("[OnlineWebControl] Web auto-update skipped: %s" % error)
        return False


# ---------------------------------------------------------------------------
# States of the gate
# ---------------------------------------------------------------------------
STATE_CLOSED, STATE_OPEN, STATE_OPENING, STATE_CLOSING = 0, 1, 2, 3
POLL_MS = 500
AUTO_REFRESH_MS = 2000
WAIT_OPEN_TICKS = 20    # 20 x 0.5s = 10 seconds to wait for the port to open
WAIT_CLOSE_TICKS = 10   # 10 x 0.5s = 5 seconds to wait for the port to close

HELP_H1 = "ما هو دور البلجن؟"
HELP_B1 = ("•  هو «بوابة» لوحة تحكم Online4Tech على الرسيفر.\n"
           "•  لما تفتح البوابة تقدر تدخل اللوحة من الموبايل أو الكمبيوتر.\n"
           "•  لما تقفلها اللوحة بتتوقف ومحدش يقدر يدخل عليها.")
HELP_H2 = "طريقة التشغيل"
HELP_B2 = ("أولًا:  اضغط الأخضر لفتح البوابة وانتظر لحد ما الكارت يبقى أخضر.\n"
           "ثانيًا:  من الموبايل أو الكمبيوتر على نفس الشبكة افتح الرابط الظاهر.\n"
           "ثالثًا:  لما تخلص اضغط الأحمر لقفل البوابة.")
HELP_NOTE = ("الأصفر: تحديث البلجن   •   OK: فحص الحالة   •   EXIT: خروج\n"
             "لوحة الويب بتتحدّث لوحدها من GitHub، والموبايل لازم يبقى على نفس الواي فاي.")


class OnlineWebControlHelp(Screen):
    def __init__(self, session):
        self.skin = _help_skin()
        Screen.__init__(self, session)
        if not _logo_ok():
            self["brand"] = Label("Online4Tech Control Center")
            self["tagline"] = Label("خليك دايمًا أونلاين")
        self["h1"] = Label(HELP_H1)
        self["b1"] = Label(HELP_B1)
        self["h2"] = Label(HELP_H2)
        self["b2"] = Label(HELP_B2)
        self["note"] = Label(HELP_NOTE)
        self["hint"] = Label("اضغط أي زرار للرجوع")
        self["footer"] = Label("ONLINE4TECH  •  VERSION %s" % (VERSION or "N/A"))
        self["actions"] = ActionMap(
            ["ColorActions", "OkCancelActions"],
            {"ok": self.close, "cancel": self.close, "green": self.close,
             "red": self.close, "yellow": self.close, "blue": self.close},
            -1
        )


class OnlineWebControlScreen(Screen):
    def __init__(self, session):
        self.skin = _main_skin()
        Screen.__init__(self, session)
        self.session = session
        self.state = STATE_CLOSED
        self.ticks = 0
        self.remote_version = None

        if not _logo_ok():
            self["brand"] = Label("Online4Tech Control Center")
            self["tagline"] = Label("خليك دايمًا أونلاين")

        # per-state widgets (only the one matching the gate state is shown)
        for st in STATES:
            for prefix in ("st_", "pt_", "pb_", "cb_"):
                self[prefix + st] = Label("")
        for name in ("hl_green", "hl_red", "hl_yellow"):
            self[name] = Label("")

        self["role"] = Label("بوابة التحكم في لوحة الويب")
        self["role2"] = Label("افتح أو اقفل الدخول عليها بضغطة زرار")
        self["card_sub"] = Label("")
        self["link_label"] = Label("رابط لوحة الويب")
        self["url"] = Label("")
        self["chip"] = Label("")
        self["ip_label"] = Label("IP ADDRESS")
        self["ip_value"] = Label("")
        self["port_label"] = Label("PORT")
        self["port_value"] = Label(str(PORT))
        self["ver_label"] = Label("VERSION")
        self["ver_value"] = Label(VERSION or "N/A")
        self["green"] = Label("فتح")
        self["green_off"] = Label("مفتوحة بالفعل")
        self["red"] = Label("قفل")
        self["red_off"] = Label("مقفولة بالفعل")
        self["yellow"] = Label("تحديث")
        self["blue"] = Label("شرح")
        self["hint"] = Label("")
        self["footer"] = Label("ONLINE4TECH  •  ONLINE CONTROL CENTER")
        self["actions"] = ActionMap(
            ["ColorActions", "OkCancelActions"],
            {
                "green": self.do_open,
                "red": self.do_close,
                "yellow": self.do_update,
                "blue": self.show_help,
                "ok": self.refresh_status,
                "cancel": self.close,
            },
            -1
        )

        # One timer: polls while opening/closing, and auto-refreshes while idle
        self.timer = eTimer()
        self.timer_conn = None
        try:
            self.timer_conn = self.timer.timeout.connect(self._on_tick)
        except AttributeError:
            self.timer.callback.append(self._on_tick)

        self.onLayoutFinish.append(self._on_layout)
        self.onClose.append(self._on_close)

    # ---- lifecycle -------------------------------------------------------
    def _update_available(self):
        return bool(self.remote_version and _ver_tuple(self.remote_version) > _ver_tuple(VERSION))

    def _idle_hint(self):
        if self._update_available():
            return "● يوجد إصدار جديد %s — اضغط الأصفر لتحديث البلجن" % self.remote_version
        return "الأصفر: تحديث البلجن من GitHub بضغطة واحدة"

    def _refresh_update_ui(self):
        new = self._update_available()
        self["yellow"].setText("تحديث متاح" if new else "تحديث")
        if new:
            self["hl_yellow"].show()
        else:
            self["hl_yellow"].hide()

    def _check_updates(self):
        self.remote_version = get_remote_version()
        auto_update_web()

    def _on_layout(self):
        try:
            if not _logo_ok():
                threading.Thread(target=sync_brand_assets, daemon=True).start()
            threading.Thread(target=self._check_updates, daemon=True).start()
            self.refresh_status()
            self.timer.start(AUTO_REFRESH_MS, True)
        except Exception:
            _dbg("on_layout")

    def _on_close(self):
        try:
            self.timer.stop()
        except Exception:
            pass

    # ---- state handling --------------------------------------------------
    def _show_state_widgets(self, suffix, pill_text, big_text):
        for st in STATES:
            for prefix in ("st_", "pt_", "pb_", "cb_"):
                self[prefix + st].hide()
        for prefix in ("st_", "pt_", "pb_", "cb_"):
            self[prefix + suffix].show()
        self["pt_" + suffix].setText(pill_text)
        self["st_" + suffix].setText(big_text)

    def _set_state(self, state):
        self.state = state
        ip = get_ip()
        url = "http://%s:%d" % (ip, PORT)
        self["ip_value"].setText(ip)
        self["port_value"].setText(str(PORT))

        for name in ("green", "green_off", "red", "red_off", "hl_green", "hl_red"):
            self[name].hide()

        if state == STATE_OPEN:
            self._show_state_widgets("open", "●  مفتوحة", "البوابة مفتوحة")
            self["card_sub"].setText("اللوحة شغالة وجاهزة للدخول من أي جهاز على نفس الشبكة")
            self["url"].setText(url)
            self["chip"].setText("جاهزة للدخول من أي جهاز على الشبكة")
            self["green_off"].setText("مفتوحة بالفعل")
            self["green_off"].show()
            self["red"].show()
            self["hl_red"].show()
            self["hint"].setText(self._idle_hint())
        elif state == STATE_CLOSED:
            self._show_state_widgets("closed", "●  مقفولة", "البوابة مقفولة")
            self["card_sub"].setText("اللوحة متوقفة ومفيش دخول عليها")
            self["url"].setText("اضغط الأخضر للفتح")
            self["chip"].setText("اللوحة متوقفة")
            self["red_off"].setText("مقفولة بالفعل")
            self["green"].show()
            self["hl_green"].show()
            self["red_off"].show()
            self["hint"].setText(self._idle_hint())
        elif state == STATE_OPENING:
            self._show_state_widgets("wait", "◌  جاري الفتح", "جاري الفتح ...")
            self["card_sub"].setText("")
            self["url"].setText(url)
            self["chip"].setText("استنى لحظات")
            self["green_off"].setText("جاري الفتح ...")
            self["green_off"].show()
            self["red_off"].setText("مقفولة بالفعل")
            self["red_off"].show()
            self["hint"].setText("استنى لحظات لحد ما البورت يفتح")
        elif state == STATE_CLOSING:
            self._show_state_widgets("wait", "◌  جاري القفل", "جاري القفل ...")
            self["card_sub"].setText("")
            self["url"].setText(url)
            self["chip"].setText("استنى لحظات")
            self["green_off"].setText("مفتوحة بالفعل")
            self["green_off"].show()
            self["red_off"].setText("جاري القفل ...")
            self["red_off"].show()
            self["hint"].setText("استنى لحظات لحد ما البورت يتقفل")
        self._refresh_update_ui()

    def refresh_status(self):
        if self.state in (STATE_OPENING, STATE_CLOSING):
            return
        try:
            self._set_state(STATE_OPEN if is_running() else STATE_CLOSED)
        except Exception:
            _dbg("refresh_status")

    def _on_tick(self):
        try:
            if self.state == STATE_OPENING:
                self.ticks += 1
                if is_running():
                    self._set_state(STATE_OPEN)
                    self.timer.start(AUTO_REFRESH_MS, True)
                elif self.ticks >= WAIT_OPEN_TICKS:
                    self._set_state(STATE_CLOSED)
                    _show_result(self.session, "تعذر فتح اللوحة. جرّب تاني أو تأكد إن Python شغال على الرسيفر.", timeout=8)
                    self.timer.start(AUTO_REFRESH_MS, True)
                else:
                    self.timer.start(POLL_MS, True)
            elif self.state == STATE_CLOSING:
                self.ticks += 1
                if not is_running():
                    self._set_state(STATE_CLOSED)
                    self.timer.start(AUTO_REFRESH_MS, True)
                elif self.ticks >= WAIT_CLOSE_TICKS:
                    os.system("pkill -9 -f online_web_control.py >/dev/null 2>&1")
                    self.ticks = 0
                    self.timer.start(POLL_MS, True)
                else:
                    self.timer.start(POLL_MS, True)
            else:
                self.refresh_status()
                if self.remote_version and self.state in (STATE_OPEN, STATE_CLOSED):
                    self["hint"].setText(self._idle_hint())
                    self._refresh_update_ui()
                self.timer.start(AUTO_REFRESH_MS, True)
        except Exception as error:
            _dbg("tick")
            print("[OnlineWebControl] Tick error: %s" % error)
            self.timer.start(AUTO_REFRESH_MS, True)

    # ---- actions ---------------------------------------------------------
    def do_open(self):
        if self.state != STATE_CLOSED:
            return
        start_server()
        self.ticks = 0
        self._set_state(STATE_OPENING)
        self.timer.start(POLL_MS, True)

    def do_close(self):
        if self.state != STATE_OPEN:
            return
        stop_server()
        self.ticks = 0
        self._set_state(STATE_CLOSING)
        self.timer.start(POLL_MS, True)

    def do_update(self):
        if self.state in (STATE_OPENING, STATE_CLOSING):
            return
        _show_result(self.session, "جاري فحص الإصدار على GitHub ...", timeout=2)
        remote = get_remote_version()
        if not remote:
            _show_result(self.session, "تعذر الاتصال بـ GitHub. تأكد من الإنترنت وجرّب تاني.", timeout=6)
            return
        self.remote_version = remote
        if _ver_tuple(remote) <= _ver_tuple(VERSION):
            self._refresh_update_ui()
            _show_result(self.session, "أنت على آخر إصدار (%s) ✔\nمفيش تحديث جديد." % (VERSION or remote), timeout=5)
            return
        _show_result(self.session, "يوجد إصدار جديد %s (الحالي %s)\nجاري سحب التحديث من GitHub ..." % (remote, VERSION), timeout=3)
        update_plugin(self.session)

    def show_help(self):
        try:
            self.session.open(OnlineWebControlHelp)
        except Exception:
            _dbg("show_help")


def main(session, **kwargs):
    try:
        session.open(OnlineWebControlScreen)
    except Exception as error:
        print("[OnlineWebControl] Screen error: %s" % error)
        _show_result(session, "تعذر فتح واجهة التحكم:\n%s" % error)




def ensure_plugin_icon():
    """Create fallback icon if missing, and sync the custom O4T icon/banner once from GitHub."""
    try:
        if os.path.isfile(BRAND_ICON_PATH) and os.path.getsize(BRAND_ICON_PATH) > 0:
            _install_menu_icon(BRAND_ICON_PATH)
        if not os.path.isfile(BRAND_BANNER_PATH) or not os.path.isfile(BRAND_ICON_PATH):
            threading.Thread(target=sync_brand_assets, daemon=True).start()
    except Exception as error:
        print("[OnlineWebControl] Icon creation failed: %s" % error)


def Plugins(**kwargs):
    ensure_plugin_icon()
    threading.Thread(target=auto_update_web, daemon=True).start()
    return [PluginDescriptor(name="Online4Tech Control Center",
                             description="بوابة لوحة Online4Tech: فتح وقفل ومتابعة IP والبورت %d" % PORT,
                             where=PluginDescriptor.WHERE_PLUGINMENU,
                             icon=PLUGIN_ICON,
                             fnc=main)]
