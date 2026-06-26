"""
SCANNER-SITE - Sayt Sahifa Skanerlovchi
Internet tezligiga qarab parallel (tez) skanerlaydi.
Ishlatish: python scanner_site.py
"""
# ── Standart kutubxonalar (o'rnatish shart emas) ─────────────
import math, queue, random, threading, time
import urllib.parse, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from typing import Optional
import tkinter as tk
from tkinter import messagebox, ttk
# ── requests (bo'lsa yaxshiroq, bo'lmasa ham ishlaydi) ───────
try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
# ══════════════════════════════════════════════════
#  RANGLAR
# ══════════════════════════════════════════════════
BG      = "#0d1117"
PANEL   = "#161b22"
BLUE    = "#58a6ff"
GREEN   = "#3fb950"
RED     = "#f78166"
YELLOW  = "#d29922"
TEXT    = "#e6edf3"
DIM     = "#8b949e"
BORDER  = "#30363d"
# ══════════════════════════════════════════════════
#  1) HTML dan havolalarni ajratuvchi
# ══════════════════════════════════════════════════
class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []
    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for k, v in attrs:
                if k == "href" and v:
                    self.found.append(v)
def get_links(html: str, base: str) -> list[str]:
    p = _LinkParser()
    try: p.feed(html)
    except: pass
    base_parsed = urllib.parse.urlparse(base)
    result = []
    for raw in p.found:
        raw = raw.strip()
        if not raw or raw.startswith("#") or raw.lower().startswith("javascript"):
            continue
        full = urllib.parse.urljoin(base, raw)
        fp   = urllib.parse.urlparse(full)
        if fp.scheme in ("http", "https") and fp.netloc == base_parsed.netloc:
            clean = urllib.parse.urlunparse((fp.scheme, fp.netloc, fp.path, "", "", ""))
            if clean:
                result.append(clean)
    return list(dict.fromkeys(result))
# ══════════════════════════════════════════════════
#  2) HTTP so'rov yuboruvchi
# ══════════════════════════════════════════════════
class HTTP:
    def __init__(self, timeout=10.0):
        self.timeout = timeout
        if HAS_REQUESTS:
            self.s = requests.Session()
            a = HTTPAdapter(max_retries=Retry(total=2, backoff_factor=0.3,
                            status_forcelist=[429,500,502,503,504]))
            self.s.mount("http://",  a)
            self.s.mount("https://", a)
            self.s.headers["User-Agent"] = "Mozilla/5.0 ScannerBot/3.0"
        else:
            self.s = None
    def get(self, url) -> tuple[int, str]:
        try:
            if self.s:
                r = self.s.get(url, timeout=self.timeout, allow_redirects=True)
                return r.status_code, (r.text if r.status_code == 200 else "")
            else:
                req = urllib.request.Request(url,
                          headers={"User-Agent":"Mozilla/5.0 ScannerBot/3.0"})
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return r.status, r.read().decode("utf-8","replace")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except:
            return 0, ""
    def measure_mbps(self) -> float:
        """Internet tezligini Mbps da o'lchaydi."""
        urls = [
            "http://speedtest.tele2.net/512KB.zip",
            "https://httpbin.org/bytes/524288",
        ]
        for url in urls:
            try:
                t = time.perf_counter()
                if self.s:
                    r = self.s.get(url, timeout=15, stream=True)
                    size = sum(len(c) for c in r.iter_content(8192)
                               if (size := 0) is not None)
                    # iter_content bilan o'lchaymiz
                    size = 0
                    r2 = self.s.get(url, timeout=15, stream=True)
                    for chunk in r2.iter_content(8192):
                        size += len(chunk)
                        if size >= 524288: break
                else:
                    req = urllib.request.Request(url)
                    with urllib.request.urlopen(req, timeout=15) as r:
                        size = len(r.read(524288))
                el = time.perf_counter() - t
                if el > 0 and size > 1000:
                    return round(size * 8 / el / 1_000_000, 2)
            except:
                continue
        # Fallback: google ping vaqtiga qarab taxmin
        try:
            t = time.perf_counter()
            if self.s:
                self.s.get("https://www.google.com", timeout=8)
            else:
                urllib.request.urlopen("https://www.google.com", timeout=8)
            el = time.perf_counter() - t
            if el < 0.3: return 25.0
            if el < 0.7: return 12.0
            if el < 1.5: return 5.0
            return 2.0
        except:
            return 0.0
