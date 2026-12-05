#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
规则维护后端（容器内常驻，默认监听 0.0.0.0:9097）

设计要点
--------
1. 自定义规则不写进主配置，而是落到两个「文件型规则集」里：
       /root/.config/clash/ruleset/custom-proxy.yaml    -> RULE-SET,custom-proxy,PROXY
       /root/.config/clash/ruleset/custom-direct.yaml   -> RULE-SET,custom-direct,DIRECT
2. 改完只 PUT /providers/rules/<name> 重载这一个规则集：
   不动主配置、不触发整份 reload、语法错误也影响不到其他规则，零断网风险。
3. 同时把内容回写到挂载目录 /app/config/ruleset/ 作为种子，容器重建后由 entrypoint 投放。
4. 页面 /ui/rules.html 由 mihomo 面板目录提供（同源 :9090），跨端口访问本服务，故需 CORS。

运行：python3 /app/config/ruleui/server.py
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = "/root/.config/clash"
RULES_DIR = os.path.join(HOME, "ruleset")
SEED_DIR = "/app/config/ruleset"
CONF = "/app/config/config.yaml"
PAGE = "/app/config/dashboard/rules.html"
LOG = "/app/config/logs/ruleui.log"

LISTEN_HOST = "0.0.0.0"
LISTEN_PORT = 9097
CLASH_API = "http://127.0.0.1:9090"
PROXY_ADDR = "127.0.0.1:7890"

TARGETS = {"proxy": "custom-proxy", "direct": "custom-direct"}
MAX_RULES = 5000

KNOWN_TYPES = (
    "DOMAIN", "DOMAIN-SUFFIX", "DOMAIN-KEYWORD", "DOMAIN-REGEX",
    "IP-CIDR", "IP-CIDR6", "SRC-IP-CIDR", "GEOIP", "GEOSITE",
    "PROCESS-NAME", "PROCESS-PATH", "DST-PORT", "SRC-PORT",
    "RULE-SET", "IPSET", "MATCH",
)

_lock = threading.Lock()


# ---------------------------------------------------------------- 基础工具

def log(msg):
    line = "[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    sys.stdout.write(line)
    sys.stdout.flush()


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path, text):
    tmp = path + ".tmp"
    # newline='' + 显式 \n：绝不能带 CRLF，否则 awk/shell 侧解析会带上 \r
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def yaml_scalar(v):
    if not v or re.search(r"[:#\[\]{}&*!|>'\"%@`]", v) or v != v.strip():
        return "'" + v.replace("'", "''") + "'"
    return v


def parse_payload(text):
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s == "payload:" or s == "payload: []":
            continue
        if s.startswith("- "):
            s = s[2:].strip()
        elif s.startswith("-"):
            s = s[1:].strip()
        if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
            s = s[1:-1]
        if s:
            out.append(s)
    return out


def dump_payload(target, rules):
    key = TARGETS[target]
    lines = [
        "# 本文件由面板「规则维护」自动生成，请勿手工编辑（会被覆盖）",
        "# 规则集：%s   条目数：%d" % (key, len(rules)),
        "# 页面：http://<网关IP>:9090/ui/rules.html",
        "payload:" if rules else "payload: []",
    ]
    for r in rules:
        lines.append("  - " + yaml_scalar(r))
    return "\n".join(lines) + "\n"


def normalize_rule(raw):
    """把用户随手输入的东西规范成一条 classical 规则"""
    v = (raw or "").strip()
    if not v:
        raise ValueError("规则为空")
    if len(v) > 300:
        raise ValueError("规则过长")

    up = v.upper()
    if "," in v and up.split(",", 1)[0].strip() in KNOWN_TYPES:
        return v

    if up.startswith("KW:"):
        return "DOMAIN-KEYWORD," + v[3:].strip()
    if up.startswith("FULL:"):
        return "DOMAIN," + v[5:].strip().lstrip(".")
    if up.startswith("CIDR:"):
        return "IP-CIDR," + v[5:].strip() + ("" if "no-resolve" in v.lower() else ",no-resolve")

    if re.match(r"^\d{1,3}(\.\d{1,3}){3}(/\d{1,2})?$", v):
        return "IP-CIDR,%s,no-resolve" % (v if "/" in v else v + "/32")

    d = v.lower()
    d = re.sub(r"^[a-z]+://", "", d)
    d = d.split("/")[0].split("?")[0].split(":")[0]
    d = d.lstrip("*").lstrip(".")
    if not re.match(r"^[a-z0-9_.\-]+$", d) or "." not in d:
        raise ValueError("无法识别：%s（可写成 DOMAIN-SUFFIX,xxx.com 这样的完整规则）" % v)
    return "DOMAIN-SUFFIX," + d


