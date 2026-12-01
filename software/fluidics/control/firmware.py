"""What firmware the controller runs, and whether this software and this
rig's config can use it.

One firmware tree builds two targets -- teensy41 for the V2/V3 boards,
teensy41_v4s for FLUIDICS V4 SIMPLE -- and they are flashed out-of-band while
this software updates through git. Neither mismatch announces itself: the v4s
build answers CMD_INVALID to the disc pump, which DiscPump does not read, so
an Open Chamber run would add reagent and never aspirate; and firmware from
another protocol version fails at the first command that changed, hours into
a run. Every status packet therefore says what sent it (bus_rules.h, the
identity byte), and bring-up judges that here before anything else moves.
"""

from ..errors import DeviceError
from ._def import BOARD_ID, PROTOCOL_VERSION

# Board -> the PlatformIO target that builds its firmware. Named in the
# advice below; test_firmware_mirror.py checks platformio.ini has them.
UPLOAD_ENVS = {BOARD_ID.V2_V3: "teensy41", BOARD_ID.V4S: "teensy41_v4s"}

_BOTH_UPLOADS = ("`pio run -e teensy41 -t upload` for a V2/V3 board, "
                 "`pio run -e teensy41_v4s -t upload` for a FLUIDICS V4 SIMPLE "
                 "board")


def _upload(board):
    env = UPLOAD_ENVS.get(board)
    return f"`pio run -e {env} -t upload`" if env else _BOTH_UPLOADS


def check_firmware(status, config):
    """Judge the firmware one parsed status packet reports.

    Raises DeviceError for firmware this rig cannot run on. Returns a notice
    for firmware that works but should be reflashed, and None when there is
    nothing to say.
    """
    board = status["firmware_board"]
    version = status["firmware_protocol_version"]

    if board == 0 and version == 0:
        # Flashed before the identity byte existed. It runs the configs it
        # always ran, so this is a notice, not a refusal -- for now: once the
        # rigs are reflashed this is the branch to turn into a raise.
        return ("The controller's firmware does not say which version it is: "
                "it predates this software. It will run, but reflash it from "
                f"this checkout's firmware/ folder -- {_BOTH_UPLOADS}.")

    if version != PROTOCOL_VERSION:
        raise DeviceError(
            f"The controller's firmware speaks protocol version {version}; "
            f"this software speaks version {PROTOCOL_VERSION}. Flash the "
            f"firmware from this checkout's firmware/ folder -- {_upload(board)} "
            "-- or update this software to match the firmware.")

    if board == BOARD_ID.V4S and config.application == "Open Chamber":
        raise DeviceError(
            "The controller runs the v4s firmware build, which refuses the "
            "disc pump Open Chamber aspirates with. On a V2/V3 board, flash "
            f"its own build from firmware/: {_upload(BOARD_ID.V2_V3)}. A "
            "FLUIDICS V4 SIMPLE board has no disc pump and cannot run Open "
            "Chamber.")

    return None
