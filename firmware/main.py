# 温湿度・気圧計  電源を入れると画面が自動で切り替わる
#   ボタンを押す : 次の画面に切り替えて、その画面で固定
#   ボタン長押し : 自動切り替えに戻る
import time
from machine import Pin, I2C
import ssd1306
from sensors import AHT20, BMP280

# ---- 設定(変えたいときはここだけ直す) ----
TEMP_OFFSET = 0.0     # 温度の補正(℃)。高めに出るなら -0.5 など
ALTITUDE_M = 0        # 標高(m)。入れると天気予報と同じ海面気圧で表示
MAIN_SEC = 8          # 温度・湿度画面の表示秒数
GRAPH_SEC = 5         # グラフ画面の表示秒数
BRIGHTNESS = 0x8F     # 画面の明るさ 0x00〜0xFF
PIN_OLED_SDA, PIN_OLED_SCL = 26, 27
PIN_SENS_SDA, PIN_SENS_SCL = 28, 29
PIN_BUTTON = 14       # もう片方の足はGNDへ
LONG_MS = 800         # 長押しと判定する時間

W, H = 128, 64


def open_oled():
    i2c = I2C(1, sda=Pin(PIN_OLED_SDA), scl=Pin(PIN_OLED_SCL), freq=400000)
    while True:           # OLEDの線が抜けていたら、つながるまで待つ
        try:
            addr = 0x3D if 0x3D in i2c.scan() else 0x3C
            o = ssd1306.SSD1306_I2C(W, H, i2c, addr=addr)
            o.contrast(BRIGHTNESS)
            return o
        except OSError:
            time.sleep_ms(500)


oled = open_oled()


# ---- センサー ----
class Station:
    def __init__(self):
        self.aht = self.bmp = None

    def read(self):
        # 読めなければ OSError。線を挿し直せば次の回で復帰する
        try:
            if self.aht is None:
                i2c = I2C(0, sda=Pin(PIN_SENS_SDA), scl=Pin(PIN_SENS_SCL), freq=100000)
                self.bmp = BMP280(i2c)
                self.aht = AHT20(i2c)
            t, h = self.aht.read()
            p = self.bmp.read()
        except OSError:
            self.aht = self.bmp = None
            raise
        p /= (1 - ALTITUDE_M / 44330) ** 5.255
        return t + TEMP_OFFSET, h, p


