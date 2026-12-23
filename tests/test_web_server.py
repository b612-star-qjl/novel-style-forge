"""Automated HTTP integration tests for the StyleForge Studio local Web UI server."""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from styleforge.web_server import create_server


def _req(base_url: str, path: str, payload: dict | None = None) -> tuple[int, dict | str]:
    url = base_url + path
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    else:
        req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=5) as resp:
        raw = resp.read().decode("utf-8")
        ctype = resp.headers.get("Content-Type", "")
        if "application/json" in ctype:
            return resp.status, json.loads(raw)
        return resp.status, raw


def test_web_studio_end_to_end_api(tmp_path: Path) -> None:
    ws = tmp_path / "demo_studio_ws"
    server = create_server(ws, host="127.0.0.1", port=0, demo=True)
    port = server.server_address[1]
    base_url = f"http://127.0.0.1:{port}"

    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        # 1. Static HTML/CSS/JS served cleanly
        st, html = _req(base_url, "/")
        assert st == 200 and "StyleForge Studio" in html
        st_css, css = _req(base_url, "/styles.css")
        assert st_css == 200 and "--accent" in css
        st_js, js = _req(base_url, "/app.js")
        assert st_js == 200 and "handleManuscriptSelection" in js

        # 2. Bootstrap returns demo story, 3-tier outline, Wiki DB, pending updates, chapters
        st_b, boot = _req(base_url, "/api/bootstrap")
        assert st_b == 200
        assert boot["status"]["title"] == "霜穹暗账"
        assert len(boot["wiki_db"]["characters"]) == 3
        assert len(boot["pending_updates"]) == 2
        assert len(boot["outline_tree"]["chapter_plans"][0]["scenes"]) == 3

        # 3. Chapter 1 & Chapter 2 branch picker
        st_c1, ch1 = _req(base_url, "/api/chapters/1")
        assert st_c1 == 200 and "陈默" in ch1["text"]
        assert "陈默" in ch1["recalled"]["matched_characters"]

        st_c2, ch2 = _req(base_url, "/api/chapters/2")
        assert st_c2 == 200 and len(ch2["branch_set"]["branches"]) == 3
        assert ch2["branch_set"]["selected_option"] == ""

        # Pick branch B on Chapter 2
        st_pick, picked = _req(
            base_url,
            "/api/branches/pick",
            {"chapter_num": 2, "choice": "B", "custom_adjustment": "加一句对父亲旧账的暗提"},
        )
        assert st_pick == 200 and picked["branch_set"]["selected_option"] == "B"

        # 4. Selection shortcut & Scene expand
        st_sc, sc_res = _req(
            base_url,
            "/api/edit/shortcut",
            {"action": "de-ai", "text": "他嘴角微微上扬，空气仿佛凝固了。"},
        )
        assert st_sc == 200 and "嘴角微微上扬" in sc_res["prompt"]

        st_se, se_res = _req(
            base_url,
            "/api/edit/scene-expand",
            {"chapter_num": 1, "scene_id": "S2", "visual": 5, "dialogue": 4, "action": 3},
        )
        assert st_se == 200 and "画面感 `5/5`" in se_res["prompt"]

        # 5. Live preflight check catches injury conflict + depleted item + compliance + AI cliché
        buggy = "陈默右手拔剑，同时激发应急热能信号弹。他嘴角微微上扬，空气仿佛凝固了。"
        st_ck, ck = _req(base_url, "/api/check", {"text": buggy, "platform": "fanqie"})
        assert st_ck == 200
        cats = {c["category"] for c in ck["consistency"]}
        assert "injury_conflict" in cats
        assert "item_depleted" in cats
        assert len(ck["style_eval"]["ai_cliches"]) >= 2

        # 6. Pending state confirmation queue + Publish export
        st_cf, cf = _req(base_url, "/api/wiki/confirm", {})
        assert st_cf == 200 and len(cf["applied"]) == 2 and cf["pending_updates"] == []

        st_pb, pb = _req(base_url, "/api/toolbox/publish", {"text": "# 第一章\n\n**陈默**推门。"})
        assert st_pb == 200 and pb["formatted_text"].startswith("\u3000\u3000第一章")
    finally:
        server.shutdown()
        server.server_close()
