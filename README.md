# Blinking Eyes ✦

<p align="center">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=25&pause=1000&color=F7B7C8&center=true&vCenter=true&width=650&lines=Pixels+into+personality.;Frames+into+art.;A+little+code%2C+a+lot+of+visual+magic." alt="Animated project tagline" />
</p>

<p align="center">
  <b>A small playground for turning code into living visuals.</b><br/>
  Fullscreen ASCII and dot-matrix video experiments, alongside procedural flowers that grow, bloom and sway.
</p>

<p align="center">
  <a href="#-whats-inside">Explore the files</a> ·
  <a href="#-quick-start">Run a project</a> ·
  <a href="#-keyboard-controls">Controls</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.x-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/OpenCV-video%20rendering-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white" alt="OpenCV"/>
  <img src="https://img.shields.io/badge/Pygame-real--time%20graphics-2E8B57?style=for-the-badge" alt="Pygame"/>
  <img src="https://img.shields.io/badge/Platform-desktop-lightgrey?style=for-the-badge" alt="Desktop"/>
</p>

---

## ✨ What's inside

This repository is a collection of independent visual experiments. Pick the one you want to run; each script has its own entry point.

| Experiment | What it does | Main file |
|---|---|---|
| **ASCII Eyes** | Converts a video into a fullscreen animation made from text characters. | [`eyes.py`](eyes.py) |
| **DotSketch** | Reinterprets video frames as a high-contrast grid of dots. | [`dot.py`](dot.py) |
| **One Flower** | Draws and animates a detailed, procedural rose. | [`flowers.py`](flowers.py) |
| **Digital Flower Garden** | Builds a living garden with growing stems, unfolding petals, wind and pollen. | [`flowers_garden.py`](flowers_garden.py) |
| **Original Flower Prototype** | The earlier particle-based 3D flower experiment. | [`flowers_original.py`](flowers_original.py) |

## 🌸 A closer look

<details>
<summary><strong>01 · ASCII Eyes — video, rebuilt as characters</strong></summary>

`eyes.py` reads a video with OpenCV, converts each frame to grayscale, adjusts contrast and maps brightness to an ASCII character. The character grid is sized and centred to fit the display while keeping the video's proportions.

- Accepts a video path as a command-line argument.
- Loops the video when it reaches the end.
- Runs in a fullscreen OpenCV window.
- Lets you change the character-grid detail while it plays.

</details>

<details>
<summary><strong>02 · DotSketch — video, rebuilt as dots</strong></summary>

`dot.py` samples a video frame on a grid and draws dark circles whose radii are based on pixel darkness. The result is a monochrome dot-art animation.

- Fits and centres the video artwork on a black canvas.
- Uses contrast and blur to shape the sampled image.
- Lets you adjust dot spacing in real time.
- Uses the display dimensions reported by macOS, with a fallback size.

</details>

<details>
<summary><strong>03 · One Flower — a procedural rose</strong></summary>

`flowers.py` creates a single detailed rose using Pygame drawing and generated petal sprites. Petals have layered colour, shading and vein details; the stem and leaves complete the composition. It does not need external image assets.

- Animated bloom that can be replayed.
- Fullscreen or resizable window mode.
- Optional bloom glow effect.
- Screenshot saving.

</details>

<details>
<summary><strong>04 · Digital Flower Garden — a garden that grows</strong></summary>

`flowers_garden.py` is the expanded garden experiment. It renders different flower varieties from procedural petal and leaf shapes, then animates growth, blooming and gentle wind movement. It also includes atmospheric particles and an optional bloom pass.

- Click in the window to plant another flower.
- Flowers use varied shapes, colours and timing.
- Pause, restart, fullscreen and screenshot controls.
- Includes options for deterministic seeds, screenshot rendering and frame benchmarking.

</details>

<details>
<summary><strong>05 · Original Flower Prototype — where it started</strong></summary>

`flowers_original.py` is the earlier Pygame experiment. It represents petals as 3D-projected particles, animates flower growth and bloom, and adds floating particles. It is kept in the repository as an earlier approach to compare with the later sprite-based garden.

</details>

## 🚀 Quick start

### 1. Get the code

