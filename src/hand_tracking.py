
import threading
import time
import serial
import cv2
import mediapipe as mp

# ==========================================
# 1. INSTÄLLNINGAR
# ==========================================

SERIAL_PORT = "/dev/cu.usbmodem101"
BAUD_RATE = 115200

CAMERA_INDEX = 0
CAMERA_WIDTH = 320
CAMERA_HEIGHT = 240

# Servoinställningar
servo_center = 90

max_pan_offset = 40
max_tilt_offset = 30

# Geometrisk kalibrering (100 cm avstånd)
# Tornet är 28 cm höger och 19 cm under kameran
pan_offset = -35.0
tilt_offset = -32.0

# Rörelseutjämning. Högre värde = mindre fördröjning, mer skakning.
# 1.0 följer handen direkt.
smoothing_factor = 0.85
return_smoothing_factor = 0.05

# Återgång efter 2 sekunder utan hand
return_delay = 2.0

# Skicka högst 50 kommandon per sekund
send_interval = 0.02

PAN_MIN = 30
PAN_MAX = 150

TILT_MIN = 45
TILT_MAX = 135


# ==========================================
# 2. MEDIAPIPE
# ==========================================

options = mp.tasks.vision.HandLandmarkerOptions(
    base_options=mp.tasks.BaseOptions(
        model_asset_path="models/hand_landmarker.task"
    ),
    running_mode=mp.tasks.vision.RunningMode.VIDEO,
    num_hands=1
)

hand_landmarker = (
    mp.tasks.vision.HandLandmarker
    .create_from_options(options)
)


# ==========================================
# 3. ARDUINO
# ==========================================

arduino = serial.Serial(
    SERIAL_PORT,
    BAUD_RATE,
    timeout=1,
    write_timeout=1
)

time.sleep(2)

last_command = None


def send_servo_angles(pan, tilt):
    global last_command

    pan = max(PAN_MIN, min(PAN_MAX, round(pan)))
    tilt = max(TILT_MIN, min(TILT_MAX, round(tilt)))

    command = (pan, tilt)

    if command != last_command:
        arduino.write(
            f"{pan},{tilt}\n".encode()
        )
        print(f"Sending PAN={pan}, TILT={tilt}")
        last_command = command


# ==========================================
# 4. KAMERA
# ==========================================

camera = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_AVFOUNDATION)

camera.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
camera.set(cv2.CAP_PROP_FPS, 30)
camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

if not camera.isOpened():
    arduino.close()
    hand_landmarker.close()
    raise RuntimeError("Could not open camera")

# Kameran fyller en kö om MediaPipe är långsammare än bildtakten.
# Tråden behåller bara senaste bilden, så servona inte jagar en gammal hand.
running = True
latest_frame = None
frame_lock = threading.Lock()


def read_camera():
    global latest_frame

    while running:
        success, grabbed = camera.read()

        if not success:
            break

        with frame_lock:
            latest_frame = grabbed.copy()


camera_thread = threading.Thread(target=read_camera, daemon=True)
camera_thread.start()


# ==========================================
# 5. STARTVÄRDEN
# ==========================================

smoothed_pan = 0.0
smoothed_tilt = 0.0

last_hand_seen = time.monotonic()
last_send_time = 0.0

start_time = time.monotonic()


# ==========================================
# 6. HUVUDLOOP
# ==========================================

try:
    while True:

        with frame_lock:
            frame = latest_frame
            latest_frame = None

        if frame is None:
            time.sleep(0.001)
            continue

        # Spegelvänd kamerabilden
        frame = cv2.flip(frame, 1)

        now = time.monotonic()

        # Konvertera till RGB
        rgb = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb
        )

        timestamp_ms = int(
            (now - start_time) * 1000
        )

        # Kör handdetektion
        result = hand_landmarker.detect_for_video(
            mp_image,
            timestamp_ms
        )

        # ==================================
        # HAND UPPTÄCKT
        # ==================================

        if result.hand_landmarks:

            last_hand_seen = now

            landmarks = result.hand_landmarks[0]

            # Palmcentrum
            hand_x = landmarks[9].x
            hand_y = landmarks[9].y

            # Normaliserade koordinater (-1 till 1)
            error_x = (hand_x - 0.5) * 2
            error_y = (hand_y - 0.5) * 2

            # Mjuk rörelse
            smoothed_pan += smoothing_factor * (
                error_x - smoothed_pan
            )

            smoothed_tilt += smoothing_factor * (
                error_y - smoothed_tilt
            )

            # Markera handens position
            h, w = frame.shape[:2]

            cv2.circle(
                frame,
                (
                    int(hand_x * w),
                    int(hand_y * h)
                ),
                1,
                (0, 255, 0),
                -1
            )

            status = "TRACKING"

        # ==================================
        # INGEN HAND UPPTÄCKT
        # ==================================

        else:

            status = "NO HAND"

            if now - last_hand_seen >= return_delay:

                smoothed_pan *= (
                    1 - return_smoothing_factor
                )

                smoothed_tilt *= (
                    1 - return_smoothing_factor
                )

                status = "RETURNING TO CENTER"

        # ==================================
        # 7. BERÄKNA SERVOVINKLAR
        # ==================================

        # PAN: kompensera för sidoförskjutning
        pan_angle = (
            servo_center
            + smoothed_pan * max_pan_offset
            + pan_offset
        )

        # TILT: kompensera för höjdskillnad
        # Inverterad riktning enligt vår montering
        tilt_angle = (
            servo_center
            + smoothed_tilt * max_tilt_offset
            + tilt_offset
        )

        # ==================================
        # 8. SKICKA TILL ARDUINO
        # ==================================

        if now - last_send_time >= send_interval:

            send_servo_angles(
                pan_angle,
                tilt_angle
            )

            last_send_time = now

        # ==================================
        # 9. VISA INFORMATION
        # ==================================

        cv2.putText(
            frame,
            status,
            (10, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 0),
            1
        )

        cv2.putText(
            frame,
            f"PAN: {round(pan_angle)}",
            (10, 45),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 255, 255),
            1
        )

        cv2.putText(
            frame,
            f"TILT: {round(tilt_angle)}",
            (10, 65),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (255, 255, 255),
            1
        )

        # Rita kors i kamerans mitt
        h, w = frame.shape[:2]

        cv2.drawMarker(
            frame,
            (w // 2, h // 2),
            (255, 0, 0),
            cv2.MARKER_CROSS,
            15,
            1
        )

        cv2.imshow("Vision Guided Hand Tracker", frame)

        # Avsluta med Q
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

# ==========================================
# 10. STÄNG PROGRAMMET
# ==========================================

finally:
    running = False
    camera_thread.join(timeout=1)

    try:
        # Tillbaka till kalibrerat mittläge
        send_servo_angles(
            servo_center + pan_offset,
            servo_center + tilt_offset
        )
        time.sleep(0.3)
    finally:
        camera.release()
        cv2.destroyAllWindows()
        hand_landmarker.close()
        arduino.close()

    print("Program stopped.")