# ---------------------------------------------------------------- Clash API

def read_secret():
    try:
        m = re.search(r"^secret:\s*['\"]?([^'\"\r\n]*)['\"]?\s*$", read_text(CONF), re.M)
        return m.group(1).strip() if m else ""
    except OSError:
        return ""


SECRET = read_secret()


def api_call(path, method="GET", timeout=8):
    req = urllib.request.Request(CLASH_API + path, method=method)
    if SECRET:
        req.add_header("Authorization", "Bearer " + SECRET)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, body
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # 连接失败等
        return 0, str(e).encode()


def api_json(path, timeout=8):
    code, body = api_call(path, timeout=timeout)
    if code != 200:
        raise RuntimeError("Clash API %s 返回 %s" % (path, code))
    return json.loads(body.decode("utf-8", "replace"))


def reload_provider(name):
    """只重载一个规则集：PUT /providers/rules/<name>"""
    for _ in range(3):
        code, body = api_call("/providers/rules/%s" % name, method="PUT", timeout=12)
        if code in (200, 204):
            return True
        msg = body.decode("utf-8", "replace")[:200]
        log("reload %s -> %s %s" % (name, code, msg))
        time.sleep(0.4)
    return False


def provider_stats():
    try:
        data = api_json("/providers/rules")
        out = []
        for name, v in (data.get("providers") or {}).items():
            out.append({
                "name": name,
                "type": v.get("vehicleType") or v.get("type") or "",
                "count": int(v.get("ruleCount") or 0),
                "updated": (v.get("updatedAt") or "")[:19],
                "custom": name in TARGETS.values(),
            })
        out.sort(key=lambda x: (not x["custom"], x["name"]))
        return out
    except Exception as e:
        log("provider_stats failed: %s" % e)
        return []


def rules_total():
    try:
        return len(api_json("/rules").get("rules") or [])
    except Exception:
        return 0


def auth_cred():
    try:
        m = re.search(r"^authentication:\s*\n((?:\s*-\s*.+\n)+)", read_text(CONF), re.M)
        if m:
            first = m.group(1).strip().splitlines()[0]
            return first.lstrip("- ").strip()
    except OSError:
        pass
    return ""


