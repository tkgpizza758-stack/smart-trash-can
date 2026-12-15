
import argparse
import math
import socket
import time
import secrets
import subprocess
import tempfile
import os

from pathlib import Path
from collections import deque

import cv2
import numpy as np

from picamera2 import Picamera2

import settings as cfg


# ==========================================
# ファイル設定
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

INTRINSICS_FILE = BASE_DIR / "intrinsics.npz"
FLOOR_FILE = BASE_DIR / "floor_pose.npz"

SIZE = (
    cfg.FRAME_WIDTH,
    cfg.FRAME_HEIGHT
)

WINDOW = "Smart Trashbox"

KERNEL = np.ones(
    (3, 3),
    np.uint8
)


# ==========================================
# Wi-Fi接続
# ==========================================

def connect_wifi():

    if not cfg.AUTO_CONNECT_WIFI:

        print("Using OS network connection")
        return

    from wifi_secrets import SSID, PASSPHRASE

    if "\n" in PASSPHRASE or "\r" in PASSPHRASE:

        raise ValueError("Invalid passphrase")

    def nmcli(args, check=True):

        result = subprocess.run(
            ["nmcli"] + args,
            capture_output=True,
            text=True,
            timeout=60
        )

        if check and result.returncode != 0:

            raise RuntimeError(
                "NetworkManager operation failed"
            )

        return result

    profile = cfg.WIFI_PROFILE
    interface = cfg.WIFI_INTERFACE

    nmcli(["radio", "wifi", "on"])

    result = nmcli(
        ["connection", "show", "id", profile],
        check=False
    )

    if result.returncode != 0:

        nmcli([
            "connection", "add",
            "type", "wifi",
            "ifname", interface,
            "con-name", profile,
            "ssid", SSID
        ])

    nmcli([
        "connection", "modify", profile,

        "802-11-wireless.ssid", SSID,

        "wifi-sec.key-mgmt", "wpa-psk",

        "wifi-sec.psk-flags", "2",

        "wifi-sec.psk", "",

        "ipv4.method", "auto",

        "connection.autoconnect", "no"
    ])

    password_file = None

    try:

        # 一時ファイルを使用し、
        # パスフレーズを引数に含めない
        with tempfile.NamedTemporaryFile(
            mode="w",
            dir="/dev/shm",
            prefix="wifi_secret_",
            delete=False
        ) as f:

            password_file = f.name

            os.chmod(password_file, 0o600)

            f.write(
                "802-11-wireless-security.psk:"
                + PASSPHRASE
                + "\n"
            )

        nmcli([
            "--wait", "30",
            "connection", "up",
            "id", profile,
            "ifname", interface,
            "passwd-file", password_file
        ])

    finally:

        if password_file is not None:

            os.unlink(password_file)

    print("Wi-Fi connected")


# ==========================================
# カメラ起動
# ==========================================

def open_camera():

    camera = Picamera2()

    camera_config = camera.create_preview_configuration(
        main={
            "size": SIZE,
            "format": "RGB888"
        },
        controls={
            "FrameRate": cfg.FPS
        },
        buffer_count=4,
        queue=False
    )

    camera.configure(camera_config)

    controls = {}

    # AF対応機種ではフォーカスを固定
    if (
        "AfMode" in camera.camera_controls
        and "LensPosition" in camera.camera_controls
    ):

        controls["AfMode"] = 0

        controls["LensPosition"] = (
            cfg.LENS_POSITION
        )

    # 必要に応じて露光を固定
    if cfg.MANUAL_EXPOSURE:

        controls["AeEnable"] = False

        controls["ExposureTime"] = (
            cfg.EXPOSURE_US
        )

        controls["AnalogueGain"] = (
            cfg.ANALOGUE_GAIN
        )

    if controls:

        camera.set_controls(controls)

    camera.start()

    time.sleep(1.5)

    return camera


# ==========================================
# フレーム取得
# ==========================================

def capture_frame(camera):

    request = camera.capture_request()

    try:

        frame = request.make_array("main")

        metadata = request.get_metadata()

        # センサーのタイムスタンプ
        sensor_time = metadata.get(
            "SensorTimestamp"
        )

        if sensor_time is None:

            timestamp = time.monotonic()

        else:

            timestamp = sensor_time / 1e9

    finally:

        request.release()

    return frame, timestamp


# ==========================================
# 画面への文字表示
# ==========================================

def put_text(frame, text, x, y,
             color=(255, 255, 255),
             scale=0.55):

    cv2.putText(
        frame,
        str(text),
        (x, y),
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        (0, 0, 0),
        3,
        cv2.LINE_AA
    )

    cv2.putText(
        frame,
        str(text),
        (x, y),
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        color,
        1,
        cv2.LINE_AA
    )


