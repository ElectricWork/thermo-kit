# AHT20(温度・湿度) + BMP280(気圧) ドライバ
import time


class AHT20:
    ADDR = 0x38

    def __init__(self, i2c):
        self.i2c = i2c
        time.sleep_ms(40)
        if i2c.readfrom(self.ADDR, 1)[0] & 0x18 != 0x18:
            i2c.writeto(self.ADDR, b"\xBE\x08\x00")
            time.sleep_ms(10)

    def read(self):
        # (温度℃, 湿度%) を返す
        self.i2c.writeto(self.ADDR, b"\xAC\x33\x00")
        time.sleep_ms(80)
        for _ in range(10):
            d = self.i2c.readfrom(self.ADDR, 7)
            if not d[0] & 0x80:
                break
            time.sleep_ms(10)
        else:
            raise OSError("AHT20 busy")
        crc = 0xFF
        for b in d[:6]:
            crc ^= b
            for _ in range(8):
                crc = ((crc << 1) ^ 0x31) & 0xFF if crc & 0x80 else crc << 1
        if crc != d[6]:
            raise OSError("AHT20 crc")
        h = (d[1] << 12) | (d[2] << 4) | (d[3] >> 4)
        t = ((d[3] & 0x0F) << 16) | (d[4] << 8) | d[5]
        return t * 200 / 1048576 - 50, h * 100 / 1048576


class BMP280:
    def __init__(self, i2c):
        self.i2c = i2c
        found = i2c.scan()
        for a in (0x77, 0x76):
            if a in found:
                self.addr = a
                break
        else:
            raise OSError("BMP280 not found")
        c = i2c.readfrom_mem(self.addr, 0x88, 24)
        v = [c[i] | (c[i + 1] << 8) for i in range(0, 24, 2)]
        # T1とP1だけ符号なし、残りは符号つき16bit
        self.cal = [x if i in (0, 3) or x < 32768 else x - 65536
                    for i, x in enumerate(v)]
        i2c.writeto_mem(self.addr, 0xF5, b"\x90")  # 500ms間隔、フィルタ16
        i2c.writeto_mem(self.addr, 0xF4, b"\x57")  # 温度x2、気圧x16、連続測定
        time.sleep_ms(100)

    def read(self):
        # 気圧 hPa を返す
        d = self.i2c.readfrom_mem(self.addr, 0xF7, 6)
        return self.compensate((d[3] << 12) | (d[4] << 4) | (d[5] >> 4),
                               (d[0] << 12) | (d[1] << 4) | (d[2] >> 4))

    def compensate(self, adc_t, adc_p):
        # データシートの64bit整数式(RP2040の小数は精度が足りないため整数で計算)
        t1, t2, t3, p1, p2, p3, p4, p5, p6, p7, p8, p9 = self.cal
        a = (((adc_t >> 3) - (t1 << 1)) * t2) >> 11
        b = ((((adc_t >> 4) - t1) ** 2 >> 12) * t3) >> 14
        v1 = a + b - 128000
        v2 = v1 * v1 * p6 + ((v1 * p5) << 17) + (p4 << 35)
        v1 = ((v1 * v1 * p3) >> 8) + ((v1 * p2) << 12)
        v1 = (((1 << 47) + v1) * p1) >> 33
        if v1 == 0:
            raise OSError("BMP280 calibration")
        p = (((1048576 - adc_p) << 31) - v2) * 3125 // v1
        v1 = (p9 * (p >> 13) * (p >> 13)) >> 25
        v2 = (p8 * p) >> 19
        return (((p + v1 + v2) >> 8) + (p7 << 4)) / 25600
