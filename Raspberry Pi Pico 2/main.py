import network
import socket
import time
import errno
 
from machine import Pin, PWM
 
# 設定読み込み前にドライバを無効化
stby = Pin(5, Pin.OUT, value=0)
 
import settings as cfg
from wifi_secrets import SSID, PASSPHRASE
 
 
# ==========================================
# GPIO初期化
# ==========================================
 
stby = Pin(cfg.PIN_STBY, Pin.OUT, value=0)
 
led = Pin("LED", Pin.OUT)
led.off()
 
 
# ==========================================
# モーター制御クラス
# ==========================================
 
class Motor:
 
    def __init__(self, in1, in2, pwm_pin,
                 reverse=False):
 
        self.in1 = Pin(in1, Pin.OUT, value=0)
        self.in2 = Pin(in2, Pin.OUT, value=0)
 
        self.pwm = PWM(Pin(pwm_pin))
        self.pwm.freq(cfg.PWM_FREQ)
        self.pwm.duty_u16(0)
 
        self.reverse = reverse
 
        self.applied = 0
        self.last_direction = 0
 
        self.zero_since = time.ticks_ms()
 
    def stop(self):
 
        self.pwm.duty_u16(0)
 
        self.in1.value(1)
        self.in2.value(1)
 
        if self.applied != 0:
 
            self.zero_since = time.ticks_ms()
 
        self.applied = 0
 
    def update(self, speed):
 
        speed = max(
            -cfg.MAX_SPEED,
            min(cfg.MAX_SPEED, int(speed))
        )
 
        if self.reverse:
            speed = -speed
 
        if speed == 0:
 
            self.stop()
            return
 
        direction = 1 if speed > 0 else -1
 
        # 正逆転の切り替え保護
        if (
            self.last_direction != 0
            and direction != self.last_direction
        ):
 
            if self.applied != 0:
 
                self.stop()
                return
 
            elapsed = time.ticks_diff(
                time.ticks_ms(),
                self.zero_since
            )
 
            if elapsed < cfg.REVERSE_WAIT_MS:
 
                return
 
        # 出力に変更がなければ更新しない
        if speed == self.applied:
            return
 
        # 方向を変更する前にPWM停止
        if direction != self.last_direction:
 
            self.pwm.duty_u16(0)
 
        if direction > 0:
 
            self.in1.value(1)
            self.in2.value(0)
 
        else:
 
            self.in1.value(0)
            self.in2.value(1)
 
        duty = int(
            abs(speed) * 65535 / 100
        )
 
        self.pwm.duty_u16(duty)
 
        self.applied = speed
        self.last_direction = direction
 
 
# ==========================================
# 左右モーターの初期化
# ==========================================
 
motor_a = Motor(
    cfg.PIN_AIN1,
    cfg.PIN_AIN2,
    cfg.PIN_PWMA,
    cfg.MOTOR_A_REVERSE
)
 
motor_b = Motor(
    cfg.PIN_BIN1,
    cfg.PIN_BIN2,
    cfg.PIN_PWMB,
    cfg.MOTOR_B_REVERSE
)
 
 
# ==========================================
# 全モーター停止
# ==========================================
 
def stop_all():
 
    # 最初にドライバを無効化
    stby.value(0)
 
    motor_a.stop()
    motor_b.stop()
 
 
# ==========================================
# 左右のモーター駆動
# ==========================================
 
def drive(left, right):
 
    if left == 0 and right == 0:
 
        stop_all()
        return
 
    motor_a.update(left)
    motor_b.update(right)
 
    if (
        motor_a.applied != 0
        or motor_b.applied != 0
    ):
 
        stby.value(1)
 
    else:
 
        stby.value(0)
 
 
# ==========================================
# Wi-Fi接続
# ==========================================
 