def mbps_to_threads(mbps: float) -> int:
    """Mbps → parallel thread soni (ko'proq = tezroq)"""
    if mbps <= 0:  return 2
    if mbps >= 50: return 20
    if mbps >= 20: return 15
    if mbps >= 10: return 10
    if mbps >= 5:  return 6
    if mbps >= 2:  return 4
    return 2
# ══════════════════════════════════════════════════
#  3) SKANERLASH MEXANIZMI (parallel)
# ══════════════════════════════════════════════════
class Scanner(threading.Thread):
    """
    XML-generator kabi tez ishlaydi:
    - Bir vaqtda ko'p sahifani parallel yuklab oladi
    - Hech qanday sun'iy kutish yo'q
    - Internet tezligi = parallel thread soni
    """
    def __init__(self, url, max_pages, out_q, stop_ev):
        super().__init__(daemon=True)
        self.url      = url.rstrip("/")
        self.max_p    = max_pages
        self.out      = out_q
        self.stop     = stop_ev
    def push(self, t, d=None):
        self.out.put({"t": t, "d": d})
    def fetch(self, url, http):
        t0 = time.perf_counter()
        st, html = http.get(url)
        ms = int((time.perf_counter() - t0) * 1000)
        links = get_links(html, url) if st == 200 else []
        return {"url": url, "st": st, "ms": ms, "links": links}
    def run(self):
        try:
            self._main()
        except Exception as e:
            self.push("error", str(e))
        finally:
            self.push("done")
    def _main(self):
        # Tezlikni o'lchash
        self.push("status", "🌐 Internet tezligi o'lchanmoqda...")
        http0 = HTTP(timeout=15)
        mbps  = http0.measure_mbps()
        self.push("speed", mbps)
        W = mbps_to_threads(mbps)
        if mbps <= 0:
            self.push("status", f"⚠️ Tezlik aniqlanmadi → {W} parallel thread")
        else:
            self.push("status",
                f"✅ {mbps:.1f} Mbps → {W} parallel thread bilan TEZKOR skanerlash!")
        # Parallel skanerlash
        visited   = set()
        v_lock    = threading.Lock()
        url_q     = queue.Queue()
        count     = [0]
        c_lock    = threading.Lock()
        pool      = [HTTP(timeout=10) for _ in range(W)]
        futures   = {}
        active    = [0]
        a_lock    = threading.Lock()
        url_q.put(self.url)
        visited.add(self.url.rstrip("/"))
        self.push("status", f"🚀 {W} parallel thread bilan skanerlash boshlandi!")
        def submit():
            try: u = url_q.get_nowait()
            except queue.Empty: return False
            with a_lock: idx = active[0] % W; active[0] += 1
            f = ex.submit(self.fetch, u, pool[idx])
            futures[f] = u
            self.push("scan", u)
            return True
        with ThreadPoolExecutor(max_workers=W) as ex:
            # Birinchi URL ni yuborish
            submit()
            while futures:
                if self.stop.is_set():
                    ex.shutdown(wait=False, cancel_futures=True)
                    self.push("status", "🛑 To'xtatildi")
                    return
                done = [f for f in list(futures) if f.done()]
                if not done:
                    time.sleep(0.015)
                    continue
                for f in done:
                    futures.pop(f, None)
                    with a_lock: active[0] = max(0, active[0]-1)
                    try:
                        r = f.result()
                    except:
                        continue
                    if r["st"] == 200:
                        with c_lock:
                            count[0] += 1
                            n = count[0]
                        with v_lock:
                            for lnk in r["links"]:
                                nrm = lnk.rstrip("/")
                                if nrm not in visited and n < self.max_p:
                                    visited.add(nrm)
                                    url_q.put(lnk)
                        self.push("page", {"url": r["url"], "ms": r["ms"],
                                           "n": n, "links": len(r["links"])})
                        if n >= self.max_p:
                            ex.shutdown(wait=False, cancel_futures=True)
                            self.push("status", f"✅ {self.max_p} ta limit to'ldi!")
                            return
                    else:
                        self.push("err", {"url": r["url"], "st": r["st"], "ms": r["ms"]})
                    # Bo'sh slotlarni to'ldir
                    with a_lock: slots = W - active[0]
                    for _ in range(max(0, slots)):
                        if not submit(): break
        with c_lock: n = count[0]
        self.push("status", f"✅ Tugadi — {n} sahifa topildi")
