# Air Whiteboard

Air Whiteboard is a Windows desktop application for drawing in the air. A webcam tracks the right hand, and hand gestures draw, change colour, erase, undo and clear on a plain white canvas. The webcam picture is used only for tracking. It is never displayed or saved.

## Features

- Freehand drawing with the index and middle fingers
- Three colours, selected by gesture: red, green and yellow
- Eraser that removes whole strokes
- Undo for drawing, erasing and Clear All (up to 500 steps)
- Pointer smoothing with a One Euro Filter
- Automatic reconnection if the webcam stops responding
- Webcam active only while the application window has the focus
- Optional JSON settings file and a technical log
- Runs on the CPU; no graphics card is required

## Technologies

| Purpose | Technology |
|---|---|
| Language | Python 3.12 |
| Webcam capture | OpenCV |
| Hand tracking | MediaPipe Hand Landmarker (pretrained model, 21 landmarks per hand) |
| Geometry and collision detection | NumPy |
| Desktop interface | PySide6 (Qt) |
| Packaging | PyInstaller |
| Tests | `unittest` |

## Installation

Requirements: Windows 10 or 11 (64-bit), Python 3.12 (64-bit) and a webcam.

1. Download or clone this repository, and open PowerShell in its folder.
2. Create a virtual environment and install the dependencies:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

3. Check that the hand model exists at `assets\hand_landmarker.task`. If it is missing, download **HandLandmarker (full)** from the Models section of the [MediaPipe documentation](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker/index) and place it there.

MediaPipe is pinned to 0.10.33, because releases from 0.10.35 on send usage metrics to Google. The build stops if another version is installed.

## Running the application

Double-click `run.bat`, or run:

```powershell
.\.venv\Scripts\python.exe main.py
```

A start screen checks the settings, screen, OpenCV, MediaPipe, hand model and webcam. If a check fails, the whiteboard still opens and describes the problem.

F11 switches fullscreen on and off, and Esc leaves it. Some laptops need Fn + F11.

## Gesture controls

Use the right hand with the palm towards the webcam.

| Gesture | Action |
|---|---|
| Index and middle finger raised and **joined**, others folded | Draw |
| **Separate** the two fingers | End the stroke. Join them again to start a new one |
| Thumb only | Red |
| Thumb and index finger | Green |
| Thumb, index and middle finger, **spread apart** | Yellow |
| Open palm, then **move** it | Erase every stroke that the circle touches |
| Closed fist, held **still** for 0.5 seconds | Undo. Open the hand before the next undo |
| **Both** palms open for 0.7 seconds | Clear All. Undo restores the drawing |

- The pointer is pale while pointing and dark while drawing.
- After each stroke, and when the hand comes into view, separate the fingers once before drawing.
- The first fist after erasing only puts the eraser away. Open the hand, then make a fist to undo.
- Right after an undo, hold the open palm for 1.3 seconds to get the eraser.
- The left hand is ignored, except for Clear All.

## Configuration

The application has no settings window. Settings are read from `%APPDATA%\AirWhiteboard\settings.json`, which is created on the first start. Add individual values to `overrides`, then restart the application. This example selects the second webcam and a larger eraser:

```json
{
  "overrides": {
    "camera": {"index": 1},
    "canvas": {"eraser_radius": 60}
  }
}
```

