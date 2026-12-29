#ifndef STEPPER_H
#define STEPPER_H

#include <stdint.h>

// Sets up the pins of all 6 motors and enables the drivers (motors hold position).
void stepperInit();

// motor 1..6 = U1..U6, positive deg = clockwise looking at the face from outside the cube.
struct Turn { int motor, deg; };

// Turns 1 or 2 motors together and waits until done. Returns the duration in ms.
// The longest turn follows rpm and accel (rev/s^2), a shorter one runs slower and ends at the same time.
uint32_t stepperTurn(const Turn *turns, int count, int rpm, int accel);

#endif