# ==========================================
# カメラ内部パラメータ校正
# ==========================================

def calibrate_intrinsics(camera):

    cols, rows = cfg.CHESSBOARD

    obj = np.zeros(
        (cols * rows, 3),
        np.float32
    )

    obj[:, :2] = (
        np.mgrid[0:cols, 0:rows]
        .T.reshape(-1, 2)
        * cfg.SQUARE_SIZE
    )

    object_points = []
    image_points = []

    cv2.namedWindow(WINDOW)

    print("C: Capture calibration image")
    print("S: Calculate and save")
    print("Q: Quit")

    while True:

        frame, _ = capture_frame(camera)

        gray = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2GRAY
        )

        found, corners = cv2.findChessboardCorners(
            gray,
            cfg.CHESSBOARD,
            cv2.CALIB_CB_ADAPTIVE_THRESH
            | cv2.CALIB_CB_NORMALIZE_IMAGE
            | cv2.CALIB_CB_FAST_CHECK
        )

        display = frame.copy()

        if found:

            corners = cv2.cornerSubPix(
                gray,
                corners,
                (11, 11),
                (-1, -1),
                (
                    cv2.TERM_CRITERIA_EPS
                    | cv2.TERM_CRITERIA_MAX_ITER,
                    30,
                    0.001
                )
            )

            cv2.drawChessboardCorners(
                display,
                cfg.CHESSBOARD,
                corners,
                found
            )

        put_text(
            display,
            "Images: {}".format(
                len(image_points)
            ),
            15, 30
        )

        put_text(
            display,
            "C: capture  S: save  Q: quit",
            15, 60
        )

        cv2.imshow(WINDOW, display)

        key = cv2.waitKey(1) & 0xFF

        if key == ord("q"):

            return

        if key == ord("c") and found:

            object_points.append(obj.copy())

            image_points.append(corners.copy())

            print(
                "Captured:",
                len(image_points)
            )

        if key == ord("s"):

            if (
                len(image_points)
                < cfg.MIN_CALIBRATION_IMAGES
            ):

                print("More images required")
                continue

            rms, matrix, distortion, _, _ = (
                cv2.calibrateCamera(
                    object_points,
                    image_points,
                    SIZE,
                    None,
                    None
                )
            )

            print("Calibration RMS:", rms)

            if not np.isfinite(rms) or rms > 1.0:

                print(
                    "Calibration error too large."
                    " Capture better images."
                )

                continue

            np.savez(
                INTRINSICS_FILE,
                K=matrix,
                D=distortion,
                size=np.array(SIZE)
            )

            print("Saved:", INTRINSICS_FILE)

            return


# ==========================================
# 内部パラメータ読み込み
# ==========================================

def load_intrinsics():

    with np.load(INTRINSICS_FILE) as data:

        matrix = data["K"]
        distortion = data["D"]

        image_size = tuple(
            data["size"].tolist()
        )

    if image_size != SIZE:

        raise RuntimeError(
            "Camera resolution has changed"
        )

    return matrix, distortion


# ==========================================
# 床面基準点
# ==========================================

def floor_points():

    w = cfg.FIELD_WIDTH
    d = cfg.FIELD_DEPTH

    return np.array([
        [0, 0, 0],
        [w, 0, 0],
        [w, d, 0],
        [0, d, 0],
        [w / 2, d / 2, 0],
        [w / 2, 0, 0]
    ], dtype=np.float64)


# ==========================================
# カメラ位置・姿勢の校正
# ==========================================

