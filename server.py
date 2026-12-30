"""HTTP server for 一盞照明公司 (OneLight Lighting) official site & repair portals.

Zero external dependencies — runs directly with Python 3 standard library.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import sys
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import db
from scripts.import_excel import sync_from_excel

ROOT_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = ROOT_DIR
ALLOWED_ROOT_FILES = {"index.html", "client.html", "admin.html", "404.html"}

ADMIN_COOKIE = "onelight_admin_session"
CLIENT_COOKIE = "onelight_client_session"
MAX_BODY_BYTES = 1_048_576  # 1 MB


class OneLightHandler(BaseHTTPRequestHandler):
    server_version = "OneLightHTTP/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write(f"[{self.log_date_time_string()}] {self.address_string()} - {format % args}\n")
        sys.stdout.flush()

    def _get_cookie(self, name: str) -> str | None:
        raw = self.headers.get("Cookie", "")
        if not raw:
            return None
        c = SimpleCookie()
        c.load(raw)
        morsel = c.get(name)
        return morsel.value if morsel else None

    def _make_cookie_header(self, name: str, value: str, max_age: int) -> str:
        return f"{name}={value}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}"

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > MAX_BODY_BYTES:
            raise ValueError("請求內容過大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("無效的 JSON 格式") from exc
        if not isinstance(data, dict):
            raise ValueError("請求格式必須為 JSON 物件")
        return data

    def _send_json(
        self,
        data: Any,
        status: int = HTTPStatus.OK,
        extra_headers: list[tuple[str, str]] | None = None,
    ) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, req_path: str) -> None:
        clean = req_path.split("?", 1)[0]
        if clean in ("", "/"):
            rel = "index.html"
        elif clean == "/client":
            rel = "client.html"
        elif clean == "/admin":
            rel = "admin.html"
        else:
            rel = clean.lstrip("/")

        target = (PUBLIC_DIR / rel).resolve()
        try:
            rel_norm = target.relative_to(PUBLIC_DIR.resolve()).as_posix()
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
            return

        if rel_norm not in ALLOWED_ROOT_FILES and not rel_norm.startswith("assets/"):
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        if not target.exists() or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return

        ctype, _ = mimetypes.guess_type(str(target))
        if not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"

        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if target.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".svg"):
            self.send_header("Cache-Control", "public, max-age=3600")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _require_admin(self) -> dict[str, Any] | None:
        sess = db.get_session(self._get_cookie(ADMIN_COOKIE), "admin")
        if not sess:
            self._send_json({"error": "請先登入管理系統"}, status=HTTPStatus.UNAUTHORIZED)
            return None
        return sess

    def _require_client(self) -> dict[str, Any] | None:
        sess = db.get_session(self._get_cookie(CLIENT_COOKIE), "client")
        if not sess:
            self._send_json({"error": "請先登入客戶報修系統"}, status=HTTPStatus.UNAUTHORIZED)
            return None
        return sess

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/public/summary":
            self._send_json(db.get_public_summary())
            return

        if path == "/api/auth/admin/me":
            sess = db.get_session(self._get_cookie(ADMIN_COOKIE), "admin")
            if not sess:
                self._send_json({"authenticated": False})
                return
            self._send_json(
                {
                    "authenticated": True,
                    "username": sess["username"],
                    "display_name": sess["display_name"],
                }
            )
            return

        if path == "/api/auth/client/me":
            sess = db.get_session(self._get_cookie(CLIENT_COOKIE), "client")
            if not sess:
                self._send_json({"authenticated": False})
                return
            self._send_json(
                {
                    "authenticated": True,
                    "client": sess["client"],
                }
            )
            return

        if path == "/api/client/repairs":
            sess = self._require_client()
            if not sess:
                return
            # Strictly isolated to sess["client_id"]
            data = db.list_client_repairs(sess["client_id"])
            self._send_json(data)
            return

        if path == "/api/admin/overview":
            if not self._require_admin():
                return
            self._send_json(db.get_admin_overview())
            return

        if path == "/api/admin/repairs":
            if not self._require_admin():
                return
            status = (qs.get("status") or [""])[0]
            district = (qs.get("district") or [""])[0]
            q = (qs.get("q") or [""])[0]
            cid_raw = (qs.get("client_id") or [""])[0]
            cid = int(cid_raw) if cid_raw.isdigit() else None
            repairs = db.list_admin_repairs(status=status, district=district, query=q, client_id=cid)
            self._send_json({"repairs": repairs})
            return

        if path == "/api/admin/clients":
            if not self._require_admin():
                return
            district = (qs.get("district") or [""])[0]
            q = (qs.get("q") or [""])[0]
            clients = db.list_admin_clients(district=district, query=q)
            self._send_json({"clients": clients})
            return

        if path.startswith("/api/"):
            self._send_json({"error": "API 路徑不存在"}, status=HTTPStatus.NOT_FOUND)
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/auth/admin/login":
            username = str(body.get("username", ""))
            password = str(body.get("password", ""))
            auth = db.authenticate_admin(username, password)
            if not auth:
                self._send_json({"error": "管理帳號或密碼錯誤"}, status=HTTPStatus.UNAUTHORIZED)
                return
            cookie = self._make_cookie_header(ADMIN_COOKIE, auth["token"], 7 * 86400)
            self._send_json(
                {
                    "ok": True,
                    "username": auth["username"],
                    "display_name": auth["display_name"],
                },
                extra_headers=[("Set-Cookie", cookie)],
            )
            return

        if path == "/api/auth/admin/logout":
            db.delete_session(self._get_cookie(ADMIN_COOKIE))
            cookie = self._make_cookie_header(ADMIN_COOKIE, "", 0)
            self._send_json({"ok": True}, extra_headers=[("Set-Cookie", cookie)])
            return

        if path == "/api/auth/client/login":
            username = str(body.get("username", ""))
            password = str(body.get("password", ""))
            client_id = body.get("client_id")
            result = db.authenticate_client(username, password, client_id=client_id)
            if result.get("needs_selection"):
                self._send_json(result, status=HTTPStatus.OK)
                return
            if not result.get("ok"):
                self._send_json({"error": result.get("error", "登入失敗")}, status=HTTPStatus.UNAUTHORIZED)
                return
            cookie = self._make_cookie_header(CLIENT_COOKIE, result["token"], 7 * 86400)
            self._send_json(
                {"ok": True, "client": result["client"]},
                extra_headers=[("Set-Cookie", cookie)],
            )
            return

        if path == "/api/auth/client/logout":
            db.delete_session(self._get_cookie(CLIENT_COOKIE))
            cookie = self._make_cookie_header(CLIENT_COOKIE, "", 0)
            self._send_json({"ok": True}, extra_headers=[("Set-Cookie", cookie)])
            return

        if path == "/api/client/repairs":
            sess = self._require_client()
            if not sess:
                return
            try:
                repair = db.create_repair(sess["client_id"], body, actor_role="client")
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "repair": repair}, status=HTTPStatus.CREATED)
            return

        if path == "/api/admin/repairs":
            if not self._require_admin():
                return
            raw_cid = body.get("client_id")
            if not raw_cid or not str(raw_cid).isdigit():
                self._send_json({"error": "請選擇報修客戶"}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                repair = db.create_repair(int(raw_cid), body, actor_role="admin")
            except ValueError as exc:
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"ok": True, "repair": repair}, status=HTTPStatus.CREATED)
            return

        if path == "/api/admin/sync-excel":
            if not self._require_admin():
                return
            try:
                stats = sync_from_excel(db.DB_PATH)
            except PermissionError:
                self._send_json(
                    {"error": "客戶名冊(台北).xlsx 目前正被 Excel 開啟中，請先關閉 Excel 後再執行同步。"},
                    status=HTTPStatus.CONFLICT,
                )
                return
            except Exception as exc:
                self._send_json({"error": f"同步失敗：{exc}"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            self._send_json({"ok": True, "stats": stats})
            return

        self._send_json({"error": "API 路徑不存在"}, status=HTTPStatus.NOT_FOUND)

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        m = re.fullmatch(r"/api/admin/repairs/(\d+)", path)
        if not m:
            self._send_json({"error": "API 路徑不存在"}, status=HTTPStatus.NOT_FOUND)
            return

        if not self._require_admin():
            return

        try:
            body = self._read_json()
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        repair_id = int(m.group(1))
        try:
            updated = db.update_admin_repair(repair_id, body)
        except KeyError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        self._send_json({"ok": True, "repair": updated})


def run_server(host: str = "127.0.0.1", port: int = 8000) -> None:
    db.init_db()
    httpd = ThreadingHTTPServer((host, port), OneLightHandler)
    print(f"一盞照明公司官網與報修系統已啟動：http://{host}:{port}")
    print(f"  - 公司官網：http://{host}:{port}/")
    print(f"  - 客戶報修系統：http://{host}:{port}/client.html")
    print(f"  - 管理後台：http://{host}:{port}/admin.html")
    sys.stdout.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n伺服器已停止。")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    run_server(host=host, port=port)
