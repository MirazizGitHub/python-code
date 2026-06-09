"""
HTML Batch Editor  v4  —  To'liq qayta ishlangan UI
Aniq uzbekcha yorliqlar, har bir maydon uchun tushuntirish,
streaming worker, jonli konsol.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os, re, threading, queue

try:
    from bs4 import BeautifulSoup
    BS4 = True
except ImportError:
    BS4 = False

# ══════════════════════════════════════════════
#  RANGLAR VA SHRIFT
# ══════════════════════════════════════════════
C = {
    "bg"        : "#111827",
    "panel"     : "#1f2937",
    "card"      : "#1a2332",
    "input"     : "#0d1520",
    "border"    : "#2d3f55",
    "accent"    : "#38bdf8",    # ko'k
    "gold"      : "#fbbf24",
    "gold_dim"  : "#92620a",
    "green"     : "#22c55e",
    "red"       : "#ef4444",
    "orange"    : "#f97316",
    "purple"    : "#a78bfa",
    "teal"      : "#2dd4bf",
    "text"      : "#e2e8f0",
    "text_dim"  : "#64748b",
    "text_mid"  : "#94a3b8",
    "console_bg": "#090e18",
    "footer_bg" : "#0f1a0f",
}

MONO  = ("Consolas", 10)
MONO_S= ("Consolas",  9)
MONO_L= ("Consolas", 12, "bold")
MONO_T= ("Consolas", 13)

EXTENSIONS   = (".html", ".php", ".json")
MAX_LOG_ROWS = 3000
TRIM_TO      = 2000
MAX_PER_TICK = 30
SKIP_BATCH   = 50


# ══════════════════════════════════════════════
#  LOGIKA
# ══════════════════════════════════════════════

def stream_files(folder):
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for fn in sorted(files):
            if fn.lower().endswith(EXTENSIONS):
                yield os.path.join(root, fn)

def op_replace_text(old, new, scope):
    """Body yoki butun fayldagi matnni almashtiradi."""
    def run(content):
        if old not in content:
            return content, False, 0
        cnt = content.count(old)
        if scope == "body" and BS4:
            soup = BeautifulSoup(content, "html.parser")
            body = soup.find("body")
            if not body or old not in str(body):
                return content, False, 0
            new_body = str(body).replace(old, new)
            body.replace_with(BeautifulSoup(new_body,"html.parser").find("body"))
            return str(soup), True, cnt
        return content.replace(old, new), True, cnt
    return run

def op_replace_url(selector, old_prefix, new_prefix, exts_str):
    """
    Berilgan element ichidagi href/src manzillarining boshini almashtiradi.
    selector bo'sh bo'lsa — butun faylda qidiradi.
    """
    end_exts = [e.strip() for e in exts_str.replace(",", " ").split() if e.strip()]

    def run(content):
        if not BS4 or not old_prefix:
            return content, False, 0
        soup  = BeautifulSoup(content, "html.parser")
        count = 0
        # Qaysi elementlar ichida qidiramiz
        if selector.startswith("#"):
            roots = soup.find_all(id=selector[1:]) or [soup]
        elif selector.startswith("."):
            roots = soup.find_all(class_=selector[1:]) or [soup]
        elif selector:
            roots = soup.find_all(selector) or [soup]
        else:
            roots = [soup]

        for root_el in roots:
            for tag in root_el.find_all(True):
                for attr in ("href","src","action","data-src"):
                    val = tag.get(attr,"")
                    if val.startswith(old_prefix):
                        suffix = val[len(old_prefix):]
                        if not end_exts or any(suffix.endswith(e) for e in end_exts):
                            tag[attr] = new_prefix + suffix
                            count += 1
        if count:
            return str(soup), True, count
        return content, False, 0
    return run

def op_change_attr_value(selector, attr_name, old_val, new_val):
    """Elementning atribut qiymatini o'zgartiradi."""
    def run(content):
        if not BS4 or not selector or not attr_name:
            return content, False, 0
        soup = BeautifulSoup(content, "html.parser")
        if selector.startswith("#"):
            elems = soup.find_all(id=selector[1:])
        elif selector.startswith("."):
            elems = soup.find_all(class_=selector[1:])
        else:
            elems = soup.find_all(selector)
        count = 0
        for el in elems:
            val = el.get(attr_name, "")
            if old_val == "" or old_val in val:
                el[attr_name] = val.replace(old_val, new_val) if old_val else new_val
                count += 1
        return (str(soup), True, count) if count else (content, False, 0)
    return run

