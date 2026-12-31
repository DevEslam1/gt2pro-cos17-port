#!/usr/bin/env python3
"""Lightweight stdlib HTTP + SSE server for the ColorOS 17 Port Builder GUI.

Zero external dependencies (uses Python stdlib ThreadingHTTPServer).
Serves `static/` at `/` and exposes the JSON + SSE API contract:
  GET  /api/defaults
  GET  /api/profile
  POST /api/profile
  GET  /api/basepack/status
  POST /api/basepack/build
  POST /api/guard/scan
  GET  /api/device/status
  POST /api/device/health
  POST /api/device/postflash
  POST /api/device/flash
  GET  /api/browse?path=...
  POST /api/inspect
  GET  /api/status
  POST /api/build
  POST /api/cancel
  GET  /api/logs/stream
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import queue
import signal
import sys
import threading
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from engine import (  # noqa: E402
    DEFAULT_BASE_PORT_PATH,
    DEFAULT_CAMERA_APK_PATH,
    DEFAULT_CAMERA_LIBS_ZIP,
    DEFAULT_COLORLAB_PATH,
    DEFAULT_DONOR_PATH,
    DEFAULT_KERNEL_PATH,
    DEFAULT_OUTPUT_ZIP,
    DEFAULT_PUI_INSTALLER_PATH,
    DEFAULT_RECOVERY_PATH,
    DEFAULT_STOCK_PATH,
    DEFAULT_WORK_DIR,
    PIPELINE_STEPS,
    SUPER_GROUP_LIMIT,
    PortBuilderJob,
    _version_sort_key,
    cleanup_work_dir,
    fetch_github_release,
    get_defaults,
    get_work_dir_usage,
    inspect_inputs,
    resolve_latest_defaults,
    utc_now_iso,
)
from donor_guard import scan_port_guard  # noqa: E402
from mini_zip_and_diff import build_mini_patch_zip, generate_donor_diff  # noqa: E402
from flash_health import (  # noqa: E402
    flash_partitions,
    get_device_status,
    run_health_check,
    run_post_flash_adb,
)

SCRIPTS_1702_DIR = Path("/run/media/eslam/linux/rom/v2/scripts/port_1702")
if str(SCRIPTS_1702_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_1702_DIR))
from build_base_pack import DEFAULT_OUT as DEFAULT_BASE_PACK_PATH  # noqa: E402
from build_base_pack import build_base_pack, inspect_base_pack  # noqa: E402

PROFILE_FILE = APP_DIR / "port_profile.json"


def load_profile() -> dict[str, Any]:
    defaults = get_defaults()
    base = {
        "stock_path": defaults.get("stock_path", DEFAULT_STOCK_PATH),
        "donor_path": defaults.get("donor_path", DEFAULT_DONOR_PATH),
        "base_port_path": defaults.get("base_port_path", DEFAULT_BASE_PORT_PATH),
        "base_pack_path": str(DEFAULT_BASE_PACK_PATH),
        "kernel_path": defaults.get("kernel_path", DEFAULT_KERNEL_PATH),
        "recovery_path": defaults.get("recovery_path", DEFAULT_RECOVERY_PATH),
        "colorlab_path": defaults.get("colorlab_path", DEFAULT_COLORLAB_PATH),
        "pui_installer_path": defaults.get("pui_installer_path", DEFAULT_PUI_INSTALLER_PATH),
        "camera_libs_zip": defaults.get("camera_libs_zip", DEFAULT_CAMERA_LIBS_ZIP),
        "camera_apk_path": defaults.get("camera_apk_path", DEFAULT_CAMERA_APK_PATH),
        "work_dir": defaults.get("work_dir", DEFAULT_WORK_DIR),
        "output_zip": defaults.get("output_zip", DEFAULT_OUTPUT_ZIP),
        "build_display_template": "RMX3301_{ver}_Dev_Eslam",
        "auto_fetch_github": False,
        "region": "EG_EUEX",
    }
    if PROFILE_FILE.is_file():
        try:
            saved = json.loads(PROFILE_FILE.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                base.update(saved)
        except Exception:
            pass
    # Auto-heal stale or older recovery/addon paths when user drops a newer version in inputs/
    for key in (
        "recovery_path",
        "kernel_path",
        "colorlab_path",
        "pui_installer_path",
        "camera_libs_zip",
        "camera_apk_path",
        "donor_path",
    ):
        val = base.get(key)
        dflt = defaults.get(key)
        if not dflt or not Path(dflt).exists():
            continue
        if not val or not Path(val).exists():
            base[key] = dflt
            continue
        vp, dp = Path(val), Path(dflt)
        if vp.is_file() and dp.is_file() and vp.parent.resolve() == dp.parent.resolve():
            if _version_sort_key(dp) > _version_sort_key(vp):
                base[key] = dflt
    return base


def save_profile(data: dict[str, Any]) -> dict[str, Any]:
    cur = load_profile()
    for k, v in data.items():
        if isinstance(k, str) and not k.startswith("_"):
            cur[k] = v
    PROFILE_FILE.write_text(json.dumps(cur, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"ok": True, "path": str(PROFILE_FILE), "profile": cur}


class BuildManager:
    """Thread-safe coordinator for active/last build job and SSE subscribers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._job: PortBuilderJob | None = None
        self._thread: threading.Thread | None = None
        self._logs: deque[dict[str, Any]] = deque(maxlen=600)
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()

    def status(self) -> dict[str, Any]:
        with self._lock:
            if self._job is not None:
                return self._job.snapshot()
        return {
            "running": False,
            "job_id": None,
            "step": "",
            "percent": 0,
            "steps": [{"id": s["id"], "title": s["title"], "status": "pending"} for s in PIPELINE_STEPS],
            "super_used": 0,
            "super_limit": SUPER_GROUP_LIMIT,
            "preflight": [],
            "output_zip": DEFAULT_OUTPUT_ZIP,
            "error": None,
            "dry_run": False,
        }

    def _broadcast(self, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except queue.Empty:
                    pass

    def _on_log(self, level: str, message: str) -> None:
        ev = {"type": "log", "ts": utc_now_iso(), "level": level, "message": message}
        with self._lock:
            self._logs.append(ev)
        self._broadcast(ev)

    def _on_status(self, state: dict[str, Any]) -> None:
        ev = {"type": "status", **state}
        self._broadcast(ev)

    def start_build(self, payload: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        with self._lock:
            if self._job is not None and self._job.snapshot()["running"]:
                return False, {"error": "A build job is already running", "job_id": self._job.job_id}
            self._logs.clear()
            latest = resolve_latest_defaults()
            job = PortBuilderJob(
                stock_path=payload.get("stock_path") or latest["stock_path"],
                donor_path=payload.get("donor_path") or latest["donor_path"],
                base_port_path=payload.get("base_port_path") or latest["base_port_path"],
                work_dir=payload.get("work_dir") or DEFAULT_WORK_DIR,
                output_zip=payload.get("output_zip") or DEFAULT_OUTPUT_ZIP,
                options=payload.get("options") or {},
                on_log=self._on_log,
                on_status=self._on_status,
                kernel_path=payload.get("kernel_path") or latest["kernel_path"],
                recovery_path=payload.get("recovery_path") or latest["recovery_path"],
                colorlab_path=payload.get("colorlab_path") or latest["colorlab_path"],
                pui_installer_path=payload.get("pui_installer_path") or latest["pui_installer_path"],
                camera_libs_zip=payload.get("camera_libs_zip") or latest["camera_libs_zip"],
                camera_apk_path=payload.get("camera_apk_path") if "camera_apk_path" in payload else latest["camera_apk_path"],
            )
            self._job = job
            t = threading.Thread(target=job.run, name=f"build-{job.job_id}", daemon=True)
            self._thread = t
            t.start()
            return True, {"ok": True, "job_id": job.job_id}

    def cancel_build(self) -> dict[str, Any]:
        with self._lock:
            job = self._job
        if job is None or not job.snapshot()["running"]:
            return {"ok": True, "cancelled": False, "message": "No running build"}
        job.cancel()
        return {"ok": True, "cancelled": True, "job_id": job.job_id}

    def subscribe(self) -> tuple[queue.Queue[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=400)
        with self._lock:
            self._subscribers.add(q)
            history = list(self._logs)
        return q, history, self.status()

    def unsubscribe(self, q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(q)


MANAGER = BuildManager()


def browse_directory(raw_path: str | None) -> dict[str, Any]:
    target_str = (raw_path or "").strip() or "/run/media/eslam/linux/rom"
    try:
        target = Path(target_str).expanduser().resolve()
    except OSError:
        target = Path("/run/media/eslam/linux/rom")

    if target.is_file():
        target = target.parent
    if not target.exists():
        # Walk up to nearest existing parent
        cur = target
        while not cur.exists() and cur != cur.parent:
            cur = cur.parent
        target = cur if cur.is_dir() else Path("/")

    entries: list[dict[str, Any]] = []
    try:
        with os.scandir(target) as it:
            for de in it:
                try:
                    is_dir = de.is_dir(follow_symlinks=True)
                    size = 0 if is_dir else de.stat(follow_symlinks=True).st_size
                    entries.append({
                        "name": de.name,
                        "path": str(Path(de.path)),
                        "is_dir": is_dir,
                        "size": size,
                    })
                except OSError:
                    continue
    except PermissionError as exc:
        return {
            "path": str(target),
            "parent": str(target.parent) if target != target.parent else None,
            "entries": [],
            "error": f"Permission denied: {exc}",
        }

    entries.sort(key=lambda e: (not e["is_dir"], e["name"].lower()))
    parent = str(target.parent) if target != target.parent else None
    return {"path": str(target), "parent": parent, "entries": entries}


class PortBuilderHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Quiet default stderr request logging for cleaner console output
        pass

    def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("Request body too large")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed

    def _serve_static(self, req_path: str) -> None:
        rel = req_path.lstrip("/")
        if not rel or rel == "/":
            rel = "index.html"
        try:
            full = (STATIC_DIR / rel).resolve()
            static_root = STATIC_DIR.resolve()
            full.relative_to(static_root)
        except ValueError:
            self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
            return

        if full.is_dir():
            full = full / "index.html"
        if not full.is_file():
            self._send_json({"error": f"Not found: {req_path}"}, HTTPStatus.NOT_FOUND)
            return

        ctype, _ = mimetypes.guess_type(str(full))
        ctype = ctype or "application/octet-stream"
        if ctype.startswith(("text/", "application/javascript")):
            ctype = f"{ctype}; charset=utf-8"

        data = full.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _handle_sse(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        q, history, current_status = MANAGER.subscribe()
        try:
            def send_event(obj: dict[str, Any]) -> None:
                chunk = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode("utf-8")
                self.wfile.write(chunk)
                self.wfile.flush()

            send_event({"type": "status", **current_status})
            for item in history:
                send_event(item)

            while True:
                try:
                    ev = q.get(timeout=15.0)
                    send_event(ev)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            MANAGER.unsubscribe(q)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/defaults":
            self._send_json(get_defaults())
        elif path == "/api/profile":
            self._send_json({"ok": True, "path": str(PROFILE_FILE), "profile": load_profile()})
        elif path == "/api/basepack/status":
            pack_path = Path(qs.get("path", [str(DEFAULT_BASE_PACK_PATH)])[0])
            self._send_json(inspect_base_pack(pack_path))
        elif path == "/api/device/status":
            imgs_dir = qs.get("images_dir", [None])[0]
            self._send_json(get_device_status(imgs_dir))
        elif path == "/api/work/usage":
            wd = qs.get("work_dir", [DEFAULT_WORK_DIR])[0]
            self._send_json(get_work_dir_usage(wd))
        elif path == "/api/browse":
            browse_path = qs.get("path", [None])[0]
            self._send_json(browse_directory(browse_path))
        elif path == "/api/status":
            self._send_json(MANAGER.status())
        elif path == "/api/logs/stream":
            self._handle_sse()
        elif path.startswith("/api/"):
            self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)
        else:
            self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json({"error": f"Invalid JSON body: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/inspect":
            latest = resolve_latest_defaults()
            res = inspect_inputs(
                stock_path=body.get("stock_path") or "",
                donor_path=body.get("donor_path") or latest["donor_path"],
                work_dir=body.get("work_dir") or DEFAULT_WORK_DIR,
                base_port_path=body.get("base_port_path") or latest["base_port_path"],
                kernel_path=body.get("kernel_path") or latest["kernel_path"],
                recovery_path=body.get("recovery_path") or latest["recovery_path"],
                colorlab_path=body.get("colorlab_path") or latest["colorlab_path"],
                pui_installer_path=body.get("pui_installer_path") or latest["pui_installer_path"],
                camera_libs_zip=body.get("camera_libs_zip") or latest["camera_libs_zip"],
                camera_apk_path=body.get("camera_apk_path") if "camera_apk_path" in body else latest["camera_apk_path"],
                options=body.get("options"),
            )
            self._send_json(res)
        elif path == "/api/build":
            ok, res = MANAGER.start_build(body)
            self._send_json(res, HTTPStatus.OK if ok else HTTPStatus.CONFLICT)
        elif path == "/api/cancel":
            self._send_json(MANAGER.cancel_build())
        elif path == "/api/github/fetch":
            res = fetch_github_release(
                target=body.get("target") or "",
                repo=body.get("repo"),
                dest_dir=body.get("dest_dir"),
            )
            self._send_json(res, HTTPStatus.OK)
        elif path == "/api/profile":
            self._send_json(save_profile(body))
        elif path == "/api/basepack/build":
            pack_path = Path(body.get("output_path") or DEFAULT_BASE_PACK_PATH)
            level = int(body.get("level") or 6)
            try:
                res = build_base_pack(pack_path, zstd_level=level)
                self._send_json(res, HTTPStatus.OK)
            except BaseException as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
        elif path == "/api/guard/scan":
            res = scan_port_guard(
                tree_path=body.get("tree_path"),
                camera_libs_zip=body.get("camera_libs_zip"),
            )
            self._send_json(res, HTTPStatus.OK)
        elif path == "/api/guard/diff":
            res = generate_donor_diff(
                new_tree_path=body.get("new_tree_path"),
                base_tree_path=body.get("base_tree_path"),
            )
            self._send_json(res, HTTPStatus.OK)
        elif path == "/api/build/mini":
            res = build_mini_patch_zip(
                partitions=body.get("partitions") or [],
                images_dir=body.get("images_dir"),
                output_zip=body.get("output_zip"),
            )
            self._send_json(res, HTTPStatus.OK)
        elif path == "/api/device/health":
            self._send_json(run_health_check(), HTTPStatus.OK)
        elif path == "/api/device/postflash":
            self._send_json(run_post_flash_adb(), HTTPStatus.OK)
        elif path == "/api/device/flash":
            parts = body.get("partitions") or []
            imgs_dir = body.get("images_dir")
            reboot_after = bool(body.get("reboot_after", False))
            res = flash_partitions(parts, images_dir=imgs_dir, reboot_after=reboot_after, on_log=MANAGER._on_log)
            self._send_json(res, HTTPStatus.OK)
        elif path == "/api/work/cleanup":
            wd = body.get("work_dir") or DEFAULT_WORK_DIR
            keep_donor = bool(body.get("keep_donor_images", False))
            res = cleanup_work_dir(wd, keep_donor_images=keep_donor)
            self._send_json(res, HTTPStatus.OK)
        else:
            self._send_json({"error": f"Unknown endpoint: {path}"}, HTTPStatus.NOT_FOUND)


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    ap = argparse.ArgumentParser(description="ColorOS 17 Port Builder GUI Server")
    ap.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    args = ap.parse_args()

    server = ReusableThreadingHTTPServer((args.host, args.port), PortBuilderHandler)

    def _shutdown(signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    url = f"http://{args.host}:{args.port}"
    print(f"GT2 Pro ColorOS Port Builder running at {url}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
