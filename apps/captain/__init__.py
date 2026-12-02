"""
Captain: a networking badge for The Unreal Lab.

Wear it and it runs a show for the people in front of you:
  HELLO     - who you are, over a field of particles that tilt with you
  BUILD     - Mumba.ai, Pantheon and ASHVAA, one at a time
  ASK ME    - conversation starters people can ask you
  SCAN      - a big QR code (LinkedIn, or your site)
  MET       - how many people you've met at the event

Sensors:
  * Shake it  - anyone can shake your badge to get a "hot take" card.
  * Gyro/tilt - the particle field and the name slide with your movement.
  * Light     - dark party room = neon party mode with LED strobes.
  * Upside-down (you lift it to read it) - your private stats.
  * Badge link - hold badges back to back to swap cards with ANY badge running
    the built-in Contacts app. Swaps are saved into Contacts too.
  * Touch    - LEFT / RIGHT browse, SELECT pauses the show.
  * Case LEDs - chase in show mode, sparkle on a swap.
"""

import os
import sys
import math
import json
import random

APP_DIR = "/system/apps/captain"
try:
    os.chdir(APP_DIR)
    sys.path.insert(0, APP_DIR)
except OSError:
    pass

from badgeware import State

try:
    from badgeware import link as badgelink
except ImportError:
    badgelink = None

try:
    from badgeware import display
except ImportError:
    display = None

try:
    import machine
except ImportError:
    machine = None

try:
    import secrets as _cfg
except ImportError:
    _cfg = None

badge.mode(HIRES | VSYNC)
screen.antialias = image.X2

W = screen.width
H = screen.height
G = 16384.0


def cfg(name, default=""):
    value = getattr(_cfg, name, "") if _cfg else ""
    return str(value or default).strip()


# ------------------------------------------------------------------ who you are
NAME = cfg("CONTACT_NAME", "Ishan Panchaal")
NICK = cfg("BADGE_NICK", "Captain")
ROLE = cfg("BADGE_ROLE", "Founder & CEO")
ORG = cfg("BADGE_ORG", "The Unreal Lab")
AFFIL = cfg("BADGE_AFFIL", "Vanguard || TheUNREALLAB")
TAGLINE = cfg("BADGE_TAGLINE", "We make the unreal real.")
EVENT = cfg("BADGE_EVENT", "re:Invent 2026")
SITE = cfg("BADGE_SITE", "https://theunreallab.com")
GITHUB = cfg("GITHUB_USERNAME")
LINKEDIN_RAW = cfg("CONTACT_LINKEDIN")
AUTO_SWAP = cfg("BADGE_AUTO_SWAP", "yes").lower() not in ("no", "false", "0")


def linkedin_url(value):
    """Same rules as the built-in Contacts app, so the card is accepted."""
    if not value:
        return ""
    rest = value.split("://", 1)[-1]
    host, _, path = rest.partition("/")
    host = host.lower()
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        return "https://" + host + "/" + path
    if "." in value:
        return ""
    return "https://www.linkedin.com/in/" + value.strip("/")


LINKEDIN = linkedin_url(LINKEDIN_RAW)
MY_CARD = {"name": NAME, "github": GITHUB, "linkedin": LINKEDIN}
CARD_READY = bool(GITHUB or LINKEDIN)
QR_URL = LINKEDIN or SITE

PRODUCTS = (
    ("Mumba.ai", "Branching AI conversations.", "Fork any chat, explore every path."),
    ("Pantheon", "Shared memory for all your AIs,", "with a judge on the door."),
    ("ASHVAA", "Agentic security scanning", "for your whole codebase."),
)

ASK_ME = (
    "how 5 different AIs share one brain",
    "why your agents need a judge",
    "what an AI venture studio builds",
    "branching conversations with AI",
    "agents that scan code for holes",
    "running AI agents for $200/month",
)

HOT_TAKES = (
    "Every company will run many AIs.\nThe hard part is their memory.",
    "Prompts are data,\nnot code.",
    "Agent confidence is not\npermission to act.",
    "Your AI forgets everything.\nOurs keeps receipts.",
    "The best agent demo is\nthe one that asks first.",
    "Chat is a tree,\nnot a line.",
)

