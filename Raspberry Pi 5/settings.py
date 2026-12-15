# ==========================================
# ネットワーク設定
# ==========================================
 
PICO_IP = "192.168.1.100"
 
LOCAL_PORT = 5000
PEER_PORT = 5000
 
# OSでWi-Fi接続済みの場合はFalse
AUTO_CONNECT_WIFI = False
 
WIFI_INTERFACE = "wlan0"
WIFI_PROFILE = "smart-trashbox-test"
 
ACK_TIMEOUT = 0.35
 
 
# ==========================================
# カメラ設定
# ==========================================
 
FRAME_WIDTH = 960
FRAME_HEIGHT = 720
 
FPS = 30
 
# Camera Module 3などのAF対応機種
# 校正時と実行時で同じ設定を使用
LENS_POSITION = 0.5
 
# 短い露光時間を手動で設定する場合
MANUAL_EXPOSURE = False
 
EXPOSURE_US = 5000
ANALOGUE_GAIN = 2.0
 
 
# ==========================================
# チェッカーボード設定
# ==========================================
 
# 内側交点の個数
CHESSBOARD = (9, 6)
 
# 1マスの実寸（m）
SQUARE_SIZE = 0.025
 
MIN_CALIBRATION_IMAGES = 15
 
 
# ==========================================
# 実験エリア（m）
# ==========================================
 
FIELD_WIDTH = 2.0
FIELD_DEPTH = 2.0
 
# 壁や実験エリア端からの安全距離
BOUNDARY_MARGIN = 0.30
 
 
# ==========================================
# ゴミ箱の設定（m）
# ==========================================
 
# 開口部の床からの高さ
RIM_HEIGHT = 0.35
 
# 青・緑マーカーの床からの高さ
MARKER_HEIGHT = 0.35
 
# 青・緑マーカーの中心間距離
MARKER_SPACING = 0.40
 
# ゴミ箱中心と目標位置の許容誤差
STOP_DISTANCE = 0.08
 
 
# ==========================================
# 追跡対象の設定
# ==========================================
 
# 球体の直径（m）
BALL_DIAMETER = 0.08
 
GRAVITY = 9.80665
 
# オレンジ色
BALL_HSV_LOW = (5, 120, 100)
BALL_HSV_HIGH = (25, 255, 255)
 
# 青色
FRONT_HSV_LOW = (95, 100, 60)
FRONT_HSV_HIGH = (130, 255, 255)
 
# 緑色
REAR_HSV_LOW = (40, 100, 60)
REAR_HSV_HIGH = (85, 255, 255)
 
BALL_MIN_AREA = 80
MARKER_MIN_AREA = 60
 
 
# ==========================================
# 軌道予測設定
# ==========================================
 
MIN_TRACK_POINTS = 5
 
TRACK_WINDOW_SEC = 0.40
 
MAX_TRACK_GAP_SEC = 0.15
 
MAX_PREDICTION_SEC = 1.5
 
MAX_FIT_ERROR = 0.10
 
MAX_BALL_SPEED = 10.0
 
 
# ==========================================
# モーター制御設定
# ==========================================
 
MAX_SPEED = 50
 
MIN_FORWARD_SPEED = 28
 
DISTANCE_GAIN = 90.0
 
TURN_GAIN = 35.0
 
# 旋回を優先する角度
TURN_FIRST_DEG = 45.0
 
# 捕球直前に停止する残り時間
FINAL_STOP_SEC = 0.07
 
# フレーム処理が遅れた場合の停止
MAX_FRAME_GAP_SEC = 0.20