このプロジェクトでは投げられたゴミを検知して自動で動くゴミ箱の、自走式ゴミ箱についてのREADMEです。
一部のコードはAIによって生成されています。

○表記
このプロジェクトでは2つのマイクロコンピュータ（Raspberry Pi）を使っています。
・カメラ側（Raspberry Pi Pico 2）:投げられたゴミを検知・落下位置を予測・その位置を送信
・ゴミ箱側（Raspberry Pi 5）:送信された位置までモーターを動かす
以下では、2つのマイコンをモデル名で記載します。

○手順
1.次のコマンドをRaspberry Pi 5側のターミナルで実行します
sudo apt update
 
sudo apt install -y \
    python3-picamera2 \
    python3-opencv \
    python3-numpy
 
パッケージのアップデートと必要なライブラリのインストールをします

2.Raspberry Pi 5に接続しているカメラモジュールの確認をします
次のコマンドでRaspberry Pi 5側のターミナルで実行し、カメラモジュールの認識をします
rpicam-hello --list-cameras
 
そして、次のコマンドでRaspberry Pi 5側のターミナルで実行し、カメラの映像を確認します
rpicam-hello -t 5000

3.フォルダ名のマイコンにその中身を同じように配置する

○注意
wifi_secrets.py内に実際のSSID及びパスワードを入力した場合、それらをGitHub等のオンライン上にはアップロードしないでください