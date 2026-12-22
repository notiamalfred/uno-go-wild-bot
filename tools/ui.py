#!/usr/bin/python3
"""Host-side virtual pointer for Waydroid UI (uses /dev/uinput; no root needed here)."""
import argparse, fcntl, os, struct, time

import evdev
from evdev import AbsInfo, UInput, ecodes as e

SCREEN_W = 2880
SCREEN_H = 1800


def open_uinput():
    return UInput(
        {
            e.EV_ABS: [
                (e.ABS_X, AbsInfo(0, 0, SCREEN_W, 0, 0, 0)),
                (e.ABS_Y, AbsInfo(0, 0, SCREEN_H, 0, 0, 0)),
            ],
            e.EV_KEY: [e.BTN_LEFT],
        },
        name="uno-go-wild-pointer",
        bustype=0x03,
        vendor=0x1d6b,
        product=0x0101,
        version=1,
    )


def move(ui, x, y):
    ui.write(e.EV_ABS, e.ABS_X, int(x))
    ui.write(e.EV_ABS, e.ABS_Y, int(y))
    ui.syn()


def click(ui, x, y, settle=0.25, hold=0.08):
    move(ui, x, y)
    time.sleep(settle)
    ui.write(e.EV_KEY, e.BTN_LEFT, 1)
    ui.syn()
    time.sleep(hold)
    ui.write(e.EV_KEY, e.BTN_LEFT, 0)
    ui.syn()
    time.sleep(settle)


def swipe(ui, x1, y1, x2, y2, steps=30, duration=0.4):
    move(ui, x1, y1)
    time.sleep(0.1)
    ui.write(e.EV_KEY, e.BTN_LEFT, 1)
    ui.syn()
    for i in range(1, steps + 1):
        t = i / steps
        move(ui, x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        time.sleep(duration / steps)
    ui.write(e.EV_KEY, e.BTN_LEFT, 0)
    ui.syn()
    time.sleep(0.2)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("click"); c.add_argument("x", type=float); c.add_argument("y", type=float)
    s = sub.add_parser("swipe"); [s.add_argument(a, type=float) for a in ("x1", "y1", "x2", "y2")]
    m = sub.add_parser("move"); m.add_argument("x", type=float); m.add_argument("y", type=float)
    args = ap.parse_args()
    ui = open_uinput()
    try:
        time.sleep(0.4)
        if args.cmd == "click":
            click(ui, args.x, args.y)
        elif args.cmd == "move":
            move(ui, args.x, args.y)
        elif args.cmd == "swipe":
            swipe(ui, args.x1, args.y1, args.x2, args.y2)
    finally:
        ui.close()


if __name__ == "__main__":
    main()