```bash
git clone https://github.com/prabhtheone/blinking-eyes.git
cd blinking-eyes
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

### 3. Install the dependency for the experiment you want

**For ASCII Eyes or DotSketch:**

```bash
python -m pip install opencv-python numpy
```

**For the flower experiments:**

```bash
python -m pip install pygame
```

> You do not need to install both dependency sets unless you want to run both kinds of experiments. The flower scripts use Pygame; the video renderers use OpenCV and NumPy.

## ▶️ Run it

### ASCII Eyes

```bash
python eyes.py /path/to/your/video.mp4
```

If no path is supplied, the script uses `~/Downloads/Video-42747.mp4` as its default.

### DotSketch

```bash
python dot.py /path/to/your/video.mp4
```

If no path is supplied, it uses the same default video path as above.

### One Flower

```bash
python flowers.py
```

Run in a window instead of fullscreen:

```bash
python flowers.py --windowed
```

### Digital Flower Garden

```bash
python flowers_garden.py
```

Run in a window:

```bash
python flowers_garden.py --windowed
```

The garden also supports options such as `--seed`, `--no-bloom`, `--screenshot-at`, `--screenshot-path` and `--benchmark-frames`. Use `python flowers_garden.py --help` to see the available arguments.

### Original Flower Prototype

```bash
python flowers_original.py
```

## ⌨️ Keyboard controls

### Video experiments

| Key | Action |
|---|---|
| `Space` / `Enter` | Pause or resume |
| `+` / `=` | Increase dot spacing in DotSketch / increase ASCII detail in ASCII Eyes |
| `-` | Decrease dot spacing / ASCII detail |
| `R` | Reset dot spacing (DotSketch only) |
| `Esc` / `Q` | Quit |

### One Flower and Digital Flower Garden

| Key | Action |
|---|---|
| `Space` | Pause or resume |
| `R` | Replay the rose / restart the garden |
| `F` | Toggle fullscreen |
| `S` | Save a screenshot |
| `B` | Toggle bloom glow |
| `Esc` | Quit |
| Left click | Plant a flower (Digital Flower Garden only) |

The original prototype supports `Space` to pause, `R` to restart and `Esc` to quit.

## 🗂️ Repository map

```text
blinking-eyes/
├── dot.py              # Live dot-matrix video renderer (OpenCV + NumPy)
├── eyes.py             # Fullscreen ASCII video renderer (OpenCV + NumPy)
├── flowers.py          # Single procedural rose (Pygame)
├── flowers_garden.py   # Interactive procedural flower garden (Pygame)
├── flowers_original.py # Earlier 3D particle flower prototype (Pygame)
└── .gitignore          # Ignores the local virtual environment and macOS metadata
```

### The five main Python files

- **`eyes.py`** — video input, grayscale processing, character mapping, fullscreen display and playback controls.
- **`dot.py`** — video input, dot-grid sampling, darkness-to-radius mapping and live dot-spacing controls.
- **`flowers.py`** — procedural petal sprite generation, rose composition, bloom animation and screenshot/fullscreen controls.
- **`flowers_garden.py`** — flower varieties, sprite-based garden rendering, growth and wind animation, click-to-plant interaction and optional visual effects.
- **`flowers_original.py`** — the first particle-based flower implementation, including 3D projection and floating particles.

## 🧰 Requirements

- Python 3
- A desktop environment capable of opening graphical windows
- A video file for `eyes.py` and `dot.py`
- OpenCV and NumPy for the video experiments
- Pygame for the flower experiments

The video scripts currently use macOS's `system_profiler` to detect display dimensions and fall back to a preset resolution if that command is unavailable. The flower scripts use Pygame's display APIs.

## 💡 A note on the project

These experiments explore different ways of making ordinary pixels feel expressive: text, dots, procedural shapes, motion and interaction. They are separate scripts rather than one combined application.

If you try one, tweak it, or build on the idea, feel free to explore and experiment.

---

<p align="center">
  Made with Python, curiosity, and a little visual magic ✦<br/>
  <a href="https://github.com/prabhtheone">Prabhjot Singh</a> ·
  <a href="https://github.com/prabhtheone/blinking-eyes">Repository</a>
</p>