def calibrate_floor(camera):

    matrix, distortion = load_intrinsics()

    points_3d = floor_points()

    clicked = []

    frame, _ = capture_frame(camera)

    def mouse_callback(event, x, y, flags, param):

        if (
            event == cv2.EVENT_LBUTTONDOWN
            and len(clicked) < len(points_3d)
        ):

            clicked.append((x, y))

    cv2.namedWindow(WINDOW)

    cv2.setMouseCallback(
        WINDOW,
        mouse_callback
    )

    print("Click 6 floor points in order")
    print("R: Reset  S: Save  Q: Quit")

    while True:

        display = frame.copy()

        for i, point in enumerate(clicked):

            cv2.circle(
                display,
                point,
                5,
                (0, 0, 255),
                -1
            )

            put_text(
                display,
                i + 1,
                point[0] + 8,
                point[1] - 8
            )

        put_text(
            display,
            "Floor points: {}/6".format(
                len(clicked)
            ),
            15, 30
        )

        put_text(
            display,
            "R: reset  S: save  Q: quit",
            15, 60
        )

        cv2.imshow(WINDOW, display)

        key = cv2.waitKey(20) & 0xFF

        if key == ord("q"):

            return

        if key == ord("r"):

            clicked.clear()

        if key != ord("s"):

            continue

        if len(clicked) != 6:

            print("6 points are required")
            continue

        points_2d = np.array(
            clicked,
            dtype=np.float64
        )

        ok, rvec, tvec = cv2.solvePnP(
            points_3d,
            points_2d,
            matrix,
            distortion,
            flags=cv2.SOLVEPNP_ITERATIVE
        )

        if not ok:

            print("Pose estimation failed")
            continue

        rotation, _ = cv2.Rodrigues(rvec)

        camera_position = (
            -rotation.T @ tvec.reshape(3)
        )

        projected, _ = cv2.projectPoints(
            points_3d,
            rvec,
            tvec,
            matrix,
            distortion
        )

        error = projected.reshape(-1, 2) - points_2d

        rms = np.sqrt(
            np.mean(
                np.sum(error ** 2, axis=1)
            )
        )

        depths = (
            rotation @ points_3d.T
            + tvec.reshape(3, 1)
        )[2]

        print("Reprojection error:", rms)
        print("Camera XYZ:", camera_position)

        if (
            not np.isfinite(rms)
            or rms > 4.0
            or camera_position[2] <= cfg.RIM_HEIGHT
            or np.any(depths <= 0)
        ):

            print("Invalid floor calibration")
            print("Check point order and dimensions")

            continue

        np.savez(
            FLOOR_FILE,
            rvec=rvec,
            tvec=tvec,
            field=np.array([
                cfg.FIELD_WIDTH,
                cfg.FIELD_DEPTH
            ]),
            K=matrix,
            D=distortion
        )

        print("Saved:", FLOOR_FILE)

        return


# ==========================================
# 3次元座標計算クラス
# ==========================================

class Geometry:

    def __init__(self):

        self.K, self.D = load_intrinsics()

        with np.load(FLOOR_FILE) as data:

            self.rvec = data["rvec"]
            self.tvec = data["tvec"].reshape(3)

            field = data["field"]

            if not np.allclose(
                field,
                [
                    cfg.FIELD_WIDTH,
                    cfg.FIELD_DEPTH
                ]
            ):

                raise RuntimeError(
                    "Floor dimensions have changed"
                )

            if (
                not np.allclose(data["K"], self.K)
                or not np.allclose(data["D"], self.D)
            ):

                raise RuntimeError(
                    "Recalibrate the floor"
                )

        self.R, _ = cv2.Rodrigues(
            self.rvec
        )

        self.camera_position = (
            -self.R.T @ self.tvec
        )

    # --------------------------------------
    # 画像座標から正規化光線を取得
    # --------------------------------------

    def rays(self, pixels):

        pixels = np.asarray(
            pixels,
            dtype=np.float64
        ).reshape(-1, 1, 2)

        normalized = cv2.undistortPoints(
            pixels,
            self.K,
            self.D
        ).reshape(-1, 2)

        rays = np.column_stack((
            normalized,
            np.ones(len(normalized))
        ))

        rays /= np.linalg.norm(
            rays,
            axis=1,
            keepdims=True
        )

        return rays

    # --------------------------------------
    # カメラ座標から世界座標へ
    # --------------------------------------

    def camera_to_world(self, xyz):

        return self.R.T @ (
            np.asarray(xyz) - self.tvec
        )

    # --------------------------------------
    # 既知の高さの平面と光線の交点
    # --------------------------------------

    def pixel_to_plane(self, pixel, height):

        ray = self.rays([pixel])[0]

        world_ray = self.R.T @ ray

        if abs(world_ray[2]) < 1e-8:

            return None

        distance = (
            height - self.camera_position[2]
        ) / world_ray[2]

        if distance <= 0:

            return None

        return (
            self.camera_position
            + distance * world_ray
        )

    # --------------------------------------
    # 球体輪郭から3次元位置を推定
    # --------------------------------------

    def sphere_position(self, contour):

        pixels = contour.reshape(-1, 2)

        if len(pixels) < 12:

            return None

        rays = self.rays(pixels)

        center = rays.mean(axis=0)

        # 単位球上に投影した輪郭は、
        # 理想的には同一平面上の円となる
        _, _, vh = np.linalg.svd(
            rays - center,
            full_matrices=False
        )

        direction = vh[-1]

        if np.dot(direction, center) < 0:

            direction = -direction

        cos_angles = np.clip(
            rays @ direction,
            -1.0,
            1.0
        )

        angles = np.arccos(cos_angles)

        angular_radius = np.median(angles)

        if not 0.003 < angular_radius < 0.35:

            return None

        # 円形から大きく外れる輪郭を拒否
        if (
            np.std(angles)
            > angular_radius * 0.20
        ):

            return None

        radius = cfg.BALL_DIAMETER / 2

        distance = (
            radius / math.sin(angular_radius)
        )

        if not 0.2 < distance < 8.0:

            return None

        xyz_camera = direction * distance

        if xyz_camera[2] <= 0:

            return None

        xyz_world = self.camera_to_world(
            xyz_camera
        )

        if not np.all(np.isfinite(xyz_world)):

            return None

        if not (
            -1.0 < xyz_world[0]
            < cfg.FIELD_WIDTH + 1.0

            and -1.0 < xyz_world[1]
            < cfg.FIELD_DEPTH + 1.0

            and -0.10 < xyz_world[2] < 4.0
        ):

            return None

        return xyz_world

    # --------------------------------------
    # 世界座標を画像に投影
    # --------------------------------------

    def project(self, xyz):

        xyz = np.asarray(
            xyz,
            dtype=np.float64
        ).reshape(3)

        camera_xyz = self.R @ xyz + self.tvec

        if camera_xyz[2] <= 0:

            return None

        pixels, _ = cv2.projectPoints(
            xyz.reshape(1, 1, 3),
            self.rvec,
            self.tvec,
            self.K,
            self.D
        )

        pixel = pixels.reshape(2)

        if not np.all(np.isfinite(pixel)):

            return None

        x, y = map(
            int,
            np.round(pixel)
        )

        if not (
            0 <= x < cfg.FRAME_WIDTH
            and 0 <= y < cfg.FRAME_HEIGHT
        ):

            return None

        return x, y


