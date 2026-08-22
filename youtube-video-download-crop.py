"""
YouTube Video Yuklovchi Pro (8K / 4K / 2K / Full HD)
- Videoda mavjud bo'lgan BARCHA tiniqliklar (8K, 4K, 2K, 1080p, 720p) eng yuqori bitrate bilan
- Node.js JS Runtime (EJS Solver) integratsiyasi
- download_range_func orqali to'g'ridan-to'g'ri kesib yuklash
- Haqiqiy vaqtli progress (foiz, tezlik, hajm, ETA)
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import threading
import os
import re
import json
import yt_dlp
from yt_dlp.utils import download_range_func

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


class YTLogger:
    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


class YouTubeDownloader:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Video Yuklovchi Pro (8K / 4K / Full HD)")
        self.root.geometry("640x640")
        self.root.resizable(False, False)

        self.downloading = False
        self.video_info = None
        self.format_map = {}  # {display_label: format_string}
        self.cookie_file_path = self._load_saved_cookie_path()

        self._build_ui()

    def _load_saved_cookie_path(self):
        try:
            if os.path.exists(CONFIG_FILE):
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    path = data.get("cookie_file")
                    if path and os.path.exists(path):
                        return path
        except Exception:
            pass
        return None

    def _save_cookie_path(self, path):
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump({"cookie_file": path}, f)
        except Exception:
            pass

    def _build_ui(self):
        # ---- URL ----
        tk.Label(self.root, text="Video URL:", font=("Arial", 11, "bold")).pack(anchor="w", padx=20, pady=(12, 3))
        url_frame = tk.Frame(self.root)
        url_frame.pack(padx=20, fill="x")
        self.url_entry = tk.Entry(url_frame, font=("Arial", 10))
        self.url_entry.pack(side="left", fill="x", expand=True)
        self.btn_check = tk.Button(url_frame, text="🔍 Tekshirish", font=("Arial", 10, "bold"),
                                   bg="#FF9800", fg="white", padx=12, command=self._on_check)
        self.btn_check.pack(side="right", padx=(8, 0))

        self.info_var = tk.StringVar(value="")
        tk.Label(self.root, textvariable=self.info_var, font=("Arial", 9),
                 fg="#222", wraplength=600, justify="left").pack(anchor="w", padx=20, pady=(6, 0))

        # ---- Sifat ----
        cfg_frame = tk.Frame(self.root)
        cfg_frame.pack(pady=6)
        tk.Label(cfg_frame, text="Tiniqlik darajasi:", font=("Arial", 10, "bold")).grid(row=0, column=0, padx=(0, 5), sticky="e")
        self.quality_var = tk.StringVar(value="-- Avval URL tekshiring --")
        self.quality_combo = ttk.Combobox(cfg_frame, textvariable=self.quality_var,
                                          state="readonly", width=48, font=("Arial", 9))
        self.quality_combo.grid(row=0, column=1, padx=5)

        # ---- Kesish vaqtlari ----
        time_frame = tk.LabelFrame(self.root, text="  Kesish vaqtlari  ", font=("Arial", 10))
        time_frame.pack(padx=20, pady=6, fill="x")
        inner = tk.Frame(time_frame)
        inner.pack(pady=6)
        tk.Label(inner, text="Boshlanish (HH:MM:SS):", font=("Arial", 10)).grid(row=0, column=0, padx=8, sticky="e")
        self.start_entry = tk.Entry(inner, width=11, font=("Arial", 11))
        self.start_entry.grid(row=0, column=1)
        self.start_entry.insert(0, "00:00:00")
        tk.Label(inner, text="Tugash (HH:MM:SS):", font=("Arial", 10)).grid(row=0, column=2, padx=(16, 8), sticky="e")
        self.end_entry = tk.Entry(inner, width=11, font=("Arial", 11))
        self.end_entry.grid(row=0, column=3)
        self.end_entry.insert(0, "00:00:00")

        # ---- Saqlash papkasi ----
        folder_frame = tk.Frame(self.root)
        folder_frame.pack(pady=4)
        tk.Label(folder_frame, text="Saqlash joyi:", font=("Arial", 10)).pack(side="left", padx=(20, 5))
        self.folder_var = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Desktop"))
        tk.Label(folder_frame, textvariable=self.folder_var, width=44, anchor="w",
                 relief="sunken", padx=4, font=("Arial", 9)).pack(side="left")
        tk.Button(folder_frame, text="📁 Papka", command=self._choose_folder).pack(side="left", padx=5)

        # ---- Cookie Fayl (ixtiyoriy) ----
        cookie_frame = tk.LabelFrame(self.root, text="  YouTube Cookie (ixtiyoriy)  ", font=("Arial", 9))
        cookie_frame.pack(padx=20, pady=6, fill="x")
        c_inner = tk.Frame(cookie_frame)
        c_inner.pack(pady=6, padx=10, fill="x")

        cookie_display = f"✅ Faol: {os.path.basename(self.cookie_file_path)}" if self.cookie_file_path else "O'chirilgan (Avtomatik Node.js solver ishlaydi)"
        self.cookie_var = tk.StringVar(value=cookie_display)
        self.cookie_label = tk.Label(c_inner, textvariable=self.cookie_var, width=44, anchor="w",
                                     relief="groove", padx=6, font=("Arial", 9),
                                     fg="#2e7d32" if self.cookie_file_path else "#666")
        self.cookie_label.pack(side="left", fill="x", expand=True)

        tk.Button(c_inner, text="🍪 cookies.txt", font=("Arial", 9, "bold"),
                  bg="#00897B", fg="white", command=self._choose_cookie_file).pack(side="left", padx=6)
        tk.Button(c_inner, text="❌", font=("Arial", 9), command=self._clear_cookie_file).pack(side="left")

        # ---- Tugmalar ----
        btn_frame = tk.Frame(self.root)
        btn_frame.pack(pady=10)
        self.btn_full = tk.Button(btn_frame, text="📥  To'liq yuklash", font=("Arial", 11, "bold"),
                                  width=20, height=2, bg="#4CAF50", fg="white",
                                  command=self._download_full)
        self.btn_full.grid(row=0, column=0, padx=8)
        self.btn_cut = tk.Button(btn_frame, text="✂️  Kesib yuklash", font=("Arial", 11, "bold"),
                                 width=20, height=2, bg="#2196F3", fg="white",
                                 command=self._download_cut)
        self.btn_cut.grid(row=0, column=1, padx=8)

        # ---- Progress ----
        self.progress = ttk.Progressbar(self.root, length=580, mode="determinate", maximum=100)
        self.progress.pack(pady=(6, 2))

        self.percent_var = tk.StringVar(value="")
        tk.Label(self.root, textvariable=self.percent_var, font=("Arial", 12, "bold"), fg="#2196F3").pack()

        self.speed_var = tk.StringVar(value="")
        tk.Label(self.root, textvariable=self.speed_var, font=("Arial", 10), fg="#777").pack()

        self.status_var = tk.StringVar(value='URL kiriting va "Tekshirish" bosing.')
        tk.Label(self.root, textvariable=self.status_var, font=("Arial", 10), fg="#555", wraplength=600).pack(pady=2)

    # ======================== Helpers ========================

    def _choose_folder(self):
        p = filedialog.askdirectory()
        if p:
            self.folder_var.set(p)

    def _choose_cookie_file(self):
        f = filedialog.askopenfilename(
            title="cookies.txt faylini tanlang",
            filetypes=[("Text fayllar", "*.txt"), ("Barcha fayllar", "*.*")]
        )
        if f:
            self.cookie_file_path = f
            self._save_cookie_path(f)
            self.cookie_var.set(f"✅ Faol: {os.path.basename(f)}")
            self.cookie_label.config(fg="#2e7d32")
            messagebox.showinfo("Saqlandi", f"Cookie fayl saqlandi:\n{f}")

    def _clear_cookie_file(self):
        self.cookie_file_path = None
        self._save_cookie_path("")
        self.cookie_var.set("O'chirilgan (Avtomatik Node.js solver ishlaydi)")
        self.cookie_label.config(fg="#666")

    @staticmethod
    def _time_to_seconds(t):
        parts = [float(p) for p in t.strip().split(":")]
        if len(parts) == 3: return parts[0] * 3600 + parts[1] * 60 + parts[2]
        if len(parts) == 2: return parts[0] * 60 + parts[1]
        return parts[0] if parts else 0

    @staticmethod
    def _fmt_dur(sec):
        sec = int(sec)
        h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

    def _set_buttons(self, state):
        self.btn_full.config(state=state)
        self.btn_cut.config(state=state)
        self.btn_check.config(state=state)

    def _get_base_opts(self, use_cookie=True):
        opts = {
            "quiet": True,
            "no_warnings": True,
            "logger": YTLogger(),
            "js_runtimes": {"node": {}},
            "remote_components": ["ejs:github"],
        }
        if use_cookie and self.cookie_file_path and os.path.exists(self.cookie_file_path):
            opts["cookiefile"] = self.cookie_file_path
        return opts

    # ======================== Tekshirish ========================

    def _on_check(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Xato", "URL kiriting!")
            return
        self._set_buttons("disabled")
        self.progress.config(mode="indeterminate")
        self.progress.start(15)
        self.status_var.set("Video ma'lumotlari va barcha tiniqlik darajalari olinmoqda...")
        self.info_var.set("")
        self.percent_var.set("")
        self.speed_var.set("")
        threading.Thread(target=self._fetch_info, args=(url,), daemon=True).start()

    def _fetch_info(self, url):
        try:
            info = None
            last_err = None

            # 1-urinish: agar cookie bo'lsa cookie bilan
            if self.cookie_file_path and os.path.exists(self.cookie_file_path):
                try:
                    with yt_dlp.YoutubeDL(self._get_base_opts(use_cookie=True)) as ydl:
                        info = ydl.extract_info(url, download=False)
                except Exception as e:
                    last_err = e

            # 2-urinish: cookiesiz (Node.js EJS solver orqali)
            if info is None:
                try:
                    with yt_dlp.YoutubeDL(self._get_base_opts(use_cookie=False)) as ydl:
                        info = ydl.extract_info(url, download=False)
                except Exception as e:
                    last_err = e

            if info is None:
                raise last_err

            self.video_info = info
            title = info.get("title", "Nomaʼlum")
            duration = info.get("duration", 0)

            # Barcha mavjud formatlarni height bo'yicha guruhlash
            formats = info.get("formats", [])
            by_height = {}
            for f in formats:
                h = f.get("height")
                vc = f.get("vcodec", "")
                if h and vc and vc != "none":
                    if h not in by_height:
                        by_height[h] = []
                    by_height[h].append(f)

            self.format_map = {}
            options = []

            for h in sorted(by_height.keys(), reverse=True):
                if h < 144: continue
                stream_list = by_height[h]
                
                # Eng yuqori bitrate yoki VP9/AV1 formatini tanlash
                best_stream = max(stream_list, key=lambda x: (
                    x.get("tbr") or 0,
                    1 if ("av01" in str(x.get("vcodec")) or "vp9" in str(x.get("vcodec"))) else 0
                ))
                
                fid = best_stream.get("format_id")
                tbr = best_stream.get("tbr")
                tbr_str = f" (~{tbr/1000:.1f} Mbps)" if tbr and tbr >= 1000 else (f" ({tbr:.0f} kbps)" if tbr else "")
                fps = best_stream.get("fps")
                fps_str = f" {fps:.0f}fps" if fps and fps > 30 else ""

                if h >= 4320:
                    badge = "8K Ultra HD"
                elif h >= 2160:
                    badge = "4K Ultra HD"
                elif h >= 1440:
                    badge = "2K Quad HD"
                elif h >= 1080:
                    badge = "Full HD"
                elif h >= 720:
                    badge = "HD"
                else:
                    badge = "SD"

                label = f"🎬 {h}p{fps_str} ({badge}){tbr_str}"
                options.append(label)
                
                # Aniq format_id + eng yaxshi audio
                self.format_map[label] = {
                    "format": f"{fid}+bestaudio/bestvideo[height<={h}]+bestaudio/best",
                    "is_audio": False
                }

            # Audio
            has_audio = any(f.get("acodec", "none") != "none" for f in formats)
            if has_audio:
                audio_label = "🎵 Faqat audio (MP3 320 kbps — Studio Sifat)"
                options.append(audio_label)
                self.format_map[audio_label] = {
                    "format": "bestaudio/best",
                    "is_audio": True
                }

            def update():
                self.quality_combo["values"] = options
                if options:
                    self.quality_combo.current(0)
                self.info_var.set(f"📹 {title}\n⏱ Davomiyligi: {self._fmt_dur(duration) if duration else '?'}")
                if duration:
                    hh, mm, ss = int(duration // 3600), int((duration % 3600) // 60), int(duration % 60)
                    self.end_entry.delete(0, tk.END)
                    self.end_entry.insert(0, f"{hh:02d}:{mm:02d}:{ss:02d}")
                self._set_buttons("normal")
                self.progress.stop()
                self.progress.config(mode="determinate")
                self.progress["value"] = 0
                self.status_var.set(f"✅ Tayyor! Videoda mavjud {len(options)} ta tiniqlik darajasi topildi.")

            self.root.after(0, update)

        except Exception as e:
            err_msg = str(e)
            if "The page needs to be reloaded" in err_msg:
                err_msg = "Cookie eskirgan. Iltimos '❌' tugmasini bosing va qayta tekshiring."
            self.root.after(0, self.status_var.set, f"❌ {err_msg}")
            self.root.after(0, self._set_buttons, "normal")
            self.root.after(0, self.progress.stop)

    # ======================== Format tanlash ========================

    def _get_selected_format_info(self):
        sel = self.quality_var.get()
        if sel in self.format_map:
            return self.format_map[sel]["format"], self.format_map[sel]["is_audio"]
        
        is_audio = "audio" in sel.lower()
        if is_audio:
            return "bestaudio/best", True
        m = re.search(r"(\d+)p", sel)
        if m:
            h = m.group(1)
            return f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best", False
        return "bestvideo+bestaudio/best", False

    # ======================== Progress ========================

    def _progress_hook(self, d):
        status = d.get("status", "")
        if status == "downloading":
            pct_str = d.get("_percent_str", "0%").strip()
            try:
                pct = float(pct_str.replace("%", ""))
            except ValueError:
                pct = 0
            self.root.after(0, self._update_pct, pct)

            speed = d.get("_speed_str", "").strip()
            eta = d.get("_eta_str", "").strip()
            total = d.get("_total_bytes_str", "").strip() or d.get("_total_bytes_estimate_str", "").strip()

            parts = []
            if total: parts.append(f"Hajm: {total}")
            if speed: parts.append(f"Tezlik: {speed}")
            if eta: parts.append(f"Qoldi: {eta}")
            self.root.after(0, self.speed_var.set, "  |  ".join(parts))

        elif status == "finished":
            self.root.after(0, self._update_pct, 100)
            self.root.after(0, self.speed_var.set, "Maksimal sifatda birlashtirilmoqda...")

    def _update_pct(self, pct):
        self.progress["value"] = min(pct, 100)
        self.percent_var.set(f"{pct:.1f}%" if pct < 100 else "100% ✅")

    # ======================== Yuklash ========================

    def _build_opts(self, fmt, is_audio, section=None, use_cookie=True):
        folder = self.folder_var.get()
        base = self._get_base_opts(use_cookie=use_cookie)

        opts = {
            **base,
            "format": fmt,
            "outtmpl": {"default": os.path.join(folder, "%(title)s.%(ext)s")},
            "progress_hooks": [self._progress_hook],
        }

        # Kesish
        if section:
            start_sec, end_sec = section
            opts["download_ranges"] = download_range_func(None, [(start_sec, end_sec)])
            opts["force_keyframes_at_cuts"] = False

        if is_audio:
            opts["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "320",
            }]
        else:
            opts["merge_output_format"] = "mp4"

        return opts

    def _do_download(self, url, fmt, is_audio, section, success_msg):
        try:
            self.root.after(0, self.status_var.set, "Yuqori tiniqlikda yuklanmoqda...")
            downloaded = False
            last_err = None

            # 1-urinish
            opts = self._build_opts(fmt, is_audio, section=section, use_cookie=True)
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
                downloaded = True
            except Exception as e:
                last_err = e

            # 2-urinish: agar cookie bilan xato bersa cookiesiz
            if not downloaded and self.cookie_file_path:
                self.root.after(0, self.status_var.set, "Qayta urinilmoqda...")
                opts2 = self._build_opts(fmt, is_audio, section=section, use_cookie=False)
                try:
                    with yt_dlp.YoutubeDL(opts2) as ydl:
                        ydl.download([url])
                    downloaded = True
                except Exception as e:
                    last_err = e

            if not downloaded:
                raise last_err

            self.root.after(0, self._update_pct, 100)
            self.root.after(0, self.speed_var.set, "")
            self.root.after(0, self.status_var.set, f"✅ {success_msg}")
            self.root.after(0, lambda: messagebox.showinfo("Tayyor ✅", success_msg))

        except Exception as e:
            self.root.after(0, self.status_var.set, f"❌ {e}")
            self.root.after(0, self.speed_var.set, "")
        finally:
            self.root.after(0, self._set_buttons, "normal")
            self.downloading = False

    def _download_full(self):
        url = self.url_entry.get().strip()
        if not url or self.downloading:
            return
        self.downloading = True
        self._set_buttons("disabled")
        self.progress["value"] = 0
        self.percent_var.set("0%")
        self.speed_var.set("Ulanmoqda...")

        fmt, is_audio = self._get_selected_format_info()
        threading.Thread(target=self._do_download,
                         args=(url, fmt, is_audio, None, "Video maksimal tiniqlikda yuklandi!"),
                         daemon=True).start()

    def _download_cut(self):
        url = self.url_entry.get().strip()
        if not url or self.downloading:
            return
        start_str = self.start_entry.get().strip()
        end_str = self.end_entry.get().strip()
        try:
            s = self._time_to_seconds(start_str)
            e = self._time_to_seconds(end_str)
        except (ValueError, IndexError):
            messagebox.showwarning("Xato", "Vaqt formatini tekshiring! HH:MM:SS")
            return
        if e <= s:
            messagebox.showwarning("Xato", "Tugash vaqti boshlanishdan katta bo'lishi kerak!")
            return

        self.downloading = True
        self._set_buttons("disabled")
        self.progress["value"] = 0
        self.percent_var.set("0%")
        self.speed_var.set(f"Ulanmoqda... ({self._fmt_dur(e - s)} kesiladi)")
        self.status_var.set(f"Faqat {start_str} → {end_str} yuklanmoqda...")

        fmt, is_audio = self._get_selected_format_info()
        threading.Thread(
            target=self._do_download,
            args=(url, fmt, is_audio, (s, e), f"Kesilgan video ({start_str} → {end_str}) maksimal tiniqlikda yuklandi!"),
            daemon=True,
        ).start()


if __name__ == "__main__":
    root = tk.Tk()
    app = YouTubeDownloader(root)
    root.mainloop()
