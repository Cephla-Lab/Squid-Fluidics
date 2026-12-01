import logging
from ._def import BOARD_ID, CMD_SET, COMMAND_STATUS, MCU_CONSTANTS
from .firmware import upload_advice

from ..errors import DeviceError, RunControl

_logger = logging.getLogger(__name__)


class DiscPump():
    def __init__(self, fluid_controller, run_control=None):
        self.fc = fluid_controller
        self.run_control = run_control if run_control is not None else RunControl()
        # Waited on, and the answer read. A build for a board without the
        # pump answers CMD_INVALID to this and to every power command after
        # it; unread, the run went on adding reagent and never aspirated.
        # The wait outlasts the firmware's handler, which gives a pump that
        # does not answer up to 38 s before reporting CMD_EXECUTION_ERROR.
        # That status is not judged: the handler also reports it on the first
        # initialization after power-up, pump or no pump.
        status = self.fc.send_command_blocking(
            CMD_SET.INITIALIZE_DISC_PUMP, MCU_CONSTANTS.TTP_MAX_PW, timeout=60)
        if status == COMMAND_STATUS.CMD_INVALID:
            raise DeviceError(
                "The controller refused the disc pump: it runs the v4s "
                "firmware build, which has none. On a V2/V3 board, flash its "
                f"own build from firmware/: {upload_advice(BOARD_ID.V2_V3)}. A "
                "FLUIDICS V4 SIMPLE board has no disc pump and cannot run "
                "Open Chamber.")
        _logger.info("Disc pump initialized.")

    def _set_power(self, power):
        # A power command completes within one MCU status interval (~60 ms);
        # the 30 s default would only ever cost time on a dead MCU -- and
        # make_safe waits on this before the operator hears why the run ended.
        self.fc.send_command_blocking(CMD_SET.SET_PUMP_PWR_OPEN_LOOP, power, timeout=2)

    def aspirate(self, time_s):
        """Full power for time_s seconds of running time, then off.

        A pause switches the pump off and the remainder resumes with it, so a
        run held for ten minutes does not drain the chamber for ten minutes.
        Raises the run's cause if cancelled before starting or mid-way -- the
        latter after switching off.
        """
        remaining = time_s
        while remaining > 0:
            self.start(1.0)          # gates: a paused run holds before it powers
            try:
                remaining -= self.run_control.run_for(remaining)
            finally:
                self.stop()

    def start(self, power_percentage):
        """Power the pump until stop(). Holds while the run is paused and
        raises if it is cancelled, rather than powering it for the moment
        before the caller's next checked call unwinds."""
        self.run_control.checkpoint()
        self._set_power(power_percentage * MCU_CONSTANTS.TTP_MAX_PW)

    def stop(self):
        # Deliberately unchecked: it runs on the unwind path (the drain's own
        # finally) and from DeviceSet.make_safe, both after the cancel.
        self._set_power(0)