# ==========================================
# 色検出
# ==========================================

def detect_blob(hsv, low, high,
                min_area, circular=False):

    mask = cv2.inRange(
        hsv,
        np.array(low, dtype=np.uint8),
        np.array(high, dtype=np.uint8)
    )

    mask = cv2.morphologyEx(
        mask,
        cv2.MORPH_OPEN,
        KERNEL
    )

    mask = cv2.morphologyEx(
        mask,
        cv2.MORPH_CLOSE,
        KERNEL
    )

    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE
    )

    candidates = []

    for contour in contours:

        area = cv2.contourArea(contour)

        if area < min_area:

            continue

        x, y, w, h = cv2.boundingRect(
            contour
        )

        # 画面端で切れた物体は拒否
        if (
            x <= 2 or y <= 2
            or x + w >= cfg.FRAME_WIDTH - 2
            or y + h >= cfg.FRAME_HEIGHT - 2
        ):

            continue

        if circular:

            perimeter = cv2.arcLength(
                contour,
                True
            )

            if perimeter <= 0:

                continue

            circularity = (
                4 * math.pi * area
                / (perimeter ** 2)
            )

            if circularity < 0.60:

                continue

            ratio = w / max(h, 1)

            if not 0.65 < ratio < 1.5:

                continue

        candidates.append((area, contour))

    candidates.sort(
        key=lambda item: item[0],
        reverse=True
    )

    if not candidates:

        return None

    # 同程度の候補が複数ある場合は
    # 誤認識防止のため検出しない
    if (
        len(candidates) > 1
        and candidates[1][0]
        > candidates[0][0] * 0.65
    ):

        return None

    contour = candidates[0][1]

    moments = cv2.moments(contour)

    if moments["m00"] == 0:

        return None

    center = (
        moments["m10"] / moments["m00"],
        moments["m01"] / moments["m00"]
    )

    return center, contour


# ==========================================
# 台車の位置・方向検出
# ==========================================

def detect_car(hsv, geometry):

    front = detect_blob(
        hsv,
        cfg.FRONT_HSV_LOW,
        cfg.FRONT_HSV_HIGH,
        cfg.MARKER_MIN_AREA
    )

    rear = detect_blob(
        hsv,
        cfg.REAR_HSV_LOW,
        cfg.REAR_HSV_HIGH,
        cfg.MARKER_MIN_AREA
    )

    if front is None or rear is None:

        return None

    front_xyz = geometry.pixel_to_plane(
        front[0],
        cfg.MARKER_HEIGHT
    )

    rear_xyz = geometry.pixel_to_plane(
        rear[0],
        cfg.MARKER_HEIGHT
    )

    if front_xyz is None or rear_xyz is None:

        return None

    front_xy = front_xyz[:2]
    rear_xy = rear_xyz[:2]

    vector = front_xy - rear_xy

    spacing = np.linalg.norm(vector)

    if not (
        cfg.MARKER_SPACING * 0.65
        <= spacing
        <= cfg.MARKER_SPACING * 1.35
    ):

        return None

    position = (front_xy + rear_xy) / 2

    heading = math.atan2(
        vector[1],
        vector[0]
    )

    return {
        "position": position,
        "heading": heading,
        "front_pixel": front[0],
        "rear_pixel": rear[0]
    }


