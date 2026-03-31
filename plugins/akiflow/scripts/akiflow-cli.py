#!/usr/bin/env python3
"""Akiflow CLI - Claude Code용 Akiflow API v5 래퍼.

Akiflow API를 통해 태스크 생성, 목록 조회, 완료 처리를 수행합니다.
stdlib만 사용, 외부 의존성 없음.

인증: 브라우저에서 JWT 토큰을 추출하거나 수동 입력.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# --- Constants ---

API_BASE = "https://api.akiflow.com"
TOKEN_REFRESH_URL = "https://web.akiflow.com/oauth/refreshToken"
CONFIG_DIR = Path(os.environ.get("AF_CONFIG_DIR", Path.home() / ".config" / "af"))
CREDENTIALS_FILE = CONFIG_DIR / "credentials.json"
AKIFLOW_VERSION = "2.66.3"
AKIFLOW_PLATFORM = "mac"

# Akiflow desktop app path (Electron, highest priority)
AKIFLOW_APP_PATH = Path.home() / "Library/Application Support/Akiflow"

# Browser paths (macOS, fallback)
BROWSER_PATHS = {
    "chrome": Path.home() / "Library/Application Support/Google/Chrome",
    "arc": Path.home() / "Library/Application Support/Arc/User Data",
    "brave": Path.home() / "Library/Application Support/BraveSoftware/Brave-Browser",
    "edge": Path.home() / "Library/Application Support/Microsoft Edge",
    "firefox": Path.home() / "Library/Application Support/Firefox/Profiles",
}

JWT_PATTERN = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


# --- Credentials ---


def _load_credentials() -> dict | None:
    """저장된 인증 정보 로드."""
    if not CREDENTIALS_FILE.exists():
        return None
    try:
        data = json.loads(CREDENTIALS_FILE.read_text())
        if data.get("token"):
            return data
    except (json.JSONDecodeError, KeyError):
        pass
    return None


def _save_credentials(creds: dict) -> None:
    """인증 정보 저장."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CREDENTIALS_FILE.write_text(json.dumps(creds, indent=2))
    CREDENTIALS_FILE.chmod(0o600)


def _is_token_expired(creds: dict) -> bool:
    """JWT 토큰 만료 여부 확인."""
    expiry = creds.get("expiryTimestamp")
    if not expiry:
        return True
    try:
        exp_dt = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
        return datetime.now(timezone.utc) >= exp_dt
    except (ValueError, TypeError):
        return True


def _decode_jwt_payload(token: str) -> dict | None:
    """JWT payload 디코딩 (검증 없이)."""
    import base64

    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload = parts[1]
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += "=" * padding
        decoded = base64.urlsafe_b64decode(payload)
        return json.loads(decoded)
    except Exception:
        return None


