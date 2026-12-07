
#include <Servo.h>

Servo panServo;
Servo tiltServo;

const int laserPin = 8;

void setup() {
  digitalWrite(laserPin, LOW);
  pinMode(laserPin, OUTPUT);

  Serial.begin(115200);
  Serial.setTimeout(5);

  panServo.attach(9);
  tiltServo.attach(10);

  panServo.write(90);
  tiltServo.write(90);
}

void loop() {
  if (Serial.available() > 0) {

    String data = Serial.readStringUntil('\n');
    data.trim();

    // Acceptera även formatet P,90,90
    if (data.startsWith("P,")) {
      data.remove(0, 2);
    }

    int separator = data.indexOf(',');

    if (separator != -1) {
      int pan = data.substring(0, separator).toInt();
      int tilt = data.substring(separator + 1).toInt();

      pan = constrain(pan, 30, 150);
      tilt = constrain(tilt, 45, 135);

      // Laser alltid av under rörelse
      digitalWrite(laserPin, HIGH);

      panServo.write(pan);
      tiltServo.write(tilt);
    }
  }
}
