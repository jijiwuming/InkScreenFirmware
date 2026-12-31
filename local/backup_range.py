#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
区间备份工具：只读取 [start, end) 这一段 flash，用于快速保存单块板子的
MAC/晶振校准/屏参数等尾部数据（0x76000~0x80000，约 40KB）。

用法:
  python local/backup_range.py <COMx> <outfile> <start_hex> <end_hex> [baud] [listen_sec]

示例:
  python local/backup_range.py COM7 firmware/backup2_tail.bin 0x76000 0x80000 460800 60
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import serial
import TLSR825xComFlasher as F


def read_chunk(sp, offset, n, retries=6):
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
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "firmware", "backup2_tail.bin")
    start = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x76000
    end = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0x80000
    baud = int(sys.argv[5]) if len(sys.argv) > 5 else 460800
    listen_sec = int(sys.argv[6]) if len(sys.argv) > 6 else 60
    chunk = 0x100

    # 已存在且长度合理则断点续传（文件内偏移 = addr - start）
    done = 0
    if os.path.exists(out):
        sz = os.path.getsize(out)
        if sz <= (end - start):
            done = sz - (sz % chunk)
    offset = start + done
    print("output: %s" % out)
    print("range 0x%06x-0x%06x, resume from 0x%06x, listen %ds" % (start, end, offset, listen_sec), flush=True)

    sp = serial.Serial(port, baud)
    sp.timeout = 0.1
    sp.reset_input_buffer()

    F.debug = False
    deadline = time.time() + listen_sec
    synced = False

    f = open(out, "r+b" if done > 0 else "wb")
    f.seek(done)
    try:
        while offset < end and time.time() < deadline:
            if not synced:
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

            n = min(chunk, end - offset)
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
    return 0 if offset >= end else 1


if __name__ == "__main__":
    sys.exit(main())