def _refresh_token(creds: dict) -> dict | None:
    """리프레시 토큰으로 새 액세스 토큰 획득."""
    refresh = creds.get("refreshToken")
    if not refresh:
        return None
    try:
        body = json.dumps({"refreshToken": refresh}).encode()
        req = Request(
            TOKEN_REFRESH_URL,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
        new_token = data.get("token") or data.get("access_token")
        if not new_token:
            return None
        payload = _decode_jwt_payload(new_token)
        expiry = None
        if payload and "exp" in payload:
            expiry = datetime.fromtimestamp(payload["exp"], tz=timezone.utc).isoformat()
        new_creds = {
            "token": new_token,
            "clientId": creds.get("clientId", str(uuid.uuid4())),
            "expiryTimestamp": expiry,
            "refreshToken": data.get("refreshToken", refresh),
        }
        _save_credentials(new_creds)
        return new_creds
    except Exception as e:
        print(f"WARNING: 토큰 갱신 실패 - {e}", file=sys.stderr)
        return None


def _get_credentials() -> dict:
    """유효한 인증 정보 반환. 만료 시 자동 갱신."""
    creds = _load_credentials()
    if not creds:
        print("ERROR: 인증 정보 없음. 먼저 'auth' 명령 실행 필요.", file=sys.stderr)
        print(f"  설정 파일: {CREDENTIALS_FILE}", file=sys.stderr)
        sys.exit(1)
    if _is_token_expired(creds):
        refreshed = _refresh_token(creds)
        if refreshed:
            return refreshed
        print("ERROR: 토큰 만료. 'auth' 명령으로 재인증 필요.", file=sys.stderr)
        sys.exit(1)
    return creds


# --- Browser Token Extraction ---


def _scan_files_for_jwts(directory: Path) -> list[tuple[str, dict]]:
    """디렉토리에서 JWT 토큰과 페이로드를 추출 (.ldb, .log 파일)."""
    results = []
    if not directory.exists():
        return results
    for ext in ("*.ldb", "*.log"):
        for f in directory.rglob(ext):
            try:
                data = f.read_bytes().decode("utf-8", errors="ignore")
                for match in JWT_PATTERN.finditer(data):
                    token = match.group(0)
                    payload = _decode_jwt_payload(token)
                    if payload and "exp" in payload:
                        results.append((token, payload))
            except Exception:
                continue
    return results


def _is_akiflow_access_token(payload: dict) -> bool:
    """Akiflow 액세스 토큰인지 판별 (aud + sub 클레임)."""
    return "aud" in payload and "sub" in payload


def _is_akiflow_refresh_token(payload: dict) -> bool:
    """Akiflow 리프레시 토큰인지 판별 (user_id 클레임)."""
    return "user_id" in payload and "aud" not in payload


def _collect_tokens(directories: list[Path]) -> tuple[list[tuple[str, float]], str | None]:
    """여러 디렉토리에서 액세스 토큰 + 리프레시 토큰을 수집."""
    now_ts = datetime.now(timezone.utc).timestamp()
    access_tokens: list[tuple[str, float]] = []
    best_refresh: tuple[str, float] | None = None

    for directory in directories:
        for token, payload in _scan_files_for_jwts(directory):
            exp = payload.get("exp", 0)
            if exp <= now_ts:
                continue
            if _is_akiflow_access_token(payload):
                access_tokens.append((token, exp))
            elif _is_akiflow_refresh_token(payload):
                if best_refresh is None or exp > best_refresh[1]:
                    best_refresh = (token, exp)

    refresh = best_refresh[0] if best_refresh else None
    return access_tokens, refresh


def _build_creds(access_tokens: list[tuple[str, float]], refresh_token: str | None) -> dict | None:
    """수집된 토큰으로 credentials dict 생성."""
    if not access_tokens and not refresh_token:
        return None

    if access_tokens:
        access_tokens.sort(key=lambda x: x[1], reverse=True)
        best = access_tokens[0][0]
        payload = _decode_jwt_payload(best)
        expiry = None
        if payload and "exp" in payload:
            expiry = datetime.fromtimestamp(payload["exp"], tz=timezone.utc).isoformat()
        return {
            "token": best,
            "clientId": str(uuid.uuid4()),
            "expiryTimestamp": expiry,
            "refreshToken": refresh_token,
        }

    # 리프레시 토큰만 있으면 갱신 시도
    if refresh_token:
        print("  액세스 토큰 만료, 리프레시 토큰으로 갱신 시도...", file=sys.stderr)
        refreshed = _refresh_token({
            "token": "",
            "clientId": str(uuid.uuid4()),
            "refreshToken": refresh_token,
        })
        if refreshed:
            return refreshed
        print("  WARNING: 리프레시 토큰 갱신 실패", file=sys.stderr)

    return None


def _extract_from_desktop() -> dict | None:
    """Akiflow 데스크톱 앱에서 토큰 추출."""
    if not AKIFLOW_APP_PATH.exists():
        print("  SKIP: Akiflow 데스크톱 앱 미설치", file=sys.stderr)
        return None

    print("  Akiflow 데스크톱 앱 탐색 중...", file=sys.stderr)
    dirs = [
        AKIFLOW_APP_PATH / "IndexedDB",
        AKIFLOW_APP_PATH / "Local Storage" / "leveldb",
    ]
    access_tokens, refresh = _collect_tokens(dirs)
    result = _build_creds(access_tokens, refresh)
    if result:
        print(f"  OK: 데스크톱 앱에서 토큰 발견 (액세스: {len(access_tokens)}개)", file=sys.stderr)
    else:
        print("  FAIL: 데스크톱 앱에서 유효한 토큰 없음", file=sys.stderr)
    return result


def _extract_from_browser(browser_name: str | None = None) -> dict | None:
    """웹 브라우저에서 토큰 추출. browser_name=None이면 모든 브라우저 시도."""
    targets = {}
    if browser_name:
        path = BROWSER_PATHS.get(browser_name)
        if path:
            targets[browser_name] = path
        else:
            print(f"  ERROR: 지원하지 않는 브라우저: {browser_name}", file=sys.stderr)
            print(f"  지원 목록: {', '.join(BROWSER_PATHS.keys())}", file=sys.stderr)
            return None
    else:
        targets = BROWSER_PATHS

    all_access: list[tuple[str, float]] = []
    all_refresh: str | None = None

    for name, base_path in targets.items():
        if not base_path.exists():
            continue
        print(f"  {name} 탐색 중...", file=sys.stderr)

        # 프로필 디렉토리 탐색
        dirs: list[Path] = []
        for profile in ["Default", "Profile 1", "Profile 2", "Profile 3"]:
            idb = base_path / profile / "IndexedDB"
            if idb.exists():
                # akiflow 관련 IndexedDB만 탐색
                for db_dir in idb.iterdir():
                    if "akiflow" in db_dir.name.lower():
                        dirs.append(db_dir)
            ls = base_path / profile / "Local Storage" / "leveldb"
            if ls.exists():
                dirs.append(ls)

        # Firefox는 다른 구조
        if name == "firefox":
            for profile_dir in base_path.iterdir():
                if not profile_dir.is_dir():
                    continue
                storage = profile_dir / "storage" / "default"
                if not storage.exists():
                    continue
                for site_dir in storage.iterdir():
                    if "akiflow" in site_dir.name.lower():
                        dirs.append(site_dir)

        if not dirs:
            continue

        access, refresh = _collect_tokens(dirs)
        all_access.extend(access)
        if refresh and not all_refresh:
            all_refresh = refresh

    result = _build_creds(all_access, all_refresh)
    if result:
        print(f"  OK: 브라우저에서 토큰 발견 (액세스: {len(all_access)}개)", file=sys.stderr)
    return result


def _auto_extract_token(source: str | None = None) -> dict | None:
    """토큰 자동 추출. source: 'desktop', 'web', 'chrome' 등. None이면 모두 시도."""
    if source == "desktop":
        return _extract_from_desktop()

    if source == "web":
        return _extract_from_browser()

    if source in BROWSER_PATHS:
        return _extract_from_browser(source)

    # source=None: 데스크톱 → 브라우저 순서로 시도
    result = _extract_from_desktop()
    if result:
        return result
    return _extract_from_browser()


# --- API Client ---


def _api_request(
    method: str,
    path: str,
    creds: dict,
    body: object | None = None,
    params: dict | None = None,
) -> dict:
    """Akiflow API 요청."""
    url = f"{API_BASE}{path}"
    if params:
        url += "?" + urlencode(params)

    headers = {
        "Authorization": f"Bearer {creds['token']}",
        "Akiflow-Client-Id": creds.get("clientId", str(uuid.uuid4())),
        "Akiflow-Version": AKIFLOW_VERSION,
        "Akiflow-Platform": AKIFLOW_PLATFORM,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }

    data = None
    if body is not None:
        data = json.dumps(body).encode()

    req = Request(url, data=data, headers=headers, method=method)

    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except HTTPError as e:
        if e.code == 401:
            print("ERROR: 인증 만료. 'auth' 명령으로 재인증 필요.", file=sys.stderr)
            sys.exit(1)
        error_body = ""
        try:
            error_body = e.read().decode()
        except Exception:
            pass
        print(f"ERROR: HTTP {e.code} - {e.reason}\n{error_body}", file=sys.stderr)
        sys.exit(1)
    except URLError as e:
        print(f"ERROR: 네트워크 오류 - {e.reason}", file=sys.stderr)
        sys.exit(1)


def _now_iso() -> str:
    """현재 시각 ISO8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _text_to_html(text: str) -> str:
    """Plain text를 Akiflow description HTML로 변환.

    - 줄바꿈 → <br> 또는 <p> 태그
    - '- ' 또는 '* '로 시작하는 줄 → <ol><li data-list="bullet"> 리스트
    - URL은 <a> 태그로 변환
    """
    import html as html_module

    lines = text.split("\n")
    result = []
    in_list = False

    for line in lines:
        stripped = line.strip()
        is_bullet = stripped.startswith("- ") or stripped.startswith("* ")

        if is_bullet:
            if not in_list:
                result.append("<ol>")
                in_list = True
            content = html_module.escape(stripped[2:])
            result.append(f'<li data-list="bullet"><span></span>{content}</li>')
        else:
            if in_list:
                result.append("</ol>")
                in_list = False
            if stripped:
                result.append(f"<p>{html_module.escape(stripped)}</p>")
            else:
                result.append("<p><br></p>")

    if in_list:
        result.append("</ol>")

    return "".join(result)


# --- Commands ---


def cmd_auth(args: argparse.Namespace) -> None:
    """인증 설정."""
    if args.token:
        payload = _decode_jwt_payload(args.token)
        expiry = None
        if payload and "exp" in payload:
            expiry = datetime.fromtimestamp(payload["exp"], tz=timezone.utc).isoformat()
        creds = {
            "token": args.token,
            "clientId": str(uuid.uuid4()),
            "expiryTimestamp": expiry,
            "refreshToken": None,
        }
        _save_credentials(creds)
        print(f"OK: 토큰 저장됨 → {CREDENTIALS_FILE}")
        if expiry:
            print(f"   만료: {expiry}")
        return

    source = getattr(args, "source", None)
    source_label = source or "auto (desktop → web)"
    print(f"Akiflow 토큰 추출 시도 [{source_label}]...", file=sys.stderr)

    creds = _auto_extract_token(source)
    if creds:
        _save_credentials(creds)
        print(f"OK: 토큰 저장됨 → {CREDENTIALS_FILE}")
        if creds.get("expiryTimestamp"):
            print(f"   만료: {creds['expiryTimestamp']}")
    else:
        print("FAIL: 유효한 토큰을 찾지 못했습니다.", file=sys.stderr)
        print("", file=sys.stderr)
        print("시도할 수 있는 방법:", file=sys.stderr)
        print(f"  1. 데스크톱 앱:  python3 {__file__} auth --source desktop", file=sys.stderr)
        print(f"  2. 웹 브라우저:  python3 {__file__} auth --source web", file=sys.stderr)
        print(f"  3. Chrome만:    python3 {__file__} auth --source chrome", file=sys.stderr)
        print(f"  4. 수동 입력:   python3 {__file__} auth --token 'eyJ...'", file=sys.stderr)
        sys.exit(1)


def cmd_add(args: argparse.Namespace) -> None:
    """태스크 생성."""
    creds = _get_credentials()
    now = _now_iso()
    task_id = str(uuid.uuid4())

    task = {
        "id": task_id,
        "title": args.title,
        "global_created_at": now,
        "global_updated_at": now,
    }

    if args.date:
        task["date"] = args.date
        task["datetime"] = f"{args.date}T00:00:00.000Z"
        task["datetime_tz"] = "Asia/Seoul"
    if args.description:
        task["description"] = _text_to_html(args.description)
    if args.priority is not None:
        task["priority"] = args.priority
    if args.label:
        label_id = _resolve_label_id(creds, args.label)
        if label_id:
            task["label_id"] = label_id

    result = _api_request("PATCH", "/v5/tasks", creds, body=[task])
    tasks = result.get("data", [])
    if tasks:
        t = tasks[0]
        print(f"OK: 태스크 생성됨")
        print(f"  ID: {t.get('id', task_id)}")
        print(f"  제목: {t.get('title', args.title)}")
        date_val = t.get("date") or t.get("datetime")
        if date_val:
            print(f"  날짜: {date_val[:10]}")
    else:
        print(f"OK: 태스크 전송됨 (ID: {task_id})")


def cmd_list(args: argparse.Namespace) -> None:
    """태스크 목록 조회."""
    creds = _get_credentials()
    params = {"limit": str(args.limit)}

    result = _api_request("GET", "/v5/tasks", creds, params=params)
    tasks = result.get("data", [])

    # 삭제/완료 필터링
    if not args.all:
        tasks = [t for t in tasks if not t.get("deleted_at") and not t.get("done")]

    # 날짜 필터
    if args.date:
        tasks = [t for t in tasks if (t.get("date") or "").startswith(args.date)]

    # today 필터
    if args.today:
        today_str = datetime.now().strftime("%Y-%m-%d")
        tasks = [t for t in tasks if (t.get("date") or "").startswith(today_str)]

    if not tasks:
        print("태스크 없음.")
        return

    # 날짜순 정렬
    tasks.sort(key=lambda t: t.get("date") or "9999")

    for t in tasks[:args.limit]:
        status = "v" if t.get("done") else " "
        date = t.get("date", "미정")[:10] if t.get("date") else "미정"
        priority = t.get("priority", 0) or 0
        pri_mark = ["  ", "! ", "!!", "!!!"][min(priority, 3)]
        title = t.get("title", "(무제)")
        tid = t.get("id", "")[:8]
        print(f"[{status}] {pri_mark} {date}  {title}  ({tid})")


def cmd_done(args: argparse.Namespace) -> None:
    """태스크 완료 처리."""
    creds = _get_credentials()
    now = _now_iso()

    # ID prefix로 매칭
    task_id = _resolve_task_id(creds, args.task_id)
    if not task_id:
        print(f"ERROR: 태스크를 찾을 수 없음: {args.task_id}", file=sys.stderr)
        sys.exit(1)

    update = {
        "id": task_id,
        "status": 2,
        "done": True,
        "done_at": now,
        "global_updated_at": now,
    }

    result = _api_request("PATCH", "/v5/tasks", creds, body=[update])
    print(f"OK: 태스크 완료 처리됨 ({task_id[:8]})")


def cmd_delete(args: argparse.Namespace) -> None:
    """태스크 삭제 (soft delete)."""
    creds = _get_credentials()
    now = _now_iso()

    task_id = _resolve_task_id(creds, args.task_id)
    if not task_id:
        print(f"ERROR: 태스크를 찾을 수 없음: {args.task_id}", file=sys.stderr)
        sys.exit(1)

    update = {
        "id": task_id,
        "deleted_at": now,
        "global_updated_at": now,
    }

    result = _api_request("PATCH", "/v5/tasks", creds, body=[update])
    print(f"OK: 태스크 삭제됨 ({task_id[:8]})")


def cmd_move(args: argparse.Namespace) -> None:
    """태스크 날짜 변경."""
    creds = _get_credentials()
    now = _now_iso()

    task_id = _resolve_task_id(creds, args.task_id)
    if not task_id:
        print(f"ERROR: 태스크를 찾을 수 없음: {args.task_id}", file=sys.stderr)
        sys.exit(1)

    update = {
        "id": task_id,
        "date": args.date,
        "datetime": f"{args.date}T00:00:00.000Z",
        "datetime_tz": "Asia/Seoul",
        "global_updated_at": now,
    }

    result = _api_request("PATCH", "/v5/tasks", creds, body=[update])
    print(f"OK: 태스크 이동됨 → {args.date} ({task_id[:8]})")


def cmd_labels(args: argparse.Namespace) -> None:
    """라벨(프로젝트) 목록 조회."""
    creds = _get_credentials()
    result = _api_request("GET", "/v5/labels", creds, params={"limit": "500"})
    labels = result.get("data", [])

    labels = [l for l in labels if not l.get("deleted_at")]
    labels.sort(key=lambda l: l.get("sorting", 0))

    if not labels:
        print("라벨 없음.")
        return

    # Build parent map for hierarchy display
    label_map = {l["id"]: l for l in labels}
    folders = [l for l in labels if l.get("type") == "folder"]
    projects = [l for l in labels if l.get("type") != "folder"]

    for folder in folders:
        name = folder.get("title") or folder.get("name") or "(무제)"
        print(f"\n[{name}]")
        children = [p for p in projects if p.get("parent_id") == folder["id"]]
        children.sort(key=lambda l: l.get("sorting", 0))
        for p in children:
            pname = p.get("title") or p.get("name") or "(무제)"
            pid = p.get("id", "")[:8]
            color = p.get("color", "")
            print(f"  {pname}  ({pid})  {color}")

    # Orphan projects (no parent)
    orphans = [p for p in projects if not p.get("parent_id")]
    if orphans:
        print(f"\n[기타]")
        for p in orphans:
            pname = p.get("title") or p.get("name") or "(무제)"
            pid = p.get("id", "")[:8]
            print(f"  {pname}  ({pid})")


def cmd_check(args: argparse.Namespace) -> None:
    """인증 상태 확인."""
    creds = _load_credentials()
    if not creds:
        print(f"FAIL: 인증 정보 없음 ({CREDENTIALS_FILE})")
        sys.exit(1)

    print(f"설정 파일: {CREDENTIALS_FILE}")
    print(f"Client ID: {creds.get('clientId', 'N/A')[:8]}...")
    print(f"만료: {creds.get('expiryTimestamp', 'N/A')}")
    expired = _is_token_expired(creds)
    print(f"상태: {'만료됨' if expired else '유효'}")

    if not expired:
        # API 연결 테스트
        try:
            result = _api_request("GET", "/v5/labels", creds, params={"limit": "1"})
            print("API: 연결 OK")
        except SystemExit:
            print("API: 연결 실패")


# --- Helpers ---


def _resolve_task_id(creds: dict, partial_id: str) -> str | None:
    """부분 ID로 전체 태스크 ID 검색."""
    result = _api_request("GET", "/v5/tasks", creds, params={"limit": "2500"})
    tasks = result.get("data", [])
    for t in tasks:
        tid = t.get("id", "")
        if tid.startswith(partial_id) or tid[:8] == partial_id:
            return tid
    return None


def _resolve_label_id(creds: dict, label_name: str) -> str | None:
    """라벨(프로젝트) 이름으로 ID 검색 (대소문자 무시)."""
    result = _api_request("GET", "/v5/labels", creds, params={"limit": "500"})
    labels = result.get("data", [])
    labels = [l for l in labels if not l.get("deleted_at")]
    name_lower = label_name.lower()
    # 정확 매칭 (title 필드)
    for l in labels:
        title = (l.get("title") or l.get("name") or "").lower()
        if title == name_lower:
            return l["id"]
    # 부분 매칭
    for l in labels:
        title = (l.get("title") or l.get("name") or "").lower()
        if name_lower in title:
            return l["id"]
    return None


# --- Main ---


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="akiflow-cli",
        description="Akiflow CLI - Claude Code용 태스크 관리",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # auth
    p_auth = sub.add_parser("auth", help="인증 설정 (자동 추출 또는 수동 입력)")
    p_auth.add_argument("--token", help="JWT 토큰 직접 입력")
    p_auth.add_argument(
        "--source", "-s",
        choices=["desktop", "web", "chrome", "arc", "brave", "edge", "firefox"],
        help="토큰 추출 소스 (기본: desktop → web 순서)",
    )

    # add
    p_add = sub.add_parser("add", help="태스크 생성")
    p_add.add_argument("title", help="태스크 제목")
    p_add.add_argument("--date", "-d", help="예정일 (YYYY-MM-DD)")
    p_add.add_argument("--description", help="설명")
    p_add.add_argument("--priority", "-p", type=int, choices=[0, 1, 2, 3], help="우선순위 (0=없음, 1=낮음, 2=중간, 3=높음)")
    p_add.add_argument("--label", "-l", help="라벨(프로젝트) 이름")

    # list
    p_list = sub.add_parser("list", aliases=["ls"], help="태스크 목록")
    p_list.add_argument("--date", "-d", help="날짜 필터 (YYYY-MM-DD)")
    p_list.add_argument("--today", "-t", action="store_true", help="오늘 태스크만")
    p_list.add_argument("--all", "-a", action="store_true", help="완료/삭제 포함")
    p_list.add_argument("--limit", "-n", type=int, default=50, help="최대 개수")

    # done
    p_done = sub.add_parser("done", aliases=["do"], help="태스크 완료")
    p_done.add_argument("task_id", help="태스크 ID (앞 8자리도 가능)")

    # delete
    p_del = sub.add_parser("delete", aliases=["rm"], help="태스크 삭제")
    p_del.add_argument("task_id", help="태스크 ID")

    # move
    p_move = sub.add_parser("move", aliases=["mv"], help="태스크 날짜 변경")
    p_move.add_argument("task_id", help="태스크 ID")
    p_move.add_argument("date", help="새 날짜 (YYYY-MM-DD)")

    # labels
    sub.add_parser("labels", help="라벨(프로젝트) 목록")

    # check
    sub.add_parser("check", help="인증 상태 확인")

    args = parser.parse_args()

    commands = {
        "auth": cmd_auth,
        "add": cmd_add,
        "list": cmd_list,
        "ls": cmd_list,
        "done": cmd_done,
        "do": cmd_done,
        "delete": cmd_delete,
        "rm": cmd_delete,
        "move": cmd_move,
        "mv": cmd_move,
        "labels": cmd_labels,
        "check": cmd_check,
    }

    fn = commands.get(args.command)
    if fn:
        fn(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
