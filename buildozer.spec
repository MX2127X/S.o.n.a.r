[app]
title = S.O.N.A.R.
package.name = sonar
package.domain = org.sonar
source.dir = .
source.include_exts = py,png,jpg,kv,atlas,json
version = 27.89
requirements = python3,kivy==2.3.0,openpyxl,et_xmlfile,sqlite3
orientation = portrait
fullscreen = 0
android.permissions = WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE
android.api = 33
android.minapi = 24
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
