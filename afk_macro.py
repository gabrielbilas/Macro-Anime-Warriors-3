import customtkinter as ctk
import tkinter as tk
import threading
import time
import ctypes
from ctypes import wintypes
import pyautogui
import json
import os

pyautogui.FAILSAFE = True

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "afk_macro_config.json")
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "afk_macro_log.txt")

# Debounce: tempo mínimo (segundos) entre dois cliques consecutivos em qualquer função,
# evita clique duplicado caso o pixel "tremule" entre detectado/não-detectado
MIN_CLICK_INTERVAL = 1.0

JOIN_X, JOIN_Y = 637, 484
MID_CARD_X, MID_CARD_Y = 656, 350
REPLAY_X, REPLAY_Y = 656, 360
START_X, START_Y = 656, 370

# ---------------------------------------------------------------------------
# Paleta — "Arcane Night": grafite arroxeado escuro com acento violeta,
# inspirado no clima de RPG/raid do jogo. Verde e dourado seguem como
# acentos funcionais (Join = verde de progresso, Replay = dourado de drop).
# ---------------------------------------------------------------------------
COL_BG          = "#15121e"   # fundo da janela
COL_SURFACE     = "#1e1a2c"   # fundo de cards/seções
COL_SURFACE_HI  = "#272238"   # cards em hover/destaque
COL_BORDER      = "#322c45"   # bordas sutis
COL_TEXT        = "#ECE8F7"   # texto primário
COL_TEXT_DIM    = "#9A93B5"   # texto secundário
COL_ACCENT      = "#8B5CF6"   # violeta — acento de marca
COL_ACCENT_HOVER= "#7C3AED"
COL_SUCCESS     = "#22C55E"   # verde — Join / ligado
COL_SUCCESS_HOV = "#16A34A"
COL_DANGER      = "#EF4444"   # vermelho — parar/desligar
COL_DANGER_HOV  = "#DC2626"
COL_GOLD        = "#F5B942"   # dourado — Replay
COL_GOLD_HOV    = "#E0A52E"
COL_BLUE        = "#5B8DEF"   # azul — capturar posição
COL_BLUE_HOV    = "#3E6FD8"

FONT_FAMILY      = "Segoe UI"
FONT_FAMILY_MONO = "Consolas"

# Windows API — simula mouse real no nível do SO
MOUSEEVENTF_MOVE     = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP   = 0x0004
MOUSEEVENTF_ABSOLUTE = 0x8000

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx",          wintypes.LONG),
        ("dy",          wintypes.LONG),
        ("mouseData",   wintypes.DWORD),
        ("dwFlags",     wintypes.DWORD),
        ("time",        wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]

class INPUT(ctypes.Structure):
    class _INPUT(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT)]
    _anonymous_ = ("_input",)
    _fields_ = [("type", wintypes.DWORD), ("_input", _INPUT)]

def win_move(x, y):
    sw = ctypes.windll.user32.GetSystemMetrics(0)
    sh = ctypes.windll.user32.GetSystemMetrics(1)
    nx = int(x * 65535 / sw)
    ny = int(y * 65535 / sh)
    inp = INPUT(type=0)
    inp.mi = MOUSEINPUT(dx=nx, dy=ny, mouseData=0,
                        dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE,
                        time=0, dwExtraInfo=None)
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

def win_click(x, y):
    # Move para longe, depois desliza até o botão para forçar hover real
    win_move(x - 80, y)
    time.sleep(0.08)
    # Desliza em pequenos passos simulando movimento humano
    steps = 10
    for i in range(1, steps + 1):
        wx = int((x - 80) + (80 * i / steps))
        win_move(wx, y)
        time.sleep(0.01)
    time.sleep(0.15)  # aguarda hover ativar no Roblox
    # Clique real pelo Windows API
    for flag in [MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP]:
        inp = INPUT(type=0)
        inp.mi = MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=flag,
                            time=0, dwExtraInfo=None)
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))
        time.sleep(0.05)

def is_green(pixel):
    r, g, b = pixel
    return g > 150 and g > r + 60 and g > b + 60

def is_yellow(pixel):
    r, g, b = pixel
    # Amarelo/dourado do botão Replay: R alto, G médio-alto, B baixo
    return r > 180 and 110 < g < 200 and b < 70 and r > g


class StatusPill(ctk.CTkFrame):
    """Pequeno indicador de status com bolinha colorida + texto, estilo 'pill'."""
    def __init__(self, parent, text="Aguardando", dot_color=COL_TEXT_DIM, **kwargs):
        super().__init__(parent, corner_radius=20, fg_color=COL_SURFACE_HI, **kwargs)
        self.dot = ctk.CTkLabel(self, text="●", text_color=dot_color,
                                 font=(FONT_FAMILY, 12), width=14)
        self.dot.pack(side="left", padx=(12, 4), pady=6)
        self.lbl = ctk.CTkLabel(self, text=text, text_color=COL_TEXT,
                                 font=(FONT_FAMILY, 12, "bold"))
        self.lbl.pack(side="left", padx=(0, 14), pady=6)

    def set_state(self, text, dot_color):
        self.lbl.configure(text=text)
        self.dot.configure(text_color=dot_color)


