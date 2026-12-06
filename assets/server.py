#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
《千图拼一帧：把 2026 拼成你》本地启动服务 v3（真·千图离线增强版）
- 支持单文件夹自动识别主图、EXIF + 文件名智能日期解析
- 自动检测本地 BGM 音乐文件（bgm.mp3 / bgm.wav / bgm.ogg / bgm.m4a 或 bgm/ 目录）
- 自动统计浏览器暂不支持的 HEIC 文件数量并提示
"""

import http.server
import socketserver
import os
import re
import json
import urllib.parse
import webbrowser
import threading
import time
import datetime
import socket
import shutil
import subprocess
import uuid
import hashlib

try:
    from PIL import Image as PILImage, ImageOps as PILImageOps
    HAS_PIL = True
except Exception:
    HAS_PIL = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EXPORTS_DIR = os.path.join(BASE_DIR, 'exports')
THUMB_CACHE_DIR = os.path.join(BASE_DIR, '.cache', 'thumbs')
FFMPEG_PATH = shutil.which('ffmpeg')
RENDER_SESSIONS = {}
RENDER_LOCK = threading.Lock()
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.avif'}
HEIC_EXTS = {'.heic', '.heif'}
AUDIO_EXTS = {'.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac'}
MAIN_STEMS = {'main', 'hero', 'cover', '主图', '主合照', '合照'}
DEFAULT_PORT = 8765


def is_image(filename):
    return os.path.splitext(filename)[1].lower() in IMAGE_EXTS


def is_heic(filename):
    return os.path.splitext(filename)[1].lower() in HEIC_EXTS


def is_audio(filename):
    return os.path.splitext(filename)[1].lower() in AUDIO_EXTS


def extract_exif_date_simple(filepath):
    try:
        if not filepath.lower().endswith(('.jpg', '.jpeg')):
            return None
        with open(filepath, 'rb') as f:
            head = f.read(131072)
        matches = re.findall(rb'(20\d{2}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})', head)
        if matches:
            y, m, d, hh, mm, ss = matches[0]
            yi, mi, di = int(y), int(m), int(d)
            if 2000 <= yi <= 2099 and 1 <= mi <= 12 and 1 <= di <= 31:
                return f"{yi:04d}.{mi:02d}.{di:02d}"
    except Exception:
        pass
    return None


def extract_filename_date(filename):
    stem = os.path.splitext(os.path.basename(filename))[0]
    # 1. Standard YYYY[-._]MM[-._]DD or YYYYMMDD
    m = re.search(r'(?<!\d)(20\d{2})[-._/]?(0[1-9]|1[0-2])[-._/]?(0[1-9]|[12]\d|3[01])(?!\d)', stem)
    if m:
        return f"{m.group(1)}.{m.group(2)}.{m.group(3)}"
    # 2. WeChat / Android millisecond timestamps (e.g. mmexport1769123456789, wx_camera_1769...)
    m_ms = re.search(r'(?<!\d)(1[5-9]\d{11})(?!\d)', stem)
    if m_ms:
        try:
            dt = datetime.datetime.fromtimestamp(int(m_ms.group(1)) / 1000.0)
            if 2015 <= dt.year <= 2035:
                return dt.strftime('%Y.%m.%d')
        except Exception:
            pass
    # 3. 10-digit Unix seconds timestamp
    m_s = re.search(r'(?<!\d)(1[5-9]\d{8})(?!\d)', stem)
    if m_s:
        try:
            dt = datetime.datetime.fromtimestamp(int(m_s.group(1)))
            if 2015 <= dt.year <= 2035:
                return dt.strftime('%Y.%m.%d')
        except Exception:
            pass
    return None


def get_file_date(filepath):
    exif = extract_exif_date_simple(filepath)
    if exif:
        return exif
    fn_date = extract_filename_date(filepath)
    if fn_date:
        return fn_date
    try:
        ts = os.path.getmtime(filepath)
        return datetime.datetime.fromtimestamp(ts).strftime('%Y.%m.%d')
    except Exception:
        return '2026.01.01'


def url_from_rel(rel_path):
    parts = rel_path.replace('\\', '/').split('/')
    return '/'.join(urllib.parse.quote(p) for p in parts)


def find_local_bgm():
    # Priority 1: root directory bgm.* or any audio file
    for f in sorted(os.listdir(BASE_DIR)):
        full = os.path.join(BASE_DIR, f)
        if os.path.isfile(full) and not f.startswith('.') and is_audio(f):
            return {'url': url_from_rel(f), 'name': os.path.splitext(f)[0]}
    # Priority 2: bgm/ folder
    bgm_dir = os.path.join(BASE_DIR, 'bgm')
    if os.path.isdir(bgm_dir):
        for f in sorted(os.listdir(bgm_dir)):
            full = os.path.join(bgm_dir, f)
            if os.path.isfile(full) and not f.startswith('.') and is_audio(f):
                return {'url': url_from_rel(os.path.join('bgm', f)), 'name': os.path.splitext(f)[0]}
    return None


def scan_local_media():
    main_photo = None
    photos = []
    seen_paths = set()
    heic_count = 0

    # 1. Explicit override in main/ folder (optional)
    main_dir = os.path.join(BASE_DIR, 'main')
    if os.path.isdir(main_dir):
        candidates = sorted(
            f for f in os.listdir(main_dir)
            if os.path.isfile(os.path.join(main_dir, f)) and is_image(f) and not f.startswith('.')
        )
        if candidates:
            full = os.path.join(main_dir, candidates[0])
            rel = os.path.join('main', candidates[0])
            main_photo = {
                'url': url_from_rel(rel),
                'name': candidates[0],
                'date': get_file_date(full),
                'source': 'main_folder'
            }
            seen_paths.add(os.path.normcase(os.path.abspath(full)))

    # 2. Check root directory: named main.* becomes explicit main, other loose images join photos
    for f in sorted(os.listdir(BASE_DIR)):
        full = os.path.join(BASE_DIR, f)
        if not os.path.isfile(full) or f.startswith('.'):
            continue
        if is_heic(f):
            heic_count += 1
            continue
        if not is_image(f):
            continue
        stem = os.path.splitext(f)[0].lower()
        if not main_photo and stem in MAIN_STEMS:
            main_photo = {
                'url': url_from_rel(f),
                'name': f,
                'date': get_file_date(full),
                'source': 'named_main'
            }
            seen_paths.add(os.path.normcase(os.path.abspath(full)))
        else:
            norm = os.path.normcase(os.path.abspath(full))
            if norm not in seen_paths:
                seen_paths.add(norm)
                st = os.stat(full)
                photos.append({
                    'url': url_from_rel(f),
                    'name': os.path.splitext(f)[0],
                    'date': get_file_date(full),
                    'sig': f'{int(st.st_mtime)}_{st.st_size}',
                    'mtime': st.st_mtime
                })

    # 3. Recursively scan photos/ folder (main recommended folder)
    photos_dir = os.path.join(BASE_DIR, 'photos')
    if os.path.isdir(photos_dir):
        for r, dirs, files in os.walk(photos_dir):
            dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
            for f in sorted(files):
                if f.startswith('.'):
                    continue
                if is_heic(f):
                    heic_count += 1
                    continue
                if not is_image(f):
                    continue
                full = os.path.join(r, f)
                norm = os.path.normcase(os.path.abspath(full))
                if norm in seen_paths:
                    continue
                seen_paths.add(norm)
                rel = os.path.relpath(full, BASE_DIR)
                stem = os.path.splitext(f)[0].lower()
                st = os.stat(full)
                item = {
                    'url': url_from_rel(rel),
                    'name': os.path.splitext(f)[0],
                    'date': get_file_date(full),
                    'sig': f'{int(st.st_mtime)}_{st.st_size}',
                    'mtime': st.st_mtime
                }
                if not main_photo and stem in MAIN_STEMS:
                    main_photo = {
                        'url': item['url'],
                        'name': f,
                        'date': item['date'],
                        'source': 'named_main'
                    }
                photos.append(item)

    photos.sort(key=lambda x: (x['date'], x['mtime']))
    for p in photos:
        p.pop('mtime', None)

    return {
        'mode': 'local_server',
        'version': 5,
        'main': main_photo,
        'photos': photos,
        'count': len(photos),
        'heicCount': heic_count,
        'bgm': find_local_bgm(),
        'hasFfmpeg': bool(FFMPEG_PATH),
        'hasThumbApi': HAS_PIL,
        'scannedAt': int(time.time() * 1000)
    }


def get_or_build_thumb(rel_url, sig=''):
    if not HAS_PIL:
        return None
    rel_clean = urllib.parse.unquote(rel_url).lstrip('/').replace('/', os.sep)
    full_path = os.path.abspath(os.path.join(BASE_DIR, rel_clean))
    if not full_path.startswith(os.path.abspath(BASE_DIR)) or not os.path.isfile(full_path):
        return None
    os.makedirs(THUMB_CACHE_DIR, exist_ok=True)
    cache_key = hashlib.md5(f'{rel_clean}|{sig}'.encode('utf-8')).hexdigest()
    thumb_path = os.path.join(THUMB_CACHE_DIR, f'{cache_key}.jpg')
    if os.path.isfile(thumb_path):
        try:
            with open(thumb_path, 'rb') as f:
                return f.read()
        except Exception:
            pass
    try:
        with PILImage.open(full_path) as im:
            im = PILImageOps.exif_transpose(im)
            if im.mode not in ('RGB',):
                im = im.convert('RGB')
            w, h = im.size
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            im = im.crop((left, top, left + side, top + side))
            im = im.resize((256, 256), PILImage.Resampling.LANCZOS)
            im.save(thumb_path, format='JPEG', quality=84, optimize=True)
        with open(thumb_path, 'rb') as f:
            return f.read()
    except Exception:
        return None


def _cleanup_render_session(sid, kill_proc=True):
    with RENDER_LOCK:
        sess = RENDER_SESSIONS.pop(sid, None)
    if not sess:
        return
    proc = sess.get('proc')
    if proc:
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        if kill_proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


class MosaicHandler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        '.mjs': 'application/javascript; charset=utf-8',
        '.wasm': 'application/wasm',
        '.woff2': 'font/woff2',
        '.task': 'application/octet-stream',
        '.tflite': 'application/octet-stream',
        '.mp4': 'video/mp4',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        parsed_path = urllib.parse.urlparse(getattr(self, 'path', '')).path
        if parsed_path.startswith('/api/thumb'):
            self.send_header('Cache-Control', 'public, max-age=31536000, immutable')
        elif parsed_path.startswith('/vendor/') or os.path.splitext(parsed_path)[1].lower() in IMAGE_EXTS:
            self.send_header('Cache-Control', 'public, max-age=86400')
        else:
            self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def _send_json(self, code, obj):
        payload = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        length = int(self.headers.get('Content-Length', '0') or '0')
        body = self.rfile.read(length) if length > 0 else b''

        if parsed.path == '/api/render/start':
            if not FFMPEG_PATH:
                self._send_json(500, {'ok': False, 'error': '未检测到 ffmpeg'})
                return
            try:
                cfg = json.loads(body.decode('utf-8') or '{}')
                fps = max(24, min(60, int(cfg.get('fps', 60))))
                duration = max(5.0, min(120.0, float(cfg.get('duration', 20))))
                label = re.sub(r'[^a-zA-Z0-9_\-]', '_', str(cfg.get('label', '4K')))
                os.makedirs(EXPORTS_DIR, exist_ok=True)
                ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f'2026_千图拼一帧_{label}_{ts}.mp4'
                out_path = os.path.join(EXPORTS_DIR, filename)

                # Check if local BGM exists to mux cleanly into MP4
                bgm_info = find_local_bgm()
                bgm_path = None
                if bgm_info and bgm_info.get('url'):
                    rel_bgm = urllib.parse.unquote(bgm_info['url']).replace('/', os.sep)
                    cand = os.path.join(BASE_DIR, rel_bgm)
                    if os.path.isfile(cand):
                        bgm_path = cand

                cmd = [
                    FFMPEG_PATH, '-y', '-loglevel', 'error',
                    '-f', 'image2pipe', '-vcodec', 'mjpeg', '-framerate', str(fps), '-i', 'pipe:0'
                ]
                if bgm_path:
                    fade_st = max(0.0, duration - 2.0)
                    cmd += [
                        '-stream_loop', '-1', '-i', bgm_path,
                        '-map', '0:v:0', '-map', '1:a:0',
                        '-c:a', 'aac', '-b:a', '192k',
                        '-af', f'afade=t=out:st={fade_st:.2f}:d=2.0',
                        '-shortest'
                    ]
                cmd += [
                    '-c:v', 'libx264',
                    '-preset', 'medium',
                    '-crf', '15',
                    '-pix_fmt', 'yuv420p',
                    '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2',
                    '-movflags', '+faststart',
                    out_path
                ]

                proc = subprocess.Popen(
                    cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
                )
                sid = uuid.uuid4().hex[:12]
                with RENDER_LOCK:
                    RENDER_SESSIONS[sid] = {
                        'proc': proc,
                        'out_path': out_path,
                        'filename': filename,
                        'rel_url': url_from_rel(os.path.join('exports', filename)),
                        'frames': 0
                    }
                self._send_json(200, {'ok': True, 'id': sid, 'filename': filename, 'hasBgm': bool(bgm_path)})
            except Exception as e:
                self._send_json(500, {'ok': False, 'error': str(e)})
            return

        if parsed.path == '/api/render/frame':
            sid = (qs.get('id') or [''])[0]
            with RENDER_LOCK:
                sess = RENDER_SESSIONS.get(sid)
            if not sess or not sess['proc'] or sess['proc'].poll() is not None:
                self._send_json(400, {'ok': False, 'error': '渲染会话已结束'})
                return
            try:
                sess['proc'].stdin.write(body)
                sess['frames'] += 1
                self._send_json(200, {'ok': True, 'frames': sess['frames']})
            except Exception as e:
                _cleanup_render_session(sid, kill_proc=True)
                self._send_json(500, {'ok': False, 'error': str(e)})
            return

        if parsed.path == '/api/render/finish':
            sid = (qs.get('id') or [''])[0]
            with RENDER_LOCK:
                sess = RENDER_SESSIONS.pop(sid, None)
            if not sess:
                self._send_json(400, {'ok': False, 'error': '无效渲染会话'})
                return
            proc = sess['proc']
            try:
                if proc.stdin:
                    proc.stdin.close()
                _, err_bytes = proc.communicate(timeout=180)
                if proc.returncode != 0:
                    err_msg = err_bytes.decode('utf-8', errors='ignore') if err_bytes else 'ffmpeg 编码失败'
                    self._send_json(500, {'ok': False, 'error': err_msg})
                    return
                size_mb = round(os.path.getsize(sess['out_path']) / (1024 * 1024), 2)
                self._send_json(200, {
                    'ok': True,
                    'url': sess['rel_url'],
                    'filename': sess['filename'],
                    'path': sess['out_path'],
                    'frames': sess['frames'],
                    'sizeMB': size_mb
                })
            except Exception as e:
                _cleanup_render_session(sid, kill_proc=True)
                self._send_json(500, {'ok': False, 'error': str(e)})
            return

        if parsed.path == '/api/render/cancel':
            sid = (qs.get('id') or [''])[0]
            _cleanup_render_session(sid, kill_proc=True)
            self._send_json(200, {'ok': True})
            return

        self._send_json(404, {'ok': False, 'error': 'Not Found'})

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == '/api/manifest':
            data = scan_local_media()
            payload = json.dumps(data, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            try:
                self.wfile.write(payload)
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                pass
            return
        if parsed.path == '/api/thumb':
            qs = urllib.parse.parse_qs(parsed.query)
            rel_p = (qs.get('p') or [''])[0]
            sig = (qs.get('s') or [''])[0]
            thumb_bytes = get_or_build_thumb(rel_p, sig)
            if thumb_bytes:
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(thumb_bytes)))
                self.end_headers()
                try:
                    self.wfile.write(thumb_bytes)
                except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                    pass
                return
            self.send_error(404, 'Thumb unavailable')
            return
        try:
            super().do_GET()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def log_message(self, format, *args):
        pass


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def find_free_port(start_port=DEFAULT_PORT):
    for port in range(start_port, start_port + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('127.0.0.1', port))
                return port
            except OSError:
                continue
    return 0


def main():
    os.chdir(BASE_DIR)
    port = find_free_port(DEFAULT_PORT)
    server = ThreadedHTTPServer(('127.0.0.1', port), MosaicHandler)
    actual_port = server.server_address[1]
    url = f'http://127.0.0.1:{actual_port}/'

    info = scan_local_media()
    print('=' * 60)
    print('  《千图拼一帧：把 2026 拼成你》本地服务 v3 (真·千图离线版)')
    print('=' * 60)
    print(f'  访问地址: {url}')
    if info['main']:
        print(f'  指定主图: {info["main"]["name"]}')
    elif info['count'] > 0:
        print(f'  智能主图: 将自动从 {info["count"]} 张照片中识别最优主图！')
    else:
        print('  照片状态: photos/ 暂为空（将先显示内置演示图库）')
    print(f'  日常照库: 已扫描到 {info["count"]} 张（最高支持 1024 张独立砖块）')
    if info['heicCount'] > 0:
        print(f'  格式提示: 检测到 {info["heicCount"]} 张 HEIC 照片，请先转为 JPG/PNG')
    if info['bgm']:
        print(f'  本地配乐: 已自动载入 {info["bgm"]["name"]}')
    print('-' * 60)
    print('  用法：把照片全放进 photos/，可选放一首 bgm.mp3 在根目录。')
    print('  随时增删照片后，在网页点「刷新文件夹」即可热更新。')
    print('=' * 60)

    def open_browser():
        time.sleep(0.5)
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n已停止本地服务。')
        server.shutdown()


if __name__ == '__main__':
    main()
