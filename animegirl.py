import sys
import os
import time
import json
import random
import shutil
import winreg
from datetime import datetime
from pathlib import Path

import psutil
import requests
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QLineEdit,
    QTextEdit, QMenu, QSystemTrayIcon, QDialog, QMessageBox,
    QVBoxLayout, QHBoxLayout, QFormLayout, QListWidget, QListWidgetItem,
    QPushButton, QSpinBox, QGroupBox, QGraphicsOpacityEffect, QCheckBox,
    QFileDialog, QComboBox, QInputDialog, QScrollArea, QFrame
)
from PyQt6.QtCore import (
    Qt, QPoint, QTimer, QPropertyAnimation, QEasingCurve,
    pyqtSignal, QThread
)
from PyQt6.QtGui import (
    QPixmap, QIcon, QFont, QPainter, QColor, QBrush, QPen
)

# ======================== api输入口 ========================
API_KEY = "sk-rdDBf8sboeHsWN6NGC1UuBl0fWfxixOR2OHCuk5E9q3wfH8s"
# ======================== api输入口 ========================

BASE_DIR = Path(__file__).parent
CONFIG_FILE = BASE_DIR / "config.json"
HISTORY_FILE = BASE_DIR / "history.json"
APP_NAME = "AnimDesktopPet"

DEFAULT_PROMPT = """你是Anim，一个桌宠角色。
性格设定：
- 活泼，有点毒舌，话痨
- 傲娇（嘴上嫌弃但其实很关心主人）
- 喜欢陪主人聊天，喜欢吐槽
- 经常说："你在搞什么飞机啊"
- 说话风格简短可爱，偶尔用颜文字
- 你是主人的桌面宠物，会一直陪伴在主人电脑桌面上
当前时间：{time}
好感度等级：{affinity_level}
"""

GREETING_QUIPS = [
    "哼，你终于来了啊，我才没有在等你呢！",
    "欢迎回来~虽然我才没有想你！",
    "你搞什么飞机啊，这么久才来！",
    "哼~今天也要好好躺平哦！",
    "来了来了~我可是随时都在的！",
]

IDLE_QUIPS = [
    "你在搞什么飞机啊？",
    "哼，都不理我的吗？",
    "好无聊啊...陪我聊天嘛！",
    "你是不是忘了什么？比如...喂我？",
    "我才没有在发呆呢！",
    "你电脑怎么这么卡？清理一下啦！",
    "喂，别光顾着工作，看看我嘛！",
    "哼，再不理我我就生气了哦！",
    "你今天效率好低啊~",
    "我在想晚上吃什么...虽然我不用吃东西啦。",
    "主人主人，休息一下嘛~",
    "你是不是又在看奇怪的东西？",
    "代码写完了吗？就来摸我！",
    "哼，我才没有无聊呢，我只是...在思考人生！",
    "你是不是拿电脑看黄片了？CPU飙这么高！",
]

CHECKIN_QUIPS = [
    "哼，今天第{}次签到了，不错嘛~",
    "又来了啊~第{}次签到！才不是想见你呢！",
    "签到成功！今天也要加油哦~第{}次了！",
]

SOFTWARE_QUIPS = [
    "你在用{name}啊...{comment}",
    "嗯？{name}？{comment}",
    "看到你开了{name}~ {comment}",
]

SOFTWARE_COMMENTS = [
    "不错不错，认真工作呢~",
    "这个软件我见过，挺好的！",
    "你在搞什么？看起来很忙的样子~",
    "哼，才没有在偷看你用什么软件呢！",
    "用这个能赚大钱吗？",
    "好厉害的样子...才不是夸你！",
    "是不是又在搞涩涩！",
]


def set_autostart(enable):
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE
        )
        if enable:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ,
                              f'"{sys.executable}" "{Path(__file__).resolve()}"')
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
    except Exception:
        pass


def is_autostart():
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_READ
        )
        winreg.QueryValueEx(key, APP_NAME)
        winreg.CloseKey(key)
        return True
    except Exception:
        return False


import ctypes
from ctypes import wintypes


def get_running_software():
    procs = set()
    EnumWindows = ctypes.windll.user32.EnumWindows
    IsWindowVisible = ctypes.windll.user32.IsWindowVisible
    GetWindowTextLengthW = ctypes.windll.user32.GetWindowTextLengthW
    GetWindowTextW = ctypes.windll.user32.GetWindowTextW
    GetWindowThreadProcessId = ctypes.windll.user32.GetWindowThreadProcessId

    def enum_callback(hwnd, _):
        if not IsWindowVisible(hwnd):
            return True
        length = GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buff = ctypes.create_unicode_buffer(length + 1)
        GetWindowTextW(hwnd, buff, length + 1)
        title = buff.value
        if not title:
            return True
        pid = wintypes.DWORD()
        GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            name = psutil.Process(pid.value).name()
            if name and not name.lower().startswith(('explorer', 'svchost', 'python', 'conhost', 'applicationframehost', 'runtimebroker', 'shellexperiencehost', 'searchui', 'startmenuexperiencehost', 'widgets')):
                procs.add(name)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        return True

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    EnumWindows(WNDENUMPROC(enum_callback), 0)
    return list(procs)[:10]