# ==========================================
# 球体トラッキングと軌道予測
# ==========================================

class BallTracker:

    def __init__(self):

        self.history = deque(maxlen=30)

    def reset(self):

        self.history.clear()

    def update(self, timestamp, xyz):

        xyz = np.asarray(
            xyz,
            dtype=np.float64
        )

        if self.history:

            last_t, last_xyz = self.history[-1]

            dt = timestamp - last_t

            jump = np.linalg.norm(
                xyz - last_xyz
            )

            if (
                dt <= 0
                or dt > cfg.MAX_TRACK_GAP_SEC
                or jump > cfg.MAX_BALL_SPEED * dt + 0.10
            ):

                self.reset()

        self.history.append((
            timestamp,
            xyz
        ))

        while (
            self.history
            and timestamp - self.history[0][0]
            > cfg.TRACK_WINDOW_SEC
        ):

            self.history.popleft()

    # --------------------------------------
    # 落下地点の予測
    # --------------------------------------

    def predict(self):

        if (
            len(self.history)
            < cfg.MIN_TRACK_POINTS
        ):

            return None

        latest_t = self.history[-1][0]

        times = np.array([
            t - latest_t
            for t, _ in self.history
        ])

        xyz = np.array([
            p for _, p in self.history
        ])

        if times[-1] - times[0] < 0.10:

            return None

        # ほぼ静止している球体は除外
        if np.max(
            np.linalg.norm(
                xyz - xyz[0],
                axis=1
            )
        ) < 0.10:

            return None

        # z(t) + 1/2*g*t^2 を線形近似
        corrected = xyz.copy()

        corrected[:, 2] += (
            0.5 * cfg.GRAVITY * times ** 2
        )

        design = np.column_stack((
            np.ones(len(times)),
            times
        ))

        coefficients, _, _, _ = (
            np.linalg.lstsq(
                design,
                corrected,
                rcond=None
            )
        )

        position = coefficients[0]

        velocity = coefficients[1]

        fitted = design @ coefficients

        fitted[:, 2] -= (
            0.5 * cfg.GRAVITY * times ** 2
        )

        errors = np.linalg.norm(
            xyz - fitted,
            axis=1
        )

        rms = np.sqrt(
            np.mean(errors ** 2)
        )

        if (
            rms > cfg.MAX_FIT_ERROR
            or np.max(errors) > 0.18
            or np.linalg.norm(velocity)
            > cfg.MAX_BALL_SPEED
        ):

            return None

        # 球体の下端が開口部に達する高さ
        catch_height = (
            cfg.RIM_HEIGHT
            + cfg.BALL_DIAMETER / 2
        )

        if position[2] <= catch_height:

            return None

        vz = velocity[2]

        discriminant = (
            vz ** 2
            + 2 * cfg.GRAVITY
            * (position[2] - catch_height)
        )

        if discriminant < 0:

            return None

        # 下降時に開口部の高さに到達する時刻
        arrival = (
            vz + math.sqrt(discriminant)
        ) / cfg.GRAVITY

        if not 0 < arrival <= cfg.MAX_PREDICTION_SEC:

            return None

        target = (
            position[:2]
            + velocity[:2] * arrival
        )

        return {
            "position": position,
            "velocity": velocity,
            "target": target,
            "arrival": arrival,
            "error": rms
        }


# ==========================================
# 実験エリア内か確認
# ==========================================

def inside_field(xy):

    x, y = xy

    margin = cfg.BOUNDARY_MARGIN

    return (
        margin <= x
        <= cfg.FIELD_WIDTH - margin

        and margin <= y
        <= cfg.FIELD_DEPTH - margin
    )


# ==========================================
# 台車の移動制御
# ==========================================

