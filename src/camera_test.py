"""Show a mirrored preview of the default webcam."""

import cv2


WINDOW_TITLE = "Camera preview (Q to quit)"


def main() -> None:
    camera = cv2.VideoCapture(0)
    window_shown = False

    try:
        if not camera.isOpened():
            raise SystemExit("Could not open the default camera. Check camera permissions.")

        while True:
            success, frame = camera.read()
            if not success:
                raise SystemExit("Could not read a frame from the default camera.")

            cv2.imshow(WINDOW_TITLE, cv2.flip(frame, 1))
            window_shown = True
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), ord("Q")):
                return
    finally:
        camera.release()
        if window_shown:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