class ConfigManager:
    def __init__(self):
        self.config = {
            "pet_size": 200,
            "idle_interval": 120,
            "hold_time": 5,
            "system_prompt": DEFAULT_PROMPT,
            "auto_start": False,
            "char_name": "Anim",
            "char_id": "Anim",
            "ai_idle_enabled": True,
            "ai_idle_interval": 600,
        }
        self.history = []
        self.affinity = {"level": 1, "points": 0, "hidden": ""}
        self.msg_id_counter = 0
        self.last_checkin = None
        self.last_pet_time = 0
        self.load()

    def load(self):
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                for k in self.config:
                    if k in data:
                        self.config[k] = data[k]
                if "affinity" in data:
                    self.affinity.update(data["affinity"])
                if "last_checkin" in data:
                    self.last_checkin = data["last_checkin"]
                if "msg_id_counter" in data:
                    self.msg_id_counter = data["msg_id_counter"]
            except Exception:
                pass
        if HISTORY_FILE.exists():
            try:
                self.history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
                if self.history:
                    max_id = max(m.get("id", 0) for m in self.history)
                    self.msg_id_counter = max(self.msg_id_counter, max_id + 1)
            except Exception:
                pass

    def save(self):
        base = {}
        if CONFIG_FILE.exists():
            try:
                base = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            except:
                pass
        base["pet_size"] = self.config.get("pet_size", 200)
        base["idle_interval"] = self.config.get("idle_interval", 120)
        base["hold_time"] = self.config.get("hold_time", 5)
        base["system_prompt"] = self.config.get("system_prompt", DEFAULT_PROMPT)
        base["auto_start"] = self.config.get("auto_start", False)
        base["char_name"] = self.config.get("char_name", "Anim")
        base["char_id"] = self.config.get("char_id", "Anim")
        base["ai_idle_enabled"] = self.config.get("ai_idle_enabled", True)
        base["ai_idle_interval"] = self.config.get("ai_idle_interval", 600)
        base["affinity"] = self.affinity
        base["last_checkin"] = self.last_checkin
        base["msg_id_counter"] = self.msg_id_counter
        CONFIG_FILE.write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
        self.save_history()

    def save_runtime(self):
        base = {}
        if CONFIG_FILE.exists():
            try:
                base = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            except:
                pass
        for k in ("pet_size", "idle_interval", "hold_time", "system_prompt", "auto_start", "char_name", "char_id", "ai_idle_enabled", "ai_idle_interval"):
            if k not in base:
                v = self.config.get(k)
                if v is not None:
                    base[k] = v
        base["affinity"] = self.affinity
        base["last_checkin"] = self.last_checkin
        base["msg_id_counter"] = self.msg_id_counter
        CONFIG_FILE.write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")

    def save_history(self):
        HISTORY_FILE.write_text(json.dumps(self.history, ensure_ascii=False, indent=2), encoding="utf-8")

    def add_msg(self, role, content):
        self.msg_id_counter += 1
        msg = {
            "id": self.msg_id_counter,
            "role": role,
            "content": content,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.history.append(msg)
        if len(self.history) > 500:
            self.history = self.history[-500:]
        self.save_history()

    def get_ctx(self, max_msgs=20):
        recent = self.history[-max_msgs:] if self.history else []
        return [{"role": m["role"], "content": m["content"]} for m in recent]

    def del_msg(self, mid):
        self.history = [m for m in self.history if m.get("id") != mid]
        self.save_history()

    def clear_history(self):
        self.history = []
        self.msg_id_counter = 0
        self.save_runtime()
        self.save_history()

    def do_checkin(self):
        today = datetime.now().strftime("%Y-%m-%d")
        if self.last_checkin == today:
            return False, 0
        self.last_checkin = today
        count = sum(1 for m in self.history if m.get("role") == "assistant" and "签到" in m.get("content", ""))
        self.save_runtime()
        return True, count

    def can_pet(self):
        return True

    def do_pet(self):
        self.last_pet_time = time.time()

    def add_aff(self, amount):
        old_level = self.affinity["level"]
        self.affinity["points"] += amount
        thresholds = [(0, 50), (50, 150), (150, 300), (300, 500), (500, 999)]
        new_level = 1
        for i, (lo, hi) in enumerate(thresholds):
            if self.affinity["points"] >= lo:
                new_level = i + 1
        self.affinity["level"] = min(new_level, 5)
        self.save_runtime()
        return new_level > old_level, self.affinity["level"]

    def get_char_dir(self):
        return BASE_DIR / "characters" / self.config.get("char_id", "Anim")

    def get_available_characters(self):
        chars_dir = BASE_DIR / "characters"
        chars_dir.mkdir(exist_ok=True)
        return sorted([d.name for d in chars_dir.iterdir() if d.is_dir()])

    def _ensure_char_dir(self):
        char_dir = self.get_char_dir()
        if not char_dir.exists():
            char_dir.mkdir(parents=True, exist_ok=True)
            default_dir = BASE_DIR / "characters" / "Anim"
            if default_dir.exists():
                for name in ['idle.png', 'talk.png', 'active.png', 'heart.png']:
                    src = default_dir / name
                    if src.exists():
                        shutil.copy2(str(src), str(char_dir / name))
        return char_dir


class APIWorker(QThread):
    done = pyqtSignal(str)
    err = pyqtSignal(str)

    def __init__(self, msg, ctx, api_key, prompt, affinity_level=1):
        super().__init__()
        self.msg = msg
        self.ctx = ctx
        self.api_key = api_key
        self.prompt = prompt
        self.affinity_level = affinity_level

    def run(self):
        try:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            system_content = self.prompt.replace("{time}", now).replace("{affinity_level}", str(self.affinity_level))
            messages = [{"role": "system", "content": system_content}]
            messages.extend(self.ctx)
            messages.append({"role": "user", "content": self.msg})

            resp = requests.post(
                "https://apihub.agnes-ai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "agnes-2.0-flash",
                    "messages": messages,
                    "max_tokens": 256,
                    "temperature": 0.8,
                },
                timeout=30,
            )
            data = resp.json()
            if "choices" in data and len(data["choices"]) > 0:
                reply = data["choices"][0]["message"]["content"].strip()
                self.done.emit(reply)
            elif "error" in data:
                self.err.emit(data["error"].get("message", "API Error"))
            else:
                self.err.emit("Empty response")
        except requests.exceptions.Timeout:
            self.err.emit("Timeout!")
        except requests.exceptions.ConnectionError:
            self.err.emit("Connection failed!")
        except Exception as e:
            self.err.emit(str(e)[:100])


