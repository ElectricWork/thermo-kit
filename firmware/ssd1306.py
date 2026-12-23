# SSD1306 OLED (128x64, I2C) 最小ドライバ
import framebuf


class SSD1306_I2C(framebuf.FrameBuffer):
    def __init__(self, width, height, i2c, addr=0x3C):
        self.width = width
        self.height = height
        self.i2c = i2c
        self.addr = addr
        self.pages = height // 8
        self.buffer = bytearray(self.pages * width)
        super().__init__(self.buffer, width, height, framebuf.MONO_VLSB)
        self.init_display()

    def cmd(self, c):
        self.i2c.writeto(self.addr, bytes((0x80, c)))

    def init_display(self):
        for c in (
            0xAE,                    # 表示OFF
            0x20, 0x00,              # 水平アドレッシング
            0x40,                    # 開始ライン0
            0xA1,                    # 左右反転(正しい向き)
            0xA8, self.height - 1,   # マルチプレクス比
            0xC8,                    # 上下反転(正しい向き)
            0xD3, 0x00,              # 表示オフセット
            0xDA, 0x12 if self.height == 64 else 0x02,
            0xD5, 0xF0,              # クロック(最大。カメラ撮影時のちらつき対策)
            0xD9, 0xF1,              # プリチャージ
            0xDB, 0x30,              # VCOMH
            0x81, 0xCF,              # コントラスト
            0xA4,                    # RAM内容を表示
            0xA6,                    # 通常表示
            0x8D, 0x14,              # チャージポンプON
            0xAF,                    # 表示ON
        ):
            self.cmd(c)
        self.fill(0)
        self.show()

    def contrast(self, v):
        self.cmd(0x81)
        self.cmd(v)

    def invert(self, on):
        self.cmd(0xA7 if on else 0xA6)

    def poweroff(self):
        self.cmd(0xAE)

    def poweron(self):
        self.cmd(0xAF)

    def show(self):
        for c in (0x21, 0, self.width - 1, 0x22, 0, self.pages - 1):
            self.cmd(c)
        self.i2c.writevto(self.addr, (b"\x40", self.buffer))