class AFK_Macro:
    def __init__(self, root):
        self.root = root
        self.root.title("Anime Warriors 3 — Raid Macro")
        self.root.geometry("460x680")
        self.root.resizable(False, False)
        self.root.attributes('-topmost', True)
        self.root.configure(fg_color=COL_BG)

        self.running = False
        self.thread = None
        self.elapsed = 0
        self.join_count = 0
        self.check_count = 0
        self.capturing = False

        # Estado da função "Mid Card Only" (independente do macro de Join)
        self.mid_card_running = False
        self.mid_card_thread = None
        self.mid_card_click_count = 0
        self.mid_card_capturing = False

        # Estado da função "Auto Replay" (independente, mesmo caminho do Join)
        self.replay_running = False
        self.replay_thread = None
        self.replay_elapsed = 0
        self.replay_check_count = 0
        self.replay_click_count = 0
        self.replay_capturing = False

        # Estado da função "Auto Start" (independente, mesmo caminho do Join,
        # mas o botão Start é do dono da raid, clicado após o Replay reiniciar)
        self.start_btn_running = False
        self.start_btn_thread = None
        self.start_btn_elapsed = 0
        self.start_btn_check_count = 0
        self.start_btn_click_count = 0
        self.start_btn_capturing = False

        # Timestamps do último clique de cada função (para debounce e indicador "há quanto tempo")
        self.last_click_join = None
        self.last_click_card = None
        self.last_click_replay = None
        self.last_click_start_btn = None

        self._build_ui()
        self._load_config()
        self._update_last_click_labels()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Evita que o foco fique "preso" num campo de X/Y: qualquer clique fora
        # de um Entry tira o foco do campo e devolve pra janela principal.
        self.root.bind_all("<Button-1>", self._maybe_clear_entry_focus, add="+")

        # Quando a janela do macro volta a receber foco do sistema (ex: Alt+Tab
        # vindo do Roblox), forçamos o foco de volta pra janela principal, pra
        # nenhuma tecla digitada cair sozinha em algum campo de posição.
        self.root.bind("<FocusIn>", self._on_window_focus_in)

    def _on_window_focus_in(self, event):
        if event.widget == self.root and isinstance(self.root.focus_get(), ctk.CTkEntry):
            self.root.focus_set()

    def _maybe_clear_entry_focus(self, event):
        widget = event.widget
        if not isinstance(widget, (ctk.CTkEntry, tk.Entry)):
            self.root.focus_set()

    def _on_close(self):
        self._save_config()
        self.running = False
        self.mid_card_running = False
        self.replay_running = False
        self.start_btn_running = False
        self.root.destroy()

    # ---------------------------------------------------------------- UI ----

    def _build_ui(self):
        header = ctk.CTkFrame(self.root, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(20, 8))

        ctk.CTkLabel(header, text="ANIME WARRIORS 3", text_color=COL_TEXT,
                     font=(FONT_FAMILY, 18, "bold")).pack(anchor="w")
        ctk.CTkLabel(header, text="Raid Macro · automação de cliques",
                     text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 11)).pack(anchor="w", pady=(2, 0))

        self.tabview = ctk.CTkTabview(
            self.root, fg_color=COL_SURFACE, segmented_button_fg_color=COL_SURFACE,
            segmented_button_selected_color=COL_ACCENT,
            segmented_button_selected_hover_color=COL_ACCENT_HOVER,
            segmented_button_unselected_color=COL_SURFACE,
            segmented_button_unselected_hover_color=COL_SURFACE_HI,
            text_color=COL_TEXT, corner_radius=14,
        )
        self.tabview.pack(fill="both", expand=True, padx=20, pady=(4, 8))

        tab_macro = self.tabview.add("Join")
        tab_card = self.tabview.add("Card")
        tab_replay = self.tabview.add("Replay")
        tab_start = self.tabview.add("Start")

        self._build_tab_macro(tab_macro)
        self._build_tab_card(tab_card)
        self._build_tab_replay(tab_replay)
        self._build_tab_start(tab_start)

        log_label = ctk.CTkLabel(self.root, text="LOG", text_color=COL_TEXT_DIM,
                                  font=(FONT_FAMILY, 10, "bold"))
        log_label.pack(anchor="w", padx=24, pady=(0, 2))

        self.log_text = ctk.CTkTextbox(
            self.root, height=110, fg_color=COL_SURFACE, text_color=COL_TEXT_DIM,
            font=(FONT_FAMILY_MONO, 10), corner_radius=12, border_width=1,
            border_color=COL_BORDER,
        )
        self.log_text.pack(fill="x", padx=20, pady=(0, 16))
        self.log_text.configure(state="disabled")

    # -- helpers de seção -----------------------------------------------

    def _section(self, parent, **kwargs):
        """Card arredondado padrão usado dentro das abas."""
        card = ctk.CTkFrame(parent, fg_color=COL_SURFACE_HI, corner_radius=12, **kwargs)
        card.pack(fill="x", padx=4, pady=(8, 0))
        return card

    def _section_title(self, card, text):
        ctk.CTkLabel(card, text=text, text_color=COL_TEXT_DIM,
                     font=(FONT_FAMILY, 10, "bold")).pack(anchor="w", padx=14, pady=(10, 2))

    def _coord_row(self, card, label_text, default_x, default_y, on_test, on_capture):
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(0, 4))

        ctk.CTkLabel(row, text="X", text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 11),
                     width=14).pack(side="left")
        entry_x = ctk.CTkEntry(row, width=56, fg_color=COL_SURFACE, border_color=COL_BORDER,
                                text_color=COL_TEXT, corner_radius=8)
        entry_x.insert(0, str(default_x))
        entry_x.pack(side="left", padx=(2, 10))

        ctk.CTkLabel(row, text="Y", text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 11),
                     width=14).pack(side="left")
        entry_y = ctk.CTkEntry(row, width=56, fg_color=COL_SURFACE, border_color=COL_BORDER,
                                text_color=COL_TEXT, corner_radius=8)
        entry_y.insert(0, str(default_y))
        entry_y.pack(side="left", padx=(2, 10))

        btn_test = ctk.CTkButton(row, text="Testar", width=64, height=28, corner_radius=8,
                                  fg_color=COL_SURFACE, hover_color=COL_BORDER,
                                  text_color=COL_TEXT, font=(FONT_FAMILY, 11),
                                  command=on_test)
        btn_test.pack(side="left", padx=(0, 6))

        btn_capture = ctk.CTkButton(row, text="📍 F2", width=56, height=28, corner_radius=8,
                                     fg_color=COL_BLUE, hover_color=COL_BLUE_HOV,
                                     text_color="white", font=(FONT_FAMILY, 11, "bold"),
                                     command=on_capture)
        btn_capture.pack(side="left")

        return entry_x, entry_y, btn_capture

    def _interval_row(self, card, var, vmin, vmax):
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(4, 12))
        slider = ctk.CTkSlider(row, from_=vmin, to=vmax, number_of_steps=vmax - vmin,
                                progress_color=COL_ACCENT, button_color=COL_ACCENT,
                                button_hover_color=COL_ACCENT_HOVER, fg_color=COL_SURFACE,
                                command=lambda v: var.set(int(round(v))))
        slider.set(var.get())
        slider.pack(side="left", fill="x", expand=True, padx=(0, 10))
        value_lbl = ctk.CTkLabel(row, text=f"{var.get()}s", text_color=COL_TEXT,
                                  font=(FONT_FAMILY, 11, "bold"), width=30)
        value_lbl.pack(side="left")

        def _sync(*_):
            value_lbl.configure(text=f"{var.get()}s")
        var.trace_add("write", _sync)
        return slider

    def _action_buttons(self, parent, start_text, stop_text, on_start, on_stop):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=4, pady=(14, 4))
        btn_start = ctk.CTkButton(row, text=start_text, height=38, corner_radius=10,
                                   fg_color=COL_SUCCESS, hover_color=COL_SUCCESS_HOV,
                                   text_color="white", font=(FONT_FAMILY, 12, "bold"),
                                   command=on_start)
        btn_start.pack(side="left", expand=True, fill="x", padx=(0, 6))
        btn_stop = ctk.CTkButton(row, text=stop_text, height=38, corner_radius=10,
                                  fg_color=COL_DANGER, hover_color=COL_DANGER_HOV,
                                  text_color="white", font=(FONT_FAMILY, 12, "bold"),
                                  state="disabled", command=on_stop)
        btn_stop.pack(side="left", expand=True, fill="x", padx=(6, 0))
        return btn_start, btn_stop

    # -- aba Join ---------------------------------------------------------

    def _build_tab_macro(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=4, pady=(4, 0))
        self.status_join = StatusPill(top, text="Aguardando", dot_color=COL_TEXT_DIM)
        self.status_join.pack(side="left")
        self.lbl_timer = ctk.CTkLabel(top, text="00:00", text_color=COL_TEXT,
                                       font=(FONT_FAMILY_MONO, 16, "bold"))
        self.lbl_timer.pack(side="right", padx=4)

        stats = ctk.CTkFrame(parent, fg_color="transparent")
        stats.pack(fill="x", padx=4, pady=(10, 0))
        self.lbl_joins = ctk.CTkLabel(stats, text="Raids entradas: 0", text_color=COL_SUCCESS,
                                       font=(FONT_FAMILY, 12, "bold"))
        self.lbl_joins.pack(side="left")
        self.lbl_checks = ctk.CTkLabel(stats, text="Verificações: 0", text_color=COL_TEXT_DIM,
                                        font=(FONT_FAMILY, 11))
        self.lbl_checks.pack(side="right")

        self.lbl_last_click_join = ctk.CTkLabel(parent, text="Último clique: —",
                                                 text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 10))
        self.lbl_last_click_join.pack(anchor="w", padx=4, pady=(2, 0))

        card = self._section(parent)
        self._section_title(card, "POSIÇÃO DO BOTÃO JOIN")
        self.entry_x, self.entry_y, self.btn_capture = self._coord_row(
            card, "Join", JOIN_X, JOIN_Y, self._test_pos, self._start_capture)

        self.lbl_capture_hint = ctk.CTkLabel(card, text="", text_color=COL_BLUE,
                                              font=(FONT_FAMILY, 10))
        self.lbl_capture_hint.pack(anchor="w", padx=14, pady=(0, 6))

        color_row = ctk.CTkFrame(card, fg_color="transparent")
        color_row.pack(fill="x", padx=14, pady=(0, 12))
        self.color_preview = ctk.CTkFrame(color_row, width=24, height=24, corner_radius=6,
                                           fg_color="#666666", border_width=1,
                                           border_color=COL_BORDER)
        self.color_preview.pack(side="left")
        self.lbl_color = ctk.CTkLabel(color_row, text="—", text_color=COL_TEXT_DIM,
                                       font=(FONT_FAMILY_MONO, 10))
        self.lbl_color.pack(side="left", padx=8)
        self.lbl_is_green = ctk.CTkLabel(color_row, text="", font=(FONT_FAMILY, 10, "bold"))
        self.lbl_is_green.pack(side="left")

        card2 = self._section(parent)
        self._section_title(card2, "VERIFICAR A CADA")
        self.interval_var = tk.IntVar(value=1)
        self._interval_row(card2, self.interval_var, 1, 10)

        self.btn_start, self.btn_stop = self._action_buttons(
            parent, "▶  Iniciar", "■  Parar", self.start, self.stop)

    # -- aba Card -----------------------------------------------------------

    def _build_tab_card(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=4, pady=(4, 0))
        self.status_card = StatusPill(top, text="Desativado", dot_color=COL_TEXT_DIM)
        self.status_card.pack(side="left")
        self.lbl_card_clicks = ctk.CTkLabel(top, text="Cliques: 0", text_color=COL_SUCCESS,
                                             font=(FONT_FAMILY, 12, "bold"))
        self.lbl_card_clicks.pack(side="right", padx=4)

        ctk.CTkLabel(parent,
                     text="Clica automaticamente na carta do meio na tela de 'Select a modifier'.",
                     text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 11),
                     wraplength=380, justify="left").pack(anchor="w", padx=4, pady=(10, 0))

        self.lbl_last_click_card = ctk.CTkLabel(parent, text="Último clique: —",
                                                 text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 10))
        self.lbl_last_click_card.pack(anchor="w", padx=4, pady=(4, 0))

        card = self._section(parent)
        self._section_title(card, "POSIÇÃO DA CARTA DO MEIO")
        self.entry_card_x, self.entry_card_y, self.btn_card_capture = self._coord_row(
            card, "Card", MID_CARD_X, MID_CARD_Y, self._test_card_pos, self._start_card_capture)

        self.lbl_card_capture_hint = ctk.CTkLabel(card, text="", text_color=COL_BLUE,
                                                   font=(FONT_FAMILY, 10))
        self.lbl_card_capture_hint.pack(anchor="w", padx=14, pady=(0, 12))

        card2 = self._section(parent)
        self._section_title(card2, "CLICAR A CADA")
        self.card_interval_var = tk.IntVar(value=2)
        self._interval_row(card2, self.card_interval_var, 1, 15)

        self.btn_card_start, self.btn_card_stop = self._action_buttons(
            parent, "▶  Ativar", "■  Desativar", self.start_mid_card, self.stop_mid_card)

    # -- aba Replay -----------------------------------------------------------

    def _build_tab_replay(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=4, pady=(4, 0))
        self.status_replay = StatusPill(top, text="Aguardando", dot_color=COL_TEXT_DIM)
        self.status_replay.pack(side="left")
        self.lbl_replay_timer = ctk.CTkLabel(top, text="00:00", text_color=COL_TEXT,
                                              font=(FONT_FAMILY_MONO, 16, "bold"))
        self.lbl_replay_timer.pack(side="right", padx=4)

        stats = ctk.CTkFrame(parent, fg_color="transparent")
        stats.pack(fill="x", padx=4, pady=(10, 0))
        self.lbl_replays = ctk.CTkLabel(stats, text="Replays clicados: 0", text_color=COL_GOLD,
                                         font=(FONT_FAMILY, 12, "bold"))
        self.lbl_replays.pack(side="left")
        self.lbl_replay_checks = ctk.CTkLabel(stats, text="Verificações: 0", text_color=COL_TEXT_DIM,
                                               font=(FONT_FAMILY, 11))
        self.lbl_replay_checks.pack(side="right")

        self.lbl_last_click_replay = ctk.CTkLabel(parent, text="Último clique: —",
                                                   text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 10))
        self.lbl_last_click_replay.pack(anchor="w", padx=4, pady=(2, 0))

        card = self._section(parent)
        self._section_title(card, "POSIÇÃO DO BOTÃO REPLAY")
        self.entry_replay_x, self.entry_replay_y, self.btn_replay_capture = self._coord_row(
            card, "Replay", REPLAY_X, REPLAY_Y, self._test_replay_pos, self._start_replay_capture)

        self.lbl_replay_capture_hint = ctk.CTkLabel(card, text="", text_color=COL_BLUE,
                                                     font=(FONT_FAMILY, 10))
        self.lbl_replay_capture_hint.pack(anchor="w", padx=14, pady=(0, 6))

        color_row = ctk.CTkFrame(card, fg_color="transparent")
        color_row.pack(fill="x", padx=14, pady=(0, 12))
        self.replay_color_preview = ctk.CTkFrame(color_row, width=24, height=24, corner_radius=6,
                                                   fg_color="#666666", border_width=1,
                                                   border_color=COL_BORDER)
        self.replay_color_preview.pack(side="left")
        self.lbl_replay_color = ctk.CTkLabel(color_row, text="—", text_color=COL_TEXT_DIM,
                                              font=(FONT_FAMILY_MONO, 10))
        self.lbl_replay_color.pack(side="left", padx=8)
        self.lbl_replay_is_yellow = ctk.CTkLabel(color_row, text="", font=(FONT_FAMILY, 10, "bold"))
        self.lbl_replay_is_yellow.pack(side="left")

        card2 = self._section(parent)
        self._section_title(card2, "VERIFICAR A CADA")
        self.replay_interval_var = tk.IntVar(value=1)
        self._interval_row(card2, self.replay_interval_var, 1, 10)

        self.btn_replay_start, self.btn_replay_stop = self._action_buttons(
            parent, "▶  Iniciar", "■  Parar", self.start_replay, self.stop_replay)

    # -- aba Start -----------------------------------------------------------

    def _build_tab_start(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=4, pady=(4, 0))
        self.status_start_btn = StatusPill(top, text="Aguardando", dot_color=COL_TEXT_DIM)
        self.status_start_btn.pack(side="left")
        self.lbl_start_btn_timer = ctk.CTkLabel(top, text="00:00", text_color=COL_TEXT,
                                                 font=(FONT_FAMILY_MONO, 16, "bold"))
        self.lbl_start_btn_timer.pack(side="right", padx=4)

        ctk.CTkLabel(parent,
                     text="Clica em Start automaticamente para reiniciar a raid (botão do dono, após o Replay).",
                     text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 11),
                     wraplength=380, justify="left").pack(anchor="w", padx=4, pady=(10, 0))

        stats = ctk.CTkFrame(parent, fg_color="transparent")
        stats.pack(fill="x", padx=4, pady=(8, 0))
        self.lbl_starts = ctk.CTkLabel(stats, text="Starts clicados: 0", text_color=COL_SUCCESS,
                                        font=(FONT_FAMILY, 12, "bold"))
        self.lbl_starts.pack(side="left")
        self.lbl_start_btn_checks = ctk.CTkLabel(stats, text="Verificações: 0", text_color=COL_TEXT_DIM,
                                                  font=(FONT_FAMILY, 11))
        self.lbl_start_btn_checks.pack(side="right")

        self.lbl_last_click_start_btn = ctk.CTkLabel(parent, text="Último clique: —",
                                                      text_color=COL_TEXT_DIM, font=(FONT_FAMILY, 10))
        self.lbl_last_click_start_btn.pack(anchor="w", padx=4, pady=(2, 0))

        card = self._section(parent)
        self._section_title(card, "POSIÇÃO DO BOTÃO START")
        self.entry_start_btn_x, self.entry_start_btn_y, self.btn_start_btn_capture = self._coord_row(
            card, "Start", START_X, START_Y, self._test_start_btn_pos, self._start_start_btn_capture)

        self.lbl_start_btn_capture_hint = ctk.CTkLabel(card, text="", text_color=COL_BLUE,
                                                        font=(FONT_FAMILY, 10))
        self.lbl_start_btn_capture_hint.pack(anchor="w", padx=14, pady=(0, 6))

        color_row = ctk.CTkFrame(card, fg_color="transparent")
        color_row.pack(fill="x", padx=14, pady=(0, 12))
        self.start_btn_color_preview = ctk.CTkFrame(color_row, width=24, height=24, corner_radius=6,
                                                      fg_color="#666666", border_width=1,
                                                      border_color=COL_BORDER)
        self.start_btn_color_preview.pack(side="left")
        self.lbl_start_btn_color = ctk.CTkLabel(color_row, text="—", text_color=COL_TEXT_DIM,
                                                 font=(FONT_FAMILY_MONO, 10))
        self.lbl_start_btn_color.pack(side="left", padx=8)
        self.lbl_start_btn_is_green = ctk.CTkLabel(color_row, text="", font=(FONT_FAMILY, 10, "bold"))
        self.lbl_start_btn_is_green.pack(side="left")

        card2 = self._section(parent)
        self._section_title(card2, "VERIFICAR A CADA")
        self.start_btn_interval_var = tk.IntVar(value=1)
        self._interval_row(card2, self.start_btn_interval_var, 1, 10)

        self.btn_start_btn_start, self.btn_start_btn_stop = self._action_buttons(
            parent, "▶  Iniciar", "■  Parar", self.start_start_btn, self.stop_start_btn)

    # ----------------------------------------------------------- captura ----

    def _start_capture(self):
        self._start_capture_generic(
            key="join", entry_x=self.entry_x, entry_y=self.entry_y,
            btn=self.btn_capture, hint_lbl=self.lbl_capture_hint,
            target_name="o botão Join", on_done=self._test_pos,
        )

    def _start_card_capture(self):
        self._start_capture_generic(
            key="card", entry_x=self.entry_card_x, entry_y=self.entry_card_y,
            btn=self.btn_card_capture, hint_lbl=self.lbl_card_capture_hint,
            target_name="a carta do meio", on_done=self._test_card_pos,
        )

    def _start_replay_capture(self):
        self._start_capture_generic(
            key="replay", entry_x=self.entry_replay_x, entry_y=self.entry_replay_y,
            btn=self.btn_replay_capture, hint_lbl=self.lbl_replay_capture_hint,
            target_name="o botão Replay", on_done=self._test_replay_pos,
        )

    def _start_start_btn_capture(self):
        self._start_capture_generic(
            key="start_btn", entry_x=self.entry_start_btn_x, entry_y=self.entry_start_btn_y,
            btn=self.btn_start_btn_capture, hint_lbl=self.lbl_start_btn_capture_hint,
            target_name="o botão Start", on_done=self._test_start_btn_pos,
        )

    def _capturing_flag(self, key):
        return {
            "join": self.capturing, "card": self.mid_card_capturing,
            "replay": self.replay_capturing, "start_btn": self.start_btn_capturing,
        }[key]

    def _set_capturing_flag(self, key, value):
        if key == "join":
            self.capturing = value
        elif key == "card":
            self.mid_card_capturing = value
        elif key == "replay":
            self.replay_capturing = value
        elif key == "start_btn":
            self.start_btn_capturing = value

    def _start_capture_generic(self, key, entry_x, entry_y, btn, hint_lbl, target_name, on_done):
        if self.capturing or self.mid_card_capturing or self.replay_capturing or self.start_btn_capturing:
            return
        self._set_capturing_flag(key, True)
        btn.configure(text="F2...", fg_color=COL_GOLD, hover_color=COL_GOLD_HOV)
        hint_lbl.configure(text=f"Mova o mouse até {target_name} e pressione F2. ESC cancela.")
        self._log(f"Mova o mouse até {target_name} e pressione F2...")
        self.root.after(100, lambda: self._poll_capture(key, entry_x, entry_y, btn, hint_lbl, on_done))

    def _poll_capture(self, key, entry_x, entry_y, btn, hint_lbl, on_done):
        if not self._capturing_flag(key):
            return
        try:
            import keyboard
            if keyboard.is_pressed('f2'):
                x, y = pyautogui.position()
                entry_x.delete(0, tk.END)
                entry_x.insert(0, str(x))
                entry_y.delete(0, tk.END)
                entry_y.insert(0, str(y))
                self._log(f"Coordenada capturada: ({x}, {y})")
                self._cancel_capture(key, btn, hint_lbl)
                on_done()
                return
            elif keyboard.is_pressed('escape'):
                self._log("Captura cancelada.")
                self._cancel_capture(key, btn, hint_lbl)
                return
        except ImportError:
            hint_lbl.configure(text="Rode: pip install keyboard")
            self._cancel_capture(key, btn, hint_lbl)
            return
        self.root.after(100, lambda: self._poll_capture(key, entry_x, entry_y, btn, hint_lbl, on_done))

    def _cancel_capture(self, key, btn, hint_lbl):
        self._set_capturing_flag(key, False)
        btn.configure(text="📍 F2", fg_color=COL_BLUE, hover_color=COL_BLUE_HOV)
        hint_lbl.configure(text="")

    # ------------------------------------------------------------- testar ----

    def _test_pos(self):
        try:
            x = int(self.entry_x.get())
            y = int(self.entry_y.get())
            pixel = pyautogui.pixel(x, y)
            r, g, b = pixel
            hex_color = f"#{r:02x}{g:02x}{b:02x}"
            self.color_preview.configure(fg_color=hex_color)
            self.lbl_color.configure(text=f"RGB({r},{g},{b})  {hex_color}")
            if is_green(pixel):
                self.lbl_is_green.configure(text="✓ Verde — vai clicar!", text_color=COL_SUCCESS)
            else:
                self.lbl_is_green.configure(text="✗ Não verde — não clica", text_color=COL_DANGER)
            self._log(f"Pixel em ({x},{y}): RGB({r},{g},{b}) — {'VERDE ✓' if is_green(pixel) else 'não verde'}")
        except Exception as e:
            self._log(f"Erro ao testar: {e}")

    def _test_card_pos(self):
        try:
            x = int(self.entry_card_x.get())
            y = int(self.entry_card_y.get())
            self._log(f"Posição da carta do meio definida: ({x},{y})")
        except Exception as e:
            self._log(f"Erro ao testar: {e}")

    def _test_replay_pos(self):
        try:
            x = int(self.entry_replay_x.get())
            y = int(self.entry_replay_y.get())
            pixel = pyautogui.pixel(x, y)
            r, g, b = pixel
            hex_color = f"#{r:02x}{g:02x}{b:02x}"
            self.replay_color_preview.configure(fg_color=hex_color)
            self.lbl_replay_color.configure(text=f"RGB({r},{g},{b})  {hex_color}")
            if is_yellow(pixel):
                self.lbl_replay_is_yellow.configure(text="✓ Amarelo — vai clicar!", text_color=COL_GOLD)
            else:
                self.lbl_replay_is_yellow.configure(text="✗ Não amarelo — não clica", text_color=COL_DANGER)
            self._log(f"Pixel em ({x},{y}): RGB({r},{g},{b}) — {'AMARELO ✓' if is_yellow(pixel) else 'não amarelo'}")
        except Exception as e:
            self._log(f"Erro ao testar: {e}")

    def _test_start_btn_pos(self):
        try:
            x = int(self.entry_start_btn_x.get())
            y = int(self.entry_start_btn_y.get())
            pixel = pyautogui.pixel(x, y)
            r, g, b = pixel
            hex_color = f"#{r:02x}{g:02x}{b:02x}"
            self.start_btn_color_preview.configure(fg_color=hex_color)
            self.lbl_start_btn_color.configure(text=f"RGB({r},{g},{b})  {hex_color}")
            if is_green(pixel):
                self.lbl_start_btn_is_green.configure(text="✓ Verde — vai clicar!", text_color=COL_SUCCESS)
            else:
                self.lbl_start_btn_is_green.configure(text="✗ Não verde — não clica", text_color=COL_DANGER)
            self._log(f"Pixel em ({x},{y}): RGB({r},{g},{b}) — {'VERDE ✓' if is_green(pixel) else 'não verde'}")
        except Exception as e:
            self._log(f"Erro ao testar: {e}")

    # --------------------------------------------------------------- log ----

    def _log(self, msg):
        t = time.strftime("%H:%M:%S")
        line = f"[{t}] {msg}"
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass  # não deixa falha de log em arquivo travar o macro

    # ------------------------------------------------------------ config ----

    def _save_config(self):
        data = {
            "join_x": self.entry_x.get(), "join_y": self.entry_y.get(),
            "join_interval": self.interval_var.get(),
            "card_x": self.entry_card_x.get(), "card_y": self.entry_card_y.get(),
            "card_interval": self.card_interval_var.get(),
            "replay_x": self.entry_replay_x.get(), "replay_y": self.entry_replay_y.get(),
            "replay_interval": self.replay_interval_var.get(),
            "start_btn_x": self.entry_start_btn_x.get(), "start_btn_y": self.entry_start_btn_y.get(),
            "start_btn_interval": self.start_btn_interval_var.get(),
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            self._log(f"Erro ao salvar configurações: {e}")

    def _load_config(self):
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:
            self._log(f"Erro ao carregar configurações: {e}")
            return

        def set_entry(entry, value):
            entry.delete(0, tk.END)
            entry.insert(0, str(value))

        try:
            if "join_x" in data: set_entry(self.entry_x, data["join_x"])
            if "join_y" in data: set_entry(self.entry_y, data["join_y"])
            if "join_interval" in data: self.interval_var.set(int(data["join_interval"]))
            if "card_x" in data: set_entry(self.entry_card_x, data["card_x"])
            if "card_y" in data: set_entry(self.entry_card_y, data["card_y"])
            if "card_interval" in data: self.card_interval_var.set(int(data["card_interval"]))
            if "replay_x" in data: set_entry(self.entry_replay_x, data["replay_x"])
            if "replay_y" in data: set_entry(self.entry_replay_y, data["replay_y"])
            if "replay_interval" in data: self.replay_interval_var.set(int(data["replay_interval"]))
            if "start_btn_x" in data: set_entry(self.entry_start_btn_x, data["start_btn_x"])
            if "start_btn_y" in data: set_entry(self.entry_start_btn_y, data["start_btn_y"])
            if "start_btn_interval" in data: self.start_btn_interval_var.set(int(data["start_btn_interval"]))
            self._log("Configurações carregadas de afk_macro_config.json")
        except Exception as e:
            self._log(f"Erro ao aplicar configurações: {e}")

    def _format_ago(self, ts):
        if ts is None:
            return "—"
        secs = int(time.time() - ts)
        if secs < 60:
            return f"há {secs}s"
        mins, s = divmod(secs, 60)
        return f"há {mins}min {s}s"

    def _update_last_click_labels(self):
        self.lbl_last_click_join.configure(text=f"Último clique: {self._format_ago(self.last_click_join)}")
        self.lbl_last_click_card.configure(text=f"Último clique: {self._format_ago(self.last_click_card)}")
        self.lbl_last_click_replay.configure(text=f"Último clique: {self._format_ago(self.last_click_replay)}")
        self.lbl_last_click_start_btn.configure(text=f"Último clique: {self._format_ago(self.last_click_start_btn)}")
        self.root.after(1000, self._update_last_click_labels)

    # ------------------------------------------------------ macro: Join -----

    def _update_timer(self):
        if self.running:
            self.elapsed += 1
            mins, secs = divmod(self.elapsed, 60)
            self.lbl_timer.configure(text=f"{mins:02d}:{secs:02d}")
            self.root.after(1000, self._update_timer)

    def _loop(self):
        x = int(self.entry_x.get())
        y = int(self.entry_y.get())
        self._log(f"Monitorando posição ({x},{y}) com Windows API...")

        while self.running:
            try:
                pixel = pyautogui.pixel(x, y)
                self.check_count += 1
                self.root.after(0, lambda: self.lbl_checks.configure(text=f"Verificações: {self.check_count}"))

                if is_green(pixel):
                    now = time.time()
                    if self.last_click_join is not None and (now - self.last_click_join) < MIN_CLICK_INTERVAL:
                        pass  # debounce: ignora clique muito próximo do anterior
                    else:
                        self._log("Join verde detectado! Movendo e clicando...")
                        win_click(x, y)
                        self.last_click_join = time.time()
                        self.join_count += 1
                        self.root.after(0, lambda: self.lbl_joins.configure(text=f"Raids entradas: {self.join_count}"))
                        time.sleep(2)

            except Exception as e:
                self.root.after(0, lambda err=e: self._log(f"Erro: {err}"))

            time.sleep(self.interval_var.get())

    def start(self):
        self.root.focus_set()
        if self.running:
            return
        self._save_config()
        self.running = True
        self.elapsed = 0
        self.check_count = 0
        self.join_count = 0
        self.status_join.set_state("Rodando", COL_SUCCESS)
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self._update_timer()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.root.focus_set()
        self.running = False
        self.status_join.set_state("Parado", COL_TEXT_DIM)
        self.btn_start.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        self._log(f"Parado. {self.join_count} raids entradas em {self.elapsed}s.")

    # ---------- Mid Card Only (independente do macro de Join) ----------

    def _mid_card_loop(self):
        x = int(self.entry_card_x.get())
        y = int(self.entry_card_y.get())
        self._log(f"[Card] Clicando em ({x},{y}) a cada {self.card_interval_var.get()}s...")

        while self.mid_card_running:
            try:
                win_click(x, y)
                self.last_click_card = time.time()
                self.mid_card_click_count += 1
                self.root.after(0, lambda: self.lbl_card_clicks.configure(text=f"Cliques: {self.mid_card_click_count}"))
            except Exception as e:
                self.root.after(0, lambda err=e: self._log(f"[Card] Erro: {err}"))

            time.sleep(self.card_interval_var.get())

    def start_mid_card(self):
        self.root.focus_set()
        if self.mid_card_running:
            return
        self._save_config()
        self.mid_card_running = True
        self.mid_card_click_count = 0
        self.status_card.set_state("Ativo", COL_SUCCESS)
        self.lbl_card_clicks.configure(text="Cliques: 0")
        self.btn_card_start.configure(state="disabled")
        self.btn_card_stop.configure(state="normal")
        self._log("[Card] Mid Card Only ativado.")
        self.mid_card_thread = threading.Thread(target=self._mid_card_loop, daemon=True)
        self.mid_card_thread.start()

    def stop_mid_card(self):
        self.root.focus_set()
        self.mid_card_running = False
        self.status_card.set_state("Desativado", COL_TEXT_DIM)
        self.btn_card_start.configure(state="normal")
        self.btn_card_stop.configure(state="disabled")
        self._log(f"[Card] Desativado. {self.mid_card_click_count} cliques realizados.")

    # ---------- Auto Replay (independente, mesmo caminho do Join) ----------

    def _update_replay_timer(self):
        if self.replay_running:
            self.replay_elapsed += 1
            mins, secs = divmod(self.replay_elapsed, 60)
            self.lbl_replay_timer.configure(text=f"{mins:02d}:{secs:02d}")
            self.root.after(1000, self._update_replay_timer)

    def _replay_loop(self):
        x = int(self.entry_replay_x.get())
        y = int(self.entry_replay_y.get())
        self._log(f"[Replay] Monitorando posição ({x},{y}) com Windows API...")

        while self.replay_running:
            try:
                pixel = pyautogui.pixel(x, y)
                self.replay_check_count += 1
                self.root.after(0, lambda: self.lbl_replay_checks.configure(text=f"Verificações: {self.replay_check_count}"))

                if is_yellow(pixel):
                    now = time.time()
                    if self.last_click_replay is not None and (now - self.last_click_replay) < MIN_CLICK_INTERVAL:
                        pass  # debounce: ignora clique muito próximo do anterior
                    else:
                        self._log("[Replay] Botão Replay detectado! Movendo e clicando...")
                        win_click(x, y)
                        self.last_click_replay = time.time()
                        self.replay_click_count += 1
                        self.root.after(0, lambda: self.lbl_replays.configure(text=f"Replays clicados: {self.replay_click_count}"))
                        time.sleep(2)

            except Exception as e:
                self.root.after(0, lambda err=e: self._log(f"[Replay] Erro: {err}"))

            time.sleep(self.replay_interval_var.get())

    def start_replay(self):
        self.root.focus_set()
        if self.replay_running:
            return
        self._save_config()
        self.replay_running = True
        self.replay_elapsed = 0
        self.replay_check_count = 0
        self.replay_click_count = 0
        self.status_replay.set_state("Rodando", COL_SUCCESS)
        self.btn_replay_start.configure(state="disabled")
        self.btn_replay_stop.configure(state="normal")
        self._update_replay_timer()
        self.replay_thread = threading.Thread(target=self._replay_loop, daemon=True)
        self.replay_thread.start()

    def stop_replay(self):
        self.root.focus_set()
        self.replay_running = False
        self.status_replay.set_state("Parado", COL_TEXT_DIM)
        self.btn_replay_start.configure(state="normal")
        self.btn_replay_stop.configure(state="disabled")
        self._log(f"[Replay] Parado. {self.replay_click_count} replays clicados em {self.replay_elapsed}s.")

    # ---------- Auto Start (independente, mesma cor verde do Join, posição própria) ----------

    def _update_start_btn_timer(self):
        if self.start_btn_running:
            self.start_btn_elapsed += 1
            mins, secs = divmod(self.start_btn_elapsed, 60)
            self.lbl_start_btn_timer.configure(text=f"{mins:02d}:{secs:02d}")
            self.root.after(1000, self._update_start_btn_timer)

    def _start_btn_loop(self):
        x = int(self.entry_start_btn_x.get())
        y = int(self.entry_start_btn_y.get())
        self._log(f"[Start] Monitorando posição ({x},{y}) com Windows API...")

        while self.start_btn_running:
            try:
                pixel = pyautogui.pixel(x, y)
                self.start_btn_check_count += 1
                self.root.after(0, lambda: self.lbl_start_btn_checks.configure(text=f"Verificações: {self.start_btn_check_count}"))

                if is_green(pixel):
                    now = time.time()
                    if self.last_click_start_btn is not None and (now - self.last_click_start_btn) < MIN_CLICK_INTERVAL:
                        pass  # debounce: ignora clique muito próximo do anterior
                    else:
                        self._log("[Start] Botão Start detectado! Movendo e clicando...")
                        win_click(x, y)
                        self.last_click_start_btn = time.time()
                        self.start_btn_click_count += 1
                        self.root.after(0, lambda: self.lbl_starts.configure(text=f"Starts clicados: {self.start_btn_click_count}"))
                        time.sleep(2)

            except Exception as e:
                self.root.after(0, lambda err=e: self._log(f"[Start] Erro: {err}"))

            time.sleep(self.start_btn_interval_var.get())

    def start_start_btn(self):
        self.root.focus_set()
        if self.start_btn_running:
            return
        self._save_config()
        self.start_btn_running = True
        self.start_btn_elapsed = 0
        self.start_btn_check_count = 0
        self.start_btn_click_count = 0
        self.status_start_btn.set_state("Rodando", COL_SUCCESS)
        self.btn_start_btn_start.configure(state="disabled")
        self.btn_start_btn_stop.configure(state="normal")
        self._update_start_btn_timer()
        self.start_btn_thread = threading.Thread(target=self._start_btn_loop, daemon=True)
        self.start_btn_thread.start()

    def stop_start_btn(self):
        self.root.focus_set()
        self.start_btn_running = False
        self.status_start_btn.set_state("Parado", COL_TEXT_DIM)
        self.btn_start_btn_start.configure(state="normal")
        self.btn_start_btn_stop.configure(state="disabled")
        self._log(f"[Start] Parado. {self.start_btn_click_count} starts clicados em {self.start_btn_elapsed}s.")


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("dark-blue")
    root = ctk.CTk()
    app = AFK_Macro(root)
    root.mainloop()