# ------------------------------------------------------------------ palette
DAY = {
    "bg": color.rgb(6, 6, 16),
    "ink": color.rgb(240, 238, 255),
    "dim": color.rgb(140, 136, 175),
    "faint": color.rgb(60, 56, 90),
    "a": color.rgb(255, 196, 77),
    "b": color.rgb(150, 110, 255),
    "c": color.rgb(80, 230, 200),
}
PARTY = {
    "bg": color.rgb(2, 0, 8),
    "ink": color.rgb(255, 255, 255),
    "dim": color.rgb(255, 120, 230),
    "faint": color.rgb(70, 20, 90),
    "a": color.rgb(255, 50, 200),
    "b": color.rgb(40, 220, 255),
    "c": color.rgb(190, 255, 60),
}
P = DAY

BIG = font.ark
BODY = font.sins

# ------------------------------------------------------------------ saved data
stats = {"met": 0, "shakes": 0, "last": ""}
try:
    State.load("captain", stats)
except Exception:
    pass


def save_stats():
    try:
        State.save("captain", stats)
    except Exception:
        pass


def save_contact(card, partner_id):
    """Add the card to the built-in Contacts app's address book."""
    book = {"cards": []}
    try:
        State.load("contacts", book)
    except Exception:
        pass
    cards = book["cards"] if isinstance(book.get("cards"), list) else []
    card = {k: str(card.get(k, "")).strip()[:120] for k in ("name", "github", "linkedin")}
    if card["linkedin"] and not card["linkedin"].startswith("https://"):
        card["linkedin"] = ""
    try:
        card["badge"] = badgelink.badge_id_hex(partner_id)
    except Exception:
        card["badge"] = str(partner_id)
    cards = [c for c in cards if c.get("badge") != card["badge"]]
    cards.insert(0, card)
    try:
        State.save("contacts", {"cards": cards})
    except Exception:
        pass
    stats["met"] += 1
    stats["last"] = card["name"]
    save_stats()


# ------------------------------------------------------------------ sensors
class Sensors:
    def __init__(self):
        self.tx = 0.0
        self.ty = 0.0
        self.hist = []
        self.cool = 0
        self.adc = None
        self.light = 0.6
        self.lo = 65535
        self.hi = 0
        self.dark_ms = 0
        try:
            pin = getattr(machine.Pin.board, "LIGHT_SENSE", None) or 43
            self.adc = machine.ADC(pin)
        except Exception:
            self.adc = None

    def update(self, dt):
        shaken = False
        ax, ay, az, gx, gy, gz = badge.imu()
        if ax or ay or az:
            k = min(1.0, dt / 160)
            self.tx += (max(-1.0, min(1.0, ax / G)) - self.tx) * k
            self.ty += (max(-1.0, min(1.0, ay / G)) - self.ty) * k
            mag = math.sqrt(ax * ax + ay * ay + az * az) / G
            self.hist.append(abs(mag - 1.0))
            if len(self.hist) > 8:
                self.hist.pop(0)
            if self.cool > 0:
                self.cool -= dt
            elif sum(1 for m in self.hist if m > 0.9) >= 3:
                shaken = True
                self.cool = 1500
                self.hist = []
        if self.adc is not None:
            raw = self.adc.read_u16()
            self.lo = min(self.lo, raw)
            self.hi = max(self.hi, raw)
            target = (raw - self.lo) / max(2000, self.hi - self.lo)
            self.light += (target - self.light) * min(1.0, dt / 800)
            # a dark room for 4 seconds turns party mode on
            if self.light < 0.25:
                self.dark_ms = min(self.dark_ms + dt, 10000)
            else:
                self.dark_ms = max(self.dark_ms - dt * 2, 0)
        return shaken

    @property
    def party(self):
        return self.dark_ms > 4000


sense = Sensors()


def set_backlight(v):
    if display is not None:
        try:
            display.backlight(max(0.15, min(1.0, v)))
        except Exception:
            pass


# ------------------------------------------------------------------ swap (Contacts protocol)
GAME = "contacts"
OFFER_MS = 15000
SWAP_MS = 8000