def route_test(domain):
    """触发一次真实请求，从 /connections 里看它命中哪条规则、走的哪条链路"""
    dom = (domain or "").strip()
    dom = re.sub(r"^[a-z]+://", "", dom.lower()).split("/")[0]
    if not dom:
        raise ValueError("域名不能为空")

    cred = auth_cred()
    proxy = "http://%s@%s" % (cred, PROXY_ADDR) if cred else "http://" + PROXY_ADDR

    def fire():
        # --limit-rate：让连接多存活一会儿，否则直连域名瞬间结束抓不到
        subprocess.run(
            ["curl", "-s", "-o", "/dev/null", "-m", "10", "--limit-rate", "3k",
             "--proxy", proxy, "https://%s/" % dom],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    threading.Thread(target=fire, daemon=True).start()

    deadline = time.time() + 9
    while time.time() < deadline:
        time.sleep(0.6)
        try:
            conns = api_json("/connections").get("connections") or []
        except Exception:
            continue
        for x in conns:
            meta = x.get("metadata") or {}
            host = str(meta.get("host") or "")
            if host == dom or host.endswith("." + dom):
                return {
                    "domain": host,
                    "rule": x.get("rule") or "",
                    "payload": x.get("rulePayload") or "",
                    "chains": x.get("chains") or [],
                }
    return {"domain": dom, "rule": "", "payload": "", "chains": [],
            "note": "未捕获到连接（域名可能无法解析，或请求已结束）"}


# ---------------------------------------------------------------- 规则文件

def load_rules(target):
    p = os.path.join(RULES_DIR, "custom-%s.yaml" % target)
    if not os.path.exists(p):
        return []
    try:
        return parse_payload(read_text(p))
    except OSError:
        return []


def save_rules(target, rules):
    if len(rules) > MAX_RULES:
        raise ValueError("单侧规则超过 %d 条，请分批维护" % MAX_RULES)
    body = dump_payload(target, rules)
    os.makedirs(RULES_DIR, exist_ok=True)
    write_text(os.path.join(RULES_DIR, "custom-%s.yaml" % target), body)
    try:
        os.makedirs(SEED_DIR, exist_ok=True)
        write_text(os.path.join(SEED_DIR, "custom-%s.yaml" % target), body)
    except OSError as e:
        log("种子回写失败 %s" % e)
    return reload_provider(TARGETS[target])


def state():
    stats = provider_stats()
    by_name = {s["name"]: s for s in stats}
    items = {t: load_rules(t) for t in TARGETS}
    return {
        "items": items,
        "counts": {t: len(v) for t, v in items.items()},
        "providers": stats,
        "loaded": {t: (by_name.get(TARGETS[t]) or {}).get("count", -1) for t in TARGETS},
        "rulesTotal": rules_total(),
        "host": LISTEN_HOST,
    }


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "ruleui/1.0"

    def log_message(self, fmt, *args):
        log("%s %s" % (self.address_string(), fmt % args))

    # -- 输出
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def send_body(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json_out(self, obj, code=200):
        self.send_body(code, json.dumps(obj, ensure_ascii=False))

    def json_err(self, msg, code=400):
        self.json_out({"ok": False, "error": str(msg)}, code)

    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 1 << 20:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            return {}

    # -- 路由
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        query = self.path.split("?", 1)[1] if "?" in self.path else ""

        if path in ("/", "/rules", "/index.html"):
            return self.page()
        if path == "/favicon.ico":
            return self.send_body(204, b"", "image/x-icon")
        if path == "/api/state":
            try:
                return self.json_out({"ok": True, **state()})
            except Exception as e:
                return self.json_err(e, 500)
        if path == "/api/why":
            dom = ""
            for kv in query.split("&"):
                if kv.startswith("domain="):
                    from urllib.parse import unquote_plus
                    dom = unquote_plus(kv[7:])
            try:
                return self.json_out({"ok": True, **route_test(dom)})
            except Exception as e:
                return self.json_err(e)
        if path == "/health":
            return self.json_out({"ok": True, "ts": int(time.time())})
        return self.json_err("not found: " + path, 404)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        data = self.body_json()

        try:
            if path == "/api/add":
                return self.handle_add(data)
            if path == "/api/remove":
                return self.handle_remove(data)
            if path == "/api/replace":
                return self.handle_replace(data)
            if path == "/api/reload":
                ok = all(reload_provider(n) for n in TARGETS.values())
                return self.json_out({"ok": ok, **state()})
            if path == "/api/test":
                return self.json_out({"ok": True, **route_test(data.get("domain") or "")})
        except Exception as e:
            log("POST %s 失败: %s" % (path, e))
            return self.json_err(e)
        return self.json_err("not found: " + path, 404)

    # -- 页面
    def page(self):
        try:
            return self.send_body(200, read_text(PAGE), "text/html; charset=utf-8")
        except OSError:
            return self.send_body(500, "<h1>rules.html 缺失</h1><p>请把页面放到 /app/config/dashboard/rules.html</p>",
                                  "text/html; charset=utf-8")

    # -- 业务
    def _target(self, data):
        t = (data.get("target") or "").strip().lower()
        if t not in TARGETS:
            raise ValueError("target 必须是 proxy 或 direct")
        return t

    def handle_add(self, data):
        target = self._target(data)
        raw = data.get("rule") or data.get("domain") or ""
        rule = normalize_rule(raw)
        with _lock:
            rules = load_rules(target)
            if rule in rules:
                return self.json_out({"ok": True, "rule": rule, "dup": True, **state()})
            rules.append(rule)
            ok = save_rules(target, rules)
        return self.json_out({"ok": ok, "rule": rule, **state()})

    def handle_remove(self, data):
        target = self._target(data)
        rule = (data.get("rule") or "").strip()
        with _lock:
            rules = load_rules(target)
            if rule not in rules:
                return self.json_err("规则不存在")
            rules.remove(rule)
            ok = save_rules(target, rules)
        return self.json_out({"ok": ok, "rule": rule, **state()})

    def handle_replace(self, data):
        """整段替换（批量编辑用）：rules 为数组或换行文本"""
        target = self._target(data)
        raw = data.get("rules")
        if isinstance(raw, str):
            raw = raw.splitlines()
        if not isinstance(raw, list):
            raise ValueError("rules 必须是数组或换行文本")
        seen, rules = set(), []
        for item in raw:
            v = (item or "").strip()
            if not v or v.startswith("#"):
                continue
            n = normalize_rule(v)
            if n in seen:
                continue
            seen.add(n)
            rules.append(n)
        with _lock:
            ok = save_rules(target, rules)
        return self.json_out({"ok": ok, "rules": rules, **state()})


def main():
    os.makedirs(SEED_DIR, exist_ok=True)
    os.makedirs(RULES_DIR, exist_ok=True)
    for t in TARGETS:
        if not os.path.exists(os.path.join(RULES_DIR, "custom-%s.yaml" % t)):
            write_text(os.path.join(RULES_DIR, "custom-%s.yaml" % t), dump_payload(t, []))
    srv = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler)
    srv.daemon_threads = True
    log("ruleui 启动 http://%s:%d  page=%s  secret=%s" % (LISTEN_HOST, LISTEN_PORT, PAGE, "set" if SECRET else "none"))
    srv.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
