# 温湿度計キット(RP2040-Zero + OLED + AHT20/BMP280)

線を5本つなぐだけで完成する、温度・湿度・気圧計のキットです。

![完成写真](hero.jpg)

- 説明書(Web版):https://electricwork.github.io/thermo-kit/manual/

## 中身

| フォルダ | 内容 |
|---|---|
| `manual/` | Web説明書(GitHub Pagesで公開) |
| `firmware/` | 本体に入っているMicroPythonのプログラム |

## 配線

| 部品 | ピン | RP2040-Zero |
|---|---|---|
| OLED | GND / VDD | GND / 3V3 |
| OLED | SCK | GP27 |
| OLED | SDA | GP26 |
| センサー | GND / VDD | GND / 3V3 |
| センサー | SDA | GP28 |
| センサー | SCL | GP29 |
| ボタン | 片方 / もう片方 | GP14 / GND |

## 書き込み方

1. [MicroPython(RPI_PICO)](https://micropython.org/download/RPI_PICO/) の `.uf2` を、BOOTボタンを押しながらUSBを挿して出てくる `RPI-RP2` ドライブにコピー
2. `pip install mpremote`
3. `firmware` フォルダで以下を実行

```
mpremote cp ssd1306.py sensors.py main.py : + reset
```

## 改造

[Thonny](https://thonny.org/) で本体の `main.py` を開くと、先頭の「設定」で温度の補正、標高、明るさ、表示秒数を変えられます。
