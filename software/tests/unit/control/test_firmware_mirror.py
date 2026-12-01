# tests/unit/control/test_firmware_mirror.py
"""The host/firmware protocol mirror, checked instead of trusted.

_def.py's command IDs, status codes, valve states, loop types and a handful of
scalars must match the firmware headers by hand -- both CLAUDE.md files call
the mirror critical, but until this test nothing failed when it drifted.
These tests parse the C++ headers directly (a regex is enough: the enums and
defines involved are flat integer literals) and compare.

When one of these fails, the fix is never "edit the test": change both sides
together, and remember the rig only picks up the firmware half after a
reflash (`pio run -e <target> -t upload`).

Deliberate asymmetries, so failures mean something:
- CMD_SET and COMMAND_STATUS must match the firmware enums exactly, both
  directions -- an opcode or status either side lacks is a wire protocol
  mismatch.
- VALVE_POSITIONS: every state the firmware names must match, but Python may
  name extra masks (SET_SOLENOID_VALVES accepts any uint16; the extras are
  named data, not opcodes). The extras are still pinned to an explicit list
  so a new one cannot appear unreviewed.
- The 15-byte command length (MCU_CMD_LENGTH) has no named firmware constant
  to compare against -- onPacketReceived just indexes the buffer -- so only
  the 30-byte reply length is mirrored here.
"""

import re
from pathlib import Path

import pytest

from fluidics.control import _def
from fluidics.control._def import CMD_SET, COMMAND_STATUS, MCU_CONSTANTS, VALVE_POSITIONS

FIRMWARE = Path(__file__).resolve().parents[4] / "firmware"


def _read(header):
    text = (FIRMWARE / header).read_text()
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def parse_enum(header, enum_name):
    """name -> value for a flat C++ enum.

    Every member must carry an explicit `= value`: all the mirrored enums do,
    and for wire-protocol constants an implicit member is exactly the kind of
    change that deserves to fail loudly here and be written out, not silently
    auto-numbered by a test.
    """
    body = re.search(rf"enum\s+{enum_name}\s*(?::\s*\w+\s*)?\{{(.*?)\}}",
                     _read(header), re.S)
    assert body, f"enum {enum_name} not found in firmware/{header}"
    values = {}
    for entry in body.group(1).split(","):
        entry = entry.strip()
        if not entry:
            continue
        name, eq, literal = entry.partition("=")
        assert eq, (f"{enum_name}.{entry} in firmware/{header} has no explicit "
                    f"value; give it one")
        values[name.strip()] = int(literal.strip(), 0)
    return values


def parse_define(header, name):
    """The numeric value of one #define, as int when it is one."""
    m = re.search(rf"#define\s+{name}\s+(\S+)", _read(header))
    assert m, f"#define {name} not found in firmware/{header}"
    literal = m.group(1)
    if literal == "UINT16_MAX":
        return (1 << 16) - 1
    try:
        return int(literal, 0)          # decimal, hex (0x..), binary (0b..)
    except ValueError:
        return float(literal)           # 1000.0, 10.0 -- == is numeric anyway


def parse_array(header, name):
    """The integer elements of one `const <type> NAME[...] = {...};`."""
    m = re.search(rf"\b{name}\s*\[[^\]]*\]\s*=\s*\{{(.*?)\}}", _read(header), re.S)
    assert m, f"array {name} not found in firmware/{header}"
    return [int(x.strip(), 0) for x in m.group(1).split(",") if x.strip()]


def _members(cls):
    return {k: v for k, v in vars(cls).items()
            if not k.startswith("_") and isinstance(v, int)}