def calculate_drive(car, target):

    position = car["position"]

    if (
        not inside_field(position)
        or not inside_field(target)
    ):

        return 0, 0, "OUTSIDE SAFE AREA"

    difference = target - position

    distance = np.linalg.norm(difference)

    if distance <= cfg.STOP_DISTANCE:

        return 0, 0, "TARGET REACHED"

    target_heading = math.atan2(
        difference[1],
        difference[0]
    )

    angle_error = (
        target_heading
        - car["heading"]
        + math.pi
    ) % (2 * math.pi) - math.pi

    # --------------------------------------
    # 目標方向から大きく外れていれば
    # その場で方向転換
    # --------------------------------------

    if abs(math.degrees(angle_error)) > cfg.TURN_FIRST_DEG:

        speed = int(np.clip(
            abs(angle_error) * cfg.TURN_GAIN,
            cfg.MIN_FORWARD_SPEED,
            cfg.MAX_SPEED
        ))

        if angle_error > 0:

            return -speed, speed, "TURN LEFT"

        else:

            return speed, -speed, "TURN RIGHT"

    # --------------------------------------
    # 目標へ前進しながら方向を修正
    # --------------------------------------

    base = np.clip(
        distance * cfg.DISTANCE_GAIN,
        cfg.MIN_FORWARD_SPEED,
        cfg.MAX_SPEED
    )

    correction = np.clip(
        angle_error * cfg.TURN_GAIN,
        -base,
        base
    )

    left = int(np.clip(
        base - correction,
        0,
        cfg.MAX_SPEED
    ))

    right = int(np.clip(
        base + correction,
        0,
        cfg.MAX_SPEED
    ))

    return left, right, "MOVING"


# ==========================================
# UDP通信クラス
# ==========================================

class MotorLink:

    def __init__(self):

        self.peer = (
            cfg.PICO_IP,
            cfg.PEER_PORT
        )

        self.sock = socket.socket(
            socket.AF_INET,
            socket.SOCK_DGRAM
        )

        self.sock.bind((
            "0.0.0.0",
            cfg.LOCAL_PORT
        ))

        self.sock.setblocking(False)

        self.state = "OFF"

        self.token = None

        self.sequence = 0
        self.last_ack_seq = 0

        self.last_ack = 0.0
        self.last_arm_send = 0.0
        self.arm_started = 0.0

        self.last_ping = 0.0
        self.last_pong = 0.0

    # --------------------------------------
    # UDP送信
    # --------------------------------------

    def send(self, message):

        try:

            self.sock.sendto(
                message.encode("ascii"),
                self.peer
            )

            return True

        except OSError:

            return False

    # --------------------------------------
    # 操作許可開始
    # --------------------------------------

    def arm(self):

        self.disarm()

        self.token = secrets.token_hex(8)

        self.sequence = 0
        self.last_ack_seq = 0

        self.arm_started = time.monotonic()

        self.last_arm_send = 0.0

        self.state = "WAIT"

        print("Requesting ARM")

    # --------------------------------------
    # 操作許可解除
    # --------------------------------------

    def disarm(self):

        if self.token is not None:

            self.send(
                "STOP," + self.token
            )

        self.state = "OFF"
        self.token = None

    # --------------------------------------
    # UDP応答受信
    # --------------------------------------

    def receive(self):

        for _ in range(30):

            try:

                data, addr = self.sock.recvfrom(256)

            except BlockingIOError:

                break

            except OSError:

                self.disarm()
                break

            if addr != self.peer:

                continue

            try:

                parts = data.decode(
                    "ascii"
                ).strip().split(",")

            except UnicodeError:

                continue

            now = time.monotonic()

            if parts[0] == "PONG":

                self.last_pong = now

            elif (
                len(parts) == 2
                and parts[0] == "READY"
                and parts[1] == self.token
                and self.state == "WAIT"
            ):

                self.state = "ARMED"

                self.last_ack = now

                print("Motor control ARMED")

            elif (
                len(parts) == 3
                and parts[0] == "ACK"
                and parts[1] == self.token
                and self.state == "ARMED"
            ):

                try:

                    seq = int(parts[2])

                except ValueError:

                    continue

                if (
                    self.last_ack_seq
                    < seq
                    <= self.sequence
                ):

                    self.last_ack_seq = seq

                    self.last_ack = now

    # --------------------------------------
    # 通信更新
    # --------------------------------------

    def service(self, left, right):

        now = time.monotonic()

        # ACK途絶時は操作許可を解除
        if (
            self.state == "ARMED"
            and now - self.last_ack
            > cfg.ACK_TIMEOUT
        ):

            print("ACK timeout")

            self.disarm()

        self.receive()

        if self.state == "OFF":

            # 非駆動時は疎通確認だけを実行
            if now - self.last_ping >= 1.0:

                self.send("PING")

                self.last_ping = now

            return

        if self.state == "WAIT":

            if now - self.arm_started > 1.5:

                print("ARM timeout")

                self.disarm()

                return

            if now - self.last_arm_send >= 0.10:

                self.send(
                    "ARM," + self.token
                )

                self.last_arm_send = now

            return

        # ARMED状態でのみ駆動指示を送信
        self.sequence += 1

        message = "DRIVE,{},{},{},{}".format(
            self.token,
            self.sequence,
            int(left),
            int(right)
        )

        if not self.send(message):

            self.disarm()

    def status(self):

        if self.state == "ARMED":

            return "ARMED"

        if self.state == "WAIT":

            return "ARM WAIT"

        if (
            self.last_pong > 0
            and time.monotonic() - self.last_pong < 2
        ):

            return "CONNECTED / DISARMED"

        return "DISCONNECTED"

    def close(self):

        self.disarm()

        self.sock.close()


