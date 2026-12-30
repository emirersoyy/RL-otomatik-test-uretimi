"""Gerçek Snake_Game.exe'yi sürer: tuşları WM_CHAR ile forma yollar, alt pencere
konumlarını okur ve ekran görüntüsü alır. Kullanım: snake_driver.py <exe> <çıktı_klasörü>"""
import ctypes, ctypes.wintypes as wt, json, subprocess, sys, time
from PIL import Image

ctypes.windll.shcore.SetProcessDpiAwareness(2)
u = ctypes.windll.user32
EXE, OUT = sys.argv[1], sys.argv[2]
WM_CHAR, WM_CLOSE = 0x0102, 0x0010
ENUM = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
OPP = {"a": "d", "d": "a", "w": "s", "s": "w"}
FIELD = (12, 16, 632, 470)
results = {}

def rect(h):
    r = wt.RECT(); u.GetWindowRect(h, ctypes.byref(r)); return r.left, r.top, r.right, r.bottom
def pid_of(h):
    p = wt.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(p)); return p.value
def cls(h):
    b = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, b, 64); return b.value
def text(h):
    b = ctypes.create_unicode_buffer(256); u.GetWindowTextW(h, b, 256); return b.value
def children(h):
    out = []
    u.EnumChildWindows(h, ENUM(lambda c, l: out.append(c) or True), 0); return out
def toplevels(pid):
    out = []
    u.EnumWindows(ENUM(lambda c, l: (out.append(c) if pid_of(c) == pid and u.IsWindowVisible(c) else None) or True), 0)
    return out

g32 = ctypes.windll.gdi32
class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]
u.GetWindowDC.restype = wt.HDC; u.GetWindowDC.argtypes = [wt.HWND]
g32.CreateCompatibleDC.restype = wt.HDC; g32.CreateCompatibleDC.argtypes = [wt.HDC]
g32.CreateCompatibleBitmap.restype = wt.HBITMAP; g32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
g32.SelectObject.restype = wt.HGDIOBJ; g32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
g32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
g32.DeleteObject.argtypes = [wt.HGDIOBJ]; g32.DeleteDC.argtypes = [wt.HDC]
u.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]; u.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
def grab_window(h):
    l, t, r, b = rect(h); w, hh = r - l, b - t
    wdc = u.GetWindowDC(h); mdc = g32.CreateCompatibleDC(wdc); bmp = g32.CreateCompatibleBitmap(wdc, w, hh)
    old = g32.SelectObject(mdc, bmp); u.PrintWindow(h, mdc, 2)
    bi = BITMAPINFOHEADER(); bi.biSize = ctypes.sizeof(bi); bi.biWidth = w; bi.biHeight = -hh; bi.biPlanes = 1; bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * hh * 4)
    g32.GetDIBits(mdc, bmp, 0, hh, buf, ctypes.byref(bi), 0)
    g32.SelectObject(mdc, old); g32.DeleteObject(bmp); g32.DeleteDC(mdc); u.ReleaseDC(h, wdc)
    return Image.frombuffer("RGB", (w, hh), buf, "raw", "BGRX", 0, 1)

