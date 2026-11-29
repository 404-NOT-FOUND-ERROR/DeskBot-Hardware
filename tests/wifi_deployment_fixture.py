"""Synthetic ESP images and Flash for portable installation/recovery tests."""
import hashlib
import struct
from pathlib import Path

from protocol.studio_resource_package import TABLE_SHA


def partition_table():
    # Generic N32R16 table only; this fixture contains no device or NVS data.
    raw = (Path(__file__).parent / 'fixtures/wifi-deployment/partition-table.bin').read_bytes()
    if len(raw) != 4096 or hashlib.sha256(raw[:0xc00]).hexdigest() != TABLE_SHA:
        raise ValueError('test partition table differs from the public layout')
    return raw


def image(marker):
    payload = bytearray(512)
    struct.pack_into('<I', payload, 0, 0xABCD5432)
    version = ('fixture-' + marker).encode('ascii')
    payload[16:16 + len(version)] = version
    payload[144:176] = hashlib.sha256(marker.encode('ascii')).digest()
    header = bytearray(24)
    header[0], header[1], header[2], header[3], header[23] = 0xE9, 1, 3, 5 << 4, 1
    raw = bytes(header) + struct.pack('<II', 0x3C000020, len(payload)) + bytes(payload)
    checksum = 0xEF
    for value in payload:
        checksum ^= value
    raw += bytes((len(raw) | 15) - len(raw)) + bytes([checksum])
    return raw + hashlib.sha256(raw).digest()


def snapshot():
    raw = bytearray(b'\xff' * 0x2000000)
    raw[0x8000:0x9000] = partition_table()
    original = image('original')
    raw[0x10000:0x10000 + len(original)] = original
    return bytes(raw), original, image('candidate')
