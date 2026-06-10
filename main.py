USE_SIMULATOR = True  # set False when running on Pi

import sys, time, math, random, threading, requests, os
from datetime import datetime
from PIL import Image, ImageDraw

HACKATIME_API_KEY = os.getenv("HACKATIME_API_KEY", "YOUR_API_KEY_HERE")
# ── CONFIG ────────────────────────────────────────────────────────────────────

HACKATIME_BASE    = "https://hackatime.hackclub.com"
I2C_PORT, I2C_ADDR = 1, 0x3C
W, H = 128, 64

QUOTES = [
    "ship it.",
    "one bug at\na time.",
    "done >\nperfect.",
    "stay curious.",
    "build things\nthat matter.",
    "deep work\nmode: on.",
    "you got this.",
    "sleep is a\nfeature too.",
    "commit often.",
    "focus.",
]

# ── DISPLAY ───────────────────────────────────────────────────────────────────
if USE_SIMULATOR:
    import pygame
    pygame.init()
    SCALE = 4
    screen = pygame.display.set_mode((W * SCALE, H * SCALE))
    pygame.display.set_caption("OLED Eye Companion")

    class FakeDevice:
        def display(self, img):
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit(); sys.exit()
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_1:
                        with lock: state["hb_age"]=5;  state["coding"]=True;  state["deep"]=True
                    if event.key == pygame.K_2:
                        with lock: state["hb_age"]=60; state["coding"]=True;  state["deep"]=False
                    if event.key == pygame.K_3:
                        with lock: state["hb_age"]=200;state["coding"]=False; state["deep"]=False
                    if event.key == pygame.K_4:
                        with lock: state["hb_age"]=999;state["coding"]=False; state["deep"]=False
                    if event.key == pygame.K_5:
                        with lock: state["mode"]="time"
                    if event.key == pygame.K_6:
                        with lock: state["quote"]=random.choice(QUOTES); state["mode"]="quote"
            rgb  = img.convert("RGB")
            surf = pygame.transform.scale(
                pygame.image.fromstring(rgb.tobytes(), rgb.size, "RGB"),
                (W * SCALE, H * SCALE))
            screen.blit(surf, (0, 0))
            pygame.display.flip()
        def clear(self):
            screen.fill((0,0,0)); pygame.display.flip()

    device = FakeDevice()
else:
    from luma.core.interface.serial import i2c
    from luma.oled.device import sh1106
    serial = i2c(port=I2C_PORT, address=I2C_ADDR)
    device = sh1106(serial)

# ── SHARED STATE ──────────────────────────────────────────────────────────────
state = {
    "mode":       "eyes",
    "coding":     False,
    "deep":       False,
    "hb_age":     9999,
    "today_secs": 0,
    "project":    "",
    "look_x":     0.0,
    "look_y":     0.0,
    "blink":      0.0,
    "quote":      "",
    "last_time":  0,
    "last_quote": 0,
    "emotion":    "happy",
}
lock = threading.Lock()

# ── HACKATIME ─────────────────────────────────────────────────────────────────
def poll_hackatime():
    if HACKATIME_API_KEY == "YOUR_API_KEY_HERE":
        return
    headers = {"Authorization": f"Bearer {HACKATIME_API_KEY}"}
    while True:
        try:
            r = requests.get(f"{HACKATIME_BASE}/api/v1/my/heartbeats/most_recent",
                             headers=headers, timeout=6)
            if r.ok:
                ts  = r.json().get("heartbeat", {}).get("time", 0)
                age = time.time() - float(ts)
                with lock:
                    state["hb_age"] = age
                    state["coding"] = age < 120
                    state["deep"]   = age < 30
                print(f"HB age={age:.0f}s | coding={state['coding']} | deep={state['deep']}")
            r2 = requests.get(
                f"{HACKATIME_BASE}/api/hackatime/v1/users/current/statusbar/today",
                headers=headers, timeout=6)
            if r2.ok:
                d     = r2.json().get("data", {})
                projs = d.get("projects", [])
                with lock:
                    state["today_secs"] = d.get("total_seconds", 0)
                    state["project"]    = projs[0]["name"] if projs else ""
        except Exception as e:
            print(f"API error: {e}")
        time.sleep(1)

