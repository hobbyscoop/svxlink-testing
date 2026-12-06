"""Offline EchoLink peer, run inside the SvxLink container on 127.0.0.2.

Sends RTCP SDES and real GSM RTP voice packets to ModuleEchoLink on 127.0.0.1.
Writing 'on' or 'off' to /tmp/echolink-tone controls its 600 Hz audio stream.
No directory server, credentials, or public network is used.
"""
import ctypes
import math
from pathlib import Path
import socket
import struct
import time


def sdes():
    name = b"TEST-L         Offline test peer"
    items = b"\x01\x08CALLSIGN" + bytes((2, len(name))) + name + b"\x08\x00\x00"
    body = b"\0" * 4 + items
    body += b"\0" * (-len(body) % 4)
    return struct.pack("!BBHI", 0xC0, 201, 1, 0) + struct.pack(
        "!BBH", 0xC1, 202, len(body) // 4
    ) + body


def main():
    gsm = ctypes.CDLL("libgsm.so.1")
    gsm.gsm_create.restype = ctypes.c_void_p
    gsm.gsm_encode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_short),
                              ctypes.POINTER(ctypes.c_ubyte)]
    gsm.gsm_destroy.argtypes = [ctypes.c_void_p]
    encoder = gsm.gsm_create()
    if not encoder:
        raise RuntimeError("gsm_create failed")
    audio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    control = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    audio.bind(("127.0.0.2", 5198))
    control.bind(("127.0.0.2", 5199))
    command = Path("/tmp/echolink-tone")
    command.write_text("off")
    next_control = next_audio = 0
    seq = offset = 0
    try:
        while True:
            now = time.monotonic()
            if now >= next_control:
                control.sendto(sdes(), ("127.0.0.1", 5199))
                next_control = now + 1
            if now >= next_audio:
                if command.read_text().strip() == "on":
                    payload = bytearray()
                    for _ in range(4):
                        samples = (ctypes.c_short * 160)(*[
                            int(10000 * math.sin(2 * math.pi * 600 * (offset + i) / 8000))
                            for i in range(160)
                        ])
                        frame = (ctypes.c_ubyte * 33)()
                        gsm.gsm_encode(encoder, samples, frame)
                        payload.extend(frame)
                        offset += 160
                    packet = struct.pack("!BBHII", 0xC0, 3, seq, 0, 0) + payload
                    audio.sendto(packet, ("127.0.0.1", 5198))
                    seq = (seq + 1) % 65536
                next_audio = now + 0.08
            time.sleep(0.005)
    finally:
        gsm.gsm_destroy(encoder)
        audio.close()
        control.close()


if __name__ == "__main__":
    main()