# ==========================================
# 画像上に安全エリアを描画
# ==========================================

def draw_field(frame, geometry):

    m = cfg.BOUNDARY_MARGIN

    points = [
        (m, m, 0),
        (cfg.FIELD_WIDTH - m, m, 0),
        (
            cfg.FIELD_WIDTH - m,
            cfg.FIELD_DEPTH - m,
            0
        ),
        (m, cfg.FIELD_DEPTH - m, 0)
    ]

    projected = [
        geometry.project(p)
        for p in points
    ]

    if all(p is not None for p in projected):

        cv2.polylines(
            frame,
            [np.array(projected, dtype=np.int32)],
            True,
            (255, 255, 0),
            2
        )


# ==========================================
# メイン画像解析処理
# ==========================================

def run_tracking(camera):

    geometry = Geometry()

    tracker = BallTracker()

    link = MotorLink()

    last_frame_time = None
    last_ball_time = None

    print("")
    print("Smart Trashbox started")
    print("Pico IP:", cfg.PICO_IP)
    print("SPACE: ARM / DISARM")
    print("S: STOP")
    print("Q: Quit")

    cv2.namedWindow(WINDOW)

    try:

        while True:

            frame, sensor_time = capture_frame(
                camera
            )

            frame_time = time.monotonic()

            # フレームが長時間途絶えた場合
            if last_frame_time is not None:

                frame_gap = (
                    frame_time - last_frame_time
                )

                if frame_gap > cfg.MAX_FRAME_GAP_SEC:

                    link.disarm()

                    tracker.reset()

            last_frame_time = frame_time

            hsv = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2HSV
            )

            display = frame.copy()

            draw_field(display, geometry)

            # 初期状態は停止
            left = 0
            right = 0

            reason = "WAITING FOR BALL"

            ball_xyz = None
            prediction = None

            # ==================================
            # 台車の認識
            # ==================================

            car = detect_car(
                hsv,
                geometry
            )

            if car is not None:

                front = tuple(map(
                    int,
                    car["front_pixel"]
                ))

                rear = tuple(map(
                    int,
                    car["rear_pixel"]
                ))

                cv2.circle(
                    display,
                    front,
                    10,
                    (255, 0, 0),
                    2
                )

                cv2.circle(
                    display,
                    rear,
                    10,
                    (0, 255, 0),
                    2
                )

                cv2.arrowedLine(
                    display,
                    rear,
                    front,
                    (255, 255, 255),
                    2
                )

            # ==================================
            # ゴミの認識
            # ==================================

            ball = detect_blob(
                hsv,
                cfg.BALL_HSV_LOW,
                cfg.BALL_HSV_HIGH,
                cfg.BALL_MIN_AREA,
                circular=True
            )

            if ball is not None:

                center, contour = ball

                ball_xyz = geometry.sphere_position(
                    contour
                )

                cv2.drawContours(
                    display,
                    [contour],
                    -1,
                    (0, 165, 255),
                    2
                )

            # ==================================
            # 軌道更新
            # ==================================

            if ball_xyz is not None:

                last_ball_time = sensor_time

                tracker.update(
                    sensor_time,
                    ball_xyz
                )

                prediction = tracker.predict()

            elif (
                last_ball_time is not None
                and sensor_time - last_ball_time
                > cfg.MAX_TRACK_GAP_SEC
            ):

                tracker.reset()

                last_ball_time = None

            # ==================================
            # モーター指示値の計算
            # ==================================

            if car is None:

                reason = "CAR NOT DETECTED"

            elif prediction is None:

                reason = "WAITING FOR VALID TRAJECTORY"

            else:

                target = prediction["target"]

                processing_delay = (
                    time.monotonic() - frame_time
                )

                remaining = (
                    prediction["arrival"]
                    - processing_delay
                )

                if remaining <= cfg.FINAL_STOP_SEC:

                    reason = "ARRIVAL / STOP"

                else:

                    left, right, reason = (
                        calculate_drive(
                            car,
                            target
                        )
                    )

                # ------------------------------
                # 予測地点表示
                # ------------------------------

                target_pixel = geometry.project((
                    target[0],
                    target[1],
                    cfg.RIM_HEIGHT
                ))

                if target_pixel is not None:

                    cv2.drawMarker(
                        display,
                        target_pixel,
                        (0, 0, 255),
                        cv2.MARKER_CROSS,
                        25,
                        2
                    )

                    put_text(
                        display,
                        "TARGET",
                        target_pixel[0] + 10,
                        target_pixel[1] - 10,
                        (0, 0, 255)
                    )

                    cv2.arrowedLine(
                        display,
                        tuple(map(
                            int,
                            (
                                np.array(
                                    car["front_pixel"]
                                )
                                + np.array(
                                    car["rear_pixel"]
                                )
                            ) / 2
                        )),
                        target_pixel,
                        (0, 255, 255),
                        2
                    )

                put_text(
                    display,
                    "Target X:{:.2f} Y:{:.2f} m".format(
                        target[0],
                        target[1]
                    ),
                    15, 150
                )

                put_text(
                    display,
                    "Arrival:{:.2f}s Fit:{:.3f}m".format(
                        remaining,
                        prediction["error"]
                    ),
                    15, 175
                )

            # ==================================
            # 過去の軌道を描画
            # ==================================

            path = []

            for _, xyz in tracker.history:

                pixel = geometry.project(xyz)

                if pixel is not None:

                    path.append(pixel)

            if len(path) >= 2:

                cv2.polylines(
                    display,
                    [np.array(path, dtype=np.int32)],
                    False,
                    (0, 165, 255),
                    2
                )

            # ==================================
            # 処理遅延時の停止
            # ==================================

            if (
                time.monotonic() - frame_time
                > cfg.MAX_FRAME_GAP_SEC
            ):

                link.disarm()

                left = 0
                right = 0

                reason = "PROCESSING DELAY"

            # ==================================
            # UDP通信
            # ==================================

            link.service(left, right)

            # ==================================
            # 状態表示
            # ==================================

            put_text(
                display,
                "LINK: " + link.status(),
                15, 25,
                (0, 255, 255)
            )

            put_text(
                display,
                reason,
                15, 50
            )

            put_text(
                display,
                "Plan L:{}% R:{}%".format(
                    left,
                    right
                ),
                15, 75
            )

            if ball_xyz is not None:

                put_text(
                    display,
                    "Ball X:{:.2f} Y:{:.2f} Z:{:.2f}m".format(
                        *ball_xyz
                    ),
                    15, 100
                )

            if car is not None:

                x, y = car["position"]

                put_text(
                    display,
                    "Car X:{:.2f} Y:{:.2f}m".format(
                        x, y
                    ),
                    15, 125
                )

            put_text(
                display,
                "SPACE: ARM   S: STOP   Q: QUIT",
                15,
                cfg.FRAME_HEIGHT - 20
            )

            cv2.imshow(WINDOW, display)

            key = cv2.waitKey(1) & 0xFF

            # ==================================
            # キーボード操作
            # ==================================

            if key == ord("q"):

                break

            elif key == ord("s"):

                link.disarm()

                tracker.reset()

            elif key == ord(" "):

                if link.state == "OFF":

                    tracker.reset()

                    link.arm()

                else:

                    link.disarm()

    finally:

        link.close()

        print("Motor STOP sent")


# ==========================================
# メインプログラム
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    modes = parser.add_mutually_exclusive_group(
        required=True
    )

    modes.add_argument(
        "--intrinsics",
        action="store_true"
    )

    modes.add_argument(
        "--floor",
        action="store_true"
    )

    modes.add_argument(
        "--run",
        action="store_true"
    )

    args = parser.parse_args()

    camera = None

    try:

        if args.run:

            connect_wifi()

        camera = open_camera()

        if args.intrinsics:

            calibrate_intrinsics(camera)

        elif args.floor:

            calibrate_floor(camera)

        elif args.run:

            run_tracking(camera)

    except KeyboardInterrupt:

        print("Program interrupted")

    finally:

        cv2.destroyAllWindows()

        if camera is not None:

            camera.stop()

            camera.close()


# ==========================================
# プログラム実行
# ==========================================

if __name__ == "__main__":

    main()