このプロジェクトでは投げられたゴミを検知して自動で動くゴミ箱の、自走式ゴミ箱についてのREADMEです。
一部のコードはAIによって生成されています。

○表記
このプロジェクトでは2つのマイクロコンピュータ（Raspberry Pi）を使っています。
・カメラ側（Raspberry Pi Pico 2）:投げられたゴミを検知・落下位置を予測・その位置を送信
・ゴミ箱側（Raspberry Pi 5）:送信された位置までモーターを動かす
以下では、2つのマイコンをモデル名で記載します。

○手順
1.パッケージのアップデート及び必要ライブラリのインストール
次のコマンドをRaspberry Pi 5側のターミナルで実行します
sudo apt update
 
sudo apt install -y \
    python3-picamera2 \
    python3-opencv \
    python3-numpy
 
2.Raspberry Pi 5に接続しているカメラモジュールの確認
次のコマンドでRaspberry Pi 5側のターミナルで実行し、カメラモジュールの認識をします。
rpicam-hello --list-cameras
 
そして、次のコマンドでRaspberry Pi 5側のターミナルで実行し、カメラの映像を確認します。
rpicam-hello -t 5000

3.Wi-Fiに関する情報を入力
最上のディレクトリの"wifi-secrets.example.py"を"wifi-secrets.py"に改名します。
ファイル内の"YOUR_WIFI_SSID"と"YOUR_WIFI_PASSWORD"を使用するWi-FiのSSIDとそのパスワードに書き換えます。
書き換えたら、2つのマイクロコンピュータのフォルダにコピーして配置してください。
元のファイルは削除しても問題ありません。

4.ファイルの配置
フォルダ名のマイコンにその中身を同じように配置します。

○注意
wifi_secrets.py内に実際のSSID及びパスワードを入力した場合、それらをGitHub等のオンライン上にはアップロードしないでください。