[app]

title = Dungeon Escape
package.name = dungeonescape
package.domain = com.joohyeokwoo
source.dir = .
source.include_exts = py,ttf,txt
source.exclude_dirs = .git,.github,.devcontainer,p4a-recipes,bin,build,.buildozer,__pycache__
version = 1.0.0
orientation = landscape
fullscreen = 1

requirements = python3,pygame-ce
android.api = 36
android.minapi = 24
android.ndk = 28c
android.archs = arm64-v8a
android.accept_sdk_license = True

p4a.bootstrap = sdl2
p4a.local_recipes = p4a-recipes
p4a.branch = develop
p4a.commit = 9205f9f4ba8596f55dd2842750b42f3b5729ca2f

[buildozer]
log_level = 2
warn_on_root = 1
