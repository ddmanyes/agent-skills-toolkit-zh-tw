#!/usr/bin/env python3
"""
CLI & Python helper for Google Gemini Decisions API (v1beta/decisions, default: gemini-decision-2).
Pure Python 3.10+ stdlib (zero third-party dependencies).
Designed as the public multimodal / long-context counterpart to local-dual-model (Clef).
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

API_URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
DEFAULT_MODEL = "gemini-decision-2"
DEFAULT_SCORE_CRITERIA = ["極差", "不良", "尚可", "良好", "極佳"]
DEFAULT_TIMEOUT = 60.0
MAX_INLINE_BYTES = 14 * 1024 * 1024  # 14 MB safe cap before base64 expansion


def get_api_key() -> str:
    """Retrieve Gemini API key from environment without ever embedding plaintext keys."""
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    raise RuntimeError(
        "無法取得 Gemini API Key！請設定環境變數 GEMINI_API_KEY（或 GOOGLE_API_KEY）。"
    )


def _infer_content_type(mime_type: str) -> str:
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("audio/"):
        return "audio"
    if mime_type.startswith("video/"):
        return "video"
    return "document"


def build_file_input(file_path: str | Path, mime_type: str | None = None) -> dict[str, Any]:
    """Encode a local file (PDF/image/audio/video) as an inline Decisions API input item."""
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"找不到檔案：{path}")
    size = path.stat().st_size
    if size > MAX_INLINE_BYTES:
        raise ValueError(
            f"檔案過大（{size / (1024 * 1024):.1f} MB > 14 MB），請先透過 Files API 上傳並改用 --uri。"
        )
    guessed_mime, _ = mimetypes.guess_type(str(path))
    mime = mime_type or guessed_mime or "application/octet-stream"
    content_type = _infer_content_type(mime)
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return {
        "type": content_type,
        "data": encoded,
        "mime_type": mime,
    }


def build_inputs(
    context: str = "",
    file_paths: list[str] | None = None,
    uri: str | None = None,
    uri_type: str = "video",
    uri_mime: str | None = None,
) -> list[dict[str, Any]]:
    """Construct the shared multimodal input array."""
    items: list[dict[str, Any]] = []
    if context:
        items.append({"type": "text", "text": context})
    for fp in file_paths or []:
        items.append(build_file_input(fp))
    if uri:
        item: dict[str, Any] = {"type": uri_type, "uri": uri}
        if uri_mime:
            item["mime_type"] = uri_mime
        items.append(item)
    if not items:
        raise ValueError("必須至少提供 --context、--context-file、--file 或 --uri 之一作為輸入。")
    return items


def build_payload(
    inputs: list[dict[str, Any]],
    questions: dict[str, dict[str, Any]],
    model: str = DEFAULT_MODEL,
) -> dict[str, Any]:
    if not questions:
        raise ValueError("questions 不可為空。")
    if len(questions) > 1000:
        raise ValueError("單次請求最多支援 1,000 個問題。")
    return {
        "model": model,
        "input": inputs,
        "questions": questions,
    }


def parse_options(raw_options: list[str]) -> dict[str, str]:
    """Parse CLI --options entries: supports either 'key=description' or bare 'label'."""
    criteria: dict[str, str] = {}
    for item in raw_options:
        if "=" in item:
            k, v = item.split("=", 1)
            k, v = k.strip(), v.strip()
            if not k or not v:
                raise ValueError(f"無效選項格式：{item!r}（應為 key=說明）")
            criteria[k] = v
        else:
            label = item.strip()
            if not label:
                continue
            criteria[label] = label
    if len(criteria) < 2:
        raise ValueError("choice 至少需要 2 個選項。")
    return criteria


def annotate_answer(answer: dict[str, Any], threshold: float) -> dict[str, Any]:
    """Enrich a raw Decisions API answer with route decision ('accept'/'fallback') and score label."""
    enriched = dict(answer)
    confidence = float(answer.get("confidence", 0.0))
    enriched["route"] = "accept" if confidence >= threshold else "fallback"

    q_type = answer.get("type")
    if q_type == "noul":
        enriched["decision"] = float(answer.get("noul", 0.0)) >= 0.5
    elif q_type == "score":
        score_val = float(answer.get("score", 0.0))
        legend = answer.get("legend") or {}
        nearest_idx = str(round(score_val))
        if nearest_idx in legend:
            enriched["label"] = legend[nearest_idx]
    return enriched


def call_decisions_api(
    payload: dict[str, Any],
    timeout: float = DEFAULT_TIMEOUT,
    max_retries: int = 3,
    dry_run: bool = False,
) -> dict[str, Any]:
    """POST payload to Gemini Decisions API with exponential backoff on HTTP 429/503."""
    if dry_run:
        redacted = json.loads(json.dumps(payload))
        for item in redacted.get("input", []):
            if "data" in item:
                item["data"] = f"<base64:{len(item['data'])} chars>"
        return {"dry_run": True, "url": API_URL, "payload": redacted}

    api_key = get_api_key()
    encoded_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "x-goog-api-key": api_key,
    }

    last_error: Exception | None = None
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(API_URL, data=encoded_body, headers=headers, method="POST")
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                data = json.loads(resp.read().decode("utf-8"))
                data["_meta"] = {"http_status": resp.status, "latency_ms": latency_ms, "model": payload["model"]}
                return data
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 503) and attempt < max_retries:
                wait_s = min(2.0 ** (attempt + 1), 16.0)
                time.sleep(wait_s)
                last_error = RuntimeError(f"HTTP {exc.code}: {err_body}")
                continue
            raise RuntimeError(f"Gemini Decisions API 錯誤（HTTP {exc.code}）：{err_body}") from exc
        except urllib.error.URLError as exc:
            if attempt < max_retries:
                time.sleep(2.0 ** attempt)
                last_error = exc
                continue
            raise RuntimeError(f"連線失敗：{exc}") from exc

    raise RuntimeError(f"重試耗盡仍失敗：{last_error}")


def decide_noul(
    instructions: str,
    context: str = "",
    *,
    file_paths: list[str] | None = None,
    uri: str | None = None,
    uri_type: str = "video",
    true_description: str | None = None,
    false_description: str | None = None,
    threshold: float = 0.8,
    model: str = DEFAULT_MODEL,
    dry_run: bool = False,
) -> dict[str, Any]:
    q: dict[str, Any] = {"type": "noul", "instructions": instructions}
    criteria: dict[str, str] = {}
    if true_description:
        criteria["true_description"] = true_description
    if false_description:
        criteria["false_description"] = false_description
    if criteria:
        q["criteria"] = criteria

    inputs = build_inputs(context=context, file_paths=file_paths, uri=uri, uri_type=uri_type)
    payload = build_payload(inputs, {"q": q}, model=model)
    raw = call_decisions_api(payload, dry_run=dry_run)
    if dry_run:
        return raw
    ans = annotate_answer(raw["answers"]["q"], threshold=threshold)
    ans["usage"] = raw.get("usage", {})
    ans["latency_ms"] = raw["_meta"]["latency_ms"]
    return ans


def decide_choice(
    instructions: str,
    options: list[str] | dict[str, str],
    context: str = "",
    *,
    file_paths: list[str] | None = None,
    uri: str | None = None,
    uri_type: str = "video",
    threshold: float = 0.7,
    model: str = DEFAULT_MODEL,
    dry_run: bool = False,
) -> dict[str, Any]:
    criteria = options if isinstance(options, dict) else parse_options(options)
    q = {"type": "choice", "instructions": instructions, "criteria": criteria}
    inputs = build_inputs(context=context, file_paths=file_paths, uri=uri, uri_type=uri_type)
    payload = build_payload(inputs, {"q": q}, model=model)
    raw = call_decisions_api(payload, dry_run=dry_run)
    if dry_run:
        return raw
    ans = annotate_answer(raw["answers"]["q"], threshold=threshold)
    ans["usage"] = raw.get("usage", {})
    ans["latency_ms"] = raw["_meta"]["latency_ms"]
    return ans


def decide_score(
    instructions: str,
    criteria: list[str] | None = None,
    context: str = "",
    *,
    file_paths: list[str] | None = None,
    uri: str | None = None,
    uri_type: str = "video",
    threshold: float = 0.7,
    model: str = DEFAULT_MODEL,
    dry_run: bool = False,
) -> dict[str, Any]:
    levels = criteria or DEFAULT_SCORE_CRITERIA
    if len(levels) < 2 or len(levels) > 255:
        raise ValueError("score criteria 需為 2 到 255 個等級描述。")
    q = {"type": "score", "instructions": instructions, "criteria": levels}
    inputs = build_inputs(context=context, file_paths=file_paths, uri=uri, uri_type=uri_type)
    payload = build_payload(inputs, {"q": q}, model=model)
    raw = call_decisions_api(payload, dry_run=dry_run)
    if dry_run:
        return raw
    ans = annotate_answer(raw["answers"]["q"], threshold=threshold)
    ans["usage"] = raw.get("usage", {})
    ans["latency_ms"] = raw["_meta"]["latency_ms"]
    return ans


def decide_batch(
    questions: dict[str, dict[str, Any]],
    context: str = "",
    *,
    file_paths: list[str] | None = None,
    uri: str | None = None,
    uri_type: str = "video",
    threshold: float = 0.7,
    model: str = DEFAULT_MODEL,
    dry_run: bool = False,
) -> dict[str, Any]:
    inputs = build_inputs(context=context, file_paths=file_paths, uri=uri, uri_type=uri_type)
    payload = build_payload(inputs, questions, model=model)
    raw = call_decisions_api(payload, dry_run=dry_run)
    if dry_run:
        return raw
    answers = {
        qid: annotate_answer(ans, threshold=threshold)
        for qid, ans in raw.get("answers", {}).items()
    }
    return {
        "answers": answers,
        "usage": raw.get("usage", {}),
        "latency_ms": raw["_meta"]["latency_ms"],
        "model": raw["_meta"]["model"],
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Gemini Decisions API (gemini-decision-2) CLI — 僅限公開或合成資料使用。"
    )
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--decide-noul", metavar="INSTRUCTIONS", help="是非判定題目")
    mode.add_argument("--decide-choice", metavar="INSTRUCTIONS", help="單選分類題目（需搭配 --options）")
    mode.add_argument("--decide-score", metavar="INSTRUCTIONS", help="有序量表評分題目（可用 --criteria 自訂）")
    mode.add_argument("--batch-schema", metavar="JSON_FILE", help="一次平行跑多題的 questions JSON 檔路徑")

    p.add_argument("--context", default="", help="文字輸入內容")
    p.add_argument("--context-file", help="從本機文字檔讀取 context")
    p.add_argument("--file", action="append", default=[], help="附加公開檔案（PDF/圖/音/影，<=14MB，可重複）")
    p.add_argument("--uri", help="外部公開 URI 或 Files API URI")
    p.add_argument("--uri-type", default="video", choices=["video", "audio", "image", "document"], help="URI 模態類型")

    p.add_argument("--options", nargs="+", help="choice 選項（支援 'key=說明' 或純標籤）")
    p.add_argument("--criteria", nargs="+", help="score 等級描述（由低到高 2-255 個）")
    p.add_argument("--true-desc", help="noul True 條件補充說明")
    p.add_argument("--false-desc", help="noul False 條件補充說明")

    p.add_argument("--threshold", type=float, default=0.75, help="信心門檻，低於此值標記 route=fallback（預設 0.75）")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"模型 ID（預設 {DEFAULT_MODEL}）")
    p.add_argument("--dry-run", action="store_true", help="僅預覽請求 JSON，不實際發送 API")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_arg_parser().parse_args(argv)
    context = args.context
    if args.context_file:
        file_text = Path(args.context_file).expanduser().read_text(encoding="utf-8")
        context = f"{context}\n{file_text}".strip() if context else file_text

    if args.decide_noul:
        result = decide_noul(
            args.decide_noul,
            context=context,
            file_paths=args.file,
            uri=args.uri,
            uri_type=args.uri_type,
            true_description=args.true_desc,
            false_description=args.false_desc,
            threshold=args.threshold,
            model=args.model,
            dry_run=args.dry_run,
        )
    elif args.decide_choice:
        if not args.options:
            raise SystemExit("錯誤：--decide-choice 必須搭配 --options。")
        result = decide_choice(
            args.decide_choice,
            options=args.options,
            context=context,
            file_paths=args.file,
            uri=args.uri,
            uri_type=args.uri_type,
            threshold=args.threshold,
            model=args.model,
            dry_run=args.dry_run,
        )
    elif args.decide_score:
        result = decide_score(
            args.decide_score,
            criteria=args.criteria,
            context=context,
            file_paths=args.file,
            uri=args.uri,
            uri_type=args.uri_type,
            threshold=args.threshold,
            model=args.model,
            dry_run=args.dry_run,
        )
    else:
        schema_path = Path(args.batch_schema).expanduser()
        questions = json.loads(schema_path.read_text(encoding="utf-8"))
        if not isinstance(questions, dict):
            raise SystemExit("錯誤：--batch-schema JSON 頂層必須是 {question_id: question_obj} 物件。")
        result = decide_batch(
            questions,
            context=context,
            file_paths=args.file,
            uri=args.uri,
            uri_type=args.uri_type,
            threshold=args.threshold,
            model=args.model,
            dry_run=args.dry_run,
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