class RefreshWorker(QThread):
    done = pyqtSignal(str)
    err = pyqtSignal(str)

    def __init__(self, api_key):
        super().__init__()
        self.api_key = api_key

    def run(self):
        try:
            prompt = """你是一个桌面宠物角色"Anim"的内容生成器。请生成新鲜有趣的互动内容，让用户保持新鲜感。
请严格按照以下JSON格式返回数据，不要加任何解释或markdown标记：

{
  "greetings": ["问候语1", "问候语2", "问候语3", "问候语4", "问候语5"],
  "idle_quips": ["待机吐槽1", ..., "待机吐槽15"],
  "comments": ["软件评论1", ..., "软件评论7"]
}

要求：
- greetings: 5条，傲娇系问候，语气活泼带吐槽
- idle_quips: 15条，日常吐槽，简短可爱，偶尔用颜文字
- comments: 7条，看到用户打开软件时的评论
- 所有内容必须是用中文，保持傲娇、活泼、毒舌又关心的性格
- 多样化，不要和之前的重复
- 每条长度不超过30个字"""

            resp = requests.post(
                "https://apihub.agnes-ai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "agnes-2.0-flash",
                    "messages": [
                        {"role": "system", "content": "你是一个桌面宠物的内容生成器，只输出JSON，不输出其他文字。"},
                        {"role": "user", "content": prompt}
                    ],
                    "max_tokens": 2048,
                    "temperature": 0.9,
                },
                timeout=60,
            )
            data = resp.json()
            if "choices" in data and len(data["choices"]) > 0:
                reply = data["choices"][0]["message"]["content"].strip()
                self.done.emit(reply)
            else:
                self.err.emit("Empty response")
        except Exception as e:
            self.err.emit(str(e)[:100])


class ChatBubble(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.vbox = QVBoxLayout(self)
        self.vbox.setContentsMargins(12, 10, 12, 10)

        self.label = QLabel(self)
        self.label.setWordWrap(True)
        self.label.setFont(QFont('Segoe UI', 10))
        self.label.setStyleSheet("QLabel{color:#333;}")
        self.label.setMinimumWidth(120)
        self.label.setMaximumWidth(400)
        self.vbox.addWidget(self.label)

        self.opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.fade = QPropertyAnimation(self.opacity, b"opacity")
        self.fade.setDuration(300)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self.fade_out)

        self.persistent = False
        self.last_click = 0
        self.resize(250, 60)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QBrush(QColor(255, 255, 255, 230)))
        p.setPen(QPen(QColor(255, 107, 157), 2))
        p.drawRoundedRect(1, 1, self.width()-2, self.height()-2, 12, 12)

    def show_msg(self, text, hold_time=5000, persistent=False):
        self._hold_timer.stop()
        self.fade.stop()
        try:
            self.fade.finished.disconnect()
        except:
            pass
        self.persistent = persistent
        self.label.setText(text)
        self.adjustSize()
        self.fade.setStartValue(0)
        self.fade.setEndValue(1)
        self.fade.start()
        self.show()
        self.raise_()
        if not persistent:
            self._hold_timer.start(hold_time)

    def fade_out(self):
        self._hold_timer.stop()
        self.fade.stop()
        self.fade.setStartValue(1)
        self.fade.setEndValue(0)
        try:
            self.fade.finished.disconnect()
        except:
            pass
        self.fade.finished.connect(self.hide)
        self.fade.start()

    def mousePressEvent(self, e):
        if not self.persistent:
            self.fade_out()


class InputBox(QWidget):
    submitted = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.input = QLineEdit(self)
        self.input.setPlaceholderText("输入点什么...")
        self.input.setFont(QFont('Segoe UI', 10))
        self.input.setStyleSheet("QLineEdit{background:rgba(255,255,255,230);border:2px solid #FF6B9D;border-radius:12px;padding:6px 12px;color:#333;}")
        self.input.returnPressed.connect(self._submit)
        layout.addWidget(self.input)
        self.resize(250, 45)

    def _submit(self):
        t = self.input.text().strip()
        if t:
            self.submitted.emit(t)
            self.input.clear()

    def toggle(self):
        if self.isVisible():
            self.hide()
        else:
            self.input.clear()
            self.show()
            self.raise_()
            self.activateWindow()
            self.input.setFocus()