class Swapper:
    """Speaks the built-in Contacts app's protocol, so any badge can swap."""

    IDLE, OFFER, SWAP, DONE = 0, 1, 2, 3

    def __init__(self):
        self.link = None
        self.prox = None
        self.mode = self.IDLE
        self.mode_at = 0
        self.was_linked = False
        self.message = ""
        self.done_name = ""
        self.reset()
        if badgelink is not None and CARD_READY:
            try:
                self.link = badgelink.Link(GAME)
                self.prox = badgelink.Proximity(self.link)
            except Exception:
                self.link = None

    def reset(self):
        self.my_accept = False
        self.their_accept = False
        self.out = json.dumps(MY_CARD).encode()
        self.chunks = None
        self.sent = 0
        self.parts = {}
        self.card = None
        self.acked = False

    @property
    def busy(self):
        return self.mode in (self.OFFER, self.SWAP, self.DONE) or (
            self.prox is not None and self.prox.syncing() is not None)

    def set(self, mode, now):
        self.mode, self.mode_at = mode, now

    def part(self, now, message=""):
        partner = self.link.partner
        self.prox.rest(partner.id if partner else None, now)
        self.link.leave()
        self.reset()
        self.message = message
        self.set(self.IDLE, now)

    def accept(self):
        if not self.my_accept and self.link.partner is not None:
            self.my_accept = True
            self.link.send(b"A")

    def update(self, now):
        if self.link is None:
            return
        try:
            self._update(now)
        except Exception as e:
            self.message = "link error"
            self.mode = self.IDLE

    def _update(self, now):
        link = self.link
        link.pump()
        linked = link.linked
        if linked and not self.was_linked:
            if self.mode == self.IDLE:
                self.reset()
                self.message = ""
                self.set(self.OFFER, now)
                if AUTO_SWAP:
                    self.accept()
            else:
                link.leave()
        if self.was_linked and not linked and self.mode in (self.OFFER, self.SWAP):
            self.prox.clear()
            if self.card is not None:
                self.finish(now)
            else:
                self.reset()
                self.message = "they walked away"
                self.set(self.IDLE, now)
        self.was_linked = linked

        if linked:
            for m in link.receive():
                kind = m[:1]
                if m == b"A":
                    self.their_accept = True
                elif m == b"D":
                    self.part(now, "they said no thanks")
                    return
                elif kind == b"K":
                    self.acked = True
                elif kind == b"C" and len(m) >= 3 and self.card is None:
                    self.parts[m[1]] = m[3:]
                    if len(self.parts) == m[2]:
                        try:
                            raw = b"".join(self.parts[i] for i in range(m[2]))
                            card = json.loads(raw)
                            if isinstance(card, dict) and card.get("name"):
                                self.card = card
                                link.send(b"K")
                        except (KeyError, ValueError):
                            self.parts = {}

        if self.mode == self.IDLE:
            self.prox.update(now)
        elif self.mode == self.OFFER:
            if self.my_accept and self.their_accept:
                self.set(self.SWAP, now)
            elif now - self.mode_at > OFFER_MS:
                link.send(b"D")
                self.part(now, "swap timed out")
        elif self.mode == self.SWAP:
            self.pump_out()
            if self.card is not None and self.acked:
                self.finish(now)
            elif now - self.mode_at > SWAP_MS:
                self.part(now, "swap failed, try again")
        elif self.mode == self.DONE and now - self.mode_at > 3500:
            self.set(self.IDLE, now)
        link.update()

    def pump_out(self):
        link = self.link
        if self.chunks is None:
            size = max(1, link.capacity() - 3)
            self.chunks = [self.out[i:i + size] for i in range(0, len(self.out), size)]
        while self.sent < len(self.chunks):
            msg = b"C" + bytes((self.sent, len(self.chunks))) + self.chunks[self.sent]
            if not link.send(msg):
                return
            self.sent += 1

    def finish(self, now):
        partner = self.link.partner
        pid = partner.id if partner else self.card.get("name", "")
        save_contact(self.card, pid)
        self.done_name = self.card.get("name", "someone")
        self.prox.rest(partner.id if partner else None, now)
        self.link.leave()
        self.reset()
        self.set(self.DONE, now)
        sparkle(2500)

    def leds(self, now):
        if self.prox is None or self.mode != self.IDLE:
            return None
        try:
            return self.prox.lights(now)
        except Exception:
            return None

    def close(self):
        if self.link is not None:
            try:
                self.link.close()
            except Exception:
                pass


swapper = Swapper()

