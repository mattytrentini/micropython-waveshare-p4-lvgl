"""GT911 probe independent of LVGL/display; no touch required to run.

No reset/IRQ drive or controller configuration rewrite. A press produces
(tracking_id, x, y, contact_size) records; release prints an empty tuple.
The probe owns I2C0. In an existing application pass its shared I2C to GT911
instead, and do not deinitialize that borrowed bus when closing the driver.
"""

from machine import I2C, Pin
from time import sleep_ms
from waveshare_p4.gt911 import GT911


def main():
    i2c = I2C(0, sda=Pin(7), scl=Pin(8), freq=400000)
    touch = None
    try:
        print("I2C0 addresses:", [hex(address) for address in i2c.scan()])
        touch = GT911(i2c, address=0x5D)
        print("GT911 product ID:", touch.product_id())
        print("Polling without reset/config writes; CTRL-C stops.")
        previous = None
        while True:
            points = touch.poll()
            if points != previous:
                print(points)
                previous = points
            sleep_ms(20)
    finally:
        try:
            if touch is not None:
                touch.deinit()
        finally:
            i2c.deinit()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