# ══════════════════════════════════════════════════
#  4) RADAR ANIMATSIYA
# ══════════════════════════════════════════════════
class Radar(tk.Canvas):
    def __init__(self, parent, size=160, **kw):
        kw.update(width=size, height=size, highlightthickness=0, bg=PANEL)
        super().__init__(parent, **kw)
        self.sz = size; self.cx = self.cy = size//2
        self.angle = 0; self.on = False
        self.dots = []; self._job = None
        self._idle()
    def _idle(self):
        self.delete("all")
        r = self.cx - 6
        for f in (1.0, 0.66, 0.33):
            c = int(r*f)
            self.create_oval(self.cx-c, self.cy-c, self.cx+c, self.cy+c,
                             outline=BORDER)
        self.create_line(self.cx,6,self.cx,self.sz-6, fill=BORDER)
        self.create_line(6,self.cy,self.sz-6,self.cy, fill=BORDER)
        self.create_oval(self.cx-4,self.cy-4,self.cx+4,self.cy+4, fill=BLUE, outline="")
        self.create_text(self.cx, self.sz-10, text="RADAR", fill=BORDER,
                         font=("Consolas",7))
    def _tick(self):
        if not self.on: return
        self.delete("all")
        r = self.cx - 6
        for f in (1.0, 0.66, 0.33):
            c = int(r*f)
            self.create_oval(self.cx-c, self.cy-c, self.cx+c, self.cy+c, outline=BORDER)
        self.create_line(self.cx,6,self.cx,self.sz-6, fill=BORDER)
        self.create_line(6,self.cy,self.sz-6,self.cy, fill=BORDER)
        # Sweep
        for i in range(80):
            a = math.radians(self.angle - i*1.1)
            g = int(180*(1-i/80))
            col = f"#00{g:02x}00"
            xe = self.cx + int(r*math.cos(a))
            ye = self.cy + int(r*math.sin(a))
            self.create_line(self.cx,self.cy,xe,ye, fill=col, width=2 if i==0 else 1)
        # Asosiy chiziq
        a0 = math.radians(self.angle)
        self.create_line(self.cx,self.cy,
                         self.cx+int(r*math.cos(a0)),
                         self.cy+int(r*math.sin(a0)), fill=GREEN, width=2)
        # Markaziy
        self.create_oval(self.cx-4,self.cy-4,self.cx+4,self.cy+4, fill=BLUE, outline="")
        # Nuqtalar
        alive = []
        for dot in self.dots:
            x,y,age = dot
            age += 0.06
            if age < 1.0:
                a = 1-age; sz = max(2,int(5*a))
                rv = int(0xf7*a); gv = int(0x81*a); bv = int(0x66*a)
                col = f"#{rv:02x}{gv:02x}{bv:02x}"
                self.create_oval(x-sz,y-sz,x+sz,y+sz, fill=col, outline="")
                alive.append([x,y,age])
        self.dots = alive
        self.angle = (self.angle+4)%360
        self._job = self.after(35, self._tick)
    def start(self):
        self.on = True
        if self._job is None: self._tick()
    def stop(self):
        self.on = False
        if self._job: self.after_cancel(self._job); self._job = None
        self._idle()
    def ping(self):
        r = self.cx-12
        a = math.radians(random.uniform(0,360))
        d = random.uniform(0.15,0.9)*r
        self.dots.append([int(self.cx+d*math.cos(a)), int(self.cy+d*math.sin(a)), 0.0])