class TestEnumMirrors:
    def test_command_ids_match_exactly(self):
        assert _members(CMD_SET) == parse_enum("_defs.h", "SerialCommands_t")

    def test_status_codes_match_exactly(self):
        assert _members(COMMAND_STATUS) == parse_enum("_defs.h", "CommandExecution_t")

    def test_loop_types_match(self):
        # MCU_CONSTANTS carries much more than loop types, so this is
        # one-directional: every firmware loop type must exist there unchanged.
        for name, value in parse_enum("_defs.h", "ClosedLoopType_t").items():
            assert getattr(MCU_CONSTANTS, name, None) == value, (
                f"MCU_CONSTANTS.{name}: "
                f"{getattr(MCU_CONSTANTS, name, '<missing>')} != firmware {value}")

    def test_firmware_named_valve_states_match(self):
        firmware = parse_enum("_defs.h", "ValvesStates_t")
        python = _members(VALVE_POSITIONS)
        for name, value in firmware.items():
            assert python.get(name) == value, (
                f"VALVE_POSITIONS.{name}: "
                f"{python.get(name, '<missing>')} != firmware {value}")
        # Python-only masks are legal (named data, not opcodes) but must be
        # added here deliberately, not by drift.
        assert set(python) - set(firmware) == {"TEST_PRESSURE", "TEST_VACUUM"}


SCALAR_MIRRORS = [
    ("MCU_MSG_LENGTH", _def.MCU_MSG_LENGTH, "_defs.h", "FROM_MCU_MSG_LENGTH"),
    ("VOLUME_UL_MAX", MCU_CONSTANTS.VOLUME_UL_MAX, "_defs.h", "VOLUME_UL_MAX"),
    ("KP_MAX", MCU_CONSTANTS.KP_MAX, "_defs.h", "KP_MAX"),
    ("KI_MAX", MCU_CONSTANTS.KI_MAX, "_defs.h", "KI_MAX"),
    ("KD_MAX", MCU_CONSTANTS.KD_MAX, "_defs.h", "KD_MAX"),
    ("ILIM_MAX", MCU_CONSTANTS.ILIM_MAX, "_defs.h", "ILIM_MAX"),
    ("TTP_MAX_PW", MCU_CONSTANTS.TTP_MAX_PW, "TTP.h", "TTP_MAX_PWR"),
    ("MCU_ASSUMED_SCALE_FACTOR_FLOW", MCU_CONSTANTS.MCU_ASSUMED_SCALE_FACTOR_FLOW,
     "SLF3X.h", "SLF3X_SCALE_FACTOR_FLOW"),
    ("SLF3X_MAX_VAL_uL_MIN", MCU_CONSTANTS.SLF3X_MAX_VAL_uL_MIN,
     "SLF3X.h", "SLF3X_MAX_VAL_uL_MIN"),
    ("SLF3X_WATER", MCU_CONSTANTS.SLF3X_WATER, "SLF3X.h", "SLF3X_MEDIUM_WATER"),
    ("SLF3X_IPA", MCU_CONSTANTS.SLF3X_IPA, "SLF3X.h", "SLF3X_MEDIUM_IPA"),
    ("MEDIUM_WATER", MCU_CONSTANTS.MEDIUM_WATER, "SLF3X.h", "SLF3X_MEDIUM_WATER"),
    ("MEDIUM_IPA", MCU_CONSTANTS.MEDIUM_IPA, "SLF3X.h", "SLF3X_MEDIUM_IPA"),
]


class TestScalarMirrors:
    @pytest.mark.parametrize(
        "py_name,py_value,header,c_name", SCALAR_MIRRORS,
        ids=[m[0] for m in SCALAR_MIRRORS])
    def test_scalar_matches_firmware(self, py_name, py_value, header, c_name):
        assert py_value == parse_define(header, c_name), (
            f"{py_name} != firmware/{header}:{c_name}")


from fluidics.control.valve_address import (
    DEFAULT_VALVE_ADDRESSES, FLOW_SENSOR_ADDRESS, MAX_VALVES, VALVE_ADDR_MAX,
    VALVE_ADDR_MIN)


