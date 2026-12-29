# Gizwits LAN protocol: Python port reference

This document records the behaviour to be ported from `@heatzy/local` 0.3.0.
It is a compatibility reference, not a claim that the Python implementation is
complete. The generic transport originated in
[Apollon77/node-ph803w](https://github.com/Apollon77/node-ph803w); the JavaScript
implementation and its protocol reference are at
[heatzy-local-js](https://github.com/heatzy-labs/heatzy-local-js).

## Transport

Discovery uses UDP broadcast to port 12414. Local sessions use TCP port 12416.
Frames start with `00 00 00 03`, followed by a varint length and a body:

```text
00 00 00 03 | body length (varint) | 00 | command (2 bytes, big endian) | payload
```

The length includes the flag, command and payload. TCP is a byte stream: frames
can arrive in fragments or together, so retain incomplete bytes until the full
frame is available. Reject malformed lengths and flags without interpreting a
partial frame as a complete message.

| Operation | Request | Response |
| --- | --- | --- |
| Discovery | `0003` | `0004` |
| Request passcode | `0006` | `0007` |
| Login | `0008` | `0009` |
| Heartbeat | `0015` | `0016` |
| Read state | `0090`, payload `02` | `0091` |
| Control | `0093` | `0094` or a state report |

The JS discovery request is `0000000303000003`. Its response contains
length-prefixed device ID, MAC, firmware and product key, followed by MCU
attributes and zero-terminated server and version strings. The device's
reported source IP is used as its address.

The passcode response contains a two-byte big-endian length and passcode bytes.
The login request includes a two-byte length and those bytes; a login response
starting with `00` indicates success. A state response `0091` contains a P0
action byte and product-specific state bytes; action `04` denotes a spontaneous
report, while the reference fixture for a requested read uses `03`. An extended
control response `0094` starts with a four-byte big-endian sequence number.
On the tested Pilote C3, a `0094` response can have flag `01` instead of `00`;
its remaining contents include a length-prefixed device identifier.
Some firmware does not send a formal control acknowledgement: receiving an
unrelated frame does not establish that a requested change was applied.

## Pilote C3

The product key is `46409c7f29d4411c85a3a46e5ee3703e`. The JavaScript codec
decodes 96 state bytes, optionally preceded by the action byte. Byte 0 contains
the mode in its three low bits: `cft`, `eco`, `fro`, `stop`, `cft1`, `cft2`
for values 0 through 5. Bytes 1–84 contain the seven days of twelve program
blocks. Bytes 85–89 and 91 contain, respectively, `derog_mode`, `derog_time`,
`lock_switch`, `time_week`, `time_hour` and `timer_switch`; byte 90 is unused
by the codec.

A control payload consists of action `01`, a 12-byte attribute mask and 96
value bytes. Attribute `n` uses bit `n % 8` in mask byte `11 - n // 8` and its
value is placed at offset `n` within the value array. The `0093` body places a
four-byte big-endian sequence before this payload. See the JavaScript codec for
validation rules and aliases until the Python implementation is complete.

## Reference vectors and limits

[`tests/fixtures/pilote_soc_c3.json`](tests/fixtures/pilote_soc_c3.json)
reproduces frames and expected results from the JavaScript C3 tests, including
the source firmware. Its JSON values use hex strings for complete frames. The
vectors cover state reports and a frost-mode request; they do not validate every
command, firmware or network condition. Generic request vectors in
[`tests/fixtures/transport.json`](tests/fixtures/transport.json) are copied
from the JavaScript implementation and are not device captures.