def connect_wifi():
 
    stop_all()
 
    wlan = network.WLAN(network.STA_IF)
 
    wlan.active(False)
 
    time.sleep_ms(200)
 
    wlan.active(True)
 
    # 対応するファームウェアでは
    # Wi-Fi省電力機能を無効化
    try:
 
        wlan.config(
            pm=network.WLAN.PM_NONE
        )
 
    except (AttributeError, ValueError, OSError):
 
        pass
 
    print("Wi-Fi connecting")
    print("SSID:", SSID)
 
    wlan.connect(SSID, PASSPHRASE)
 
    start = time.ticks_ms()
 
    while not wlan.isconnected():
 
        led.toggle()
 
        time.sleep_ms(150)
 
        elapsed = time.ticks_diff(
            time.ticks_ms(),
            start
        )
 
        if elapsed >= cfg.WIFI_TIMEOUT_MS:
 
            wlan.active(False)
            led.off()
 
            raise RuntimeError(
                "Wi-Fi connection timeout"
            )
 
    print("Wi-Fi connected")
    print("My IP:", wlan.ifconfig()[0])
    print("Peer IP:", cfg.PI_IP)
 
    led.off()
 
    return wlan
 
 
# ==========================================
# UDP返信
# ==========================================
 
def reply(sock, addr, message):
 
    try:
 
        sock.sendto(
            message.encode(),
            addr
        )
 
    except OSError:
 
        pass
 
 
# ==========================================
# セッショントークン確認
# ==========================================
 
def valid_token(token):
 
    if len(token) != 16:
 
        return False
 
    for ch in token:
 
        if ch not in "0123456789abcdef":
 
            return False
 
    return True
 
 
# ==========================================
# UDP通信・モーター制御
# ==========================================
 