# ══════════════════════════════════════════════════
#  5) ASOSIY OYNA
# ══════════════════════════════════════════════════
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("🔍 Scanner-Site — Parallel Sayt Skanerlovchi")
        self.geometry("1050x700"); self.minsize(820,560)
        self.configure(bg=BG)
        self._scanner: Optional[Scanner] = None
        self._stop    = threading.Event()
        self._q       = queue.Queue()
        self._t0      = 0.0
        self._style()
        self._ui()
        self.after(80, self._poll)
        self.protocol("WM_DELETE_WINDOW", lambda: (self._stop.set(), self.after(200,self.destroy)))
    # ── Stil ──────────────────────────────────────
    def _style(self):
        s = ttk.Style(self); s.theme_use("clam")
        s.configure("TFrame", background=BG)
        s.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI",10))
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=BORDER, foreground=DIM,
                    font=("Segoe UI",10), padding=(12,5))
        s.map("TNotebook.Tab", background=[("selected",PANEL)],
              foreground=[("selected",BLUE)])
        s.configure("Go.TButton", background=BLUE, foreground=BG,
                    font=("Segoe UI",10,"bold"), padding=(12,7), borderwidth=0)
        s.map("Go.TButton",
              background=[("active","#79b8ff"),("disabled",BORDER)],
              foreground=[("disabled",DIM)])
        s.configure("Stop.TButton", background=RED, foreground=BG,
                    font=("Segoe UI",10,"bold"), padding=(12,7), borderwidth=0)
        s.map("Stop.TButton", background=[("active","#ff9e8a")])
        s.configure("Dim.TButton", background=BORDER, foreground=TEXT,
                    font=("Segoe UI",10), padding=(12,7), borderwidth=0)
        s.map("Dim.TButton", background=[("active","#484f58")])
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                    foreground=TEXT, rowheight=24, font=("Consolas",9), borderwidth=0)
        s.configure("Treeview.Heading", background=BORDER, foreground=BLUE,
                    font=("Segoe UI",9,"bold"), relief="flat")
        s.map("Treeview", background=[("selected","#1f6feb")],
              foreground=[("selected",TEXT)])
        s.configure("Spd.Horizontal.TProgressbar",
                    troughcolor=BORDER, background=BLUE, borderwidth=0, thickness=10)
        s.configure("Ind.Horizontal.TProgressbar",
                    troughcolor=BORDER, background=GREEN, borderwidth=0, thickness=5)
    # ── UI ────────────────────────────────────────
    def _ui(self):
        # Sarlavha
        h = tk.Frame(self, bg=BG, pady=10); h.pack(fill="x", padx=18)
        tk.Label(h, text="🔍 SCANNER-SITE", bg=BG, fg=BLUE,
                 font=("Segoe UI",20,"bold")).pack(side="left")
        tk.Label(h, text="  Parallel skanerlash — XML generator kabi tez!",
                 bg=BG, fg=DIM, font=("Segoe UI",10)).pack(side="left")
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=18)
        # Asosiy
        m = tk.Frame(self, bg=BG); m.pack(fill="both",expand=True,padx=14,pady=10)
        # Sol (boshqaruv)
        L = tk.Frame(m, bg=BG, width=270); L.pack(side="left",fill="y",padx=(0,10))
        L.pack_propagate(False); self._left(L)
        # O'ng (natijalar)
        R = tk.Frame(m, bg=BG); R.pack(side="left",fill="both",expand=True)
        self._right(R)
        # Status bar
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x")
        sb = tk.Frame(self, bg=PANEL, pady=5); sb.pack(fill="x")
        self._sv = tk.StringVar(value="⏳ Tayyor — URL kiriting va boshlang")
        tk.Label(sb, textvariable=self._sv, bg=PANEL, fg=DIM,
                 font=("Segoe UI",9), anchor="w").pack(side="left",padx=12)
        self._prog = ttk.Progressbar(sb, style="Ind.Horizontal.TProgressbar",
                                     mode="indeterminate", length=140)
        self._prog.pack(side="right", padx=12)
    def _card(self, p, pady=(0,8)):
        f = tk.Frame(p, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        f.pack(fill="x", pady=pady); return f
    def _left(self, p):
        # URL
        c = self._card(p)
        tk.Label(c, text="🌐  Sayt manzili (URL)", bg=PANEL, fg=BLUE,
                 font=("Segoe UI",11,"bold")).pack(anchor="w",padx=10,pady=(10,2))
        self._url = tk.StringVar(value="https://")
        e = tk.Entry(c, textvariable=self._url, bg=BG, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=("Segoe UI",10), bd=5)
        e.pack(fill="x",padx=10,pady=(0,6))
        e.bind("<Return>", lambda _: self._go())
        tk.Label(c, text="Maksimal sahifalar soni",
                 bg=PANEL,fg=DIM,font=("Segoe UI",8)).pack(anchor="w",padx=10)
        mf = tk.Frame(c,bg=PANEL); mf.pack(fill="x",padx=10,pady=(2,10))
        self._max = tk.IntVar(value=50)
        tk.Spinbox(mf, from_=5, to=500, increment=5, textvariable=self._max,
                   bg=BG, fg=TEXT, insertbackground=TEXT,
                   buttonbackground=BORDER, relief="flat",
                   font=("Segoe UI",10), width=6, bd=4).pack(side="left")
        tk.Label(mf,text=" ta sahifa",bg=PANEL,fg=DIM,
                 font=("Segoe UI",9)).pack(side="left")
        # Tugmalar
        bf = tk.Frame(p,bg=BG); bf.pack(fill="x",pady=4)
        self._btn_go   = ttk.Button(bf,text="▶  Boshlash",style="Go.TButton",command=self._go)
        self._btn_go.pack(fill="x",pady=2)
        self._btn_stop = ttk.Button(bf,text="⏹  To'xtatish",style="Stop.TButton",
                                    command=self._halt,state="disabled")
        self._btn_stop.pack(fill="x",pady=2)
        ttk.Button(bf,text="🗑  Tozalash",style="Dim.TButton",
                   command=self._clear).pack(fill="x",pady=2)
        # Radar
        rc = self._card(p)
        tk.Label(rc,text="SKANERLASH RADARI",bg=PANEL,fg=DIM,
                 font=("Segoe UI",8)).pack(pady=(8,0))
        self._radar = Radar(rc, size=170); self._radar.pack(padx=20,pady=8)
        # Stat
        sc = self._card(p)
        tk.Label(sc,text="STATISTIKA",bg=PANEL,fg=DIM,
                 font=("Segoe UI",8)).pack(anchor="w",padx=10,pady=(8,4))
        g = tk.Frame(sc,bg=PANEL); g.pack(fill="x",padx=8,pady=(0,10))
        for i in range(4): g.columnconfigure(i,weight=1)
        self._s_pages  = self._cell(g,"0",GREEN,"Sahifalar",0)
        self._s_errors = self._cell(g,"0",RED,  "Xatoliklar",1)
        self._s_speed  = self._cell(g,"—",BLUE, "Mbps",2)
        self._s_time   = self._cell(g,"0",YELLOW,"Soniya",3)
        # Tezlik chizig'i
        sp = self._card(p,(4,0))
        tk.Label(sp,text="INTERNET TEZLIGI",bg=PANEL,fg=DIM,
                 font=("Segoe UI",8)).pack(anchor="w",padx=10,pady=(8,4))
        self._spd_bar = ttk.Progressbar(sp,style="Spd.Horizontal.TProgressbar",
                                        maximum=100,value=0)
        self._spd_bar.pack(fill="x",padx=10,pady=(0,4))
        self._spd_lbl = tk.Label(sp,text="Hali o'lchanmagan",
                                 bg=PANEL,fg=DIM,font=("Segoe UI",8))
        self._spd_lbl.pack(anchor="w",padx=10,pady=(0,8))
    def _cell(self, g, init, color, label, col):
        o = tk.Frame(g,bg=BORDER,padx=1,pady=1)
        o.grid(row=0,column=col,padx=2,pady=2,sticky="nsew")
        i = tk.Frame(o,bg=PANEL); i.pack(fill="both",expand=True)
        v = tk.Label(i,text=init,bg=PANEL,fg=color,font=("Segoe UI",15,"bold"))
        v.pack(pady=(5,0))
        tk.Label(i,text=label,bg=PANEL,fg=DIM,font=("Segoe UI",7)).pack(pady=(0,5))
        return v
    def _right(self, p):
        nb = ttk.Notebook(p); nb.pack(fill="both",expand=True)
        # Tab 1 — Sahifalar
        t1 = tk.Frame(nb,bg=BG); nb.add(t1,text="  📄 Sahifalar  ")
        cols = ("№","URL","Vaqt (ms)","Havolalar")
        self._tv = ttk.Treeview(t1,columns=cols,show="headings")
        for col,w in zip(cols,[50,490,100,100]):
            self._tv.heading(col,text=col)
            self._tv.column(col,width=w,anchor="w" if col=="URL" else "center")
        sb = ttk.Scrollbar(t1,command=self._tv.yview)
        self._tv.configure(yscrollcommand=sb.set)
        self._tv.pack(side="left",fill="both",expand=True)
        sb.pack(side="right",fill="y")
        self._tv.tag_configure("ok",  foreground=GREEN)
        self._tv.tag_configure("slow",foreground=YELLOW)
        # Tab 2 — Xatoliklar
        t2 = tk.Frame(nb,bg=BG); nb.add(t2,text="  ⚠️  Xatoliklar  ")
        cols2 = ("URL","Sabab")
        self._tv2 = ttk.Treeview(t2,columns=cols2,show="headings")
        self._tv2.heading("URL",text="URL"); self._tv2.column("URL",width=540,anchor="w")
        self._tv2.heading("Sabab",text="Sabab"); self._tv2.column("Sabab",width=200)
        sb2 = ttk.Scrollbar(t2,command=self._tv2.yview)
        self._tv2.configure(yscrollcommand=sb2.set)
        self._tv2.pack(side="left",fill="both",expand=True)
        sb2.pack(side="right",fill="y")
        self._tv2.tag_configure("e",foreground=RED)
        # Tab 3 — Log
        t3 = tk.Frame(nb,bg=BG); nb.add(t3,text="  📋 Log  ")
        self._log = tk.Text(t3,bg=BG,fg=TEXT,font=("Consolas",9),
                            bd=0,wrap="word",state="disabled",
                            insertbackground=TEXT)
        sb3 = ttk.Scrollbar(t3,command=self._log.yview)
        self._log.configure(yscrollcommand=sb3.set)
        self._log.pack(side="left",fill="both",expand=True,padx=4,pady=4)
        sb3.pack(side="right",fill="y")
        self._log.tag_config("ok", foreground=GREEN)
        self._log.tag_config("er", foreground=RED)
        self._log.tag_config("in", foreground=BLUE)
        self._log.tag_config("wa", foreground=YELLOW)
        self._log.tag_config("dm", foreground=DIM)
    # ── Boshqaruv ──────────────────────────────────
    def _go(self):
        url = self._url.get().strip()
        if not url or url in ("https://","http://"):
            messagebox.showwarning("URL kerak",
                "Iltimos, to'liq manzil kiriting.\nMisol: https://example.com")
            return
        if not url.startswith(("http://","https://")):
            url = "https://"+url; self._url.set(url)
        self._reset()
        self._stop.clear()
        self._t0 = time.perf_counter()
        self._btn_go.configure(state="disabled")
        self._btn_stop.configure(state="normal")
        self._radar.start()
        self._prog.start(10)
        self._log_write("═"*60,"dm")
        self._log_write(f"  Manzil : {url}","in")
        self._log_write(f"  Limit  : {self._max.get()} sahifa","in")
        self._log_write(f"  Vaqt   : {time.strftime('%H:%M:%S')}","dm")
        self._log_write("═"*60,"dm")
        self._scanner = Scanner(url,self._max.get(),self._q,self._stop)
        self._scanner.start()
    def _halt(self):
        self._stop.set()
        self._btn_stop.configure(state="disabled")
        self._log_write("⛔ To'xtatish so'rovi...","wa")
    def _clear(self):
        if self._scanner and self._scanner.is_alive():
            messagebox.showinfo("Diqqat","Avval to'xtating."); return
        self._reset(); self._url.set("https://")
        self._sv.set("⏳ Tayyor — URL kiriting va boshlang")
    def _reset(self):
        for i in self._tv.get_children():  self._tv.delete(i)
        for i in self._tv2.get_children(): self._tv2.delete(i)
        self._log.configure(state="normal")
        self._log.delete("1.0","end")
        self._log.configure(state="disabled")
        for lbl,v in [(self._s_pages,"0"),(self._s_errors,"0"),
                      (self._s_speed,"—"),(self._s_time,"0")]:
            lbl.config(text=v)
        self._spd_bar["value"] = 0
        self._spd_lbl.config(text="Hali o'lchanmagan",fg=DIM)
        self._radar.dots.clear()
    # ── Event polling ──────────────────────────────
    def _poll(self):
        try:
            while True: self._handle(self._q.get_nowait())
        except queue.Empty: pass
        self.after(80, self._poll)
    def _handle(self, ev):
        t, d = ev["t"], ev["d"]
        if t == "status":
            self._sv.set(d); self._log_write(d,"in")
        elif t == "speed":
            mbps = d
            self._s_speed.config(text=f"{mbps:.1f}" if mbps>0 else "—")
            self._spd_bar["value"] = min(100,int(mbps*2))
            if mbps <= 0:   txt,fg = "Internet yo'q / aniqlanmadi",RED
            elif mbps < 5:  txt,fg = f"{mbps:.1f} Mbps — Juda sekin 🐌",RED
            elif mbps < 15: txt,fg = f"{mbps:.1f} Mbps — O'rtacha 🐢",YELLOW
            elif mbps < 30: txt,fg = f"{mbps:.1f} Mbps — Yaxshi 🚀",GREEN
            else:           txt,fg = f"{mbps:.1f} Mbps — Tez ⚡",BLUE
            self._spd_lbl.config(text=txt, fg=fg)
        elif t == "page":
            n,url,ms,nl = d["n"],d["url"],d["ms"],d["links"]
            tag = "slow" if ms>1200 else "ok"
            self._tv.insert("","end",values=(n,url,f"{ms}",f"{nl} ta"),tags=(tag,))
            self._tv.yview_moveto(1.0)
            self._s_pages.config(text=str(n))
            self._s_time.config(text=str(int(time.perf_counter()-self._t0)))
            self._log_write(f"  ✅ [{n}] {url}  ({ms}ms, {nl} havola)","ok")
            self._radar.ping()
        elif t == "err":
            url,st,ms = d["url"],d["st"],d["ms"]
            self._tv2.insert("","end",values=(url,f"HTTP {st} ({ms}ms)"),tags=("e",))
            self._s_errors.config(text=str(len(self._tv2.get_children())))
            self._log_write(f"  ❌ {url} → {st} ({ms}ms)","er")
        elif t == "scan":
            short = d[:85]+"..." if len(d)>85 else d
            self._sv.set(f"🔍 {short}")
        elif t == "error":
            self._log_write(f"  XATO: {d}","er")
            messagebox.showerror("Xatolik",str(d))
        elif t == "done":
            self._finish()
    def _finish(self):
        self._radar.stop(); self._prog.stop()
        self._btn_go.configure(state="normal")
        self._btn_stop.configure(state="disabled")
        el = round(time.perf_counter()-self._t0,1)
        self._s_time.config(text=str(el))
        p = len(self._tv.get_children())
        e = len(self._tv2.get_children())
        self._log_write("═"*60,"dm")
        self._log_write(f"  YAKUNLANDI: {p} sahifa / {e} xato / {el}s","in")
        self._log_write("═"*60,"dm")
        self._sv.set(f"✅ Tugadi: {p} sahifa, {e} xato, {el}s")
    def _log_write(self, txt, tag=""):
        self._log.configure(state="normal")
        self._log.insert("end",f"[{time.strftime('%H:%M:%S')}] {txt}\n",tag)
        self._log.yview_moveto(1.0)
        self._log.configure(state="disabled")
# ══════════════════════════════════════════════════
#  ISHGA TUSHIRISH
# ══════════════════════════════════════════════════
if __name__ == "__main__":
    if not HAS_REQUESTS:
        root = tk.Tk(); root.withdraw()
        messagebox.showinfo(
            "Tavsiya",
            "pip install requests\n\n"
            "Bu buyruqni terminalda bajarsangiz dastur yanada tezroq ishlaydi.\n"
            "Hozircha standart rejimda davom etadi."
        )
        root.destroy()
    App().mainloop()