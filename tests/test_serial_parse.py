from __future__ import annotations

from collections import deque

import pytest

from drumcoach.dataio.schema import HitEvent, ImuEvent
from drumcoach.sensors.base import StatusEvent
from drumcoach.sensors.serial_source import SerialHitSource, parse_serial_line


def test_parse_hit_jsonl_bytes() -> None:
    event = parse_serial_line(
        b'{"type":"hit","ts_ms":123456,"pad":"center","peak":1820}\r\n'
    )

    assert isinstance(event, HitEvent)
    assert event.ts_ms == 123456
    assert event.source == "serial"
    assert event.pad == "center"
    assert event.peak == 1820.0
    assert event.raw == {
        "type": "hit",
        "ts_ms": 123456,
        "pad": "center",
        "peak": 1820,
    }


def test_parse_imu_and_status_records() -> None:
    imu = parse_serial_line(
        '{"type":"imu","ts_ms":123460,"roll":12.3,"pitch":-4.1,'
        '"gx":10.5,"gz":120.4,"ax":0.01,"az":0.98}'
    )
    status = parse_serial_line(
        '{"type":"status","ts_ms":123500,"message":"ready"}'
    )

    assert isinstance(imu, ImuEvent)
    assert imu.roll == pytest.approx(12.3)
    assert imu.pitch == pytest.approx(-4.1)
    assert imu.yaw is None
    assert imu.gz == pytest.approx(120.4)
    assert isinstance(status, StatusEvent)
    assert status.message == "ready"


@pytest.mark.parametrize(
    "line",
    [
        b"",
        b"not-json\n",
        b"[]\n",
        b'{"type":"hit"}\n',
        b'{"type":"hit","ts_ms":-1}\n',
        b'{"type":"hit","ts_ms":true}\n',
        b'{"type":"unknown","ts_ms":1}\n',
        b"\xff\xfe\n",
    ],
)
def test_parse_invalid_records_returns_none(line: bytes) -> None:
    assert parse_serial_line(line) is None


def test_invalid_optional_values_do_not_discard_an_event() -> None:
    hit = parse_serial_line(
        '{"type":"hit","ts_ms":"10","peak":"bad","force_level":"LOUD"}'
    )
    imu = parse_serial_line(
        '{"type":"imu","ts_ms":11,"roll":"NaN","gx":"12.5"}'
    )

    assert isinstance(hit, HitEvent)
    assert hit.peak is None
    assert hit.force_level is None
    assert isinstance(imu, ImuEvent)
    assert imu.roll is None
    assert imu.gx == pytest.approx(12.5)


class FakeSerial:
    def __init__(self, lines: list[bytes]) -> None:
        self.lines = deque(lines)
        self.is_open = True
        self.writes: list[bytes] = []

    @property
    def in_waiting(self) -> int:
        return len(self.lines)

    def readline(self) -> bytes:
        return self.lines.popleft() if self.lines else b""

    def close(self) -> None:
        self.is_open = False

    def write(self, value: bytes) -> int:
        self.writes.append(value)
        return len(value)

    def open(self) -> None:
        self.is_open = True


def test_serial_source_maps_device_uptime_to_game_time() -> None:
    transport = FakeSerial(
        [
            b'{"type":"hit","ts_ms":123456,"peak":1000}\n',
            b'{"type":"imu","ts_ms":123466,"roll":4}\n',
        ]
    )
    source = SerialHitSource("FAKE", serial_instance=transport).start()

    events = source.poll(now_ms=250)

    assert [event.ts_ms for event in events] == [250, 260]
    assert events[0].raw["ts_ms"] == 123456
    assert events[1].raw["ts_ms"] == 123466


def test_serial_source_reanchors_after_device_clock_moves_backwards() -> None:
    transport = FakeSerial([b'{"type":"hit","ts_ms":1000}\n'])
    source = SerialHitSource("FAKE", serial_instance=transport).start()
    assert source.poll(now_ms=40)[0].ts_ms == 40

    transport.lines.append(b'{"type":"hit","ts_ms":10}\n')
    rebooted = source.poll(now_ms=500)[0]

    assert rebooted.ts_ms == 500
    assert rebooted.raw["ts_ms"] == 10


def test_serial_source_skips_bad_lines_without_crashing() -> None:
    transport = FakeSerial(
        [b"bad\n", b'{"type":"hit","ts_ms":1,"peak":500}\n']
    )
    source = SerialHitSource("FAKE", serial_instance=transport).start()

    events = source.poll(now_ms=0)

    assert len(events) == 1
    assert source.invalid_line_count == 1
    assert source.last_error is None


def test_serial_source_writes_led_jsonl_on_shared_connection() -> None:
    transport = FakeSerial([])
    source = SerialHitSource("FAKE", serial_instance=transport).start()

    sent = source.write_json(
        {"cmd": "led", "color": "purple", "effect": "pulse", "duration_ms": 300}
    )

    assert sent is True
    assert transport.writes == [
        b'{"cmd":"led","color":"purple","effect":"pulse","duration_ms":300}\n'
    ]
    assert source.last_error is None
