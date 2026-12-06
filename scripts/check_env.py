#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Environment checker for photo-mosaic-3d-album skill.
Verifies Python, FFmpeg (optional, for 4K 60fps MP4 export), and offline vendor assets.
"""

import os
import sys
import shutil
import platform
import json

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(SKILL_DIR, 'assets')


def check_env():
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    ffmpeg_path = shutil.which('ffmpeg')

    required_assets = [
        'index.html',
        'server.py',
        'server.ps1',
        os.path.join('vendor', 'three.min.js'),
        os.path.join('vendor', 'fonts', 'cinzel.woff2'),
    ]
    gesture_assets = [
        os.path.join('vendor', 'hand_landmarker.task'),
        os.path.join('vendor', 'mediapipe', 'vision_bundle.mjs'),
    ]

    missing_required = [p for p in required_assets if not os.path.isfile(os.path.join(ASSETS_DIR, p))]
    has_gesture_assets = all(os.path.isfile(os.path.join(ASSETS_DIR, p)) for p in gesture_assets)

    sys_name = platform.system()
    if sys_name == 'Windows':
        ffmpeg_install_hint = 'winget install Gyan.FFmpeg'
    elif sys_name == 'Darwin':
        ffmpeg_install_hint = 'brew install ffmpeg'
    else:
        ffmpeg_install_hint = 'sudo apt install ffmpeg'

    report = {
        'ok': len(missing_required) == 0,
        'os': sys_name,
        'python': py_ver,
        'ffmpeg': bool(ffmpeg_path),
        'ffmpegPath': ffmpeg_path,
        'ffmpegInstallHint': None if ffmpeg_path else ffmpeg_install_hint,
        'offlineGestureReady': has_gesture_assets,
        'missingRequiredAssets': missing_required,
        'capabilities': {
            '3dStarlitTreeAndMosaic': len(missing_required) == 0,
            'interactivePhotoGames': len(missing_required) == 0,
            'offlineHandGestures': has_gesture_assets,
            'true4kMp4Export': bool(ffmpeg_path),
            'browserFallbackVideoExport': True
        }
    }
    return report


if __name__ == '__main__':
    res = check_env()
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res['ok'] else 1)
