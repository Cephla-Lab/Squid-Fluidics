/* RheoLink.h
   Define RheoLink Class
   https://www.idex-hs.com/docs/default-source/product-manuals/rheolink-i2c-communication-protocol-for-titanex.pdf.zip
   Control and IDEX selector valve using I2C

   This class implements the folowing features:
        - Initialization
        - Set new I2C address
        - Start a move to a position (the wait lives in the caller's state
          machine, never in this driver)
        - Get current position
        - Report status

   Class Members:
    Variables:
        uint8_t address_ - I2C address of the device
        TwoWire *w_ - Pointer to Wire object
    Functions:
        RheoLink: set the private variables
        bool begin: Initialize the device. Return false if failed
        uint8_t send_command: Send a command to the selector valve and return an error
        uint8_t read_register: Read a register in the selector valve and return its value or an error

       Created on: 8/10/2023
         Author: Kevin Marx
*/
#ifndef RHEOLINK_H_
#define RHEOLINK_H_

#include <Wire.h>
#include <Arduino.h>

/* Error codes:
              99 – valve failure (valve can not be homed)
              88 – non-volatile memory error
              77 – valve configuration error or command mode error
              66 – valve positioning error
              55 – data integrity error
              44 – data CRC error
              3x – Problem connecting over I2C
                  31 – Data too long for buffer
                  32 – NACK on address tx
                  33 – NACK on data tx
                  34 – other error
                  35 – timeout
                  36 – other other error
              22 – Not initialized
              11 – Position out of range
              current valve position (1 to N) otherwise
*/

// Commands - accessible outside this file
enum RheoLinkCommand_t {
  RheoLink_POS = 'P',
  RheoLink_CW = '-',
  RheoLink_CCW = '+',
  RheoLink_NEW_ADDR = 'N',
  RheoLink_STATUS = 'S'
};
// Definitions for this file only
#define RheoLink_DUMMY_DATA 'x'
#define RheoLink_TIMEOUT 2000
#define RheoLink_MAX_RETRIES 5
#define RheoLink_RETRY_DELAY 10
// For status polls: one attempt. A valve NACKs for the whole of a move
// (IDEX RheoLink protocol 2321383F, "Busy Status"), so a poll that is not
// answered is expected, and the next sensor tick asks again.
#define RheoLink_NO_RETRY 0

// read_register()'s codes for "the valve did not answer over I2C" (31-36).
// While a valve moves these mean busy, not failed.
inline bool RheoLink_no_answer(uint8_t status) {
  return status >= 31 && status <= 36;
}

class RheoLink {
  public:
    RheoLink();
    uint8_t begin(TwoWire &w, uint8_t address, uint8_t p_min, uint8_t p_max);
    // Deliberately no blocking position wait: a move is started with
    // send_command(RheoLink_POS, pos) and watched from the superloop's
    // state machine (INTERNAL_STATE_MOVING_ROTARY), which polls
    // read_register(RheoLink_STATUS) once per sensor tick -- a delay loop
    // here would stall control loops, telemetry, and command reception.
    // Both give up after max_retries retries (RheoLink_RETRY_DELAY apart)
    // and return the error.
    uint8_t send_command(RheoLinkCommand_t cmd, uint8_t data = RheoLink_DUMMY_DATA,
                         uint8_t max_retries = RheoLink_MAX_RETRIES);
    uint8_t read_register(RheoLinkCommand_t target,
                          uint8_t max_retries = RheoLink_MAX_RETRIES);
    // True once begin() got an ACK. A slot whose valve never answered is not
    // polled, not homed by CLEAR, and reports 0 in the status packet.
    bool initialized() const { return init_; }
    // The 8-bit write address begin() was given (address_ holds it >> 1).
    uint8_t address8() const { return address_ << 1; }
    // Forget the valve: SET_ROTARY_ADDRESS moved it to another address.
    void deinit() { init_ = false; }
    uint8_t pos_min;
    uint8_t pos_max;
  private:
    uint8_t address_;
    TwoWire *w_;
    bool init_;
};

#undef RheoLink_DUMMY_DATA
#endif /* RHEOLINK_H_ */