# ---- 履歴(最大24時間) ----
# 最初は約6秒ごとに記録し、いっぱいになるたびに半分に間引いて間隔を2倍にする
class History:
    N = 120
    MAX_MS = 720000       # 12分 x 120点 = 24時間

    def __init__(self):
        self.step = self.MAX_MS // 128
        self.data = ([], [], [])
        self.last = None

    def add(self, now, values):
        if self.last is not None and time.ticks_diff(now, self.last) < self.step:
            return
        self.last = now
        if len(self.data[0]) >= self.N:
            if self.step < self.MAX_MS:
                self.step *= 2
                self.data = tuple(d[1::2] for d in self.data)
            else:
                for d in self.data:
                    d.pop(0)
        for d, v in zip(self.data, values):
            d.append(v)

    def span(self):
        m = len(self.data[0]) * self.step // 60000
        return "{}h".format(m // 60) if m >= 60 else "{}min".format(max(m, 1))


# ---- 大きい数字(7セグ風) ----
SEG = {"0": 0x3F, "1": 0x06, "2": 0x5B, "3": 0x4F, "4": 0x66, "5": 0x6D,
       "6": 0x7D, "7": 0x07, "8": 0x7F, "9": 0x6F, "-": 0x40}


def big(s, x, y, w, h, t):
    # 描いたあとの右端のxを返す
    f = oled.fill_rect
    m = (h - t) // 2
    for c in s:
        if c == ".":
            f(x, y + h - t, t, t, 1)
            x += t + 2
            continue
        b = SEG[c]
        if b & 1:
            f(x, y, w, t, 1)
        if b & 2:
            f(x + w - t, y, t, m + t, 1)
        if b & 4:
            f(x + w - t, y + m, t, h - m, 1)
        if b & 8:
            f(x, y + h - t, w, t, 1)
        if b & 16:
            f(x, y + m, t, h - m, 1)
        if b & 32:
            f(x, y, t, m + t, 1)
        if b & 64:
            f(x, y + m, w, t, 1)
        x += w + 2
    return x


def celsius(x, y):
    oled.rect(x, y, 3, 3, 1)
    oled.text("C", x + 4, y, 1)


def center(s, y):
    oled.text(s, (W - len(s) * 8) // 2, y, 1)


# ---- 画面 ----
def page_main(v):
    t, h, _ = v
    oled.text("TEMP", 0, 0, 1)
    oled.text("HUMID", 80, 0, 1)
    s = "{:.1f}".format(t)
    if len(s) > 4:                 # -10.0以下は小数を省く
        s = "{:.0f}".format(t)
    x = big(s, 0, 14, 16, 32, 4)
    celsius(x, 14)
    s = "{:.0f}".format(h)
    x = big(s, 80 if len(s) < 3 else 74, 14, 16 if len(s) < 3 else 12, 32, 4)
    oled.text("%", x, 14, 1)
    oled.hline(0, 51, W, 1)
    center("DRY" if h < 40 else "HUMID" if h > 60 else "GOOD", 56)


def graph(d, min_range):
    # 下半分にグラフ。変化が小さいときに揺れを拡大しすぎないよう最小幅を持たせる
    top, bottom = 28, 62
    lo, hi = min(d), max(d)
    if hi - lo < min_range:
        mid = (hi + lo) / 2
        lo, hi = mid - min_range / 2, mid + min_range / 2
    for x in range(0, W, 4):
        oled.pixel(x, 63, 1)
    px = py = None
    x0 = W - len(d)                # 右端が現在
    for i, v in enumerate(d):
        y = bottom - int((v - lo) * (bottom - top) / (hi - lo) + 0.5)
        x = x0 + i
        if px is None:
            oled.pixel(x, y, 1)
        else:
            oled.line(px, py, x, y, 1)
        px, py = x, y


def page_graph(label, value, unit, d, min_range, span):
    oled.text(label, 0, 0, 1)
    oled.text(span, 0, 12, 1)
    n = sum(5 if c == "." else 12 for c in value)
    x = big(value, 102 - n, 0, 10, 20, 3)
    if unit == "C":
        celsius(x, 0)
    else:
        oled.text(unit, x, 0, 1)
    graph(d, min_range)


def draw(page, v, hist):
    oled.fill(0)
    d = hist.data
    if page == 0:
        page_main(v)
    elif page == 1:
        page_graph("TEMP", "{:.1f}".format(v[0]), "C", d[0], 2, hist.span())
    elif page == 2:
        page_graph("HUMID", "{:.0f}".format(v[1]), "%", d[1], 10, hist.span())
    else:
        page_graph("PRES", "{:.0f}".format(v[2]), "hPa", d[2], 4, hist.span())
    oled.show()


def draw_error():
    oled.fill(0)
    center("SENSOR ERROR", 16)
    center("CHECK WIRES", 36)
    oled.show()


# ---- ボタン ----
class Button:
    # センサー測定中に押されても取りこぼさないよう、割り込みで記録する
    def __init__(self):
        self.pin = Pin(PIN_BUTTON, Pin.IN, Pin.PULL_UP)
        self.edge = self.down = time.ticks_ms()
        self.pressed = False
        self.held = True           # 長押し判定済みかどうか
        self.pin.irq(self._irq, Pin.IRQ_FALLING | Pin.IRQ_RISING)

    def _irq(self, pin):
        now = time.ticks_ms()
        if pin.value() == 0 and time.ticks_diff(now, self.edge) > 30:
            self.down = now
            self.pressed = True
            self.held = False
        self.edge = now

    def short(self):
        p, self.pressed = self.pressed, False
        return p

    def long(self):
        if self.held or self.pin.value():
            return False
        if time.ticks_diff(time.ticks_ms(), self.down) < LONG_MS:
            return False
        self.held = True
        return True


def draw_auto():
    oled.fill(0)
    center("AUTO", 28)
    oled.show()
    time.sleep_ms(600)


def main():
    global oled
    st, hist, btn = Station(), History(), Button()
    page, auto, v = 0, True, None
    since = time.ticks_ms()
    measured = None
    while True:
        now = time.ticks_ms()
        redraw = False
        if measured is None or time.ticks_diff(now, measured) >= 1000:
            measured = now
            try:
                v = st.read()
                hist.add(now, v)
            except OSError:
                v = None
            redraw = True
        try:
            if btn.short():
                page, auto, redraw = (page + 1) % 4, False, True
            if btn.long():
                draw_auto()
                page, auto, redraw = 0, True, True
                since = time.ticks_ms()
            elif auto and time.ticks_diff(now, since) >= (MAIN_SEC if page == 0 else GRAPH_SEC) * 1000:
                page, since, redraw = (page + 1) % 4, now, True
            if redraw:
                draw(page, v, hist) if v else draw_error()
        except OSError:
            oled = open_oled()
        time.sleep_ms(20)


if __name__ == "__main__":
    main()
