// Turns one cube face, or two opposite faces together, on command from the app (app/robot.py). It never moves on its own.
// Command: "M <move> <rpm> <accel>\n"   e.g. "M R2 150 45", accel in rev/s^2
//          move: R = right face 90 deg clockwise, R2 = 180 deg, R' = 90 deg counter-clockwise; same for U F D L B
// Command: "M <move> <move> <rpm> <accel>\n"   two opposite faces at the same time, e.g. "M U D2 150 45"
// Command: "E <faces>\n"   the only faces that may turn from now on, e.g. "E BRFLD" (U is off), "E -" for none
// Reply:   "OK <ms>" when done (0 for E), or "ERR"

#include "stepper.h"

const char FACES[] = "BRFLDU";   // face turned by U1, U2, ... U6
const char OPPOSITE[] = "FLBRUD";   // the face across from each of FACES
char enabled[7] = "BRFLDU";      // all on after power up, the app sends its list when it connects

void setup() {
  Serial.begin(115200);
  stepperInit();
}

// Degrees for the part after the face letter, 0 if invalid.
int moveDegrees(const char *suffix) {
  if (!strcmp(suffix, "")) return 90;
  if (!strcmp(suffix, "2")) return 180;
  if (!strcmp(suffix, "'")) return -90;
  return 0;
}

// Fills in the turn for a move like "R2". False if it is invalid or the motor is off.
bool parseMove(const char *move, Turn &turn) {
  const char *face = strchr(FACES, move[0]);
  if (!face || !strchr(enabled, *face)) return false;
  turn = {(int)(face - FACES) + 1, moveDegrees(move + 1)};
  return turn.deg != 0;
}

void loop() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');

  char faces[7];
  if (sscanf(line.c_str(), "E %6s", faces) == 1) {
    bool valid = !strcmp(faces, "-") || strspn(faces, FACES) == strlen(faces);
    if (valid) strcpy(enabled, faces);
    Serial.println(valid ? "OK 0" : "ERR");
    return;
  }

  char a[3], b[3];
  int rpm, accel, count = 0;
  Turn turns[2];
  if (sscanf(line.c_str(), "M %2s %d %d", a, &rpm, &accel) == 3) count = 1;
  else if (sscanf(line.c_str(), "M %2s %2s %d %d", a, b, &rpm, &accel) == 4) count = 2;
  bool ok = count && rpm >= 10 && rpm <= 600 && accel >= 5 && accel <= 1000 && parseMove(a, turns[0]);
  if (ok && count == 2)   // neighbouring faces would jam
    ok = parseMove(b, turns[1]) && OPPOSITE[turns[0].motor - 1] == b[0];
  if (!ok) {
    Serial.println("ERR");
    return;
  }
  Serial.printf("OK %lu\n", (unsigned long)stepperTurn(turns, count, rpm, accel));
}
