# tests/unit/control/test_firmware.py
"""What the controller says it runs, judged against this software and the
rig's config.

Two builds come out of one firmware tree (teensy41 for V2/V3 boards,
teensy41_v4s for FLUIDICS V4 SIMPLE) and neither fails loudly on the wrong
board: the v4s build answers CMD_INVALID to the disc pump, and DiscPump does
not read that answer -- an Open Chamber run would add reagent and never
aspirate. check_firmware is what turns that into a refusal at bring-up.
"""

from types import SimpleNamespace

import pytest

from fluidics.control.firmware import check_firmware
from fluidics.errors import DeviceError

# Literals, not the package's constants: these are the wire values, and a
# test that imported them would agree with whatever they were changed to.
V2_V3, V4S = 1, 2
THIS_PROTOCOL = 1


def _status(board, protocol):
    return {"firmware_board": board, "firmware_protocol_version": protocol}


def _config(application):
    return SimpleNamespace(application=application)


class TestFirmwareThisSoftwareCanUse:
    @pytest.mark.parametrize("board,application", [
        (V2_V3, "Flow Cell"),
        (V2_V3, "Open Chamber"),
        (V4S, "Flow Cell"),
    ])
    def test_a_matching_build_passes_without_comment(self, board, application):
        assert check_firmware(_status(board, THIS_PROTOCOL), _config(application)) is None


class TestTheV4sBuildOnAnOpenChamberRig:
    def test_it_is_refused(self):
        with pytest.raises(DeviceError, match="disc pump"):
            check_firmware(_status(V4S, THIS_PROTOCOL), _config("Open Chamber"))

    def test_the_refusal_names_the_build_to_flash_instead(self):
        with pytest.raises(DeviceError) as refused:
            check_firmware(_status(V4S, THIS_PROTOCOL), _config("Open Chamber"))
        assert "pio run -e teensy41 -t upload" in str(refused.value)


class TestFirmwareThatPredatesIdentity:
    """A byte of 0: the firmware was flashed before it reported anything.
    It still runs existing configs, so the rig comes up -- with a notice."""

    @pytest.mark.parametrize("application", ["Flow Cell", "Open Chamber"])
    def test_it_is_reported_not_refused(self, application):
        note = check_firmware(_status(0, 0), _config(application))
        assert note is not None and "reflash" in note.lower()

    def test_the_notice_names_both_builds(self):
        """The board is unknown, so the operator has to pick."""
        note = check_firmware(_status(0, 0), _config("Flow Cell"))
        assert "-e teensy41 " in note and "-e teensy41_v4s " in note


class TestAProtocolMismatch:
    def test_another_version_is_refused_naming_both_versions(self):
        with pytest.raises(DeviceError) as refused:
            check_firmware(_status(V2_V3, THIS_PROTOCOL + 1), _config("Flow Cell"))
        message = str(refused.value)
        assert f"version {THIS_PROTOCOL + 1}" in message
        assert f"version {THIS_PROTOCOL}" in message

    def test_the_refusal_names_this_boards_build(self):
        with pytest.raises(DeviceError) as refused:
            check_firmware(_status(V4S, THIS_PROTOCOL + 1), _config("Flow Cell"))
        assert "pio run -e teensy41_v4s -t upload" in str(refused.value)

    def test_a_mismatch_outranks_the_board_check(self):
        """A build that speaks another protocol is not to be reasoned about
        further: the version is what the operator has to fix first."""
        with pytest.raises(DeviceError, match="protocol version"):
            check_firmware(_status(V4S, THIS_PROTOCOL + 1), _config("Open Chamber"))
