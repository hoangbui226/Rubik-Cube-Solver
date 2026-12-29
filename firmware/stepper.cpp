#include <Arduino.h>
#include "board.h"
#include "stepper.h"

const int MICROSTEP     = 32;                // measured with MS1 = MS2 = GND: 64 turned twice too far
const int STEPS_PER_REV = 200 * MICROSTEP;   // 6400
const int STEP_HIGH_US  = 5;
const int DIR_SETUP_US  = 20;

struct Motor { int step, dir; };

const Motor MOTORS[] = {
  {U1_STEP_PIN, U1_DIR_PIN},
  {U2_STEP_PIN, U2_DIR_PIN},
  {U3_STEP_PIN, U3_DIR_PIN},
  {U4_STEP_PIN, U4_DIR_PIN},
  {U5_STEP_PIN, U5_DIR_PIN},
  {U6_STEP_PIN, U6_DIR_PIN},
};

void stepperInit() {
  for (const Motor &m : MOTORS) {
    pinMode(m.step, OUTPUT);
    pinMode(m.dir, OUTPUT);
    digitalWrite(m.step, LOW);
  }
  pinMode(EN_PIN, OUTPUT);
  digitalWrite(EN_PIN, LOW);   // hold position
}

uint32_t stepperTurn(const Turn *turns, int count, int rpm, int accel) {
  const float maxSpeed = rpm / 60.0f * STEPS_PER_REV;         // steps/s
  const float accelSteps = (float)accel * STEPS_PER_REV;      // steps/s^2
  int own[2], steps = 0;                                      // steps of each turn and of the longest

  for (int t = 0; t < count; t++) {
    own[t] = (abs(turns[t].deg) * STEPS_PER_REV + 180) / 360;   // rounded
    steps = max(steps, own[t]);
    digitalWrite(MOTORS[turns[t].motor - 1].dir, turns[t].deg > 0 ? LOW : HIGH);   // LOW = clockwise seen from outside the cube, checked on the robot
  }
  delayMicroseconds(DIR_SETUP_US);

  int due[2] = {};   // spreads the steps of a shorter turn evenly over the longest one
  uint32_t start = micros();
  uint32_t next = start;
  for (int i = 0; i < steps; i++) {
    int n = min(i + 1, steps - i);   // steps from the nearest end: ramp up, then down
    if ((int32_t)(micros() - next) > 20) next = micros();   // too slow: stretch the move, never rush the ramp down
    next += (uint32_t)(1000000 / min(maxSpeed, sqrtf(2 * accelSteps * n)));   // cast: float math on micros() loses precision
    for (int t = 0; t < count; t++) {
      due[t] += own[t];
      if (due[t] < steps) continue;
      due[t] -= steps;
      digitalWrite(MOTORS[turns[t].motor - 1].step, HIGH);
    }
    delayMicroseconds(STEP_HIGH_US);
    for (int t = 0; t < count; t++) digitalWrite(MOTORS[turns[t].motor - 1].step, LOW);
    while ((int32_t)(micros() - next) < 0) {}
  }
  return (micros() - start) / 1000;
}