class Game:
    def __init__(self):
        self.p = subprocess.Popen([EXE]); self.pid = self.p.pid
        t0 = time.time(); self.h = None
        while time.time() - t0 < 15 and not self.h:
            for w in toplevels(self.pid):
                if text(w) == "Snake Game": self.h = w
            time.sleep(0.1)
        assert self.h, "pencere bulunamadı"
        u.SetWindowPos(self.h, 0, 60, 60, 0, 0, 0x0001 | 0x0004 | 0x0010)   # yalnızca taşı, odağı alma
        time.sleep(0.6)
        cr = wt.RECT(); u.GetClientRect(self.h, ctypes.byref(cr)); self.scale = cr.right / 644.0
        self.cur = None; self.eaten = 0
        sq = self.squares()
        assert len(sq) == 2, sq
        self.head = min(sq, key=lambda k: abs(sq[k][0] - 322) + abs(sq[k][1] - 243))
        self.mouse = next(k for k in sq if k != self.head)
        assert sq[self.head] == (322, 243), sq
    def origin(self):
        pt = wt.POINT(0, 0); u.ClientToScreen(self.h, ctypes.byref(pt)); return pt.x, pt.y
    def squares(self):
        ox, oy = self.origin(); out = {}
        for c in children(self.h):
            l, t, r, b = rect(c)
            if round((r - l) / self.scale) == 10 and round((b - t) / self.scale) == 10:
                out[c] = (round((l - ox) / self.scale), round((t - oy) / self.scale))
        return out
    def pos(self, c):
        ox, oy = self.origin(); l, t, r, b = rect(c)
        return round((l - ox) / self.scale), round((t - oy) / self.scale)
    def hpos(self): return self.pos(self.head)
    def mpos(self): return self.pos(self.mouse)
    def segs(self): return {k: v for k, v in self.squares().items() if k != self.mouse}
    def key(self, ch):
        u.PostMessageW(self.h, WM_CHAR, ord(ch), 0)
        if ch in OPP: self.cur = ch
    def dialog(self):
        for w in toplevels(self.pid):
            if cls(w) == "#32770":
                return w, " | ".join(t for t in (text(c) for c in children(w)) if t and t not in ("OK", "Tamam"))
        return None
    def tick(self, n=1, timeout=0.5):
        """n adet baş hareketi bekler; baş durduysa (oyun bitti) False döner."""
        for _ in range(n):
            p0 = self.hpos(); t0 = time.time()
            while self.hpos() == p0:
                if time.time() - t0 > timeout: return False
                time.sleep(0.002)
        return True
    def go(self, d):
        """Yönü güvenli değiştirir (180° dönüşte önce dik yöne bir adım atar)."""
        if self.cur == d: return
        if self.cur and OPP[self.cur] == d:
            x, y = self.hpos()
            perp = ("w" if y > 243 else "s") if d in "ad" else ("a" if x > 322 else "d")
            self.key(perp); self.tick()
        self.key(d)
    def steer_to_mouse(self, timeout=40):
        m0 = self.mpos(); t0 = time.time()
        while time.time() - t0 < timeout:
            (hx, hy), (mx, my) = self.hpos(), self.mpos()
            if (mx, my) != m0:
                self.eaten += 1; return True
            # duvara çıkmadan yemle kesişecek en yakın ızgara hücresi
            tx = min(max(322 + 10 * round((mx - 322) / 10), 12), 622)
            ty = min(max(243 + 10 * round((my - 243) / 10), 23), 453)
            want = ("d" if tx > hx else "a") if tx != hx else ("s" if ty > hy else "w") if ty != hy else None
            if want and want != self.cur: self.go(want)
            if not self.tick(): return False
        return False
    def shot(self, name):
        """Pencereleri PrintWindow ile yakalar (ekrandaki diğer pencerelerden bağımsız).
        İletişim kutusu varsa oyun penceresinin sağına eklenir."""
        def cap(w):
            l, t, r, b = rect(w); im = grab_window(w)
            im = im.crop((0, 0, round((r - l) / self.scale), round((b - t) / self.scale)))
            return im.crop(im.point(lambda v: 255 if v else 0).getbbox())   # görünmez pencere kenarlığını at
        form = cap(self.h); d = self.dialog()
        if not d:
            form.save(f"{OUT}/{name}.png"); return
        dlg = cap(d[0]); gap = 16
        canvas = Image.new("RGB", (form.width + gap + dlg.width, max(form.height, dlg.height)), (255, 255, 255))
        canvas.paste(form, (0, 0)); canvas.paste(dlg, (form.width + gap, (canvas.height - dlg.height) // 2))
        canvas.save(f"{OUT}/{name}.png")
    def close(self):
        self.p.kill(); self.p.wait(); time.sleep(0.4)

def scenario_a():
    g = Game()
    try:
        segs = g.segs()
        results["TC-02"] = {"mantiksal_segment": 2, "formdaki_segment_kontrolu": len(segs), "bas": g.hpos(),
                            "sonuc": "FAIL" if len(segs) < 2 else "PASS"}
        g.shot("tc02_baslangic_tek_segment")
        p0 = g.hpos(); g.key("D"); time.sleep(1.0); p1 = g.hpos()
        results["TC-03"] = {"girdi": "D (büyük harf)", "once": p0, "1sn_sonra": p1, "iletisim_kutusu": bool(g.dialog()),
                            "sonuc": "FAIL" if p1 == p0 else "PASS"}
        g.shot("tc03_buyuk_harf_D_hareket_yok")
        trail = [g.hpos()]
        g.key("d")
        for _ in range(3): g.tick(); trail.append(g.hpos())
        g.key("s")
        for _ in range(3): g.tick(); trail.append(g.hpos())
        g.shot("tc05_d_ve_s_ile_hareket")
        steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(trail, trail[1:])]
        ok = all(s in ((10, 0), (0, 10)) for s in steps) and (10, 0) in steps and (0, 10) in steps and not g.dialog()
        results["TC-05"] = {"bas_izi": trail, "adimlar": steps, "sonuc": "PASS" if ok else "FAIL"}
    finally: g.close()

def scenario_b():
    g = Game()
    try:
        g.key("a"); n = 0
        while g.tick(): n += 1
        time.sleep(0.3)
        time.sleep(0.3); d = g.dialog()
        results["TC-06"] = {"tick": n, "bas": g.hpos(), "saha_sol_sinir": FIELD[0], "mesaj": d[1] if d else None,
                            "sonuc": "PASS" if d and d[1] == "You Lost" and g.hpos()[0] < FIELD[0] else "FAIL"}
        g.shot("tc06_sol_duvar_you_lost")
    finally: g.close()

def straight_right(g, n):
    if g.hpos()[0] > 400:
        g.go("a")
        while g.hpos()[0] > 250:
            if not g.tick(): raise RuntimeError("beklenmeyen duruş: %r" % (g.dialog(),))
    y = g.hpos()[1]
    if g.cur != "d":
        if g.cur == "a": g.go("d")          # dik adım + sağa
        else: g.key("d")
    g.tick(n)

def scenario_c():
    g = Game()
    try:
        m0 = g.mpos(); g.shot("tc07_once_yem_yenmeden")
        ok = g.steer_to_mouse(); time.sleep(0.02); m1 = g.mpos(); segs = g.segs()
        g.shot("tc07_sonra_yem_yendi")
        inside = FIELD[0] <= m1[0] <= FIELD[2] - 10 and FIELD[1] <= m1[1] <= FIELD[3] - 10
        results["TC-07"] = {"yem_once": m0, "yem_sonra": m1, "yem_saha_icinde": inside, "formdaki_segment": len(segs),
                            "mantiksal_segment": 3, "sonuc": "PASS" if ok and inside and len(segs) == 2 else "FAIL"}
        results["TC-02"]["yemden_sonra"] = {"mantiksal_segment": 3, "formdaki_segment_kontrolu": len(segs)}
        # TC-04: uzunluk 2 iken 180° dönüş -> baş son kuyruk parçasının koordinatına girer
        straight_right(g, 5); before = g.hpos(); g.key("a"); moved = g.tick(4); time.sleep(0.1)
        results["TC-04"] = {"lenght_of_Snake": 2, "donus_oncesi_bas": before, "donus_sonrasi_bas": g.hpos(),
                            "iletisim_kutusu": bool(g.dialog()), "oyun_suruyor": moved,
                            "sonuc": "FAIL" if moved and not g.dialog() else "PASS"}
        g.shot("tc04_son_kuyruk_parcasi_carpisma_yok")
        ok2 = g.steer_to_mouse()
        straight_right(g, 5); before = g.hpos(); g.key("a"); g.tick(2); time.sleep(0.3); d = g.dialog()
        results["TC-01"] = {"lenght_of_Snake": 3, "ikinci_yem_yendi": ok2, "donus_oncesi_bas": before, "bas": g.hpos(),
                            "mesaj": d[1] if d else None, "sonuc": "FAIL" if d else "PASS"}
        g.shot("tc01_ters_yon_you_lost_lose")
    finally: g.close()

for sc in (scenario_a, scenario_b, scenario_c):
    try: sc()
    except Exception as e: results[sc.__name__] = f"HATA: {e!r}"
json.dump(results, open(f"{OUT}/sonuclar.json", "w", encoding="utf8"), ensure_ascii=False, indent=1)
print(json.dumps(results, ensure_ascii=False, indent=1))
