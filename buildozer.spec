# How the Android app is put together. To build it on Linux:
#     pip install buildozer cython
#     buildozer android debug
# The finished APK appears in the folder "bin".

[app]
title = Task Manager
package.name = taskmanager
package.domain = app.mytasks
version = 7.2

source.dir = .
# onnx, txt and vocab are the voice files that tools/get_voices.py puts in the folder "voice", so the app hears and speaks from the first tap
source.include_exts = py,ttf,jpg,png,txt,onnx,vocab,bz2
source.exclude_dirs = tests, tools, docs, android, bin, venv, .venv, .buildozer
source.exclude_patterns = requirements.txt

requirements = python3,libbz2,kivy==2.3.1,pyjnius,android,numpy,sqlite3,openssl,certifi,sherpa_onnx,sherpa_onnx_core,charset_normalizer

# The helper behind the microphone on the home screen
services = Quickadd:service_quickadd.py:sticky

icon.filename = %(source.dir)s/assets/icon.png
icon.adaptive_foreground.filename = %(source.dir)s/assets/icon_front.png
icon.adaptive_background.filename = %(source.dir)s/assets/icon_back.png
presplash.filename = %(source.dir)s/assets/presplash.png
android.presplash_color = #163444
orientation = portrait
fullscreen = 0

android.permissions = android.permission.INTERNET, android.permission.ACCESS_NETWORK_STATE, android.permission.RECORD_AUDIO, android.permission.POST_NOTIFICATIONS, android.permission.RECEIVE_BOOT_COMPLETED, android.permission.WAKE_LOCK, android.permission.VIBRATE, android.permission.FOREGROUND_SERVICE, android.permission.FOREGROUND_SERVICE_MICROPHONE, android.permission.SYSTEM_ALERT_WINDOW, android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, android.permission.USE_EXACT_ALARM, (name=android.permission.SCHEDULE_EXACT_ALARM;maxSdkVersion=32), android.permission.READ_CONTACTS, android.permission.CALL_PHONE, android.permission.READ_CALENDAR, android.permission.WRITE_CALENDAR
# 34 is the newest that draws the app below the clock and above the back button by itself
android.api = 34
android.minapi = 24
android.ndk_api = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
# A backup would copy the AI key to Google, and the app promises to keep it on the phone
android.allow_backup = False

android.add_src = android/src
android.add_resources = android/res:.
android.extra_manifest_xml = android/manifest_top.xml
p4a.hook = android/hook.py
p4a.local_recipes = android/recipes
# sherpa-onnx was made with a newer NDK (r30) than the one used here, and needs the C++ library of that one
android.add_libs_arm64_v8a = android/libs/arm64-v8a/*.so

[buildozer]
log_level = 2
warn_on_root = 1