# ------------------------------------------------------------------ case LEDs
sparkle_until = 0


def sparkle(ms):
    global sparkle_until
    sparkle_until = badge.ticks + ms


def update_leds():
    t = badge.ticks
    if t < sparkle_until:
        badge.caselights(*[random.random() for _ in range(4)])
        return
    prox = swapper.leds(t)
    if prox:
        badge.caselights(*prox)
        return
    if sense.party:
        beat = (t // 120) % 8
        badge.caselights(*[1.0 if (beat + n * 2) % 8 < 2 else 0.0 for n in range(4)])
        return
    if show_mode:
        i = (t // 250) % 6
        i = i if i < 4 else 6 - i
        badge.caselights(*[0.5 if n == i else 0.04 for n in range(4)])
    else:
        badge.caselights(0.08)


# ------------------------------------------------------------------ drawing helpers
def text_w(text, fnt=BODY):
    screen.font = fnt
    return screen.measure_text(text)[0]


def centred(text, y, pen, fnt=BODY, dx=0):
    screen.font = fnt
    w, _ = screen.measure_text(text)
    screen.pen = pen
    screen.text(text, (W - w) / 2 + dx, y)


def fit(text, max_w, fnt=BODY):
    screen.font = fnt
    if screen.measure_text(text)[0] <= max_w:
        return text
    while text and screen.measure_text(text + "...")[0] > max_w:
        text = text[:-1]
    return text + "..."


PARTICLES = [[random.random() * W, random.random() * H, random.random() * 6.28, 0.3 + random.random()]
             for _ in range(46)]


def draw_field(dt):
    screen.pen = P["bg"]
    screen.rectangle(0, 0, W, H)
    t = badge.ticks / 1000
    speed = 2.2 if sense.party else 1.0
    pens = (P["a"], P["b"], P["c"])
    for i, p in enumerate(PARTICLES):
        p[2] += dt / 1000 * 0.6 * speed
        p[0] = (p[0] + (math.cos(p[2]) * 8 * p[3] + sense.tx * 30 * p[3]) * dt / 1000 * speed) % W
        p[1] = (p[1] + (math.sin(p[2]) * 8 * p[3] + sense.ty * 30 * p[3]) * dt / 1000 * speed) % H
        screen.pen = pens[i % 3] if (i % 5 == 0) else P["faint"]
        size = 1 + int(p[3] * 1.6)
        screen.rectangle(int(p[0]), int(p[1]), size, size)
    # slow scanning "unreal" line
    y = (t * 40) % (H + 40) - 20
    screen.pen = color.rgb(255, 255, 255, 18)
    screen.rectangle(0, int(y), W, 2)


def glitch_text(text, y, pen, fnt=BIG):
    """Title with a small RGB-split glitch every few seconds."""
    t = badge.ticks
    dx = sense.tx * 6
    if (t // 90) % 37 == 0:
        centred(text, y, color.rgb(255, 0, 120, 160), fnt, dx - 2)
        centred(text, y, color.rgb(0, 220, 255, 160), fnt, dx + 2)
    centred(text, y, pen, fnt, dx)


def progress_dots(index, count, y):
    for i in range(count):
        screen.pen = P["a"] if i == index else P["faint"]
        screen.shape(shape.circle(W / 2 - (count - 1) * 6 + i * 12, y, 3 if i == index else 2))


# ------------------------------------------------------------------ screens
def scr_hello(t):
    glitch_text("Hi, I'm %s" % NICK, 44, P["ink"])
    centred(NAME, 82, P["dim"])
    glitch_text(AFFIL, 110, P["a"], BIG if text_w(AFFIL, BIG) <= W - 16 else BODY)
    centred(ROLE + ", " + ORG, 142, P["ink"])
    centred(TAGLINE, 172, P["c"])
    centred(EVENT, 206, P["faint"])


def scr_build(t):
    index = int(t / 3.0) % len(PRODUCTS)
    name, line1, line2 = PRODUCTS[index]
    centred("WHAT WE BUILD", 26, P["dim"])
    # orbit mark per product
    cx, cy = W / 2, 90
    for k in range(3):
        a = t * (1.2 + k * 0.5) + k * 2.1
        screen.pen = (P["a"], P["b"], P["c"])[k]
        screen.shape(shape.circle(cx + math.cos(a) * 34, cy + math.sin(a) * 14, 3))
    glitch_text(name, 80, P["ink"])
    centred(line1, 130, P["ink"])
    centred(line2, 150, P["dim"])
    progress_dots(index, len(PRODUCTS), 186)
    centred("by " + ORG, 206, P["faint"])


def scr_ask(t):
    index = int(t / 3.5) % len(ASK_ME)
    centred("ASK ME ABOUT", 40, P["a"], BIG)
    pulse = (math.sin(t * 3) + 1) / 2
    screen.pen = color.rgb(150, 110, 255, int(40 + 40 * pulse))
    screen.shape(shape.rounded_rectangle(16, 84, W - 32, 60, 12))
    words = ASK_ME[index]
    lines = wrap(words, W - 56)
    y = 114 - len(lines) * 9
    for line in lines:
        centred(line, y, P["ink"])
        y += 18
    centred("or shake my badge for a hot take", 178, P["dim"])
    progress_dots(index, len(ASK_ME), 206)


qr_image = None


def scr_scan(t):
    global qr_image
    if qr_image is None:
        try:
            qr_image = image.qr(QR_URL, image.QR_LOW, 2)
        except Exception:
            qr_image = False
    size = 150
    x, y = (W - size) // 2, 16
    if qr_image:
        screen.pen = color.rgb(255, 255, 255)
        screen.shape(shape.rounded_rectangle(x - 6, y - 6, size + 12, size + 12, 6))
        screen.blit(qr_image, rect(0, 0, qr_image.width, qr_image.height), rect(x, y, size, size))
    else:
        centred(QR_URL.split("://")[-1], 90, P["ink"])
    centred("scan to connect" if LINKEDIN else "scan me", 182, P["a"], BIG)
    centred(QR_URL.split("://")[-1][:44], 210, P["dim"])


def scr_met(t):
    centred(EVENT.upper(), 34, P["dim"])
    n = stats["met"]
    glitch_text(str(n), 70, P["a"])
    centred("people met" if n != 1 else "person met", 112, P["ink"])
    if CARD_READY:
        centred("hold badges back to back", 152, P["c"])
        centred("to swap contact cards", 170, P["c"])
    else:
        centred("add CONTACT_LINKEDIN or GITHUB_USERNAME", 152, P["dim"])
        centred("in secrets.py to swap cards", 170, P["dim"])
    if stats["last"]:
        centred("last: " + fit(stats["last"], W - 80), 204, P["faint"])


SCREENS = (scr_hello, scr_build, scr_ask, scr_scan, scr_met)
SHOW_MS = (7000, 9000, 10500, 9000, 6000)


def wrap(text, max_w):
    screen.font = BODY
    lines, line = [], ""
    for word in text.split():
        trial = word if not line else line + " " + word
        if screen.measure_text(trial)[0] <= max_w:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


# overlays ------------------------------------------------------------
take_text = ""
take_until = 0


def draw_take():
    screen.pen = color.rgb(0, 0, 0, 200)
    screen.rectangle(0, 0, W, H)
    screen.pen = P["a"]
    screen.shape(shape.rounded_rectangle(14, 44, W - 28, 140, 12))
    screen.pen = P["bg"]
    screen.shape(shape.rounded_rectangle(17, 47, W - 34, 134, 10))
    centred("HOT TAKE", 58, P["a"], BIG)
    y = 100
    for line in take_text.split("\n"):
        centred(line, y, P["ink"])
        y += 20
    centred("- " + NICK + ", " + ORG, 162, P["dim"])


def draw_swap():
    s = swapper
    screen.pen = color.rgb(0, 0, 0, 215)
    screen.rectangle(0, 0, W, H)
    now = badge.ticks
    partner = s.link.partner if s.link is not None else None
    if s.mode == s.DONE:
        glitch_text("Nice to meet you!", 70, P["a"])
        centred(fit(s.done_name, W - 30), 120, P["ink"], BIG)
        centred("saved to Contacts - %d met at %s" % (stats["met"], EVENT), 170, P["dim"])
        return
    if partner is not None:
        try:
            badgelink.draw_identicon(screen, partner.id, (W - 60) // 2, 22, 60)
        except Exception:
            pass
        centred(fit(partner.name, W - 30), 96, P["ink"], BIG)
    if s.mode == s.SWAP:
        centred("swapping cards...", 140, P["c"])
    elif s.mode == s.OFFER:
        if s.my_accept and not s.their_accept:
            centred("ready! waiting for them to press SELECT", 140, P["c"])
        elif s.their_accept:
            centred("they want to swap - press SELECT", 140, P["a"])
        else:
            centred("swap cards? SELECT yes, BACK no", 140, P["ink"])
        left = OFFER_MS - (now - s.mode_at)
        screen.pen = P["faint"]
        screen.rectangle(20, 170, int((W - 40) * max(0, left) / OFFER_MS), 4)
    else:
        peer = s.prox.syncing() if s.prox is not None else None
        if peer is not None:
            centred("badge found: " + fit(peer.name, W - 140), 120, P["ink"])
            p = s.prox.progress(now)
            screen.pen = P["faint"]
            screen.rectangle(40, 150, W - 80, 8)
            screen.pen = P["c"]
            screen.rectangle(40, 150, int((W - 80) * min(1.0, p)), 8)
            centred("keep them together...", 170, P["dim"])


def draw_private():
    """The wearer lifted the badge to look at it: show stats, not the pitch."""
    centred("just for you", 26, P["dim"])
    glitch_text("%d met" % stats["met"], 60, P["a"])
    centred("shakes from strangers: %d" % stats["shakes"], 110, P["ink"])
    try:
        level = badge.battery_level()
        centred("battery %d%%" % level, 134, P["ink"] if level > 25 else color.rgb(255, 90, 110))
    except Exception:
        pass
    centred("light %d%%  party %s" % (int(sense.light * 100), "ON" if sense.party else "off"), 158, P["dim"])
    if not CARD_READY:
        centred("set CONTACT_LINKEDIN to swap cards", 190, color.rgb(255, 90, 110))
    elif stats["last"]:
        centred("last met: " + fit(stats["last"], W - 110), 190, P["c"])


# ------------------------------------------------------------------ loop
index = 0
shown_at = 0
show_mode = True
last_touch = -60000
IDLE_TO_SHOW_MS = 20000


def go(delta):
    global index, shown_at
    index = (index + delta) % len(SCREENS)
    shown_at = badge.ticks


def update():
    global P, show_mode, last_touch, take_text, take_until
    now = badge.ticks
    dt = min(badge.ticks_delta, 100)

    if sense.update(dt) and not swapper.busy:
        take_text = random.choice(HOT_TAKES)
        take_until = now + 6000
        stats["shakes"] += 1
        save_stats()
        sparkle(900)
    P = PARTY if sense.party else DAY
    set_backlight(1.0 if sense.party else 0.35 + 0.65 * sense.light)

    swapper.update(now)

    if swapper.mode == swapper.OFFER:
        if badge.pressed(BUTTON_SELECT):
            swapper.accept()
        elif badge.pressed(BUTTON_BACK) or badge.pressed(BUTTON_LEFT):
            try:
                swapper.link.send(b"D")
                swapper.part(now)
            except Exception:
                pass
    else:
        if badge.pressed():
            last_touch = now
            show_mode = False
            take_until = 0
        if badge.pressed(BUTTON_RIGHT) or badge.pressed(BUTTON_DOWN):
            go(1)
        elif badge.pressed(BUTTON_LEFT) or badge.pressed(BUTTON_UP):
            go(-1)
        elif badge.pressed(BUTTON_SELECT):
            show_mode = not show_mode
            last_touch = now if not show_mode else -60000
        if not show_mode and now - last_touch > IDLE_TO_SHOW_MS:
            show_mode = True
        if show_mode and now - shown_at > SHOW_MS[index]:
            go(1)

    draw_field(dt)
    t = now / 1000
    private = False
    try:
        private = badge.upside_down()
    except Exception:
        private = False
    if private:
        draw_private()
    else:
        SCREENS[index](t)
        if not show_mode:
            centred("paused - SELECT to resume the show", H - 14, P["faint"])
    if now < take_until:
        draw_take()
    if swapper.busy:
        draw_swap()
    elif swapper.message and now - swapper.mode_at < 3000:
        centred(swapper.message, H - 30, P["dim"])
    update_leds()


def on_exit():
    badge.caselights(0)
    swapper.close()
    save_stats()


run(update)