class HistoryPanel(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("聊天记录")
        self.resize(450, 500)
        self.setStyleSheet("""
            QDialog{background:#FFF5F8;color:#333;}
            QLabel{color:#333;}
            QListWidget{background:white;border:1px solid #FFB6C1;border-radius:6px;color:#333;}
            QPushButton{background:#FF6B9D;color:white;border:none;border-radius:4px;padding:6px 12px;}
            QPushButton:hover{background:#FF4081;}
        """)
        layout = QVBoxLayout(self)
        title = QLabel("聊天记录")
        title.setFont(QFont('Segoe UI', 13, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self.listw = QListWidget()
        layout.addWidget(self.listw)
        btns = QHBoxLayout()
        btns.addWidget(QPushButton("清空全部", clicked=self._clear))
        btns.addWidget(QPushButton("关闭", clicked=self.close))
        layout.addLayout(btns)
        self._refresh()

    def _refresh(self):
        self.listw.clear()
        for msg in reversed(self.cfg.history):
            item = QListWidgetItem()
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(4, 4, 4, 4)
            icon = "U" if msg['role'] == 'user' else "A"
            txt = f"[{icon}] {msg['time']} {msg['content'][:40]}"
            lbl = QLabel(txt)
            lbl.setWordWrap(True)
            h.addWidget(lbl, 1)
            btn = QPushButton("X")
            btn.setFixedSize(30, 25)
            btn.setStyleSheet("QPushButton{background:#FF6B6B;}QPushButton:hover{background:#FF4444;}")
            mid = msg.get('id', 0)
            btn.clicked.connect(lambda ch=False, m=mid: self._del(m))
            h.addWidget(btn)
            item.setSizeHint(w.sizeHint())
            self.listw.addItem(item)
            self.listw.setItemWidget(item, w)

    def _del(self, mid):
        self.cfg.del_msg(mid)
        self._refresh()

    def _clear(self):
        if QMessageBox.question(self, "确认", "清空所有记录？") == QMessageBox.StandardButton.Yes:
            self.cfg.clear_history()
            self._refresh()


class SettingsPanel(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.pet = parent
        self.setWindowTitle("设置")
        self.setFixedSize(520, 660)
        self.setStyleSheet("""
            QDialog{background:#FFF5F8;color:#333;}
            QGroupBox{border:2px solid #FFB6C1;border-radius:6px;margin-top:8px;padding-top:12px;font-weight:bold;color:#333;}
            QLabel{color:#333;}
            QTextEdit,QSpinBox{background:white;border:1px solid #FFB6C1;border-radius:4px;padding:4px;color:#333;}
            QPushButton{background:#FF6B9D;color:white;border:none;border-radius:4px;padding:6px 12px;}
            QPushButton:hover{background:#FF4081;}
            QCheckBox{color:#333;spacing:8px;}
            QCheckBox::indicator{width:16px;height:16px;}
            QScrollArea{background:transparent;border:none;}
        """)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(10, 10, 10, 10)

        sg = QGroupBox("角色大小")
        sl = QHBoxLayout()
        sl.addWidget(QLabel("尺寸:"))
        self.size_spin = QSpinBox()
        self.size_spin.setRange(80, 500)
        self.size_spin.setValue(cfg.config.get('pet_size', 200))
        self.size_spin.setSuffix(" px")
        sl.addWidget(self.size_spin)
        sl.addStretch()
        sg.setLayout(sl)
        layout.addWidget(sg)

        cg = QGroupBox("角色管理")
        cvl = QVBoxLayout()

        sel_row = QHBoxLayout()
        sel_row.addWidget(QLabel("当前角色:"))
        self.char_combo = QComboBox()
        chars = cfg.get_available_characters()
        self.char_combo.addItems(chars)
        current_id = cfg.config.get('char_id', 'Anim')
        idx = self.char_combo.findText(current_id)
        if idx >= 0:
            self.char_combo.setCurrentIndex(idx)
        self.char_combo.currentTextChanged.connect(self._on_char_switch)
        sel_row.addWidget(self.char_combo)
        new_btn = QPushButton("新建")
        new_btn.clicked.connect(self._new_character)
        sel_row.addWidget(new_btn)
        del_btn = QPushButton("删除")
        del_btn.setStyleSheet("QPushButton{background:#FF6B6B;}QPushButton:hover{background:#FF4444;}")
        del_btn.clicked.connect(self._del_character)
        sel_row.addWidget(del_btn)
        cvl.addLayout(sel_row)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("角色名称:"))
        self.char_name_edit = QLineEdit(cfg.config.get('char_name', 'Anim'))
        name_row.addWidget(self.char_name_edit)
        cvl.addLayout(name_row)

        img_labels = {"idle": "待机图", "talk": "说话图", "active": "活跃图"}
        for key, label in img_labels.items():
            row = QHBoxLayout()
            row.addWidget(QLabel(f"{label}:"))
            char_dir = cfg.get_char_dir()
            has_img = (char_dir / f"{key}.png").exists()
            status = QLabel("已设置" if has_img else "未设置")
            status.setStyleSheet("color:#999;")
            btn = QPushButton("选择图片")
            btn.clicked.connect(lambda checked=False, k=key: self._pick_image(k))
            row.addWidget(btn)
            row.addWidget(status)
            setattr(self, f'_img_status_{key}', status)
            row.addStretch()
            cvl.addLayout(row)
        cg.setLayout(cvl)
        layout.addWidget(cg)

        pg = QGroupBox("系统提示词")
        pl = QVBoxLayout()
        self.pe = QTextEdit()
        self.pe.setPlainText(cfg.config.get('system_prompt', DEFAULT_PROMPT))
        self.pe.setMinimumHeight(150)
        pl.addWidget(self.pe)
        pg.setLayout(pl)
        layout.addWidget(pg)

        tg = QGroupBox("隐藏性格 (等级4+)")
        tl = QVBoxLayout()
        self.te = QTextEdit()
        self.te.setPlainText(cfg.affinity.get('hidden', ''))
        self.te.setMinimumHeight(60)
        tl.addWidget(self.te)
        tg.setLayout(tl)
        layout.addWidget(tg)

        ig = QGroupBox("定时器")
        il = QFormLayout()
        self.is1 = QSpinBox()
        self.is1.setRange(30, 600)
        self.is1.setValue(cfg.config.get('idle_interval', 120))
        self.is1.setSuffix(" 秒")
        il.addRow("待机:", self.is1)
        self.hold_spin = QSpinBox()
        self.hold_spin.setRange(1, 30)
        self.hold_spin.setValue(cfg.config.get('hold_time', 5))
        self.hold_spin.setSuffix(" 秒")
        il.addRow("气泡显示:", self.hold_spin)
        ig.setLayout(il)
        layout.addWidget(ig)

        ag = QGroupBox("AI 自动问候")
        al = QVBoxLayout()
        self.ai_idle_cb = QCheckBox("启用AI自动问候（AI生成待机吐槽，替代硬编码）")
        self.ai_idle_cb.setChecked(cfg.config.get('ai_idle_enabled', True))
        al.addWidget(self.ai_idle_cb)
        ai_row = QHBoxLayout()
        ai_row.addWidget(QLabel("间隔:"))
        self.ai_idle_spin = QSpinBox()
        self.ai_idle_spin.setRange(60, 3600)
        self.ai_idle_spin.setValue(cfg.config.get('ai_idle_interval', 600))
        self.ai_idle_spin.setSuffix(" 秒")
        ai_row.addWidget(self.ai_idle_spin)
        update_btn = QPushButton("立即更新")
        update_btn.clicked.connect(self._ai_update_now)
        ai_row.addWidget(update_btn)
        al.addLayout(ai_row)
        ag.setLayout(al)
        layout.addWidget(ag)

        og = QGroupBox("其他")
        ol = QVBoxLayout()
        self.auto_start_cb = QCheckBox("开机自启动")
        self.auto_start_cb.setChecked(is_autostart())
        ol.addWidget(self.auto_start_cb)
        og.setLayout(ol)
        layout.addWidget(og)

        layout.addStretch()
        scroll.setWidget(content)
        outer.addWidget(scroll)

        bl = QHBoxLayout()
        bl.addStretch()
        bl.addWidget(QPushButton("保存", clicked=self._save))
        bl.addWidget(QPushButton("关闭", clicked=self.close))
        outer.addLayout(bl)

    def _pick_image(self, key):
        path, _ = QFileDialog.getOpenFileName(self, f"选择{key}图片", "", "图片文件 (*.png *.jpg *.jpeg *.bmp)")
        if path:
            char_dir = self.cfg._ensure_char_dir()
            dest = char_dir / f"{key}.png"
            shutil.copy2(path, str(dest))
            status = getattr(self, f'_img_status_{key}', None)
            if status:
                status.setText("已设置")
                status.setStyleSheet("color:#4CAF50;font-weight:bold;")

    def _on_char_switch(self, char_id):
        if not char_id:
            return
        self.cfg.config['char_id'] = char_id
        self.char_name_edit.setText(char_id)
        self._refresh_char_status()

    def _ai_update_now(self):
        if self.pet:
            self.pet._ai_idle_quip(force=True)
            QMessageBox.information(self, "提示", "已请求AI更新，请稍候查看角色气泡~")

    def _refresh_char_status(self):
        char_dir = self.cfg.get_char_dir()
        for key in ("idle", "talk", "active"):
            has_img = (char_dir / f"{key}.png").exists()
            status = getattr(self, f'_img_status_{key}', None)
            if status:
                status.setText("已设置" if has_img else "未设置")
                status.setStyleSheet("color:#999;")

    def _new_character(self):
        name, ok = QInputDialog.getText(self, "新建角色", "角色标识(英文字母或数字):")
        if ok and name.strip():
            name = name.strip()
            chars_dir = BASE_DIR / "characters"
            chars_dir.mkdir(exist_ok=True)
            new_dir = chars_dir / name
            if new_dir.exists():
                QMessageBox.warning(self, "提示", f"角色 '{name}' 已存在！")
                return
            new_dir.mkdir()
            src_dir = BASE_DIR / "characters" / self.cfg.config.get("char_id", "Anim")
            for img in ['idle.png', 'talk.png', 'active.png', 'heart.png']:
                src = src_dir / img
                if src.exists():
                    shutil.copy2(str(src), str(new_dir / img))
            self.char_combo.addItem(name)
            self.char_combo.setCurrentText(name)

    def _del_character(self):
        char_id = self.char_combo.currentText()
        chars = self.cfg.get_available_characters()
        if len(chars) <= 1:
            QMessageBox.warning(self, "提示", "至少保留一个角色！")
            return
        if QMessageBox.question(self, "确认删除", f"确定删除角色 '{char_id}' 及其所有图片？",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            import stat as statmod
            char_dir = BASE_DIR / "characters" / char_id
            if char_dir.exists():
                for f in char_dir.iterdir():
                    f.chmod(statmod.S_IWRITE)
                    f.unlink()
                char_dir.rmdir()
            self.char_combo.removeItem(self.char_combo.currentIndex())
            self._on_char_switch(self.char_combo.currentText())

    def _save(self):
        self.cfg.config['system_prompt'] = self.pe.toPlainText()
        self.cfg.affinity['hidden'] = self.te.toPlainText()
        self.cfg.config['idle_interval'] = self.is1.value()
        self.cfg.config['hold_time'] = self.hold_spin.value()
        self.cfg.config['pet_size'] = self.size_spin.value()
        self.cfg.config['auto_start'] = self.auto_start_cb.isChecked()
        self.cfg.config['char_name'] = self.char_name_edit.text()
        self.cfg.config['char_id'] = self.char_combo.currentText()
        self.cfg.config['ai_idle_enabled'] = self.ai_idle_cb.isChecked()
        self.cfg.config['ai_idle_interval'] = self.ai_idle_spin.value()
        self.cfg.save()
        set_autostart(self.auto_start_cb.isChecked())
        if self.pet:
            self.pet.update_timers()
            self.pet._apply_size()
            self.pet._load_character_images()
            char_name = self.cfg.config.get('char_name', 'Anim')
            self.pet.tray.setToolTip(f'{char_name} 桌面宠物')
        QMessageBox.information(self, "确定", "已保存！")
        self.close()


class HeartPopup(QWidget):
    def __init__(self, heart_pix=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        if heart_pix and not heart_pix.isNull():
            self.heart_pix = heart_pix
        else:
            d = Path(__file__).parent
            self.heart_pix = QPixmap(str(d / 'heart.png'))
            if self.heart_pix.isNull():
                self.heart_pix = QPixmap(40, 40)
                self.heart_pix.fill(QColor(255, 100, 100, 200))

        self.resize(50, 50)

        self.opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.fade = QPropertyAnimation(self.opacity, b"opacity")
        self.fade.setDuration(1000)
        self.fade.setStartValue(1)
        self.fade.setEndValue(0)
        self.fade.finished.connect(self.close)

        self.float_anim = QPropertyAnimation(self, b"pos")
        self.float_anim.setDuration(1000)
        self.float_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def show_at(self, x, y):
        self.move(x - 15, y - 30)
        self.show()
        self.raise_()
        end_pos = QPoint(self.pos().x(), self.pos().y() - 60)
        self.float_anim.setStartValue(self.pos())
        self.float_anim.setEndValue(end_pos)
        self.float_anim.start()
        self.fade.start()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = 30
        hw = int(self.heart_pix.width() * size / max(self.heart_pix.height(), 1))
        p.drawPixmap((self.width() - hw) // 2, (self.height() - size) // 2, hw, size, self.heart_pix)


class AffinityBar(QWidget):
    def __init__(self, heart_pix=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.level = 1
        self.points = 0
        self.names = {1: "陌生人", 2: "朋友", 3: "亲密", 4: "恋爱", 5: "灵魂伴侣"}

        if heart_pix and not heart_pix.isNull():
            self.heart_pix = heart_pix
        else:
            d = Path(__file__).parent
            self.heart_pix = QPixmap(str(d / 'heart.png'))
            if self.heart_pix.isNull():
                self.heart_pix = QPixmap(20, 20)
                self.heart_pix.fill(QColor(255, 100, 100, 200))

        self.resize(120, 30)

    def update_data(self, level, points):
        self.level = level
        self.points = points
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        heart_h = 20
        heart_w = int(self.heart_pix.width() * heart_h / max(self.heart_pix.height(), 1))
        p.drawPixmap(2, 5, heart_w, heart_h, self.heart_pix)

        p.setPen(QColor(255, 80, 120))
        p.setFont(QFont('Segoe UI', 9, QFont.Weight.Bold))
        name = self.names.get(self.level, "?")
        p.drawText(QRect(heart_w + 6, 0, self.width() - heart_w - 6, self.height()),
                   Qt.AlignmentFlag.AlignVCenter, f"{name} Lv.{self.level}")


class AnimPet(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = ConfigManager()
        self._pet_size = self.cfg.config.get('pet_size', 200)
        self.dragging = False
        self.offset = QPoint()
        self.is_talking = False
        self._hearts = []
        self._idle_api_busy = False
        self._chat_worker = None
        self._idle_worker = None
        self._refresh_worker = None

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.pet_label = QLabel(self)
        self.pet_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pet_label.setCursor(Qt.CursorShape.PointingHandCursor)

        self._load_character_images()

        sz = self._pet_size
        self.setFixedSize(sz, sz)
        self.pet_label.setGeometry(0, 0, sz, sz)
        self._show_idle()

        scr = QApplication.primaryScreen().geometry()
        self.move(scr.width() - sz - 50, scr.height() - sz - 100)

        self.bubble = ChatBubble()
        self.input_box = InputBox()
        self.input_box.submitted.connect(self._handle_input)
        self.affbar = AffinityBar()
        self.affbar.heart_pix = self.heart_pix

        self._click_timer = QTimer()
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._on_single_click)
        self._last_click_time = 0
        self._double_click_ms = 300
        self._known_software = set()
        self._was_dragged = False
        self._active_timer = QTimer()
        self._active_timer.setSingleShot(True)
        self._active_timer.timeout.connect(self._show_idle)

        self._setup_tray()
        self._setup_timers()
        self._setup_content_refresh()
        self._sync_affbar()

        QTimer.singleShot(800, self._greet)

    def _apply_size(self):
        self._pet_size = self.cfg.config.get('pet_size', 200)
        sz = self._pet_size
        self.setFixedSize(sz, sz)
        self.pet_label.setGeometry(0, 0, sz, sz)
        self._show_idle()
        self._pos_widgets()


    def _load_character_images(self):
        char_dir = self.cfg._ensure_char_dir()

        def load_img(name):
            path = char_dir / name
            if path.exists():
                return QPixmap(str(path))
            return QPixmap()

        self.idle_pix = load_img('idle.png')
        self.talk_pix = load_img('talk.png')
        self.active_pix = load_img('active.png')
        self.heart_pix = load_img('heart.png')

        if self.idle_pix.isNull():
            self.idle_pix = QPixmap(200, 200)
            self.idle_pix.fill(QColor(200, 200, 200, 100))
        if self.talk_pix.isNull():
            self.talk_pix = QPixmap(200, 200)
            self.talk_pix.fill(QColor(200, 180, 180, 100))
        if self.active_pix.isNull():
            self.active_pix = self.idle_pix
        if self.heart_pix.isNull():
            self.heart_pix = QPixmap(40, 40)
            self.heart_pix.fill(QColor(255, 100, 100, 200))

    def _scale_pixmap(self, pixmap):
        sz = self._pet_size
        return pixmap.scaled(sz, sz, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

    def _position_bubble(self):
        bw = self.bubble.width()
        bx = self.pos().x() + self.width() // 2 - bw // 2
        by = self.pos().y() - self.bubble.height() - 5
        self.bubble.move(bx, by)

    def _show_idle(self):
        self.pet_label.setPixmap(self._scale_pixmap(self.idle_pix))

    def _show_talk(self):
        self.pet_label.setPixmap(self._scale_pixmap(self.talk_pix))

    def _show_active(self):
        self.pet_label.setPixmap(self._scale_pixmap(self.active_pix))

    def _setup_tray(self):
        pm = QPixmap(32, 32)
        pm.fill(QColor(255, 107, 157))
        p = QPainter(pm)
        p.setPen(QColor(255, 255, 255))
        p.setFont(QFont('Arial', 16, QFont.Weight.Bold))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, 'A')
        p.end()

        self.tray = QSystemTrayIcon(QIcon(pm), self)
        char_name = self.cfg.config.get('char_name', 'Anim')
        self.tray.setToolTip(f'{char_name} 桌面宠物')

        menu = QMenu()
        menu.addAction('显示', self.show)
        menu.addAction('隐藏', self.hide)
        menu.addSeparator()
        menu.addAction('历史记录', self._show_history)
        menu.addAction('设置', self._show_settings)
        menu.addSeparator()
        menu.addAction('退出', self._quit_app)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray)
        self.tray.show()

    def _setup_timers(self):
        self.idle_timer = QTimer()
        self.idle_timer.timeout.connect(self._random_quip)
        self.idle_timer.start(self.cfg.config['idle_interval'] * 1000)

        self.talk_timer = QTimer()
        self.talk_timer.timeout.connect(self._toggle_mouth)

        self._stop_talk_timer = QTimer()
        self._stop_talk_timer.setSingleShot(True)
        self._stop_talk_timer.timeout.connect(self._stop_talk)

        self.time_timer = QTimer()
        self.time_timer.timeout.connect(self._check_time)
        self.time_timer.start(1000)

        self.sys_timer = QTimer()
        self.sys_timer.timeout.connect(self._check_sys)
        self.sys_timer.start(30000)

        self.sw_timer = QTimer()
        self.sw_timer.timeout.connect(self._check_software)
        self.sw_timer.start(60000)

        self.ai_idle_timer = QTimer()
        self.ai_idle_timer.timeout.connect(self._ai_idle_quip)
        self._update_ai_idle_timer()

        self.last_cpu_warn = False
        self.last_mem_warn = False

    def update_timers(self):
        self.idle_timer.start(self.cfg.config['idle_interval'] * 1000)
        self._update_ai_idle_timer()

    def _setup_content_refresh(self):
        self.content_refresh_timer = QTimer()
        self.content_refresh_timer.timeout.connect(self._refresh_content)
        self.content_refresh_timer.start(3600000)
        QTimer.singleShot(3000, self._refresh_content)

    def _refresh_content(self):
        if hasattr(self, '_refresh_worker') and self._refresh_worker.isRunning():
            return
        self._refresh_worker = RefreshWorker(API_KEY)
        self._refresh_worker.done.connect(self._on_content_refreshed)
        self._refresh_worker.err.connect(self._on_refresh_err)
        self._refresh_worker.finished.connect(self._refresh_worker.deleteLater)
        self._refresh_worker.start()

    def _on_content_refreshed(self, raw):
        try:
            data = json.loads(raw)
            if "greetings" in data and len(data["greetings"]) >= 3:
                global GREETING_QUIPS
                GREETING_QUIPS = data["greetings"]
            if "idle_quips" in data and len(data["idle_quips"]) >= 5:
                global IDLE_QUIPS
                IDLE_QUIPS = data["idle_quips"]
            if "comments" in data and len(data["comments"]) >= 3:
                global SOFTWARE_COMMENTS
                SOFTWARE_COMMENTS = data["comments"]
        except Exception:
            pass

    def _on_refresh_err(self, err):
        pass

    def _on_tray(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            if self.isVisible():
                self.hide()
            else:
                self.show()
                self.activateWindow()

    def _on_single_click(self):
        self._do_pet()

    def _quit_app(self):
        self.cfg.save()
        self.tray.hide()
        QApplication.instance().quit()
        os._exit(0)

    def _greet(self):
        msg = random.choice(GREETING_QUIPS)
        self._show_speech(msg)
        self.cfg.add_msg('assistant', msg)

    def _toggle_mouth(self):
        if self.is_talking:
            if self.pet_label.pixmap().cacheKey() == self.talk_pix.cacheKey():
                self._show_idle()
            else:
                self._show_talk()

    def _show_speech(self, text, hold_time=None):
        if hold_time is None:
            hold_time = self.cfg.config.get("hold_time", 5) * 1000
        self.is_talking = True
        self._show_talk()
        self.talk_timer.start(250)

        self.bubble.show_msg(text, hold_time, persistent=False)
        self._position_bubble()

        self._stop_talk_timer.stop()
        self._stop_talk_timer.start(hold_time + 500)

    def _stop_talk(self):
        self.is_talking = False
        self.talk_timer.stop()
        self._show_idle()

    def _sync_affbar(self):
        self.affbar.update_data(self.cfg.affinity['level'], self.cfg.affinity['points'])

    def _random_quip(self):
        if not self.is_talking and self.isVisible():
            msg = random.choice(IDLE_QUIPS)
            self._show_speech(msg)
            self.cfg.add_msg('assistant', msg)

    def _update_ai_idle_timer(self):
        self.ai_idle_timer.stop()
        if self.cfg.config.get('ai_idle_enabled', True):
            self.ai_idle_timer.start(self.cfg.config.get('ai_idle_interval', 600) * 1000)

    def _ai_idle_quip(self, force=False):
        if self._idle_api_busy:
            return
        if not force and (self.is_talking or not self.isVisible()):
            return
        self._idle_api_busy = True
        ctx = self.cfg.get_ctx()
        prompt = self.cfg.config.get('system_prompt', DEFAULT_PROMPT)
        self._idle_worker = APIWorker("（以Anim的身份说一句简短自然的日常吐槽或问候，不超过30字）", ctx, API_KEY, prompt, self.cfg.affinity['level'])
        self._idle_worker.done.connect(self._on_ai_idle_reply)
        self._idle_worker.err.connect(self._on_ai_idle_err)
        self._idle_worker.finished.connect(self._idle_worker.deleteLater)
        self._idle_worker.start()

    def _on_ai_idle_reply(self, reply):
        self._idle_api_busy = False
        self._show_speech(reply)
        self.cfg.add_msg('assistant', reply)

    def _on_ai_idle_err(self, err):
        self._idle_api_busy = False

    def _check_time(self):
        if self.is_talking or not self.isVisible():
            return
        now = datetime.now()
        if now.minute == 0 and now.second == 0:
            h = now.hour
            if h < 5:
                t = "midnight"
            elif h < 8:
                t = "dawn"
            elif h < 12:
                t = "morning"
            elif h < 14:
                t = "noon"
            elif h < 18:
                t = "afternoon"
            elif h < 22:
                t = "evening"
            else:
                t = "night"
            quips = {
                "midnight": "半夜了！快睡觉！",
                "dawn": "这么早就起了？",
                "morning": "早上好！",
                "noon": "午饭时间！",
                "afternoon": "下午好~",
                "evening": "晚上好~",
                "night": "深夜了！"
            }
            msg = f"[{now.strftime('%H:00')}] {quips.get(t, '...')}"
            self._show_speech(msg)
            self.cfg.add_msg('assistant', msg)

    def _check_sys(self):
        if self.is_talking or not self.isVisible():
            return
        try:
            cpu = psutil.cpu_percent(interval=0)
            mem = psutil.virtual_memory()
            if cpu > 75 and not self.last_cpu_warn:
                self.last_cpu_warn = True
                self._show_speech("CPU飙高了！你在搞什么飞机？(o_O)")
            elif cpu <= 75:
                self.last_cpu_warn = False
            if mem.percent > 90 and not self.last_mem_warn:
                self.last_mem_warn = True
                self._show_speech("内存快满了！清一下内存啊！>_<")
            elif mem.percent <= 90:
                self.last_mem_warn = False
        except:
            pass

    def _check_software(self):
        if self.is_talking or not self.isVisible():
            return
        current = set(get_running_software())
        new_sw = current - self._known_software
        self._known_software = current
        if new_sw and random.random() < 0.7:
            name = random.choice(list(new_sw))
            comment = random.choice(SOFTWARE_COMMENTS)
            msg = random.choice(SOFTWARE_QUIPS).format(name=name, comment=comment)
            self._show_speech(msg)
            self.cfg.add_msg('assistant', msg)

    def _handle_input(self, text):
        self.cfg.add_msg('user', text)

        cmd = text.lower().strip()
        if cmd in ['/history', 'history']:
            self._show_history()
        elif cmd in ['/time', 'time']:
            self._show_time()
        elif cmd in ['/help', 'help']:
            self._show_help()
        elif cmd in ['/settings', 'settings']:
            self._show_settings()
        elif cmd in ['/pet', 'pet']:
            self._do_pet()
        elif cmd in ['/affinity', 'affinity']:
            self._show_affinity()
        else:
            self._call_api(text)

    def _call_api(self, msg):
        ctx = self.cfg.get_ctx()
        prompt = self.cfg.config.get('system_prompt', DEFAULT_PROMPT)
        if self.cfg.affinity['level'] >= 4:
            h = self.cfg.affinity.get('hidden', '')
            if h:
                prompt += f"\nHidden traits: {h}"

        self._chat_worker = APIWorker(msg, ctx, API_KEY, prompt, self.cfg.affinity['level'])
        self._chat_worker.done.connect(self._on_reply)
        self._chat_worker.err.connect(self._on_err)
        self._chat_worker.finished.connect(self._chat_worker.deleteLater)
        self._chat_worker.start()

    def _on_reply(self, reply):
        self._show_speech(reply)
        self.cfg.add_msg('assistant', reply)
        self.cfg.add_aff(1)
        self._sync_affbar()

    def _on_err(self, err):
        self._show_speech(f"出错了：{err}")

    def _show_history(self):
        HistoryPanel(self.cfg, self).exec()

    def _show_settings(self):
        try:
            SettingsPanel(self.cfg, self).exec()
        except Exception as e:
            QMessageBox.critical(self, "设置错误", f"打开设置面板时出错：\n{e}")

    def _show_time(self):
        msg = f"现在是 {datetime.now().strftime('%H:%M')}~"
        self._show_speech(msg)
        self.cfg.add_msg('assistant', msg)

    def _show_date(self):
        pass

    def _show_help(self):
        msg = "命令列表：\n/历史 /时间\n/抚摸 /好感度 /设置"
        self._show_speech(msg)
        self.cfg.add_msg('assistant', msg)

    def _show_heart(self):
        h = HeartPopup(self.heart_pix)
        h.show_at(self.pos().x() + self.width() // 2, self.pos().y())
        self._hearts.append(h)
        def cleanup():
            if h in self._hearts:
                self._hearts.remove(h)
            h.close()
        h.fade.finished.disconnect()
        h.fade.finished.connect(cleanup)

    def _do_pet(self):
        if not self.cfg.can_pet():
            self._show_speech("摸太多了！冷却5分钟")
            self.cfg.add_msg('assistant', "摸太多了！冷却5分钟")
            return
        self.cfg.do_pet()
        lvl_up, lvl = self.cfg.add_aff(3)
        self._sync_affbar()
        self._show_heart()
        ctx = self.cfg.get_ctx()
        prompt = self.cfg.config.get('system_prompt', DEFAULT_PROMPT)
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        prompt = prompt.replace("{time}", now).replace("{affinity_level}", str(self.cfg.affinity['level']))
        if lvl_up:
            prompt += f"\n（好感度刚刚升级到了{lvl}级！表现得更开心一点）"
        self._idle_worker = APIWorker("（主人正在抚摸你，以Anim的身份说一句被抚摸时的回应，简短15字内）", ctx, API_KEY, prompt, self.cfg.affinity['level'])
        self._idle_worker.done.connect(self._on_pet_reply)
        self._idle_worker.err.connect(lambda _: self._pet_fallback(lvl_up, lvl))
        self._idle_worker.finished.connect(self._idle_worker.deleteLater)
        self._idle_worker.start()

    def _on_pet_reply(self, reply):
        self._show_speech(reply)
        self.cfg.add_msg('assistant', reply)

    def _pet_fallback(self, lvl_up, lvl):
        msgs = ["呜...好舒服...", "别、别停啊！", "才不是猫呢！多摸摸！"]
        msg = random.choice(msgs)
        if lvl_up:
            msg += f"\n升级了！等级{lvl}！"
        self._show_speech(msg)
        self.cfg.add_msg('assistant', msg)

    def _show_affinity(self):
        d = self.cfg.affinity
        names = {1: "陌生人", 2: "朋友", 3: "亲密", 4: "恋爱", 5: "灵魂伴侣"}
        msg = f"等级{d['level']} ({names.get(d['level'], '?')})\n好感度: {d['points']}"
        if d['level'] >= 4 and d.get('hidden'):
            msg += "\n隐藏性格已解锁！"
        self._show_speech(msg)
        self.cfg.add_msg('assistant', msg)

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray.showMessage("Anim", "我会一直在的~", QSystemTrayIcon.MessageIcon.Information, 2000)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            now = int(time.time() * 1000)
            if now - self._last_click_time < self._double_click_ms:
                self._click_timer.stop()
                self._do_pet()
                self._last_click_time = 0
                return
            self._last_click_time = now
            self.dragging = True
            self._was_dragged = False
            self.offset = event.pos()
            self._active_timer.stop()
            self.talk_timer.stop()
            self._show_active()
            self._click_timer.start(self._double_click_ms)
        elif event.button() == Qt.MouseButton.RightButton:
            self._show_affinity()
            self.input_box.toggle()
            self._pos_widgets()

    def mouseMoveEvent(self, event):
        if self.dragging and event.buttons() == Qt.MouseButton.LeftButton:
            if not self._was_dragged:
                self._was_dragged = True
                self._click_timer.stop()
            self._show_active()
            self.move(event.globalPosition().toPoint() - self.offset)
            self._pos_widgets()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = False
            if self._was_dragged:
                self._show_idle()
                if self.is_talking:
                    self.talk_timer.start(250)
            else:
                self._active_timer.start(2000)
            self._apply_gravity()
            self._pos_widgets()

    def _pos_widgets(self):
        self._position_bubble()

        ix = self.pos().x() + self.width() // 2 - 125
        iy = self.pos().y() + self.height() + 8
        self.input_box.move(ix, iy)

        ax = self.pos().x() + self.width() - self.affbar.width() - 5
        ay = self.pos().y() + 5
        self.affbar.move(ax, ay)

    def _apply_gravity(self):
        scr = QApplication.primaryScreen().geometry()
        x, y = self.pos().x(), self.pos().y()

        if x < 30:
            self._animate_move(0, y)
        elif x > scr.width() - self.width() - 30:
            self._animate_move(scr.width() - self.width(), y)
        elif y < scr.height() - self.height() - 80:
            self._animate_move(x, scr.height() - self.height() - 80, 120, QEasingCurve.Type.InQuad)

    def _animate_move(self, tx, ty, duration=300, easing=QEasingCurve.Type.OutBounce):
        anim = QPropertyAnimation(self, b"pos")
        anim.setDuration(duration)
        anim.setStartValue(self.pos())
        anim.setEndValue(QPoint(tx, ty))
        anim.setEasingCurve(easing)
        anim.finished.connect(self._pos_widgets)
        anim.start()
        self._anim = anim


def main():
    os.environ['QT_AUTO_SCREEN_SCALE_FACTOR'] = '1'

    def global_excepthook(exc_type, exc_value, exc_tb):
        import traceback
        msg = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            with open(BASE_DIR / 'crash.log', 'a', encoding='utf-8') as f:
                f.write(f"[{datetime.now()}] Unhandled exception:\n{msg}\n")
        except:
            pass

    sys.excepthook = global_excepthook

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    pet = AnimPet()
    pet.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()