Invalid entries are reported and ignored. Delete the file to restore the defaults. `config.template.json` lists every setting with its default, and [All settings](#all-settings) explains them.

## Troubleshooting

| Problem | Solution |
|---|---|
| "Hand Not Detected" | Show the right palm with all fingers in view, about an arm's length away, in good light |
| Webcam unavailable | Close other programs that use it, and allow desktop apps under Settings > Privacy & security > Camera |
| Wrong webcam | Change `camera.index`, see [Configuration](#configuration) |
| Other problems | Check the log in `%LOCALAPPDATA%\AirWhiteboard\logs` |

## Privacy

Only the settings file and a text log (at most 4 MB) are saved. Webcam pictures, hand positions and drawings are never saved.

## Testing

Run the automated tests, which need no webcam:

```powershell
.\.venv\Scripts\python.exe -m unittest
```

`MANUAL_TESTS.md` is a checklist for testing with a real webcam. These guided checks use the webcam and produce a report:

```powershell
.\.venv\Scripts\python.exe -m tools.tracking_check
.\.venv\Scripts\python.exe -m tools.drawing_check
.\.venv\Scripts\python.exe -m tools.gesture_check
.\.venv\Scripts\python.exe -m tools.fist_check
```

`tools.finger_check` measures the finger values of a hand. Use it when the gesture limits need adjusting for another person.

## Building the Windows executable

```powershell
.\.venv\Scripts\python.exe -m PyInstaller air_whiteboard.spec --noconfirm
```

The result is the folder `dist\AirWhiteboard`, which contains `AirWhiteboard.exe`, the libraries and the hand model. Keep the whole folder together when copying or sharing it. The build is a folder because a single file would have to unpack several hundred megabytes at every start.

The executable is not signed, so Windows may show a "Windows protected your PC" message on the first start.

## Project structure

| Path | Contents |
|---|---|
| `main.py`, `air_whiteboard/app.py` | Entry point and start sequence |
| `air_whiteboard/worker.py` | Background thread for webcam and tracking |
| `air_whiteboard/camera/` | Webcam capture and fallback between webcams |
| `air_whiteboard/tracking/` | MediaPipe, hand selection, landmark geometry and smoothing |
| `air_whiteboard/gestures/` | Finger measurement and gesture state machine |
| `air_whiteboard/drawing/`, `air_whiteboard/history/` | Strokes, rendering, eraser collision and undo |
| `air_whiteboard/gui/` | Window, canvas, status panel and start screen |
| `air_whiteboard/config/` | Default settings and the settings file |
| `air_whiteboard/utils/` | Logging, start checks and file paths |
| `assets/` | MediaPipe hand model |
| `tests/`, `tools/` | Automated tests and webcam checks |
| `air_whiteboard.spec`, `build_files/` | PyInstaller build configuration |

After changing `settings.py`, run `python -m tools.make_config_template` and update [All settings](#all-settings).

## All settings

These names go into `overrides` in the settings file, inside their group (see [Configuration](#configuration)). The defaults were tuned with one webcam and one hand, so other setups may need small adjustments. Change one value at a time.

Lengths called "canvas units" don't depend on the window size: the canvas is always 1000 units high. Names ending in `_s` are times in seconds.

### camera

| Name | Default | Meaning |
|---|---|---|
| `index` | 0 | Webcam to try first |
| `max_index` | 3 | If that one fails, try the others up to this number |
| `width`, `height` | 640, 480 | Requested picture size. More pixels cost time and don't improve tracking |
| `fps` | 30 | Requested pictures per second |
| `first_frame_timeout_s` | 5.0 | How long a newly opened webcam may take to start |
| `lost_after_s` | 2.0 | No new picture for this long means the webcam is lost |
| `retry_every_s` | 2.0 | Time between attempts to reconnect |

### tracking

| Name | Default | Meaning |
|---|---|---|
| `detection_confidence`, `presence_confidence`, `tracking_confidence` | 0.6, 0.6, 0.6 | MediaPipe's own confidence limits, from 0 to 1 |
| `right_hand_label` | "Right" | MediaPipe's name for the real right hand in an unmirrored picture |
| `min_handedness_score` | 0.8 | How sure MediaPipe must be that it is a right hand |
| `max_palm_tilt_deg` | 65.0 | 0 = palm faces the webcam, 90 = edge-on, 180 = back of the hand |
| `max_roll_deg` | 60.0 | 0 = fingers point up, 90 = fingers point sideways |
| `min_palm_size` | 0.06 | Palm length compared with the picture height. Smaller means too far away |
| `max_jump_per_s` | 6.0 | Fastest believable wrist movement, in picture widths per second |
| `pictures_before_following` | 5 | Pictures in a row with only the right hand before the faster one-hand search starts |
| `same_hand_distance` | 0.1 | How closely both searches must agree on the hand's position |
| `keep_tolerance` | 1.12 | An accepted hand gets this much more room at the limits, so it doesn't flicker |
| `stable_time_s` | 0.15 | Tracking must be good for this long before it is used |
| `max_frame_gap_s` | 0.25 | A longer pause between pictures restarts that wait |

### mapping

The part of the webcam picture that covers the whole canvas. It is smaller than the picture, so the hand stays in view at the canvas edges.

| Name | Default | Meaning |
|---|---|---|
| `region_width` | 0.7 | Width, as a fraction of the picture width |
| `region_max_height` | 0.6 | Largest height, as a fraction of the picture height |
| `center_x`, `center_y` | 0.5, 0.42 | Centre of the region for the pointer. It is above the middle, to leave room for the wrist |
| `palm_center_y` | 0.62 | The same for the eraser, because the palm is lower than the fingertips |

### smoothing

The One Euro Filter, which steadies the pointer.

| Name | Default | Meaning |
|---|---|---|
| `min_cutoff` | 0.5 | Lower = steadier when the hand is slow, but with more delay |
| `beta` | 0.008 | Higher = less delay when the hand is fast |
| `speed_cutoff` | 1.0 | Smoothing of the measured speed itself |

### gestures

**Fingers and thumb.** Finger reach is about 1 for a straight finger and about 0 for a curled one. The thumb value is the distance from the thumb tip to the little-finger knuckle, in palm widths.

| Name | Default | Meaning |
|---|---|---|
| `extended_reach` | 0.6 | From here on, a finger counts as raised |
| `folded_reach` | 0.35 | Up to here, a finger counts as folded. In between it is unclear |
| `thumb_folded` | 1.3 | Drawing can start with the thumb below this |
| `thumb_out` | 1.5 | Drawing stops with the thumb above this. Colours need it |
| `thumb_open_palm` | 1.3 | The open palm accepts a more relaxed thumb |

**Drawing.** The gap is the sideways distance between the index and middle fingertips, in palm lengths.

| Name | Default | Meaning |
|---|---|---|
| `drawing_min_reach` | 0.5 | Below this, a drawing finger is being lowered |
| `fingers_joined` | 0.17 | Largest average gap while starting a line |
| `fingers_loose` | 0.19 | A gap above this ends the line after `loose_time_s` |
| `loose_time_s` | 0.2 | See `fingers_loose` |
| `fingers_separated` | 0.22 | A gap above this ends the line at once |
| `drawing_hold_s` | 0.12 | How long to hold the gesture before the pointer turns dark |
| `ink_delay_s` | 0.05 | Extra wait before ink appears, while writing |
| `ink_delay_after_switch_s` | 0.2 | The same after a colour, the eraser, undo or Clear All |
| `drawing_release_s` | 0.05 | Shorter interruptions don't end a line |
| `drawing_turn_start`, `drawing_turn_stop` | 45.0, 55.0 | Degrees the palm may be turned away to start and to keep drawing |

**Clean line ends.** Signs that the fingers begin to change to another gesture. The line is then cut back to where the change began.

| Name | Default | Meaning |
|---|---|---|
| `change_lowered` | 0.07 | Index or middle finger lowered by this much |
| `change_raised` | 0.2 | Ring or little finger raised by this much |
| `change_thumb` | 0.25 | Thumb moved out by this much |
| `change_max_s` | 0.4 | If it lasts longer, it was not a change of gesture |
| `retreat_window_s` | 0.5 | The hand's size is compared with its largest size during this time, to notice a hand pulling back |
| `retreat_suspected` | 0.94 | Below this size, new ink is provisional |
| `retreat_certain` | 0.82 | Below this size, the hand is pulling back and the line ends |

**Colours and eraser**

| Name | Default | Meaning |
|---|---|---|
| `colour_hold_s` | 0.25 | How long to hold a colour gesture |
| `eraser_hold_s` | 0.3 | How long to hold an open palm to get the eraser |
| `eraser_move_distance` | 25.0 | The palm must move this far, in canvas units, before anything is erased |
| `eraser_move_time_s` | 0.3 | It must do so within this time |
| `erasing_min_reach` | 0.5 | Below this, a finger is being closed and erasing stops |
| `other_gesture_s` | 0.15 | After a fist, showing another gesture for this long makes the eraser available again |
| `forget_hand_s` | 1.0 | So does taking the hand away for this long |
| `palm_always_s` | 1.0 | So does simply keeping the palm open for this long |
| `palm_after_undo_s` | 1.3 | The same right after an undo |

**Undo and Clear All**

| Name | Default | Meaning |
|---|---|---|
| `thumb_fist` | 1.4 | Largest thumb value for a fist |
| `undo_hold_s` | 0.5 | How long to hold the fist still |
| `undo_max_movement` | 0.025 | Movement still accepted as "still", in metres |
| `undo_cancel_distance` | 0.12 | A fist that moves this far, in metres, is ignored |
| `fist_cooldown_s` | 0.5 | Shortest time between two undos |
| `closing_time_s` | 0.6 | After erasing, a finger that is still up counts as an open hand only after this time |
| `both_palms_hold_s` | 0.7 | How long to hold both palms open. Always at least 0.1 s longer than the other gestures |
| `both_palms_max_tilt` | 60.0 | Degrees the left palm may be turned away |
| `gesture_release_s` | 0.1 | Shorter interruptions don't count as releasing a gesture |

### canvas

| Name | Default | Meaning |
|---|---|---|
| `aspect` | null | Width divided by height. `null` = the shape of the screen |
| `brush_width` | 6.0 | Line width, in canvas units |
| `min_point_distance` | 1.5 | Points closer than this, in canvas units, are left out |
| `eraser_radius` | 45.0 | Size of the eraser circle, in canvas units |
| `max_undo_operations` | 500 | Older steps are forgotten |
| `ink_smoothing` | 1.6 | Smoothing applied when a line ends. Larger = smoother |
