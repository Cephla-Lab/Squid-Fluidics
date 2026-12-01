# tests/unit/control/test_firmware.py
"""What the controller says it runs, judged against this software."""

import pytest

from fluidics.control.firmware import check_firmware, upload_advice
from fluidics.errors import DeviceError

# Literals, not the package's constants: these are the wire values, and a
# test that imported them would agree with whatever they were changed to.
V2_V3, V4S = 1, 2
THIS_PROTOCOL = 1


def _status(board, protocol):
    return {"firmware_board": board, "firmware_protocol_version": protocol}


class TestFirmwareThisSoftwareCanUse:
    @pytest.mark.parametrize("board", [V2_V3, V4S])
    def test_a_matching_build_passes_without_comment(self, board):
        assert check_firmware(_status(board, THIS_PROTOCOL)) is None


class TestFirmwareThatPredatesIdentity:
    """A byte of 0: the firmware was flashed before it reported anything.
    It still runs existing configs, so the rig comes up -- with a notice."""

    def test_it_is_reported_not_refused(self):
        note = check_firmware(_status(0, 0))
        assert note is not None and "reflash" in note.lower()

    def test_the_notice_names_every_build(self):
        """The board is unknown, so the operator has to pick."""
        note = check_firmware(_status(0, 0))
        assert "-e teensy41 " in note and "-e teensy41_v4s " in note


class TestAProtocolMismatch:
    def test_another_version_is_refused_naming_both_versions(self):
        with pytest.raises(DeviceError) as refused:
            check_firmware(_status(V2_V3, THIS_PROTOCOL + 1))
        message = str(refused.value)
        assert f"version {THIS_PROTOCOL + 1}" in message
        assert f"version {THIS_PROTOCOL}" in message

    def test_the_refusal_names_this_boards_build(self):
        with pytest.raises(DeviceError) as refused:
            check_firmware(_status(V4S, THIS_PROTOCOL + 1))
        assert "pio run -e teensy41_v4s -t upload" in str(refused.value)


class TestUploadAdvice:
    def test_a_known_board_gets_its_own_command(self):
        assert upload_advice(V4S) == "`pio run -e teensy41_v4s -t upload`"

    def test_an_unknown_board_gets_every_command_with_the_board_it_is_for(self):
        assert upload_advice(0) == (
            "`pio run -e teensy41 -t upload` for a V2/V3 board, "
            "`pio run -e teensy41_v4s -t upload` for a FLUIDICS V4 SIMPLE board")