def op_add_attribute(selector, new_attr_str, occurrence):
    """Elementga yangi atribut qo'shadi."""
    def run(content):
        if not selector or not new_attr_str:
            return content, False, 0
        # CSS selektor → regex pattern
        if selector.startswith("#"):
            pat = rf'(<[^>]+id=["\'][^"\']*{re.escape(selector[1:])}[^"\']*["\'][^>]*)(>)'
        elif selector.startswith("."):
            pat = rf'(<[^>]+class=["\'][^"\']*{re.escape(selector[1:])}[^"\']*["\'][^>]*)(>)'
        else:
            pat = rf'(<{re.escape(selector)}(?:\s[^>]*)?)(>)'

        matches = list(re.finditer(pat, content, re.IGNORECASE))
        if not matches:
            return content, False, 0

        changed = False; count = 0

        def add_a(m):
            nonlocal changed, count
            t, cl = m.group(1), m.group(2)
            if new_attr_str not in t:
                changed = True; count += 1
                return f'{t} {new_attr_str}{cl}'
            return m.group(0)

        if occurrence == "hammasi":
            nc = re.sub(pat, add_a, content, flags=re.IGNORECASE)
        else:
            try: idx = int(occurrence) - 1
            except: idx = 0
            if 0 <= idx < len(matches):
                m = matches[idx]
                if new_attr_str not in m.group(1):
                    nc = content[:m.start()] + f'{m.group(1)} {new_attr_str}{m.group(2)}' + content[m.end():]
                    changed = True; count = 1
                else:
                    nc = content
            else:
                nc = content
        return nc, changed, count
    return run

def op_remove_tag(selector, tag_name):
    """Elementdagi ma'lum tegni o'chiradi."""
    def run(content):
        if not BS4 or not selector:
            return content, False, 0
        soup = BeautifulSoup(content, "html.parser")
        if selector.startswith("#"):
            parents = soup.find_all(id=selector[1:])
        elif selector.startswith("."):
            parents = soup.find_all(class_=selector[1:])
        else:
            parents = soup.find_all(selector)
        count = 0
        for p in parents:
            for t in p.find_all(tag_name or True):
                t.decompose(); count += 1
        return (str(soup), True, count) if count else (content, False, 0)
    return run


