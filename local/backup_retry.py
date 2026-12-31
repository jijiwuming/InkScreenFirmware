#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
持续监听 + 断点续传 + 逐块重试的整片备份工具。
复用上游 scripts/TLSR825xComFlasher.py 的协议函数，不改动上游文件。

用法:
  python local/backup_retry.py <COMx> <outfile> [baud] [listen_sec]

特性:
  - 持续监听: 价签何时上电都能在 1~2 秒内自动同步
  - 断点续传: 从中断的地址继续，不重头读
  - 掉电恢复: 读取中若芯片失联，自动回到监听状态等待重新上电
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import serial
import TLSR825xComFlasher as F


def read_chunk(sp, offset, n, retries=6):
    """读一块 flash，失败返回 None。"""
    for attempt in range(retries):
        F.rd_sws_wr_addr_usbcom(sp, 0x0b3, bytearray([0x80]))
        F.rd_sws_wr_addr_usbcom(sp, 0x0d, bytearray([0x00]))
        F.rd_sws_wr_addr_usbcom(sp, 0x0c, bytearray([0x03, (offset >> 16) & 0xffff, (offset >> 8) & 0xff, offset & 0xff, 0]))
        F.rd_sws_wr_addr_usbcom(sp, 0x0d, bytearray([0x0a]))
        data = F.sws_read_data(sp, 0x0c, n)
        F.rd_sws_wr_addr_usbcom(sp, 0x0d, bytearray([0x01]))
        F.rd_sws_wr_addr_usbcom(sp, 0x0b3, bytearray([0x00]))
        if data is not None and len(data) == n:
            return bytearray(data)
        time.sleep(0.05)
    return None


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else "COM7"
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "firmware", "backup_orig.bin")
    baud = int(sys.argv[3]) if len(sys.argv) > 3 else 460800
    listen_sec = int(sys.argv[4]) if len(sys.argv) > 4 else 600
    total = 0x80000
    chunk = 0x100

    start = 0
    if os.path.exists(out):
        sz = os.path.getsize(out)
        start = sz - (sz % chunk)
    print("output: %s" % out)
    print("resume from 0x%06x, total 0x%06x, listen %ds" % (start, total, listen_sec), flush=True)

    sp = serial.Serial(port, baud)
    sp.timeout = 0.1
    sp.reset_input_buffer()

    F.debug = False
    deadline = time.time() + listen_sec
    synced = False
    offset = start

    f = open(out, "r+b" if start > 0 else "wb")
    f.seek(start)
    try:
        while offset < total and time.time() < deadline:
            if not synced:
                # 失联后先快速重同步；失败再走 5 秒长窗口等芯片上电
                sp.timeout = 0.03
                ok = F.set_sws_auto_speed(sp)
                if not ok:
                    F.activate(sp, 5000)
                    ok = F.set_sws_auto_speed(sp)
                sp.timeout = 0.1
                if not ok:
                    time.sleep(0.05)
                    continue
                synced = True
                print("\n[sync] chip responded at 0x%06x" % offset, flush=True)

            n = min(chunk, total - offset)
            print("\rRead from 0x%06x..." % offset, end="", flush=True)
            data = read_chunk(sp, offset, n)
            if data is None:
                print("\n[loss] no response at 0x%06x, back to listen..." % offset, flush=True)
                synced = False
                continue
            f.write(data)
            f.flush()
            offset += n
    finally:
        f.close()

    sz = os.path.getsize(out)
    print("\nresult: offset=0x%06x size=%d (0x%x)" % (offset, sz, sz), flush=True)
    return 0 if offset >= total else 1


if __name__ == "__main__":
    sys.exit(main())
