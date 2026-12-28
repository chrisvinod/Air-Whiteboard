from dataclasses import dataclass

CANVAS_HEIGHT = 1000.0


@dataclass(frozen=True)
class CameraSettings:
    index: int = 0
    max_index: int = 3
    width: int = 640
    height: int = 480
    fps: int = 30
    first_frame_timeout_s: float = 5.0
    lost_after_s: float = 2.0
    retry_every_s: float = 2.0


@dataclass(frozen=True)
class TrackingSettings:
    detection_confidence: float = 0.6
    presence_confidence: float = 0.6
    tracking_confidence: float = 0.6

    right_hand_label: str = "Right"
    min_handedness_score: float = 0.80

    max_palm_tilt_deg: float = 65.0
    max_roll_deg: float = 60.0
    min_palm_size: float = 0.06
    max_jump_per_s: float = 6.0

    pictures_before_following: int = 5
    same_hand_distance: float = 0.10

    keep_tolerance: float = 1.12

    stable_time_s: float = 0.15
    max_frame_gap_s: float = 0.25


@dataclass(frozen=True)
class MappingSettings:
    region_width: float = 0.70
    region_max_height: float = 0.60
    center_x: float = 0.50
    center_y: float = 0.42
    palm_center_y: float = 0.62


@dataclass(frozen=True)
class SmoothingSettings:
    min_cutoff: float = 0.5
    beta: float = 0.008
    speed_cutoff: float = 1.0


@dataclass(frozen=True)
class GestureSettings:
    extended_reach: float = 0.60
    folded_reach: float = 0.35
    drawing_min_reach: float = 0.50

    thumb_folded: float = 1.30
    thumb_out: float = 1.50
    thumb_open_palm: float = 1.30

    fingers_joined: float = 0.17
    fingers_loose: float = 0.19
    fingers_separated: float = 0.22
    loose_time_s: float = 0.20

    drawing_hold_s: float = 0.12
    ink_delay_s: float = 0.05
    ink_delay_after_switch_s: float = 0.20
    drawing_release_s: float = 0.05

    drawing_turn_start: float = 45.0
    drawing_turn_stop: float = 55.0

    change_lowered: float = 0.07
    change_raised: float = 0.20
    change_thumb: float = 0.25
    change_max_s: float = 0.40

    colour_hold_s: float = 0.25
    eraser_hold_s: float = 0.30
    eraser_move_distance: float = 25.0
    eraser_move_time_s: float = 0.30
    erasing_min_reach: float = 0.50
    other_gesture_s: float = 0.15
    forget_hand_s: float = 1.0
    palm_always_s: float = 1.0
    palm_after_undo_s: float = 1.3

    thumb_fist: float = 1.40
    undo_hold_s: float = 0.50
    undo_max_movement: float = 0.025
    undo_cancel_distance: float = 0.12
    fist_cooldown_s: float = 0.50
    closing_time_s: float = 0.60

    both_palms_hold_s: float = 0.70
    both_palms_max_tilt: float = 60.0

    gesture_release_s: float = 0.10

    retreat_window_s: float = 0.5
    retreat_suspected: float = 0.94
    retreat_certain: float = 0.82


@dataclass(frozen=True)
class CanvasSettings:
    aspect: float | None = None
    brush_width: float = 6.0
    min_point_distance: float = 1.5
    eraser_radius: float = 45.0
    max_undo_operations: int = 500
    ink_smoothing: float = 1.6


@dataclass(frozen=True)
class Settings:
    camera: CameraSettings = CameraSettings()
    tracking: TrackingSettings = TrackingSettings()
    mapping: MappingSettings = MappingSettings()
    smoothing: SmoothingSettings = SmoothingSettings()
    gestures: GestureSettings = GestureSettings()
    canvas: CanvasSettings = CanvasSettings()
