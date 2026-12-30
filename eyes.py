
import cv2
import numpy as np
import os
import sys
import argparse

# Dark to bright ASCII characters
ASCII_CHARS = "@$#W8&*+=-:. "

def get_screen_size():
    import subprocess
    import re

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

        # Convert Retina physical resolution to logical resolution.
        if width > 2000:
            width //= 2
            height //= 2

        return width, height

    return 1512, 982






def render_ascii(frame, screen_width, screen_height, columns=320):

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.convertScaleAbs(gray, alpha=1.35, beta=0)
    gray = cv2.GaussianBlur(gray, (3, 3), 0.35)

    font = cv2.FONT_HERSHEY_PLAIN
    font_scale = 0.40
    thickness = 1

    (cw, ch), baseline = cv2.getTextSize(
        "M", font, font_scale, thickness
    )

    cell_width = max(1, cw + 1)
    cell_height = max(1, ch + baseline + 1)

    # Calculate character grid while preserving video proportions
    video_h, video_w = gray.shape
    video_ratio = video_w / video_h

    max_cols = screen_width // cell_width
    max_rows = screen_height // cell_height

    # Fit the complete video inside the screen
    cols = min(max_cols, int(
        max_rows * video_ratio * cell_height / cell_width
    ))

    rows = int(
        cols * cell_width / (video_ratio * cell_height)
    )

    cols = max(1, cols)
    rows = max(1, min(rows, max_rows))

    # Slightly expand horizontally (20%)
    cols = min(max_cols, int(cols * 1.20))

    # Resize without cropping or stretching
    small = cv2.resize(
        gray,
        (cols, rows),
        interpolation=cv2.INTER_AREA
    )

    canvas = np.zeros(
        (screen_height, screen_width, 3),
        dtype=np.uint8
    )

    # Center complete artwork
    artwork_width = cols * cell_width
    artwork_height = rows * cell_height

    offset_x = (screen_width - artwork_width) // 2
    offset_y = (screen_height - artwork_height) // 2

    chars = "@%#*+=-:. "

    for y in range(rows):
        for x in range(cols):

            brightness = int(small[y, x])

            index = int(
                brightness * (len(chars) - 1) / 255
            )

            character = chars[index]

            if character == " ":
                continue

            px = offset_x + x * cell_width
            py = offset_y + (y + 1) * cell_height - baseline

            cv2.putText(
                canvas,
                character,
                (px, py),
                font,
                font_scale,
                (255, 255, 255),
                thickness,
                cv2.LINE_AA
            )

    return canvas




def main():

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "video",
        nargs="?",
        default="~/Downloads/Video-42747.mp4"
    )
    args = parser.parse_args()

    video_path = os.path.expanduser(args.video)

    if not os.path.isfile(video_path):
        print("Video not found:", video_path)
        sys.exit(1)

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():
        print("Cannot open video.")
        sys.exit(1)

    screen_width, screen_height = get_screen_size()

    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 30

    columns = 250
    paused = False

    window = "FULLSCREEN ASCII VIDEO"

    cv2.namedWindow(window, cv2.WINDOW_NORMAL)

    print("\n===== ASCII VIDEO PLAYER =====")
    print("SPACE / ENTER : Pause / Play")
    print("+             : More detail")
    print("-             : Less detail")
    print("ESC / Q       : Exit")
    print("===============================\n")

    while True:

        if not paused:

            success, frame = cap.read()

            if not success:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue

            artwork = render_ascii(
                frame,
                screen_width,
                screen_height,
                columns
            )

            cv2.imshow(window, artwork)

            # Set fullscreen after the window has been displayed
            cv2.setWindowProperty(
                window,
                cv2.WND_PROP_FULLSCREEN,
                cv2.WINDOW_FULLSCREEN
            )

        key = cv2.waitKeyEx(max(1, int(1000 / fps)))

        if key in (27, ord('q'), ord('Q')):
            break

        elif key in (13, 32):
            paused = not paused

        elif key in (43, 61, ord('+'), ord('=')):
            columns = min(300, columns + 10)
            print("ASCII detail:", columns)

        elif key in (45, ord('-')):
            columns = max(50, columns - 10)
            print("ASCII detail:", columns)

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