class TestPacketAndAddressMirrors:
    """The status-packet offsets and valve-address rules, firmware/bus_rules.h
    and _defs.h against the host."""

    def test_valve_status_bytes(self):
        assert list(_def.VALVE_POS_OFFSETS) == parse_array("bus_rules.h", "VALVE_POS_OFFSET")

    def test_default_valve_addresses(self):
        assert list(DEFAULT_VALVE_ADDRESSES) == parse_array("_defs.h", "SELECTORVALVE_ADDRS")

    def test_valve_slot_count(self):
        assert MAX_VALVES == parse_define("_defs.h", "SELECTORVALVE_MAX")
        assert MAX_VALVES == len(_def.VALVE_POS_OFFSETS)

    def test_valve_address_range(self):
        assert VALVE_ADDR_MIN == parse_define("bus_rules.h", "VALVE_ADDR_MIN")
        assert VALVE_ADDR_MAX == parse_define("bus_rules.h", "VALVE_ADDR_MAX")

    def test_flow_slot_bytes(self):
        assert list(_def.FLOW_SLOT_OFFSETS) == parse_array("bus_rules.h", "FLOW_SLOT_OFFSET")

    def test_flow_slot_count(self):
        assert parse_define("_defs.h", "SLF3X_MAX") == len(_def.FLOW_SLOT_OFFSETS)

    def test_flow_sensor_address(self):
        assert FLOW_SENSOR_ADDRESS == parse_define("SLF3X.h", "SLF3X_ADDRESS")

    def test_flow_slot_by_bus(self):
        from fluidics.control.flow_sensor import PACKET_SLOT_BY_INDEX
        firmware = parse_array("bus_rules.h", "FLOW_SLOT_BUS")
        assert {bus: slot for slot, bus in enumerate(firmware)} == PACKET_SLOT_BY_INDEX


class TestIdentityMirrors:
    """The identity byte (bus_rules.h) against the host, and the PlatformIO
    targets the host's reflash advice names."""

    def test_protocol_version(self):
        assert _def.PROTOCOL_VERSION == parse_define("bus_rules.h", "PROTOCOL_VERSION")

    def test_identity_byte_offset(self):
        assert _def.IDENTITY_OFFSET == parse_define("bus_rules.h", "IDENTITY_OFFSET")

    def test_board_ids_match_exactly(self):
        firmware = parse_enum("bus_rules.h", "BoardId_t")
        assert {name.removeprefix("BOARD_ID_"): value
                for name, value in firmware.items()} == _members(_def.BOARD_ID)

    def test_the_identity_byte_is_no_other_fields(self):
        taken = set(_def.VALVE_POS_OFFSETS)
        for offset in _def.FLOW_SLOT_OFFSETS:
            taken |= {offset, offset + 1}
        assert _def.IDENTITY_OFFSET not in taken


def _platformio():
    import configparser
    ini = configparser.ConfigParser(interpolation=None)
    ini.read(FIRMWARE / "platformio.ini")
    return ini


class TestUploadTargets:
    def test_a_bare_upload_flashes_one_build(self):
        """`pio run -t upload` processes every default env in turn. With both
        Teensy targets listed it flashed one after the other and left the v4s
        build -- which refuses the disc pump -- on whatever board was
        plugged in."""
        defaults = _platformio()["platformio"]["default_envs"].split(",")
        assert [env.strip() for env in defaults] == ["teensy41"]

    def test_each_board_has_the_target_the_reflash_advice_names(self):
        from fluidics.control.firmware import UPLOAD_ENVS
        ini = _platformio()
        assert set(UPLOAD_ENVS) == set(_members(_def.BOARD_ID).values())
        for env in UPLOAD_ENVS.values():
            assert ini.has_section(f"env:{env}"), f"no [env:{env}] in platformio.ini"

    def test_only_the_v4s_target_builds_the_v4s_profile(self):
        from fluidics.control.firmware import UPLOAD_ENVS
        ini = _platformio()
        flags = {board: ini.get(f"env:{env}", "build_flags", fallback="")
                 for board, env in UPLOAD_ENVS.items()}
        assert "BOARD_V4S" in flags[_def.BOARD_ID.V4S]
        assert "BOARD_V4S" not in flags[_def.BOARD_ID.V2_V3]
