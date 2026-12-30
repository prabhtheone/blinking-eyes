
import cv2
import numpy as np
import os
import sys
import subprocess
import re


# ==========================================
# DOTSKETCH - LIVE DOT VIDEO RENDERER
# ==========================================

def get_screen_size():
    result = subprocess.run(
        ["system_profiler", "SPDisplaysDataType"],
        capture_output=True,
        text=True
    )

    match = re.search(
        r"Resolution:\s*(\d+)\s*x\s*(\d+)",
        result.stdout
    )

    if match:
        width = int(match.group(1))
        height = int(match.group(2))

        # Retina display scaling
        if width > 2000:
            width //= 2
            height //= 2

        return width, height

    return 1512, 982


def create_dot_art(
    frame,
    screen_width,
    screen_height,
    spacing=6,
    horizontal_scale=1.20,
    contrast=1.35
):

    # Convert video to grayscale
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    gray = cv2.convertScaleAbs(
        gray,
        alpha=contrast,
        beta=0
    )

    gray = cv2.GaussianBlur(
        gray,
        (3, 3),
        0.5
    )

    video_height, video_width = gray.shape

    # Preserve original aspect ratio
    video_ratio = video_width / video_height

    # Fit complete video vertically
    target_height = screen_height

    target_width = int(
        target_height * video_ratio * horizontal_scale
    )

    # Never exceed screen width
    if target_width > screen_width:
        target_width = screen_width
        target_height = int(
            target_width / (video_ratio * horizontal_scale)
        )

    # Resize video to target dimensions
    resized = cv2.resize(
        gray,
        (target_width, target_height),
        interpolation=cv2.INTER_AREA
    )

    # White canvas
    # Black background across the entire screen
    canvas = np.zeros(
        (screen_height, screen_width, 3),
        dtype=np.uint8
    )
    

    # Center the artwork
    offset_x = (screen_width - target_width) // 2
    offset_y = (screen_height - target_height) // 2

    # White background only behind the actual video artwork
    cv2.rectangle(
        canvas,
        (offset_x, offset_y),
        (offset_x + target_width - 1,
         offset_y + target_height - 1),
        (255, 255, 255),
        -1
    )

    # Dot grid
    xs = np.arange(
        spacing // 2,
        target_width,
        spacing
    )

    ys = np.arange(
        spacing // 2,
        target_height,
        spacing
    )

    # Sample brightness
    sampled = resized[np.ix_(ys, xs)]

    # Darkness determines dot radius
    darkness = (
        255.0 - sampled.astype(np.float32)
    ) / 255.0

    darkness = np.clip(darkness, 0, 1)

    max_radius = spacing * 0.48

    # Draw black dots
    for row, y in enumerate(ys):
        for col, x in enumerate(xs):

            radius = int(
                darkness[row, col] * max_radius + 0.5
            )

            if radius < 1:
                continue

            cv2.circle(
                canvas,
                (
                    offset_x + int(x),
                    offset_y + int(y)
                ),
                radius,
                (0, 0, 0),
                -1,
                cv2.LINE_AA
            )

    return canvas


def main():

    video_path = os.path.expanduser(
        sys.argv[1]
        if len(sys.argv) > 1
        else "~/Downloads/Video-42747.mp4"
    )

    if not os.path.isfile(video_path):
        print("ERROR: Video not found:", video_path)
        sys.exit(1)

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        print("ERROR: Cannot open video.")
        sys.exit(1)

    screen_width, screen_height = get_screen_size()

    fps = cap.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        fps = 30

    # Initial settings
    spacing = 6
    horizontal_scale = 1.20
    contrast = 1.35

    paused = False

    window = "DOTSKETCH - LIVE DOT MODE"

    cv2.namedWindow(
        window,
        cv2.WINDOW_NORMAL
    )

    print("\n")
    print("===================================")
    print("       DOTSKETCH LIVE MODE")
    print("===================================")
    print("SPACE / ENTER : Pause or Resume")
    print("+             : Increase dot size")
    print("-             : Decrease dot size")
    print("R             : Reset dot size")
    print("ESC / Q       : Exit")
    print("===================================")
    print("\n")

    fullscreen_set = False

    while True:

        if not paused:

            success, frame = cap.read()

            if not success:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue

            artwork = create_dot_art(
                frame,
                screen_width,
                screen_height,
                spacing=spacing,
                horizontal_scale=horizontal_scale,
                contrast=contrast
            )

            cv2.imshow(window, artwork)

            if not fullscreen_set:
                cv2.setWindowProperty(
                    window,
                    cv2.WND_PROP_FULLSCREEN,
                    cv2.WINDOW_FULLSCREEN
                )
                fullscreen_set = True

        key = cv2.waitKeyEx(
            max(1, int(1000 / fps))
        )

        # Exit
        if key in (27, ord('q'), ord('Q')):
            break

        # Pause / Resume
        elif key in (13, 32):
            paused = not paused

        # Increase dot size
        elif key in (43, 61, ord('+'), ord('=')):
            spacing = min(20, spacing + 1)
            print("Dot spacing:", spacing)

        # Decrease dot size
        elif key in (45, ord('-')):
            spacing = max(2, spacing - 1)
            print("Dot spacing:", spacing)

        # Reset
        elif key in (ord('r'), ord('R')):
            spacing = 6
            print("Dot spacing reset:", spacing)


    cap.release()
    cv2.destroyAllWindows()

    print("\nDotSketch closed.")


if __name__ == "__main__":
    main()