def serve(wlan):
 
    sock = socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    )
 
    peer = (
        cfg.PI_IP,
        cfg.PEER_PORT
    )
 
    # 操作許可セッション
    session = None
 
    last_seq = -1
    last_rx = time.ticks_ms()
 
    desired_left = 0
    desired_right = 0
 
    try:
 
        sock.bind((
            "0.0.0.0",
            cfg.LOCAL_PORT
        ))
 
        sock.setblocking(False)
 
        print("")
        print("UDP server started")
        print("PORT:", cfg.LOCAL_PORT)
        print("Waiting for ARM command")
 
        while wlan.isconnected():
 
            now = time.ticks_ms()
 
            # ==================================
            # 通信途絶監視
            # ==================================
 
            if session is not None:
 
                elapsed = time.ticks_diff(
                    now,
                    last_rx
                )
 
                if elapsed >= cfg.WATCHDOG_MS:
 
                    stop_all()
 
                    desired_left = 0
                    desired_right = 0
 
                    session = None
                    last_seq = -1
 
                    print("WATCHDOG STOP")
 
            # ==================================
            # UDPパケット受信
            # ==================================
 
            # 1ループで処理する個数を制限
            for _ in range(8):
 
                try:
 
                    data, addr = sock.recvfrom(
                        cfg.BUFFER_SIZE
                    )
 
                except OSError as e:
 
                    code = (
                        e.args[0]
                        if e.args else None
                    )
 
                    if code in (
                        errno.EAGAIN,
                        getattr(
                            errno,
                            "EWOULDBLOCK",
                            errno.EAGAIN
                        )
                    ):
 
                        break
 
                    raise
 
                # 指定したIP・ポート以外は無視
                if addr != peer:
 
                    continue
 
                try:
 
                    parts = data.decode().strip().split(",")
 
                except Exception:
 
                    continue
 
                if not parts:
 
                    continue
 
                command = parts[0]
 
                # ------------------------------
                # 通信確認
                # ------------------------------
 
                if command == "PING":
 
                    reply(sock, addr, "PONG")
 
                    continue
 
                # ------------------------------
                # 操作許可要求
                # ARM,token
                # ------------------------------
 
                if (
                    command == "ARM"
                    and len(parts) == 2
                ):
 
                    token = parts[1]
 
                    if not valid_token(token):
 
                        continue
 
                    if session is None:
 
                        stop_all()
 
                        desired_left = 0
                        desired_right = 0
 
                        session = token
                        last_seq = -1
 
                        last_rx = time.ticks_ms()
 
                        print("ARMED")
 
                    if session == token:
 
                        if last_seq == -1:
 
                            last_rx = time.ticks_ms()
 
                        reply(
                            sock,
                            addr,
                            "READY," + token
                        )
 
                    continue
 
                # ------------------------------
                # 停止
                # STOP,token
                # ------------------------------
 
                if (
                    command == "STOP"
                    and len(parts) == 2
                    and parts[1] == session
                ):
 
                    stop_all()
 
                    desired_left = 0
                    desired_right = 0
 
                    session = None
                    last_seq = -1
 
                    print("STOP")
 
                    reply(sock, addr, "STOPPED")
 
                    continue
 
                # ------------------------------
                # 駆動指示
                # DRIVE,token,seq,left,right
                # ------------------------------
 
                if (
                    command != "DRIVE"
                    or len(parts) != 5
                ):
 
                    continue
 
                if (
                    session is None
                    or parts[1] != session
                ):
 
                    continue
 
                try:
 
                    seq = int(parts[2])
                    left = int(parts[3])
                    right = int(parts[4])
 
                except ValueError:
 
                    stop_all()
 
                    desired_left = 0
                    desired_right = 0
 
                    session = None
 
                    continue
 
                # 古いパケットを破棄
                if seq <= last_seq:
 
                    continue
 
                # 異常な速度指示は拒否
                if not (
                    -100 <= left <= 100
                    and -100 <= right <= 100
                ):
 
                    stop_all()
 
                    desired_left = 0
                    desired_right = 0
 
                    session = None
 
                    continue
 
                desired_left = max(
                    -cfg.MAX_SPEED,
                    min(cfg.MAX_SPEED, left)
                )
 
                desired_right = max(
                    -cfg.MAX_SPEED,
                    min(cfg.MAX_SPEED, right)
                )
 
                last_seq = seq
                last_rx = time.ticks_ms()
 
                # 指示を受理したことを返信
                reply(
                    sock,
                    addr,
                    "ACK,{},{}".format(
                        session,
                        seq
                    )
                )
 
            # ==================================
            # モーター制御
            # ==================================
 
            now = time.ticks_ms()
 
            if (
                session is not None
                and time.ticks_diff(
                    now,
                    last_rx
                ) < cfg.WATCHDOG_MS
                and wlan.isconnected()
            ):
 
                drive(
                    desired_left,
                    desired_right
                )
 
                led.on()
 
            else:
 
                stop_all()
 
                desired_left = 0
                desired_right = 0
                session = None
 
                # 通信待機中は低速点滅
                led.value(
                    (now // 500) % 2
                )
 
            time.sleep_ms(cfg.LOOP_MS)
 
    finally:
 
        stop_all()
 
        led.off()
 
        sock.close()
 
    raise RuntimeError("Wi-Fi disconnected")
 
 
# ==========================================
# メインプログラム
# ==========================================
 
def main():
 
    stop_all()
 
    print("")
    print("==============================")
    print(" Smart Trashbox Pico 2 W")
    print("==============================")
 
    while True:
 
        wlan = None
 
        try:
 
            stop_all()
 
            wlan = connect_wifi()
 
            serve(wlan)
 
        except Exception as e:
 
            print("ERROR:", repr(e))
 
        finally:
 
            stop_all()
 
            led.off()
 
            if wlan is not None:
 
                wlan.active(False)
 
        print("Reconnecting...")
 
        time.sleep_ms(cfg.RECONNECT_MS)
 
 
# ==========================================
# 通電時に自動実行
# ==========================================
 
try:
 
    main()
 
except KeyboardInterrupt:
 
    print("Program stopped")
 
finally:
 
    stop_all()
 
    led.off()