# ── EYE DRAWING ───────────────────────────────────────────────────────────────
EYE_W  = 38
EYE_H  = 28
RADIUS = 8
LEX    = 32
REX    = 96
EYE_Y  = 32

def filled_rounded_rect(draw, x, y, w, h, r, fill):
    if h <= 0 or w <= 0: return
    r = min(r, w//2, h//2)
    draw.rectangle([x+r, y, x+w-r, y+h], fill=fill)
    draw.rectangle([x, y+r, x+w, y+h-r], fill=fill)
    draw.ellipse([x,       y,       x+2*r,   y+2*r],   fill=fill)
    draw.ellipse([x+w-2*r, y,       x+w,     y+2*r],   fill=fill)
    draw.ellipse([x,       y+h-2*r, x+2*r,   y+h],     fill=fill)
    draw.ellipse([x+w-2*r, y+h-2*r, x+w,     y+h],     fill=fill)

def draw_eye(draw, cx, cy, emotion, blink, look_x, look_y, is_right=False):
    w = EYE_W
    h = EYE_H

    h = max(1, int(h * (1.0 - blink)))
    ox = int(look_x * 7)
    oy = int(look_y * 4)
    cx += ox
    cy += oy
    x = cx - w//2
    y = cy - h//2

    if h <= 2:
        draw.rectangle([x, cy-1, x+w, cy+1], fill=255)
        return

    # Base eye — always draw full rounded rect first
    filled_rounded_rect(draw, x, y, w, h, RADIUS, 255)

    # ── Emotion eyelid cutouts ────────────────────────────────────────────────

    if emotion == "happy":
        # Cut bottom half with a black rounded rect → creates smile/arc top
        filled_rounded_rect(draw, x-2, cy, w+4, h, RADIUS, 0)

    elif emotion == "sleepy":
        # Droopy top lid covers 55%
        lid = int(h * 0.55)
        draw.rectangle([x, y, x+w, y+lid], fill=0)
        draw.ellipse([x, y, x+2*RADIUS, y+2*RADIUS], fill=0)
        draw.ellipse([x+w-2*RADIUS, y, x+w, y+2*RADIUS], fill=0)

    elif emotion == "focused":
        # Happy base first (cut bottom)
        filled_rounded_rect(draw, x-2, cy, w+4, h, RADIUS, 0)
        # Then angle the inner top corner down (focused brow)
        lid_depth = int(h * 0.5)
        if not is_right:
            pts = [(cx, y), (x+w, y), (x+w, y+lid_depth), (cx, y)]
        else:
            pts = [(x, y), (cx, y), (cx, y+lid_depth), (x, y)]
        draw.polygon(pts, fill=0)

    # No pupil — cleaner look

def render_frame(t):
    img  = Image.new("1", (W, H), 0)
    draw = ImageDraw.Draw(img)

    with lock:
        mode    = state["mode"]
        look_x  = state["look_x"]
        look_y  = state["look_y"]
        blink   = state["blink"]
        coding  = state["coding"]
        secs    = state["today_secs"]
        project = state["project"]
        quote   = state["quote"]
        emotion = state["emotion"]

    if mode == "time":
        _draw_time(draw, secs); return img
    if mode == "quote":
        _draw_quote(draw, quote); return img

    draw_eye(draw, LEX, EYE_Y, emotion, blink, look_x, look_y, is_right=False)
    draw_eye(draw, REX, EYE_Y, emotion, blink, look_x, look_y, is_right=True)

    if coding and secs > 0:
        hrs  = secs // 3600
        mins = (secs % 3600) // 60
        tag  = f"{project[:8]}  {hrs}h{mins:02d}m" if project else f"{hrs}h{mins:02d}m"
        _tiny(draw, tag, W//2, H-8, center=True)

    return img

def _tiny(draw, text, x, y, center=False):
    from PIL import ImageFont
    font = ImageFont.load_default()
    if center:
        bb = draw.textbbox((0,0), text, font=font)
        x  = x - (bb[2]-bb[0])//2
    draw.text((x, y), text, fill=255)

def _draw_time(draw, coded_secs):
    now = datetime.now()
    try:
        from PIL import ImageFont
        font_big = ImageFont.truetype(
            "C:/Windows/Fonts/arialbd.ttf" if sys.platform=="win32"
            else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    except Exception:
        font_big = ImageFont.load_default()
    ts = now.strftime("%H:%M")
    bb = draw.textbbox((0,0), ts, font=font_big)
    draw.text((W//2-(bb[2]-bb[0])//2, 6), ts, fill=255, font=font_big)
    hrs  = coded_secs // 3600
    mins = (coded_secs % 3600) // 60
    _tiny(draw, f"{hrs}h {mins:02d}m coded today", W//2, 36, center=True)
    _tiny(draw, now.strftime("%a %d %b"), W//2, 48, center=True)

def _draw_quote(draw, quote):
    lines = quote.split("\n")
    y = 18 if len(lines) == 2 else 26
    for line in lines:
        _tiny(draw, line, W//2, y, center=True)
        y += 14

# ── STATE MACHINE ─────────────────────────────────────────────────────────────
_last_glance = 0
_glance_lx   = 0.0
_glance_ly   = 0.0
_glancing    = False

def update_state(t):
    global _last_glance, _glance_lx, _glance_ly, _glancing

    with lock:
        coding  = state["coding"]
        deep    = state["deep"]
        hb_age  = state["hb_age"]
        last_t  = state["last_time"]
        last_q  = state["last_quote"]
        mode    = state["mode"]

    # Don't interrupt time/quote mid-display
    if mode == "time":
        if t - last_t > 6:
            with lock: state["mode"] = "eyes"
        return

    if mode == "quote":
        if t - last_q > 4:
            with lock: state["mode"] = "eyes"
        return

    # Every 15 min → clock
    if t - last_t > 900:
        with lock:
            state["mode"]      = "time"
            state["last_time"] = t
        return

    # Every ~3 min → quote
    if t - last_q > 180 and random.random() < 0.04:
        with lock:
            state["quote"]      = random.choice(QUOTES)
            state["mode"]       = "quote"
            state["last_quote"] = t
        return

    # Emotion — default happy, focused when deep coding
    if deep:         emotion = "focused"
    elif hb_age>600: emotion = "sleepy"
    else:            emotion = "happy"   # always happy otherwise

    # Blink every ~5s
    blink_period = 5.0
    blink_dur    = 0.12
    phase = (t % blink_period) / blink_period
    blink = math.sin(phase * math.pi) if phase < (blink_dur/blink_period) else 0.0

    # Smooth drift
    lx = math.sin(t * 0.3) * 0.5
    ly = math.sin(t * 0.17) * 0.25

    # Random sharp glance
    if t - _last_glance > random.uniform(6, 14):
        _glance_lx   = random.choice([-1.0, -0.7, 0.7, 1.0])
        _glance_ly   = random.uniform(-0.3, 0.3)
        _last_glance = t
        _glancing    = True

    if _glancing:
        lx = _glance_lx
        ly = _glance_ly
        if t - _last_glance > 0.5:
            _glancing = False

    with lock:
        state["emotion"] = emotion
        state["blink"]   = blink
        state["look_x"]  = lx
        state["look_y"]  = ly

# ── MAIN ──────────────────────────────────────────────────────────────────────
def main():
    print("Starting eye companion...")
    print("Keys: 1=deep  2=coding  3=idle  4=sleepy  5=time  6=quote")
    has_key = HACKATIME_API_KEY != "YOUR_API_KEY_HERE"
    print(f"Hackatime: {'enabled' if has_key else 'idle mode — add API key!'}")
    if has_key:
        threading.Thread(target=poll_hackatime, daemon=True).start()
        time.sleep(1)
    try:
        while True:
            t = time.time()
            update_state(t)
            img = render_frame(t)
            device.display(img)
            time.sleep(0.04)
    except KeyboardInterrupt:
        print("\nBye!")
        device.clear()

if __name__ == "__main__":
    main()


    