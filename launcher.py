import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import os
import subprocess
import shutil
import json
import webbrowser
import threading
import sys
import zipfile
import re
import urllib.request
import time
from datetime import datetime

CURRENT_VERSION = "1.4.3"
GITHUB_REPO = "Lucas62944/MultiEngine-Launcher"

def get_base_dir():
    # Pasta do .exe (PyInstaller) ou do launcher.py, nunca a pasta de onde foi aberto
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

# Importação do Pygame para suporte a áudio (.ogg)
try:
    import pygame
    pygame.mixer.init()
    HAS_PYGAME = True
except ImportError:
    HAS_PYGAME = False

class FNFLauncher:
    def __init__(self, root):
        self.root = root
        self.root.title(f"FNF Multi-Engine Launcher v{CURRENT_VERSION}")
        self.root.geometry("880x720")
        self.root.minsize(820, 650)

        # Tema salvo (config.json) define a paleta ja na abertura
        self._dark_mode = True
        try:
            _cfg_path = os.path.join(get_base_dir(), "assets", "data", "config.json")
            if os.path.exists(_cfg_path):
                with open(_cfg_path, "r", encoding="utf-8") as _f:
                    self._dark_mode = json.load(_f).get("dark_mode", True)
        except Exception:
            pass

        # Paleta de Cores Moderna
        self.colors = {
            "bg_dark": "#121214",
            "bg_card": "#202024",
            "bg_card_secondary": "#29292e",
            "accent_cyan": "#00e676",
            "accent_purple": "#a855f7",
            "accent_pink": "#ec4899",
            "accent_yellow": "#eab308",
            "fg_white": "#f3f4f6",
            "fg_muted": "#9ca3af",
            "btn_default": "#3b82f6",
            "btn_hover": "#2563eb",
            "btn_danger": "#ef4444",
            "border": "#374151"
        }
        if not self._dark_mode:
            self.colors.update({
                "bg_dark": "#f3f4f6", "bg_card": "#ffffff", "bg_card_secondary": "#e5e7eb",
                "fg_white": "#111827", "fg_muted": "#4b5563", "border": "#d1d5db"
            })

        # Estrutura de Pastas (sempre ao lado do launcher, nao na pasta atual)
        # assets/data, assets/music e assets/translations
        self.base_dir = get_base_dir()
        self.assets_dir = os.path.join(self.base_dir, "assets")
        self.data_dir = os.path.join(self.assets_dir, "data")
        self.translations_dir = os.path.join(self.assets_dir, "translations")
        self.mods_base_path = os.path.join(self.data_dir, "mods")
        self.engines_folder_path = os.path.join(self.data_dir, "engines")
        self.music_dir = os.path.join(self.assets_dir, "music")
        self.config_file = os.path.join(self.data_dir, "config.json")
        # Registro das pastas "mods" temporarias criadas nas engines.
        # Se o launcher fechar (ou cair) com o jogo aberto, a limpeza
        # acontece na proxima abertura (ver cleanup_orphaned_temp_mods).
        self.temp_mods_file = os.path.join(self.data_dir, "temp-mods.json")
        self._temp_mods_lock = threading.Lock()

        self.engine_keys = {}
        self.engine_versions = {}
        self.engine_download_urls = {
            "Psych Engine": "https://github.com/ShadowMario/FNF-PsychEngine/releases",
            "V-Slice": "https://funkin.me/",
            "Codename Engine": "https://github.com/CodenameEngine/CodenameEngine/releases",
            "Codename": "https://github.com/CodenameEngine/CodenameEngine/releases",
            "Pico Engine": "https://github.com/Pico-Engine-Team/FNF-PicoEngine/releases"
        }

        self.mod_folder_map = {}
        self.mod_info_map = {} 
        self.fav_map = {} # Mapeia os itens da lista de favoritos para (engine_key, folder_name, clean_name)
        self.song_file_map = {}        
        self.translations = {}         
        self.available_languages = {}  
        self.code_by_title = {}        

        for folder in [self.assets_dir, self.data_dir, self.mods_base_path, self.engines_folder_path, self.music_dir, self.translations_dir]:
            if not os.path.exists(folder):
                os.makedirs(folder)

        self.discover_languages()
        self.engines = self.load_engines_list()

        for key in self.engine_keys.values():
            e_mod_dir = os.path.join(self.mods_base_path, key)
            if not os.path.exists(e_mod_dir):
                os.makedirs(e_mod_dir)
            # A pasta da engine tambem e criada (ex.: pico-engine), mesmo
            # antes de instalar a engine, pra estrutura ficar completa.
            e_engine_dir = os.path.join(self.engines_folder_path, key)
            if not os.path.exists(e_engine_dir):
                os.makedirs(e_engine_dir)

        self.cleanup_orphaned_temp_mods()

        self.default_config = {
            "dark_mode": True,
            "language": "PT-BR",
            "last_engine": self.engines[0] if self.engines else "Psych Engine",
            "music_enabled": True,
            "selected_song": "",
            "custom_engine_paths": {},
            "outdated_check": True
        }

        self.config = self.load_config()

        saved_lang_code = self.config.get("language", "PT-BR")
        if saved_lang_code not in self.available_languages:
            saved_lang_code = list(self.available_languages.keys())[0] if self.available_languages else "PT-BR"

        # Variáveis Tkinter
        self.mod_enabled_var = tk.BooleanVar(value=True)
        self.music_enabled_var = tk.BooleanVar(value=self.config.get("music_enabled", True))
        
        initial_display_lang = self.available_languages.get(saved_lang_code, saved_lang_code)
        self.current_lang_display = tk.StringVar(value=initial_display_lang)
        
        last_eng = self.config.get("last_engine", self.engines[0] if self.engines else "Psych Engine")
        if last_eng == "Codename" and "Codename Engine" in self.engines:
            last_eng = "Codename Engine"  # nome antigo salvo no config
        self.current_engine = tk.StringVar(value=last_eng if last_eng in self.engines else (self.engines[0] if self.engines else ""))
        self.current_version = tk.StringVar()
        self.selected_download_engine = tk.StringVar(value=self.engines[0] if self.engines else "")
        self.current_song_var = tk.StringVar(value=self.config.get("selected_song", ""))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.update_mods())

        self.load_lang_file(saved_lang_code)

        self.setup_custom_styles()
        self.setup_ui()
        self.update_versions()
        self.update_music_list()
        self.change_language()

        if self.music_enabled_var.get():
            self.play_bg_music()

        if self.config.get("outdated_check", True):
            threading.Thread(target=self.check_for_updates, daemon=True).start()

    # ==========================
    # HELPER DE LIST.TXT
    # ==========================

    def read_generic_list_txt(self, folder_path):
        list_txt_path = os.path.join(folder_path, "list.txt")
        items = []

        if os.path.exists(list_txt_path):
            try:
                with open(list_txt_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#"):
                            if "|" in line:
                                parts = line.split("|")
                                p1 = parts[0].strip()
                                p2 = parts[1].strip() if len(parts) > 1 else None
                                items.append((p1, p2))
                            else:
                                items.append((line, None))
            except Exception as e:
                print(f"Erro ao ler list.txt em {folder_path}: {e}")

        return items

    def save_generic_list_txt(self, folder_path, items_tuples):
        list_txt_path = os.path.join(folder_path, "list.txt")
        try:
            with open(list_txt_path, "w", encoding="utf-8") as f:
                for p1, p2 in items_tuples:
                    if p2 is not None:
                        f.write(f"{p1}|{p2}\n")
                    else:
                        f.write(f"{p1}\n")
        except Exception as e:
            print(f"Erro ao salvar list.txt em {folder_path}: {e}")

    # ==========================
    # ENGINES & TRADUÇÃO
    # ==========================

    def load_engines_list(self):
        # Le assets/data/engines/engines-list.txt no padrao:
        #   Nome da Engine (versao)
        # Ex.: Psych Engine (v1.0.4)
        # O nome vai para a caixa "Engine" e a versao para a caixa "Versao".
        # Repetir o nome em outra linha adiciona outra versao da mesma engine.
        engines_list = []
        self.engine_keys.clear()
        self.engine_versions.clear()

        # Pasta de cada engine dentro de assets/data/engines e assets/data/mods
        known_folders = {
            "Psych Engine": "psych-engine",
            "V-Slice": "vslice",
            "Codename Engine": "codename-engine",
            "Codename": "codename-engine",
            "Pico Engine": "pico-engine",
        }
        default_lines = [
            "V-Slice (v0.8.6)",
            "Psych Engine (v1.0.4)",
            "Codename Engine (v1.0.1)",
            "Pico Engine (v2.26.7)",
        ]

        list_path = os.path.join(self.engines_folder_path, "engines-list.txt")
        lines = []
        if os.path.exists(list_path):
            try:
                with open(list_path, "r", encoding="utf-8") as f:
                    lines = [line.strip() for line in f]
            except Exception as e:
                print(f"Erro ao ler engines-list.txt: {e}")
        else:
            try:
                with open(list_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(default_lines) + "\n")
            except Exception as e:
                print(f"Erro ao criar engines-list.txt: {e}")
            lines = default_lines

        for line in lines:
            if not line or line.startswith("#"):
                continue
            match = re.match(r"^(.+?)\s*\(([^)]+)\)\s*$", line)
            if match:
                name = match.group(1).strip()
                version = match.group(2).strip()
            else:
                name = line
                version = "Padrão"

            if name not in self.engine_keys:
                folder = known_folders.get(
                    name, name.lower().replace(" ", "-"))
                self.engine_keys[name] = folder
                self.engine_versions[name] = []
                engines_list.append(name)
            if version not in self.engine_versions[name]:
                self.engine_versions[name].append(version)

        if not engines_list:
            # Arquivo vazio/invalido: usa o padrao sem sobrescrever o arquivo
            for line in default_lines:
                match = re.match(r"^(.+?)\s*\(([^)]+)\)\s*$", line)
                name, version = match.group(1).strip(), match.group(2).strip()
                self.engine_keys[name] = known_folders[name]
                self.engine_versions[name] = [version]
                engines_list.append(name)

        return engines_list

    def get_custom_engine_path(self, engine_name):
        paths = self.config.get("custom_engine_paths", {})
        custom_path = paths.get(engine_name)
        if not custom_path and engine_name == "Codename Engine":
            custom_path = paths.get("Codename")  # nome antigo no config
        return custom_path

    def discover_languages(self):
        self.available_languages.clear()
        self.code_by_title.clear()

        list_entries = self.read_generic_list_txt(self.translations_dir)
        custom_titles = {code: title for code, title in list_entries if title}

        if os.path.exists(self.translations_dir):
            existing_files = [os.path.splitext(f)[0] for f in os.listdir(self.translations_dir) if f.lower().endswith(".lang")]
            
            save_list = []
            for code in existing_files:
                title_lang = custom_titles.get(code)
                if not title_lang:
                    file_path = os.path.join(self.translations_dir, f"{code}.lang")
                    try:
                        with open(file_path, "r", encoding="utf-8") as f:
                            for line in f:
                                if line.strip().startswith("title_language="):
                                    title_lang = line.split("=", 1)[1].strip()
                                    break
                    except Exception:
                        pass

                if not title_lang:
                    title_lang = code

                self.available_languages[code] = title_lang
                self.code_by_title[title_lang] = code
                save_list.append((code, title_lang))

            self.save_generic_list_txt(self.translations_dir, save_list)

    def load_lang_file(self, lang_code):
        self.translations.clear()
        file_path = os.path.join(self.translations_dir, f"{lang_code}.lang")

        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            key, val = line.split("=", 1)
                            self.translations[key.strip()] = val.strip()
            except Exception as e:
                print(f"Erro ao ler arquivo .lang: {e}")

    def tr(self, key, default_text=""):
        return self.translations.get(key, default_text if default_text else key)

    def update_music_list(self):
        self.song_file_map.clear()
        song_display_names = []

        list_entries = self.read_generic_list_txt(self.music_dir)
        custom_titles = {filename: title for filename, title in list_entries if title}

        if os.path.exists(self.music_dir):
            ogg_files = [f for f in os.listdir(self.music_dir) if f.lower().endswith(".ogg")]
            save_list = []

            for file in ogg_files:
                display_name = custom_titles.get(file, file)
                self.song_file_map[display_name] = file
                song_display_names.append(display_name)
                save_list.append((file, display_name))

            self.save_generic_list_txt(self.music_dir, save_list)

        self.combo_songs['values'] = song_display_names

        saved_song = self.config.get("selected_song", "")
        if saved_song in song_display_names:
            self.current_song_var.set(saved_song)
        elif song_display_names:
            self.current_song_var.set(song_display_names[0])
            self.update_config("selected_song", song_display_names[0])

    def play_bg_music(self):
        if not HAS_PYGAME: return
        selected_display = self.current_song_var.get()
        filename = self.song_file_map.get(selected_display)

        if filename:
            file_path = os.path.join(self.music_dir, filename)
            if os.path.exists(file_path):
                try:
                    pygame.mixer.music.load(file_path)
                    pygame.mixer.music.play(-1)
                except Exception as e:
                    print(f"Erro ao tocar áudio: {e}")

    def stop_bg_music(self):
        if HAS_PYGAME:
            pygame.mixer.music.stop()

    def toggle_music(self):
        is_enabled = self.music_enabled_var.get()
        self.update_config("music_enabled", is_enabled)
        if is_enabled:
            self.play_bg_music()
            self.btn_toggle_music.config(text=self.tr("btn_music_on", "🔊 Música: LIGADA"), bg=self.colors["accent_cyan"], fg="#000")
        else:
            self.stop_bg_music()
            self.btn_toggle_music.config(text=self.tr("btn_music_off", "🔇 Música: DESLIGADA"), bg=self.colors["btn_danger"], fg="#fff")

    def on_song_change(self, event=None):
        selected_display = self.current_song_var.get()
        self.update_config("selected_song", selected_display)
        if self.music_enabled_var.get():
            self.play_bg_music()

    # ==========================
    # CONFIGURAÇÕES
    # ==========================

    def load_config(self):
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for k, v in self.default_config.items():
                        if k not in data: data[k] = v
                    return data
            except Exception:
                return self.default_config.copy()
        else:
            self.save_config_data(self.default_config)
            return self.default_config.copy()

    def save_config_data(self, data):
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"Erro ao salvar config: {e}")

    def update_config(self, key, value):
        self.config[key] = value
        self.save_config_data(self.config)

    # ==========================
    # ESTILIZAÇÃO
    # ==========================

    def create_custom_button(self, parent, text, command, bg_color, fg_color="#ffffff", width=None, height=None, font=("Segoe UI", 10, "bold")):
        btn = tk.Button(
            parent, text=text, command=command, bg=bg_color, fg=fg_color,
            activebackground=bg_color, activeforeground=fg_color,
            font=font, bd=0, relief="flat", cursor="hand2", padx=12, pady=7
        )
        if width: btn.config(width=width)
        if height: btn.config(height=height)

        btn.bind("<Enter>", lambda e: btn.config(bg=self.adjust_color_brightness(bg_color, 1.15)))
        btn.bind("<Leave>", lambda e: btn.config(bg=bg_color))
        return btn

    def adjust_color_brightness(self, hex_color, factor):
        try:
            hex_color = hex_color.lstrip('#')
            rgb = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
            new_rgb = [min(255, int(c * factor)) for c in rgb]
            return '#{:02x}{:02x}{:02x}'.format(*new_rgb)
        except Exception:
            return hex_color

    def setup_custom_styles(self):
        style = ttk.Style()
        style.theme_use("default")
        self.root.configure(bg=self.colors["bg_dark"])

        style.configure("TNotebook", background=self.colors["bg_dark"], borderwidth=0)
        style.configure("TNotebook.Tab", background=self.colors["bg_card"], foreground=self.colors["fg_muted"],
                        padding=[20, 10], font=("Segoe UI", 10, "bold"), borderwidth=0)
        style.map("TNotebook.Tab",
                  background=[("selected", self.colors["bg_card_secondary"])],
                  foreground=[("selected", self.colors["accent_pink"])])

        style.configure("TCombobox", fieldbackground=self.colors["bg_card_secondary"], background=self.colors["bg_card"],
                        foreground=self.colors["fg_white"], borderwidth=1, arrowcolor=self.colors["accent_pink"])
        style.map("TCombobox", fieldbackground=[("readonly", self.colors["bg_card_secondary"])])

    # ==========================
    # CONSTRUÇÃO DA INTERFACE
    # ==========================

    def setup_ui(self):
        header_frame = tk.Frame(self.root, bg=self.colors["bg_dark"])
        header_frame.pack(fill="x", padx=25, pady=(15, 5))

        lbl_title = tk.Label(header_frame, text="⚡ FNF MULTI-ENGINE", font=("Segoe UI", 20, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_dark"])
        lbl_title.pack(side="left")

        lbl_subtitle = tk.Label(header_frame, text="Launcher & Mod Manager", font=("Segoe UI", 10, "italic"), fg=self.colors["accent_pink"], bg=self.colors["bg_dark"])
        lbl_subtitle.pack(side="left", padx=10, pady=(8, 0))

        self.tab_control = ttk.Notebook(self.root)
        self.tab_mods = tk.Frame(self.tab_control, bg=self.colors["bg_dark"])
        self.tab_favorites = tk.Frame(self.tab_control, bg=self.colors["bg_dark"])
        self.tab_engines = tk.Frame(self.tab_control, bg=self.colors["bg_dark"])
        self.tab_options = tk.Frame(self.tab_control, bg=self.colors["bg_dark"])

        self.tab_control.add(self.tab_mods, text=" 🎮 GERENCIADOR ")
        self.tab_control.add(self.tab_favorites, text=" ⭐ FAVORITOS ")
        self.tab_control.add(self.tab_engines, text=" ⚙️ ENGINES ")
        self.tab_control.add(self.tab_options, text=" 🔧 OPÇÕES ")
        self.tab_control.pack(expand=1, fill="both", padx=20, pady=10)
        self.tab_control.bind("<<NotebookTabChanged>>", self.on_tab_change)

        # ------------------- ABA MODS -------------------
        top_bar = tk.Frame(self.tab_mods, bg=self.colors["bg_card"], padx=15, pady=12)
        top_bar.pack(fill="x", pady=(10, 15))

        tk.Label(top_bar, text="Engine:", font=("Segoe UI", 10, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(side="left", padx=(0, 5))
        self.combo_engine = ttk.Combobox(top_bar, textvariable=self.current_engine, values=self.engines, state="readonly", width=18)
        self.combo_engine.pack(side="left", padx=(0, 15))
        self.combo_engine.bind("<<ComboboxSelected>>", self.on_engine_change)

        tk.Label(top_bar, text="Versão:", font=("Segoe UI", 10, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(side="left", padx=(0, 5))
        self.combo_version = ttk.Combobox(top_bar, textvariable=self.current_version, state="readonly", width=18)
        self.combo_version.pack(side="left")
        self.combo_version.bind("<<ComboboxSelected>>", lambda e: self.update_mods())

        # BOTÃO INICIAR JOGO
        self.btn_play = self.create_custom_button(top_bar, "▶ INICIAR JOGO", self.play_game, self.colors["accent_cyan"], fg_color="#000000", font=("Segoe UI", 10, "bold"))
        self.btn_play.pack(side="right")

        mods_container = tk.Frame(self.tab_mods, bg=self.colors["bg_dark"])
        mods_container.pack(fill="both", expand=True)

        # Painel Lista
        left_panel = tk.Frame(mods_container, bg=self.colors["bg_card"], padx=15, pady=15)
        left_panel.pack(side="left", fill="both", expand=True, padx=(0, 10))

        tk.Label(left_panel, text="Mods Instalados", font=("Segoe UI", 11, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(anchor="w", pady=(0, 8))

        search_entry = tk.Entry(left_panel, textvariable=self.search_var, font=("Segoe UI", 10),
                                bg=self.colors["bg_card_secondary"], fg=self.colors["fg_white"],
                                insertbackground=self.colors["fg_white"], borderwidth=0)
        search_entry.pack(fill="x", pady=(0, 8), ipady=4)
        search_entry.insert(0, "")
        self.search_entry = search_entry

        list_frame = tk.Frame(left_panel, bg=self.colors["bg_card"])
        list_frame.pack(fill="both", expand=True)

        self.mods_listbox = tk.Listbox(
            list_frame, font=("Segoe UI", 10), bg=self.colors["bg_card_secondary"],
            fg=self.colors["fg_white"], selectbackground=self.colors["accent_purple"],
            selectforeground="#ffffff", borderwidth=0, highlightthickness=0, activestyle="none"
        )
        self.mods_listbox.pack(side="left", fill="both", expand=True)
        self.mods_listbox.bind("<<ListboxSelect>>", self.on_mod_select)

        reorder_frame = tk.Frame(list_frame, bg=self.colors["bg_card"])
        reorder_frame.pack(side="right", fill="y", padx=(5, 0))

        self.btn_up = self.create_custom_button(reorder_frame, "⬆", self.move_mod_up, self.colors["bg_card_secondary"], width=3)
        self.btn_up.pack(pady=(0, 5))
        self.btn_down = self.create_custom_button(reorder_frame, "⬇", self.move_mod_down, self.colors["bg_card_secondary"], width=3)
        self.btn_down.pack()

        # Painel de Detalhes e Ações
        right_panel = tk.Frame(mods_container, bg=self.colors["bg_card"], padx=15, pady=15, width=300)
        right_panel.pack(side="right", fill="both")
        right_panel.pack_propagate(False)

        tk.Label(right_panel, text="Detalhes do Mod", font=("Segoe UI", 11, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(anchor="w", pady=(0, 10))

        self.lbl_compat = tk.Label(right_panel, text="Nenhum mod selecionado", font=("Segoe UI", 10, "bold"), fg=self.colors["accent_pink"], bg=self.colors["bg_card"], wraplength=260, justify="left")
        self.lbl_compat.pack(anchor="w")

        self.lbl_desc = tk.Label(right_panel, text="", font=("Segoe UI", 9), fg=self.colors["fg_muted"], bg=self.colors["bg_card"], wraplength=260, justify="left")
        self.lbl_desc.pack(anchor="w", pady=(5, 15))

        self.check_mod_active = tk.Checkbutton(
            right_panel, text=" Mod Ativado", variable=self.mod_enabled_var, command=self.toggle_mod_status,
            font=("Segoe UI", 10, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"],
            activebackground=self.colors["bg_card"], activeforeground=self.colors["fg_white"],
            selectcolor=self.colors["bg_card_secondary"]
        )
        self.check_mod_active.pack(anchor="w", pady=(0, 15))

        tk.Label(right_panel, text="Ações", font=("Segoe UI", 10, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(anchor="w", pady=(0, 8))

        # BOTÃO FAVORITAR NA LATERAL DIREITA
        self.btn_fav = self.create_custom_button(right_panel, "⭐ Favoritar / Desfavoritar", self.toggle_favorite, self.colors["accent_yellow"], fg_color="#000")
        self.btn_fav.pack(fill="x", pady=(0, 8))

        self.btn_add = self.create_custom_button(right_panel, "➕ Adicionar Mod", self.add_mod, self.colors["btn_default"])
        self.btn_add.pack(fill="x", pady=(0, 8))

        self.btn_del = self.create_custom_button(right_panel, "🗑️ Excluir Mod", self.delete_mod, self.colors["btn_danger"])
        self.btn_del.pack(fill="x")

        # ------------------- ABA FAVORITOS -------------------
        fav_container = tk.Frame(self.tab_favorites, bg=self.colors["bg_card"], padx=20, pady=20)
        fav_container.pack(fill="both", expand=True, padx=10, pady=10)

        tk.Label(fav_container, text="⭐ Meus Mods Favoritos", font=("Segoe UI", 12, "bold"), fg=self.colors["accent_yellow"], bg=self.colors["bg_card"]).pack(anchor="w", pady=(0, 10))

        fav_list_frame = tk.Frame(fav_container, bg=self.colors["bg_card"])
        fav_list_frame.pack(fill="both", expand=True)

        self.fav_listbox = tk.Listbox(
            fav_list_frame, font=("Segoe UI", 10), bg=self.colors["bg_card_secondary"],
            fg=self.colors["accent_yellow"], selectbackground=self.colors["accent_purple"],
            selectforeground="#ffffff", borderwidth=0, highlightthickness=0, activestyle="none"
        )
        self.fav_listbox.pack(side="left", fill="both", expand=True)

        fav_btn_frame = tk.Frame(fav_container, bg=self.colors["bg_card"])
        fav_btn_frame.pack(fill="x", pady=(15, 0))

        self.btn_remove_fav = self.create_custom_button(fav_btn_frame, "❌ Remover dos Favoritos", self.remove_from_favorites_page, self.colors["btn_danger"])
        self.btn_remove_fav.pack(side="left")

        # ------------------- ABA ENGINES -------------------
        engine_card = tk.Frame(self.tab_engines, bg=self.colors["bg_card"], padx=25, pady=25)
        engine_card.pack(fill="x", pady=10)

        tk.Label(engine_card, text="Gerenciador de Executáveis e Engines", font=("Segoe UI", 12, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(anchor="w", pady=(0, 15))

        tk.Label(engine_card, text="Selecione a Engine para gerenciar:", font=("Segoe UI", 10), fg=self.colors["fg_muted"], bg=self.colors["bg_card"]).pack(anchor="w")
        self.combo_download_eng = ttk.Combobox(engine_card, textvariable=self.selected_download_engine, values=self.engines, state="readonly", width=30)
        self.combo_download_eng.pack(anchor="w", pady=(5, 20))

        btn_eng_frame = tk.Frame(engine_card, bg=self.colors["bg_card"])
        btn_eng_frame.pack(anchor="w")

        self.btn_download_eng = self.create_custom_button(btn_eng_frame, "🌐 Baixar Engine", self.download_engine, self.colors["accent_purple"])
        self.btn_download_eng.pack(side="left", padx=(0, 10))

        self.btn_add_local_eng = self.create_custom_button(btn_eng_frame, "📁 Adicionar Localmente", self.add_local_engine, self.colors["btn_default"])
        self.btn_add_local_eng.pack(side="left")

        # ------------------- ABA OPÇÕES -------------------
        options_card = tk.Frame(self.tab_options, bg=self.colors["bg_card"], padx=25, pady=25)
        options_card.pack(fill="x", pady=10)

        tk.Label(options_card, text="Idioma do Launcher", font=("Segoe UI", 11, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(anchor="w")
        lang_titles = list(self.code_by_title.keys())
        self.combo_lang = ttk.Combobox(options_card, textvariable=self.current_lang_display, values=lang_titles, state="readonly", width=25)
        self.combo_lang.pack(anchor="w", pady=(5, 20))
        self.combo_lang.bind("<<ComboboxSelected>>", self.on_language_change)

        tk.Label(options_card, text="Trilha Sonora do Menu", font=("Segoe UI", 11, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(anchor="w")
        self.combo_songs = ttk.Combobox(options_card, textvariable=self.current_song_var, state="readonly", width=35)
        self.combo_songs.pack(anchor="w", pady=(5, 15))
        self.combo_songs.bind("<<ComboboxSelected>>", self.on_song_change)

        music_bg = self.colors["accent_cyan"] if self.music_enabled_var.get() else self.colors["btn_danger"]
        music_text = "🔊 Música: LIGADA" if self.music_enabled_var.get() else "🔇 Música: DESLIGADA"
        
        self.btn_toggle_music = self.create_custom_button(
            options_card, music_text, self.toggle_music_button_click, music_bg,
            fg_color="#000" if self.music_enabled_var.get() else "#fff"
        )
        self.btn_toggle_music.pack(anchor="w")

        tk.Label(options_card, text="Aparência e Atualizações", font=("Segoe UI", 11, "bold"), fg=self.colors["fg_white"], bg=self.colors["bg_card"]).pack(anchor="w", pady=(20, 8))
        theme_text = "🌙 Tema: ESCURO" if self._dark_mode else "☀️ Tema: CLARO"
        self.btn_theme = self.create_custom_button(options_card, theme_text, self.toggle_theme, self.colors["accent_purple"])
        self.btn_theme.pack(anchor="w", pady=(0, 8))
        self.outdated_var = tk.BooleanVar(value=self.config.get("outdated_check", True))
        self.check_outdated = tk.Checkbutton(
            options_card, text=" Avisar quando houver versão nova do launcher",
            variable=self.outdated_var, command=lambda: self.update_config("outdated_check", self.outdated_var.get()),
            font=("Segoe UI", 10), fg=self.colors["fg_white"], bg=self.colors["bg_card"],
            activebackground=self.colors["bg_card"], activeforeground=self.colors["fg_white"],
            selectcolor=self.colors["bg_card_secondary"])
        self.check_outdated.pack(anchor="w")
        tk.Label(options_card, text=f"Versão do launcher: {CURRENT_VERSION}", font=("Segoe UI", 9), fg=self.colors["fg_muted"], bg=self.colors["bg_card"]).pack(anchor="w", pady=(12, 0))

    def on_tab_change(self, event):
        selected_tab = self.tab_control.index(self.tab_control.select())
        if selected_tab == 1: # Aba Favoritos
            self.update_favorites_tab()

    def toggle_music_button_click(self):
        self.music_enabled_var.set(not self.music_enabled_var.get())
        self.toggle_music()

    def on_engine_change(self, event=None):
        self.update_config("last_engine", self.current_engine.get())
        self.update_versions()

    def on_language_change(self, event=None):
        selected_title = self.current_lang_display.get()
        lang_code = self.code_by_title.get(selected_title, "PT-BR")
        
        self.update_config("language", lang_code)
        self.load_lang_file(lang_code)
        self.change_language()

    # ==========================
    # GERENCIAMENTO DE MODS
    # ==========================

    def get_mods_path_for_key(self, engine_name, engine_key):
        # Os mods de TODAS as engines (incluindo Codename) ficam guardados
        # no launcher, em assets/data/mods/<engine>. A pasta "mods"
        # dentro da engine e temporaria: criada ao iniciar o jogo com um
        # mod selecionado e removida quando o jogo fecha (ver play_game).
        path = os.path.join(self.mods_base_path, engine_key)

        if not os.path.exists(path):
            os.makedirs(path)
        return path

    def get_mods_path(self):
        engine_name = self.current_engine.get()
        engine_key = self.engine_keys.get(engine_name, "psych-engine")
        return self.get_mods_path_for_key(engine_name, engine_key)

    def get_polymod_meta(self, mod_path):
        meta_file = os.path.join(mod_path, "_polymod_meta.json")
        if os.path.exists(meta_file):
            try:
                with open(meta_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    title = data.get("title") or data.get("name")
                    description = data.get("description")
                    version = data.get("mod_version") or data.get("version")
                    return title, description, version
            except Exception:
                pass
        return None, None, None

    def update_versions(self):
        # A caixa "Versao" mostra a(s) versao(oes) da engine selecionada
        # vindas do engines-list.txt. Ex.: Psych Engine -> v1.0.4
        engine_name = self.current_engine.get()
        versions = self.engine_versions.get(engine_name) or ["Padrão"]
        self.combo_version['values'] = versions
        if self.current_version.get() not in versions:
            self.current_version.set(versions[0])
        self.update_mods()

    def parse_status_code(self, status_str):
        is_active = True
        is_fav = False
        is_new = False

        if status_str:
            if "fav" in status_str: is_fav = True
            if "new" in status_str: is_new = True
            if status_str.startswith("0"): is_active = False

        return is_active, is_fav, is_new

    def make_status_code(self, is_active, is_fav, is_new):
        code = "1" if is_active else "0"
        if is_fav: code += ":fav"
        if is_new: code += ":new"
        return code

    def update_mods(self):
        self.mods_listbox.delete(0, tk.END)
        self.mod_folder_map.clear()
        self.mod_info_map.clear()
        
        path = self.get_mods_path()
        entries = self.read_generic_list_txt(path)
        
        saved_statuses = {}
        for clean_name, status_str in entries:
            saved_statuses[clean_name] = self.parse_status_code(status_str)

        if os.path.exists(path):
            existing_folders = [f for f in os.listdir(path) if os.path.isdir(os.path.join(path, f))]
            
            folder_by_clean = {f.replace("_off_", ""): f for f in existing_folders}
            all_mods = []

            for clean_name, (is_act, is_fav, is_new) in saved_statuses.items():
                if clean_name in folder_by_clean:
                    real_folder = folder_by_clean[clean_name]
                    all_mods.append({
                        "clean_name": clean_name,
                        "real_folder": real_folder,
                        "is_active": is_act,
                        "is_fav": is_fav,
                        "is_new": is_new
                    })
                    del folder_by_clean[clean_name]

            for clean_name, real_folder in folder_by_clean.items():
                is_act = not real_folder.startswith("_off_")
                all_mods.append({
                    "clean_name": clean_name,
                    "real_folder": real_folder,
                    "is_active": is_act,
                    "is_fav": False,
                    "is_new": True 
                })

            all_mods.sort(key=lambda m: not m["is_fav"])

            save_data = []
            for m in all_mods:
                clean_name = m["clean_name"]
                real_folder = m["real_folder"]
                is_active = m["is_active"]
                is_fav = m["is_fav"]
                is_new = m["is_new"]

                full_item_path = os.path.join(path, real_folder)
                
                should_be_off = not is_active
                is_currently_off = real_folder.startswith("_off_")
                
                if should_be_off and not is_currently_off:
                    new_real = "_off_" + real_folder
                    os.rename(full_item_path, os.path.join(path, new_real))
                    real_folder = new_real
                    full_item_path = os.path.join(path, real_folder)
                elif not should_be_off and is_currently_off:
                    new_real = real_folder.replace("_off_", "")
                    os.rename(full_item_path, os.path.join(path, new_real))
                    real_folder = new_real
                    full_item_path = os.path.join(path, real_folder)

                title, _, version = self.get_polymod_meta(full_item_path)
                display_name = title if title else clean_name

                if is_fav:
                    display_name = f"[⭐ FAV] {display_name}"
                if is_new:
                    display_name = f"[🆕 NOVO] {display_name}"

                if version:
                    display_name += f" [v.{version}]"

                if not is_active:
                    display_name += " (OFF)"

                # Filtro de busca
                query = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
                if query and query not in display_name.lower() and query not in clean_name.lower():
                    status_code = self.make_status_code(is_active, is_fav, is_new)
                    save_data.append((clean_name, status_code))
                    continue

                # Evita colisao quando dois mods geram o mesmo texto na lista
                if display_name in self.mod_folder_map:
                    display_name = f"{display_name} ({clean_name})"

                self.mod_folder_map[display_name] = real_folder
                self.mod_info_map[display_name] = (is_fav, is_new, is_active, clean_name)
                
                self.mods_listbox.insert(tk.END, display_name)
                
                if not is_active:
                    self.mods_listbox.itemconfig(tk.END, {'fg': self.colors["fg_muted"]})
                elif is_fav:
                    self.mods_listbox.itemconfig(tk.END, {'fg': self.colors["accent_yellow"]})

                status_code = self.make_status_code(is_active, is_fav, is_new)
                save_data.append((clean_name, status_code))

            self.save_generic_list_txt(path, save_data)

    def update_favorites_tab(self):
        self.fav_listbox.delete(0, tk.END)
        self.fav_map.clear()

        for engine_name, engine_key in self.engine_keys.items():
            path = self.get_mods_path_for_key(engine_name, engine_key)
            entries = self.read_generic_list_txt(path)

            for clean_name, status_str in entries:
                is_active, is_fav, is_new = self.parse_status_code(status_str)
                if is_fav:
                    real_folder = clean_name if is_active else f"_off_{clean_name}"
                    full_path = os.path.join(path, real_folder)
                    
                    title, _, _ = self.get_polymod_meta(full_path)
                    mod_title = title if title else clean_name
                    
                    display_text = f"[{engine_name}] ⭐ {mod_title}"
                    if not is_active:
                        display_text += " (OFF)"

                    self.fav_listbox.insert(tk.END, display_text)
                    self.fav_map[display_text] = (engine_name, engine_key, clean_name)

    def remove_from_favorites_page(self):
        sel = self.fav_listbox.curselection()
        if not sel: return

        display_text = self.fav_listbox.get(sel[0])
        if display_text in self.fav_map:
            engine_name, engine_key, clean_name = self.fav_map[display_text]
            path = self.get_mods_path_for_key(engine_name, engine_key)
            entries = self.read_generic_list_txt(path)

            new_entries = []
            for c_name, st in entries:
                if c_name == clean_name:
                    act, _, n = self.parse_status_code(st)
                    st = self.make_status_code(act, False, n)
                new_entries.append((c_name, st))

            self.save_generic_list_txt(path, new_entries)
            self.update_favorites_tab()
            self.update_mods()

    def move_mod_up(self):
        sel = self.mods_listbox.curselection()
        if not sel or sel[0] == 0: return
        idx = sel[0]
        
        path = self.get_mods_path()
        entries = self.read_generic_list_txt(path)
        
        if idx < len(entries):
            entries[idx], entries[idx-1] = entries[idx-1], entries[idx]
            self.save_generic_list_txt(path, entries)
            self.update_mods()
            self.mods_listbox.selection_set(idx-1)

    def move_mod_down(self):
        sel = self.mods_listbox.curselection()
        if not sel: return
        idx = sel[0]
        
        path = self.get_mods_path()
        entries = self.read_generic_list_txt(path)
        
        if idx < len(entries) - 1:
            entries[idx], entries[idx+1] = entries[idx+1], entries[idx]
            self.save_generic_list_txt(path, entries)
            self.update_mods()
            self.mods_listbox.selection_set(idx+1)

    # ==========================
    # EVENTOS DE INTERFACE
    # ==========================

    def on_mod_select(self, event):
        selection = self.mods_listbox.curselection()
        if selection:
            display_name = self.mods_listbox.get(selection[0])
            folder_name = self.mod_folder_map.get(display_name, display_name)
            info = self.mod_info_map.get(display_name)

            if info:
                is_fav, is_new, is_active, clean_name = info

                if is_new:
                    path = self.get_mods_path()
                    entries = self.read_generic_list_txt(path)
                    new_entries = []
                    for c_name, st in entries:
                        if c_name == clean_name:
                            st = st.replace(":new", "")
                        new_entries.append((c_name, st))
                    
                    self.save_generic_list_txt(path, new_entries)
                    self.root.after(100, self.update_mods)

                self.mod_enabled_var.set(is_active)
                
            full_mod_path = os.path.join(self.get_mods_path(), folder_name)
            title, desc, version = self.get_polymod_meta(full_mod_path)
            
            clean_folder = folder_name.replace("_off_", "")
            comp_text = f"{title or clean_folder}"
            if version:
                comp_text += f"\nVersão: {version}"
                
            self.lbl_compat.config(text=comp_text)
            self.lbl_desc.config(text=desc if desc else "Sem descrição disponível.")

    def toggle_favorite(self):
        selection = self.mods_listbox.curselection()
        if not selection: 
            messagebox.showwarning("Aviso", "Selecione um mod para favoritar!")
            return

        display_name = self.mods_listbox.get(selection[0])
        info = self.mod_info_map.get(display_name)

        if info:
            is_fav, is_new, is_active, clean_name = info
            path = self.get_mods_path()
            entries = self.read_generic_list_txt(path)

            new_entries = []
            for c_name, st in entries:
                if c_name == clean_name:
                    act, fav, n = self.parse_status_code(st)
                    st = self.make_status_code(act, not fav, n)
                new_entries.append((c_name, st))

            self.save_generic_list_txt(path, new_entries)
            self.update_mods()

    def toggle_mod_status(self):
        selection = self.mods_listbox.curselection()
        if not selection: return

        display_name = self.mods_listbox.get(selection[0])
        info = self.mod_info_map.get(display_name)

        if info:
            is_fav, is_new, is_active, clean_name = info
            folder_name = self.mod_folder_map.get(display_name, display_name)
            
            path = self.get_mods_path()
            old_path = os.path.join(path, folder_name)

            new_active = self.mod_enabled_var.get()
            new_folder_name = clean_name if new_active else f"_off_{clean_name}"
            new_path = os.path.join(path, new_folder_name)

            if old_path != new_path and os.path.exists(old_path):
                os.rename(old_path, new_path)

            entries = self.read_generic_list_txt(path)
            new_entries = []
            for c_name, st in entries:
                if c_name == clean_name:
                    _, fav, n = self.parse_status_code(st)
                    st = self.make_status_code(new_active, fav, n)
                new_entries.append((c_name, st))

            self.save_generic_list_txt(path, new_entries)
            self.update_mods()

    def add_mod(self):
        src = filedialog.askopenfilename(
            title="Selecione o Mod (pasta ou .zip)",
            filetypes=[("Mod em .zip", "*.zip"), ("Todos os arquivos", "*.*")])
        is_zip = bool(src)
        if not src:
            src = filedialog.askdirectory(title="Ou selecione a Pasta do Mod")
            if not src:
                return
        mod_name = os.path.splitext(os.path.basename(src))[0] if is_zip else os.path.basename(src)
        dest = os.path.join(self.get_mods_path(), mod_name)
        if os.path.exists(dest) and not messagebox.askyesno(
                "Sobrescrever", f"O mod '{mod_name}' ja existe. Sobrescrever?"):
            return
        self.btn_add.config(state="disabled", text="⏳ Adicionando...")

        def worker():
            try:
                if os.path.exists(dest):
                    shutil.rmtree(dest)
                if is_zip:
                    with zipfile.ZipFile(src) as z:
                        # Protecao contra zip com caminhos fora da pasta (zip slip)
                        dest_abs = os.path.abspath(dest)
                        for member in z.namelist():
                            target = os.path.abspath(os.path.join(dest, member))
                            if not target.startswith(dest_abs + os.sep):
                                raise ValueError("O .zip contem caminhos invalidos.")
                        z.extractall(dest)
                    # Se o zip tinha uma unica pasta dentro, usa ela como raiz do mod
                    inner = [d for d in os.listdir(dest) if os.path.isdir(os.path.join(dest, d))]
                    if len(inner) == 1 and len(os.listdir(dest)) == 1:
                        tmp = dest + "_tmp_extract"
                        os.rename(os.path.join(dest, inner[0]), tmp)
                        shutil.rmtree(dest)
                        os.rename(tmp, dest)
                else:
                    shutil.copytree(src, dest)
                entries = self.read_generic_list_txt(self.get_mods_path())
                if mod_name not in [e[0] for e in entries]:
                    entries.append((mod_name, "1:new"))
                self.save_generic_list_txt(self.get_mods_path(), entries)
                self.root.after(0, lambda: (
                    self.btn_add.config(state="normal", text="➕ Adicionar Mod"),
                    self.update_mods(),
                    messagebox.showinfo("Sucesso", f"Mod '{mod_name}' adicionado com sucesso!")))
            except Exception as e:
                self.root.after(0, lambda e=e: (
                    self.btn_add.config(state="normal", text="➕ Adicionar Mod"),
                    messagebox.showerror("Erro", f"Erro ao adicionar mod: {e}")))

        threading.Thread(target=worker, daemon=True).start()

    def delete_mod(self):
        selection = self.mods_listbox.curselection()
        if not selection:
            messagebox.showwarning("Aviso", "Selecione um mod para deletar.")
            return

        display_name = self.mods_listbox.get(selection[0])
        folder_name = self.mod_folder_map.get(display_name, display_name)
        info = self.mod_info_map.get(display_name)
        path = os.path.join(self.get_mods_path(), folder_name)

        if messagebox.askyesno("Confirmar Exclusão", f"Mover o mod '{folder_name}' para a lixeira do launcher (assets/data/trash)?"):
            try:
                if os.path.exists(path):
                    trash_dir = os.path.join(self.data_dir, "trash")
                    os.makedirs(trash_dir, exist_ok=True)
                    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                    shutil.move(path, os.path.join(trash_dir, f"{folder_name}_{stamp}"))

                if info:
                    clean_name = info[3]
                    base_path = self.get_mods_path()
                    entries = self.read_generic_list_txt(base_path)
                    entries = [e for e in entries if e[0] != clean_name]
                    self.save_generic_list_txt(base_path, entries)

                self.update_mods()
            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao deletar mod: {e}")

    # ==========================
    # PASTA "mods" TEMPORARIA
    # ==========================
    # Ao iniciar um jogo com mod, a pasta "mods" criada dentro da engine
    # fica registrada em assets/data/temp-mods.json junto com o PID do
    # jogo. Normalmente ela e removida quando o jogo fecha; se o launcher
    # fechar antes (ou cair), o registro permite limpar na proxima
    # abertura, sem apagar nada enquanto o jogo ainda estiver aberto.

    def _read_temp_mod_records(self):
        try:
            with open(self.temp_mods_file, "r", encoding="utf-8") as f:
                records = json.load(f)
            if isinstance(records, list):
                return [r for r in records
                        if isinstance(r, dict) and r.get("path")]
        except Exception:
            pass
        return []

    def _write_temp_mod_records(self, records):
        try:
            if records:
                with open(self.temp_mods_file, "w", encoding="utf-8") as f:
                    json.dump(records, f, indent=4, ensure_ascii=False)
            elif os.path.exists(self.temp_mods_file):
                os.remove(self.temp_mods_file)
        except Exception as e:
            print(f"Erro ao salvar registro de mods temporarios: {e}")

    def _register_temp_mod(self, path, pid):
        with self._temp_mods_lock:
            records = [r for r in self._read_temp_mod_records()
                       if os.path.normpath(r["path"]) != os.path.normpath(path)]
            records.append({"path": path, "pid": pid})
            self._write_temp_mod_records(records)

    def _unregister_temp_mod(self, path):
        with self._temp_mods_lock:
            records = [r for r in self._read_temp_mod_records()
                       if os.path.normpath(r["path"]) != os.path.normpath(path)]
            self._write_temp_mod_records(records)

    def _is_safe_temp_mod_path(self, path):
        # So remove o que o launcher criou: a pasta "mods" da engine ou
        # um mod dentro dela. Nunca a pasta de mods do proprio launcher.
        try:
            norm = os.path.normpath(os.path.abspath(path))
            parts = norm.lower().split(os.sep)
            if parts[-1] != "mods" and (len(parts) < 2 or parts[-2] != "mods"):
                return False
            storage = os.path.normpath(os.path.abspath(self.mods_base_path))
            if os.path.commonpath([norm, storage]) == storage:
                return False
            return True
        except Exception:
            return False

    @staticmethod
    def _pid_alive(pid):
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return False
        if pid <= 0:
            return False
        if os.name == "nt":
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                # PROCESS_QUERY_LIMITED_INFORMATION
                handle = kernel32.OpenProcess(0x1000, False, pid)
                if not handle:
                    # 5 = acesso negado: o processo existe
                    return kernel32.GetLastError() == 5
                try:
                    exit_code = ctypes.c_ulong(0)
                    if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                        return exit_code.value == 259  # STILL_ACTIVE
                    return True
                finally:
                    kernel32.CloseHandle(handle)
            except Exception:
                return False
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        except Exception:
            return False

    def _remove_temp_mod_path(self, path):
        if not self._is_safe_temp_mod_path(path):
            return
        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
            elif os.path.exists(path):
                os.remove(path)
        except Exception:
            pass

    def cleanup_orphaned_temp_mods(self):
        # Limpa pastas "mods" temporarias de uma sessao anterior em que
        # o launcher fechou antes do jogo. Se o jogo daquela sessao
        # ainda estiver aberto, espera ele fechar pra remover.
        with self._temp_mods_lock:
            records = self._read_temp_mod_records()
            if not records:
                return
            remaining = []
            for record in records:
                path = record["path"]
                if not os.path.exists(path):
                    continue
                if self._pid_alive(record.get("pid")):
                    remaining.append(record)
                    threading.Thread(
                        target=self._watch_orphaned_temp_mod,
                        args=(path, record.get("pid")), daemon=True).start()
                else:
                    self._remove_temp_mod_path(path)
            self._write_temp_mod_records(remaining)

    def _watch_orphaned_temp_mod(self, path, pid):
        while self._pid_alive(pid):
            time.sleep(2)
        self._remove_temp_mod_path(path)
        self._unregister_temp_mod(path)

    def play_game(self):
        engine_name = self.current_engine.get()
        engine_key = self.engine_keys.get(engine_name, "psych-engine")

        default_eng_path = os.path.join(self.engines_folder_path, engine_key)
        custom_path = self.get_custom_engine_path(engine_name)
        target_dir = custom_path if (custom_path and os.path.exists(custom_path)) else default_eng_path

        if not os.path.exists(target_dir):
            messagebox.showerror("Erro", f"A pasta da engine '{engine_name}' não foi encontrada.")
            return

        # Respeita a versao selecionada no engines-list.txt. Se a engine
        # tiver subpastas de versao (versions/<versao> ou <versao>), usa a
        # da versao escolhida; se nao tiver, a engine instalada na pasta
        # e a versao selecionada.
        selected_version = self.current_version.get()
        if selected_version and selected_version != "Padrão":
            version_names = [selected_version, selected_version.lstrip("vV")]
            candidates = [os.path.join(target_dir, "versions", v) for v in version_names]
            candidates += [os.path.join(target_dir, v) for v in version_names]
            version_dir = next((c for c in candidates if os.path.isdir(c)), None)
            if version_dir:
                target_dir = version_dir
            elif os.path.isdir(os.path.join(target_dir, "versions")):
                messagebox.showerror(
                    "Erro", f"A versão {selected_version} da engine '{engine_name}' não está instalada.")
                return

        # Acha o executavel ANTES de copiar o mod, para nao deixar a pasta
        # "mods" criada na engine se o jogo nem chegar a abrir.
        exes = [f for f in os.listdir(target_dir) if f.lower().endswith(".exe")]
        if not exes:
            messagebox.showerror(
                "Erro Executável",
                f"Nenhum arquivo .exe encontrado na pasta da engine '{engine_name}'.\n"
                f"Coloque os arquivos da engine em:\n{target_dir}")
            return

        # Prefere o executavel com nome parecido com a engine, nao o primeiro da pasta
        hints = {"psych-engine": ["psych"], "vslice": ["funkin"],
                 "codename-engine": ["codename"],
                 "pico-engine": ["pico", "funkin"]}.get(engine_key, [engine_key])
        exe_file = next((f for f in exes
                         if any(h in f.lower() for h in hints)), sorted(exes)[0])
        full_exe_path = os.path.join(target_dir, exe_file)

        # Mod selecionado (se estiver ativado), de qualquer engine
        selection = self.mods_listbox.curselection()
        folder_name = None
        if selection:
            display_name = self.mods_listbox.get(selection[0])
            selected_folder = self.mod_folder_map.get(display_name, display_name)
            if not selected_folder.startswith("_off_"):
                folder_name = selected_folder

        def remove_path(path):
            if path and os.path.exists(path):
                try:
                    shutil.rmtree(path)
                except Exception:
                    pass

        # Cria a pasta "mods" na engine selecionada com o mod dentro.
        # cleanup_path e o que sera removido quando o jogo fechar:
        # - se a pasta "mods" nao existia, remove ela inteira;
        # - se ja existia (com outros mods), remove so o mod copiado;
        # - se o mod ja estava la antes, nao mexe em nada.
        cleanup_path = None
        if folder_name:
            source_mod_dir = os.path.join(self.get_mods_path(), folder_name)
            if not os.path.isdir(source_mod_dir):
                messagebox.showerror("Erro", f"A pasta do mod '{folder_name}' não foi encontrada.")
                return

            engine_mods_dir = os.path.join(target_dir, "mods")
            mods_dir_existed = os.path.exists(engine_mods_dir)
            target_mod_dir = os.path.join(engine_mods_dir, folder_name)

            if not os.path.exists(target_mod_dir):
                try:
                    os.makedirs(engine_mods_dir, exist_ok=True)
                    shutil.copytree(source_mod_dir, target_mod_dir)
                except Exception as e:
                    # Remove a copia parcial (e a pasta "mods", se foi criada agora)
                    remove_path(engine_mods_dir if not mods_dir_existed else target_mod_dir)
                    messagebox.showerror("Erro", f"Erro ao copiar o mod para a engine: {e}")
                    return
                cleanup_path = target_mod_dir if mods_dir_existed else engine_mods_dir

        self.stop_bg_music()

        try:
            if folder_name and engine_name == "V-Slice":
                proc = subprocess.Popen([full_exe_path, "-mod", folder_name], cwd=target_dir)
            else:
                proc = subprocess.Popen(full_exe_path, cwd=target_dir)
        except Exception as e:
            # O jogo nao abriu: remove a pasta "mods" temporaria na hora
            remove_path(cleanup_path)
            messagebox.showerror("Erro", f"Erro ao iniciar o jogo: {e}")
            if self.music_enabled_var.get():
                self.play_bg_music()
            return

        # Registra a pasta temporaria: se o launcher fechar com o jogo
        # aberto, a proxima abertura limpa o que sobrou.
        if cleanup_path:
            self._register_temp_mod(cleanup_path, proc.pid)

        def monitor_and_cleanup(process, path_to_clean):
            process.wait()
            # Jogo fechado: remove a pasta "mods" temporaria da engine
            remove_path(path_to_clean)
            if path_to_clean:
                self._unregister_temp_mod(path_to_clean)
            if self.music_enabled_var.get():
                self.root.after(0, self.play_bg_music)

        threading.Thread(target=monitor_and_cleanup, args=(proc, cleanup_path), daemon=True).start()

    def toggle_theme(self):
        self.update_config("dark_mode", not self._dark_mode)
        messagebox.showinfo("Tema", "Tema salvo! Feche e abra o launcher para aplicar.")

    def check_for_updates(self):
        """Busca a release mais nova no GitHub; falha em silencio se estiver offline."""
        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                headers={"Accept": "application/vnd.github+json", "User-Agent": "FNF-MultiEngine-Launcher"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.load(resp)
            latest = str(data.get("tag_name", "")).lstrip("vV").strip()
            def parse(v):
                return tuple(int(x) for x in v.split(".") if x.isdigit())
            if latest and parse(latest) > parse(CURRENT_VERSION):
                url = data.get("html_url", f"https://github.com/{GITHUB_REPO}/releases")
                self.root.after(0, lambda: self.show_update_banner(latest, url))
        except Exception:
            pass

    def show_update_banner(self, latest, url):
        banner = tk.Label(self.root, text=f"⚠️ Versão {latest} do launcher disponível! Clique para baixar.",
                          bg="#eab308", fg="#000000", font=("Segoe UI", 10, "bold"), cursor="hand2")
        banner.pack(side="bottom", fill="x")
        banner.bind("<Button-1>", lambda e: webbrowser.open(url))

    def download_engine(self):
        engine_name = self.selected_download_engine.get()
        url = self.engine_download_urls.get(engine_name)
        if url:
            webbrowser.open(url)

    def add_local_engine(self):
        engine_name = self.selected_download_engine.get()
        engine_key = self.engine_keys.get(engine_name, "psych-engine")
        src = filedialog.askdirectory(title=f"Selecione a pasta da engine '{engine_name}'")
        
        if src:
            dest_engine = os.path.join(self.engines_folder_path, engine_key)
            try:
                if os.path.exists(dest_engine) and os.listdir(dest_engine):
                    if not messagebox.askyesno("Sobrescrever", f"A engine '{engine_name}' já existe. Substituir?"):
                        return
                if os.path.exists(dest_engine):
                    # Pasta vazia (criada pelo launcher) nao pede confirmacao
                    shutil.rmtree(dest_engine)
                
                shutil.copytree(src, dest_engine)
                messagebox.showinfo("Sucesso", f"Engine '{engine_name}' adicionada com sucesso!")
                self.update_versions()
            except Exception as e:
                messagebox.showerror("Erro", f"Erro ao adicionar engine: {e}")

    def change_language(self):
        self.tab_control.tab(0, text=f" 🎮 {self.tr('tab_manager', 'GERENCIADOR')} ")
        self.tab_control.tab(1, text=f" ⭐ {self.tr('tab_favorites', 'FAVORITOS')} ")
        self.tab_control.tab(2, text=f" ⚙️ {self.tr('tab_engines', 'ENGINES')} ")
        self.tab_control.tab(3, text=f" 🔧 {self.tr('tab_options', 'OPÇÕES')} ")

if __name__ == "__main__":
    root = tk.Tk()
    app = FNFLauncher(root)
    root.mainloop()