# ══════════════════════════════════════════════
#  ASOSIY ILOVA
# ══════════════════════════════════════════════

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("HTML Batch Editor")
        self.configure(bg=C["bg"])
        self.resizable(True, True)
        self.minsize(980, 780)

        self._q        = queue.Queue()
        self._btns     = []
        self._running  = False
        self._log_rows = 0

        self._build()
        self._poll()

    # ──────────────────────────────────────────
    #  UI
    # ──────────────────────────────────────────
    def _build(self):
        root = tk.Frame(self, bg=C["bg"])
        root.pack(fill="both", expand=True, padx=12, pady=10)

        # ── SARLAVHA ──
        hdr = tk.Frame(root, bg=C["bg"])
        hdr.pack(fill="x", pady=(0,10))
        tk.Label(hdr, text="⚙  HTML Batch Editor",
                 bg=C["bg"], fg=C["accent"],
                 font=("Consolas",16,"bold")).pack(side="left")
        tk.Label(hdr,
                 text="HTML · PHP · JSON fayllarini ommaviy tahrirlash vositasi",
                 bg=C["bg"], fg=C["text_dim"], font=MONO_S).pack(side="left", padx=14)

        # ── PAPKA TANLASH ──
        folder_card = self._card(root, "📁  Ishchi papka", C["accent"])
        folder_card.pack(fill="x", pady=(0,6))

        desc = tk.Label(folder_card,
                        text="Sayt joylashgan papkani tanlang — barcha HTML/PHP/JSON fayllar avtomatik topiladi",
                        bg=C["card"], fg=C["text_mid"], font=MONO_S)
        desc.pack(anchor="w", padx=12, pady=(0,6))

        fr = tk.Frame(folder_card, bg=C["card"])
        fr.pack(fill="x", padx=12, pady=(0,10))
        self.folder_var = tk.StringVar()
        fe = tk.Entry(fr, textvariable=self.folder_var,
                      font=MONO_T, bg=C["input"], fg=C["text"],
                      insertbackground=C["text"], relief="flat",
                      highlightthickness=1,
                      highlightbackground=C["border"],
                      highlightcolor=C["accent"])
        fe.pack(side="left", fill="x", expand=True, ipady=6)
        self._btn(fr, "  Tanlash  ", self._browse,
                  C["accent"], "#0c1a28").pack(side="left", padx=(8,0))
        self._btn(fr, " Fayl sanash ", self._count_files,
                  C["border"], C["text"]).pack(side="left", padx=(6,0))

        # ── OPERATSIYALAR ──
        # Scrollable bo'lishi uchun canvas
        canvas_frame = tk.Frame(root, bg=C["bg"])
        canvas_frame.pack(fill="both", expand=True)

        canvas = tk.Canvas(canvas_frame, bg=C["bg"],
                           highlightthickness=0, bd=0)
        vsb = ttk.Scrollbar(canvas_frame, orient="vertical",
                            command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self._ops_frame = tk.Frame(canvas, bg=C["bg"])
        win = canvas.create_window((0,0), window=self._ops_frame,
                                   anchor="nw")

        def on_resize(e):
            canvas.itemconfig(win, width=e.width)
        canvas.bind("<Configure>", on_resize)

        def on_frame_change(e):
            canvas.configure(scrollregion=canvas.bbox("all"))
        self._ops_frame.bind("<Configure>", on_frame_change)

        # Scroll bilan sichqon
        def _scroll(e):
            canvas.yview_scroll(int(-1*(e.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _scroll)

        self._build_ops()

        # ── KONSOL ──
        self._build_console(root)

    def _build_ops(self):
        f = self._ops_frame

        # ① Matn almashtirish
        c = self._card(f, "①  Matn almashtirish", C["green"])
        c.pack(fill="x", pady=4)
        tk.Label(c, text="Fayl ichidagi biror matnni boshqa matn bilan almashtiradi. "
                         "Misol: eski telefon raqam → yangi raqam, yoki eski domen → yangi domen.",
                 bg=C["card"], fg=C["text_mid"], font=MONO_S,
                 wraplength=860, justify="left").pack(anchor="w", padx=12, pady=(0,8))

        r1 = tk.Frame(c, bg=C["card"]); r1.pack(fill="x", padx=12, pady=(0,4))
        self._lbl(r1, "Qidiruv joyi", 16)
        self.rt_scope = tk.StringVar(value="body")
        scope_f = tk.Frame(r1, bg=C["card"]); scope_f.pack(side="left", padx=(0,20))
        for txt, val in [("<body> ichida","body"),("Butun fayl","file")]:
            tk.Radiobutton(scope_f, text=txt, variable=self.rt_scope, value=val,
                           bg=C["card"], fg=C["text"], selectcolor=C["input"],
                           activebackground=C["card"], activeforeground=C["green"],
                           font=MONO, highlightthickness=0).pack(side="left", padx=6)

        r2 = tk.Frame(c, bg=C["card"]); r2.pack(fill="x", padx=12, pady=4)
        self._lbl(r2, "Eski matn", 16)
        self.rt_old = self._inp(r2, "Topilishi kerak bo'lgan matn...", 42)
        self.rt_old.pack(side="left", padx=(0,12))
        self._lbl(r2, "Yangi matn", 14)
        self.rt_new = self._inp(r2, "O'rniga qo'yiladigan matn...", 42)
        self.rt_new.pack(side="left", padx=(0,12))
        self._run_btn(r2, self._run_rt, C["green"])

        # ② URL manzilini almashtirish
        c2 = self._card(f, "②  URL manzilini almashtirish", C["accent"])
        c2.pack(fill="x", pady=4)
        tk.Label(c2,
                 text="Fayllar ichidagi href, src, action, data-src manzillarining boshini almashtiradi. "
                      "Misol: eski server yo'li → yangi server yo'li. "
                      "Selektor bo'sh bo'lsa — butun faylda qidiradi.",
                 bg=C["card"], fg=C["text_mid"], font=MONO_S,
                 wraplength=860, justify="left").pack(anchor="w", padx=12, pady=(0,8))

        row = tk.Frame(c2, bg=C["card"]); row.pack(fill="x", padx=12, pady=(0,10))

        self._lbl(row, "Element\n(ixtiyoriy)", 14)
        self.url_sel = self._inp(row, "nav  yoki  .navbar  yoki  #menu", 22)
        self.url_sel.pack(side="left", padx=(0,12))

        self._lbl(row, "Eski yo'l boshi", 16)
        self.url_old = self._inp(row, "/old/assets/", 24)
        self.url_old.pack(side="left", padx=(0,12))

        self._lbl(row, "Yangi yo'l boshi", 16)
        self.url_new = self._inp(row, "/new/assets/", 24)
        self.url_new.pack(side="left", padx=(0,12))

        self._lbl(row, "Fayl turi\n(ixtiyoriy)", 14)
        self.url_ext = self._inp(row, ".html, .php", 12)
        self.url_ext.pack(side="left", padx=(0,12))

        self._run_btn(row, self._run_url, C["accent"])

        # ③ Atribut qiymatini o'zgartirish
        c3 = self._card(f, "③  Element atribut qiymatini o'zgartirish", C["purple"])
        c3.pack(fill="x", pady=4)
        tk.Label(c3,
                 text="Selektor bo'yicha topilgan elementning biror atribut qiymatini o'zgartiradi. "
                      "Misol: .logo elementining src atributini o'zgartirish.",
                 bg=C["card"], fg=C["text_mid"], font=MONO_S,
                 wraplength=860, justify="left").pack(anchor="w", padx=12, pady=(0,8))

        row3 = tk.Frame(c3, bg=C["card"]); row3.pack(fill="x", padx=12, pady=(0,10))

        self._lbl(row3, "Selektor\ntag / .class / #id", 16)
        self.av_sel  = self._inp(row3, ".banner  yoki  #logo  yoki  img", 22)
        self.av_sel.pack(side="left", padx=(0,12))

        self._lbl(row3, "Atribut nomi", 13)
        self.av_attr = self._inp(row3, "src  yoki  href", 16)
        self.av_attr.pack(side="left", padx=(0,12))

        self._lbl(row3, "Eski qiymat\n(bo'sh=hammasi)", 14)
        self.av_old  = self._inp(row3, "/old/img/logo.png", 22)
        self.av_old.pack(side="left", padx=(0,12))

        self._lbl(row3, "Yangi qiymat", 13)
        self.av_new  = self._inp(row3, "/new/img/logo.png", 22)
        self.av_new.pack(side="left", padx=(0,12))

        self._run_btn(row3, self._run_av, C["purple"])

        # ④ Atribut qo'shish
        c4 = self._card(f, "④  Elementga atribut qo'shish", C["gold"])
        c4.pack(fill="x", pady=4)
        tk.Label(c4,
                 text="Topilgan elementga yangi atribut yoki xususiyat qo'shadi. "
                      "Misol: barcha rasmlarga loading=\"lazy\" qo'shish.",
                 bg=C["card"], fg=C["text_mid"], font=MONO_S,
                 wraplength=860, justify="left").pack(anchor="w", padx=12, pady=(0,8))

        row4 = tk.Frame(c4, bg=C["card"]); row4.pack(fill="x", padx=12, pady=(0,10))

        self._lbl(row4, "Selektor\ntag / .class / #id", 16)
        self.aa_sel  = self._inp(row4, "img  yoki  .card  yoki  #banner", 26)
        self.aa_sel.pack(side="left", padx=(0,12))

        self._lbl(row4, "Qo'shiladigan atribut", 22)
        self.aa_attr = self._inp(row4, 'loading="lazy"  yoki  data-aos="fade"', 34)
        self.aa_attr.pack(side="left", padx=(0,12))

        self._lbl(row4, "Nechta element", 15)
        self.aa_occ  = tk.StringVar(value="hammasi")
        occ_cb = ttk.Combobox(row4, textvariable=self.aa_occ,
                               values=["hammasi","1","2","3","4","5"],
                               width=10, state="readonly", font=MONO)
        occ_cb.pack(side="left", padx=(0,12))
        s = ttk.Style(); s.configure("TCombobox",
            fieldbackground=C["input"], background=C["gold_dim"],
            foreground=C["text"], selectbackground=C["border"],
            bordercolor=C["border"], arrowcolor=C["gold"])

        self._run_btn(row4, self._run_aa, C["gold"])

        # ⑤ Teg o'chirish
        c5 = self._card(f, "⑤  Element ichidagi tegni o'chirish", C["orange"])
        c5.pack(fill="x", pady=4)
        tk.Label(c5,
                 text="Ko'rsatilgan element ichidagi barcha biror tegni o'chiradi. "
                      "Misol: .content ichidagi barcha <script> teglarini o'chirish.",
                 bg=C["card"], fg=C["text_mid"], font=MONO_S,
                 wraplength=860, justify="left").pack(anchor="w", padx=12, pady=(0,8))

        row5 = tk.Frame(c5, bg=C["card"]); row5.pack(fill="x", padx=12, pady=(0,10))

        self._lbl(row5, "Selektor\ntag / .class / #id", 16)
        self.rm_sel  = self._inp(row5, ".content  yoki  body  yoki  #main", 28)
        self.rm_sel.pack(side="left", padx=(0,12))

        self._lbl(row5, "O'chiriladigan teg", 18)
        self.rm_tag  = self._inp(row5, "script  yoki  iframe  yoki  style", 28)
        self.rm_tag.pack(side="left", padx=(0,12))

        self._run_btn(row5, self._run_rm, C["orange"])

    def _build_console(self, parent):
        # Tugmalar qatori
        ctrl = tk.Frame(parent, bg=C["bg"])
        ctrl.pack(fill="x", pady=(8,4))
        tk.Label(ctrl, text="Konsol — jarayon hisoboti:",
                 bg=C["bg"], fg=C["text"], font=MONO).pack(side="left")
        self._btn(ctrl, " ⛔ To'xtatish ", self._stop,
                  "#7f1d1d", C["red"]).pack(side="right", padx=(6,0))
        self._btn(ctrl, " 🗑 Tozalash ", self._clear,
                  C["panel"], C["text_mid"]).pack(side="right")

        # Progress bar
        self.prog_var = tk.DoubleVar()
        s = ttk.Style()
        s.configure("P.Horizontal.TProgressbar",
                    troughcolor=C["input"], background=C["green"],
                    bordercolor=C["bg"], lightcolor=C["green"],
                    darkcolor=C["green"])
        ttk.Progressbar(parent, variable=self.prog_var, maximum=100,
                        mode="determinate",
                        style="P.Horizontal.TProgressbar",
                        length=400).pack(fill="x", pady=(0,4))

        # Konsol
        cf = tk.Frame(parent, bg=C["console_bg"],
                      highlightbackground=C["border"], highlightthickness=1)
        cf.pack(fill="both", expand=True)

        self.console = tk.Text(
            cf, bg=C["console_bg"], fg=C["text"],
            font=("Consolas", 10), insertbackground=C["text"],
            wrap="none", state="disabled", relief="flat",
            selectbackground=C["border"], height=12)

        vsb = ttk.Scrollbar(cf, orient="vertical",  command=self.console.yview)
        hsb = ttk.Scrollbar(cf, orient="horizontal", command=self.console.xview)
        self.console.configure(yscrollcommand=vsb.set,
                               xscrollcommand=hsb.set)
        vsb.pack(side="right",  fill="y")
        hsb.pack(side="bottom", fill="x")
        self.console.pack(fill="both", expand=True, padx=4, pady=4)

        self.console.tag_configure("ok",    foreground=C["green"])
        self.console.tag_configure("fail",  foreground=C["red"])
        self.console.tag_configure("info",  foreground=C["accent"])
        self.console.tag_configure("warn",  foreground=C["orange"])
        self.console.tag_configure("skip",  foreground=C["text_dim"])
        self.console.tag_configure("title", foreground=C["teal"])

        # Footer statistika
        self.stat_var = tk.StringVar(value="Tayyor.  Papkani tanlang va operatsiya boshlang.")
        foot = tk.Frame(parent, bg=C["footer_bg"])
        foot.pack(fill="x", pady=(4,0))
        self.stat_lbl = tk.Label(foot, textvariable=self.stat_var,
                                  bg=C["footer_bg"], fg=C["green"],
                                  font=("Consolas",11,"bold"), anchor="w")
        self.stat_lbl.pack(fill="x", padx=10, pady=5)

    # ──────────────────────────────────────────
    #  Widget yordamchilari
    # ──────────────────────────────────────────
    def _card(self, parent, title, accent):
        outer = tk.Frame(parent, bg=accent)
        outer.pack_configure()
        tk.Frame(outer, bg=accent, height=2).pack(fill="x")  # top accent line

        inner = tk.Frame(outer, bg=C["card"])
        inner.pack(fill="both", padx=0, pady=(0,0))

        hdr = tk.Frame(inner, bg=C["panel"])
        hdr.pack(fill="x")
        tk.Label(hdr, text=title, bg=C["panel"], fg=accent,
                 font=("Consolas",11,"bold"),
                 padx=12, pady=6).pack(side="left")

        body = tk.Frame(inner, bg=C["card"])
        body.pack(fill="both", padx=0, pady=8)
        return body

    def _lbl(self, parent, text, width=14):
        tk.Label(parent, text=text, bg=C["card"],
                 fg=C["text_mid"], font=MONO_S,
                 width=width, anchor="e",
                 justify="right").pack(side="left", padx=(0,4))

    def _inp(self, parent, placeholder, width=24):
        e = tk.Entry(parent, font=MONO, width=width,
                     bg=C["input"], fg=C["text_dim"],
                     insertbackground=C["text"],
                     relief="flat", highlightthickness=1,
                     highlightbackground=C["border"],
                     highlightcolor=C["accent"])
        e.insert(0, placeholder)
        e.bind("<FocusIn>",  lambda ev, p=placeholder:
               (e.delete(0,"end"), e.configure(fg=C["text"]))
               if e.get()==p else None)
        e.bind("<FocusOut>", lambda ev, p=placeholder:
               (e.insert(0,p), e.configure(fg=C["text_dim"]))
               if not e.get().strip() else None)
        return e

    def _btn(self, parent, text, cmd, bg, fg):
        return tk.Button(parent, text=text, command=cmd,
                         bg=bg, fg=fg, activebackground=fg,
                         activeforeground=bg, font=MONO,
                         relief="flat", bd=0, padx=10, pady=4,
                         cursor="hand2")

    def _run_btn(self, parent, cmd, accent):
        b = tk.Button(parent, text="  ▶  Boshlash  ",
                      command=cmd,
                      bg=accent, fg="#000000",
                      activebackground=C["text"],
                      activeforeground="#000000",
                      font=("Consolas",10,"bold"),
                      relief="flat", bd=0, padx=12, pady=5,
                      cursor="hand2")
        b.pack(side="left")
        self._btns.append((b, accent))
        return b

    # ──────────────────────────────────────────
    #  Queue polling
    # ──────────────────────────────────────────
    def _poll(self):
        processed = 0
        scroll    = False
        self.console.configure(state="normal")
        try:
            while processed < MAX_PER_TICK:
                msg = self._q.get_nowait()
                processed += 1
                if msg is None:
                    self.console.configure(state="disabled")
                    if scroll: self.console.see("end")
                    self._set_btns(True)
                    self._running = False
                    self.after(100, self._poll)
                    return
                k = msg[0] if isinstance(msg, tuple) else None
                if k == "STAT":
                    self.stat_var.set(msg[1])
                    self.stat_lbl.configure(fg=msg[2])
                elif k == "PROG":
                    self.prog_var.set(msg[1])
                else:
                    self._push(msg[0], msg[1])
                    scroll = True
        except queue.Empty:
            pass
        self.console.configure(state="disabled")
        if scroll: self.console.see("end")
        self.after(30, self._poll)

    def _push(self, text, tag):
        self.console.insert("end", text+"\n", tag)
        self._log_rows += 1
        if self._log_rows > MAX_LOG_ROWS:
            trim = MAX_LOG_ROWS - TRIM_TO
            self.console.delete("1.0", f"{trim}.0")
            self._log_rows = TRIM_TO

    def _wlog(self, text, tag="info"):
        self.console.configure(state="normal")
        self._push(text, tag)
        self.console.see("end")
        self.console.configure(state="disabled")

    def _clear(self):
        self.console.configure(state="normal")
        self.console.delete("1.0","end")
        self.console.configure(state="disabled")
        self._log_rows = 0
        self.stat_var.set("Konsol tozalandi.")
        self.prog_var.set(0)

    def _stop(self):
        if self._running:
            self._running = False

    def _set_btns(self, enabled):
        for b, accent in self._btns:
            if enabled:
                b.configure(state="normal", bg=accent)
            else:
                b.configure(state="disabled", bg=C["text_dim"])

    # ──────────────────────────────────────────
    #  Papka
    # ──────────────────────────────────────────
    def _browse(self):
        d = filedialog.askdirectory(title="Sayt papkasini tanlang")
        if d:
            self.folder_var.set(d)
            self._wlog(f"📂  {d}", "info")

    def _count_files(self):
        d = self.folder_var.get().strip()
        if not d or not os.path.isdir(d):
            messagebox.showwarning("Xatolik", "Avval papkani tanlang!"); return
        threading.Thread(target=lambda:
            self._q.put((f"   📄  {sum(1 for _ in stream_files(d))} ta fayl topildi",
                         "info")), daemon=True).start()

    def _get_folder(self):
        d = self.folder_var.get().strip()
        if not d or not os.path.isdir(d):
            messagebox.showerror("Xatolik", "Papka topilmadi yoki tanlanmagan!")
            return None
        return d

    def _val(self, widget, placeholder):
        v = widget.get().strip()
        return "" if v == placeholder else v

    # ──────────────────────────────────────────
    #  Worker
    # ──────────────────────────────────────────
    def _launch(self, op_fn, title):
        if self._running:
            messagebox.showinfo("Jarayon davom etmoqda",
                                "Avval joriy operatsiyani to'xtating."); return
        folder = self._get_folder()
        if not folder: return
        self._running = True
        self._set_btns(False)
        self.prog_var.set(0)
        threading.Thread(target=self._worker,
                         args=(folder, op_fn, title),
                         daemon=True).start()

    def _worker(self, folder, op_fn, title):
        q = self._q
        ok = skip = fail = total = skip_buf = 0

        q.put((f"", "info"))
        q.put((f"{'═'*64}", "title"))
        q.put((f"  ▶  {title}", "title"))
        q.put((f"{'═'*64}", "title"))

        for fp in stream_files(folder):
            if not self._running:
                if skip_buf:
                    q.put((f"   ⬜  +{skip_buf} ta o'zgarishsiz", "skip"))
                q.put(("⛔  Foydalanuvchi to'xtatdi.", "warn"))
                break
            total += 1
            rel = os.path.relpath(fp, folder)
            if total % 20 == 0:
                q.put(("STAT", f"  ⏳  [{total}]  {rel[:72]}", C["text_dim"]))
            try:
                content = open(fp, "r", encoding="utf-8", errors="ignore").read()
                nc, changed, count = op_fn(content)
                if changed:
                    if skip_buf:
                        q.put((f"   ⬜  +{skip_buf} ta o'zgarishsiz", "skip"))
                        skip_buf = 0
                    open(fp, "w", encoding="utf-8").write(nc)
                    kb = os.path.getsize(fp) // 1024
                    q.put((f"✅  {rel}  ·  {count} ta o'zgartirish  ·  {kb} KB", "ok"))
                    ok += 1
                else:
                    skip_buf += 1; skip += 1
                    if skip_buf >= SKIP_BATCH:
                        q.put((f"   ⬜  +{skip_buf} ta o'zgarishsiz", "skip"))
                        skip_buf = 0
            except MemoryError:
                q.put((f"⚠  {rel}  [fayl juda katta]", "warn")); skip += 1
            except Exception as e:
                q.put((f"❌  {rel}  →  {e}", "fail")); fail += 1

        if skip_buf:
            q.put((f"   ⬜  +{skip_buf} ta o'zgarishsiz", "skip"))

        q.put((f"{'─'*64}", "title"))
        stat = (f"✔  {ok} ta o'zgartirildi  ·  "
                f"{skip} ta o'zgarishsiz  ·  "
                f"{fail} ta xatolik  ·  "
                f"Jami {total} ta fayl")
        q.put((stat, "ok" if fail==0 else "warn"))
        q.put(("STAT", stat, C["green"] if fail==0 else C["orange"]))
        q.put(("PROG", 100))
        q.put(None)

    # ──────────────────────────────────────────
    #  Har bir operatsiya uchun run funksiya
    # ──────────────────────────────────────────
    def _run_rt(self):
        old = self._val(self.rt_old, "Topilishi kerak bo'lgan matn...")
        new = self._val(self.rt_new, "O'rniga qo'yiladigan matn...")
        if not old:
            messagebox.showwarning("Xatolik","'Eski matn' maydonini to'ldiring!"); return
        self._launch(op_replace_text(old, new, self.rt_scope.get()),
                     f"Matn almashtirish:  «{old[:40]}»")

    def _run_url(self):
        sel  = self._val(self.url_sel, "nav  yoki  .navbar  yoki  #menu")
        old  = self._val(self.url_old, "/old/assets/")
        new  = self._val(self.url_new, "/new/assets/")
        ext  = self._val(self.url_ext, ".html, .php")
        if not old:
            messagebox.showwarning("Xatolik","'Eski yo'l' maydonini to'ldiring!"); return
        self._launch(op_replace_url(sel, old, new, ext),
                     f"URL almashtirish:  {old} → {new}")

    def _run_av(self):
        sel  = self._val(self.av_sel,  ".banner  yoki  #logo  yoki  img")
        attr = self._val(self.av_attr, "src  yoki  href")
        old  = self._val(self.av_old,  "/old/img/logo.png")
        new  = self._val(self.av_new,  "/new/img/logo.png")
        if not sel or not attr:
            messagebox.showwarning("Xatolik","Selektor va atribut nomini kiriting!"); return
        self._launch(op_change_attr_value(sel, attr, old, new),
                     f"Atribut qiymati:  {sel} [{attr}]  {old} → {new}")

    def _run_aa(self):
        sel  = self._val(self.aa_sel,  "img  yoki  .card  yoki  #banner")
        attr = self._val(self.aa_attr, 'loading="lazy"  yoki  data-aos="fade"')
        occ  = self.aa_occ.get()
        if not sel or not attr:
            messagebox.showwarning("Xatolik","Selektor va atributni kiriting!"); return
        self._launch(op_add_attribute(sel, attr, occ),
                     f"Atribut qo'shish:  {sel}  +  {attr}")

    def _run_rm(self):
        sel = self._val(self.rm_sel, ".content  yoki  body  yoki  #main")
        tag = self._val(self.rm_tag, "script  yoki  iframe  yoki  style")
        if not sel or not tag:
            messagebox.showwarning("Xatolik","Selektor va teg nomini kiriting!"); return
        self._launch(op_remove_tag(sel, tag),
                     f"Teg o'chirish:  {sel}  ichidagi  <{tag}>")


# ══════════════════════════════════════════════
if __name__ == "__main__":
    app = App()
    app.mainloop()
