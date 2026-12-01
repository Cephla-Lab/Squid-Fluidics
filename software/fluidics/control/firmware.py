"""What firmware the controller runs, and whether this software can talk to it.

The firmware is flashed out-of-band while this software updates through git,
and one firmware tree builds two targets -- teensy41 for the V2/V3 boards,
teensy41_v4s for FLUIDICS V4 SIMPLE. Firmware from another protocol version
does not announce itself: it fails at the first command that changed, hours
into a run. So every status packet says what sent it (bus_rules.h, the
identity byte), and bring-up judges that here before asking anything else.

What a board cannot do is not judged here. The firmware answers CMD_INVALID
to a command for hardware its board lacks, and the driver that asked reads
the answer -- DiscPump does, for the v4s build.
"""

from ..errors import DeviceError
from ._def import BOARD_ID, PROTOCOL_VERSION

# Board -> (what the operator calls it, the PlatformIO target that builds its
# firmware). test_firmware_mirror.py holds this against platformio.ini.
BOARDS = {
    BOARD_ID.V2_V3: ("V2/V3", "teensy41"),
    BOARD_ID.V4S: ("FLUIDICS V4 SIMPLE", "teensy41_v4s"),
}


def upload_advice(board=None):
    """The command that flashes `board`'s build -- or each board's, when the
    firmware did not say which one it is."""
    def command(known):
        return f"`pio run -e {BOARDS[known][1]} -t upload`"

    if board in BOARDS:
        return command(board)
    return ", ".join(f"{command(known)} for a {name} board"
                     for known, (name, _) in BOARDS.items())


def check_firmware(status):
    """Judge the firmware one parsed status packet reports.

    Raises DeviceError for firmware this software cannot talk to. Returns a
    notice for firmware that works but should be reflashed, and None when
    there is nothing to say.
    """
    board = status["firmware_board"]
    version = status["firmware_protocol_version"]

    if board == 0 and version == 0:
        # Flashed before the identity byte existed. It runs the configs it
        # always ran, so this is a notice, not a refusal -- for now: once the
        # rigs are reflashed this is the branch to turn into a raise.
        return ("The controller's firmware does not say which version it is: "
                "it predates this software. It will run, but reflash it from "
                f"this checkout's firmware/ folder -- {upload_advice(board)}.")

    if version != PROTOCOL_VERSION:
        raise DeviceError(
            f"The controller's firmware speaks protocol version {version}; "
            f"this software speaks version {PROTOCOL_VERSION}. Flash the "
            f"firmware from this checkout's firmware/ folder -- "
            f"{upload_advice(board)} -- or update this software to match the "
            "firmware.")

    return None
