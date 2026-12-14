"""Bài 4 · Câu 4 (tuỳ chọn): thí nghiệm thứ tự prefix trên llama.cpp.

So sánh hai layout prompt giống `caching.build_prompt`:
  - stable_first=True : system + policy + tools ổn định đứng trước, order ID ở sau
  - stable_first=False: order ID lên đầu, phần ổn định đứng sau

Đo trên llama-server (prefix/KV cache bật qua "cache_prompt": true):
  - số token được tái dùng từ KV cache (timings.cache_n) và số token phải prefill (timings.prompt_n)
  - hit = toàn bộ phần prefix trước cache breakpoint được tái dùng
  - TTFT đo phía client (thời gian tới token stream đầu tiên) và prompt_ms phía server

Chạy server trước (ví dụ, GPU qua Vulkan):
    llama-server -m qwen2.5-0.5b-instruct-q4_k_m.gguf -c 16384 -ngl 99 -np 1 --port 8080
Rồi:
    python ex04_prompt_caching/llama_prefix_experiment.py --url http://127.0.0.1:8080
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request

ORDERS = ["A1", "B2", "C3", "A1", "B2", "D4", "E5", "F6", "G7", "H8"]  # giống caching.py
TARGET_TOKENS = {"system": 3_000, "policy": 4_000, "tools": 1_000}  # giống SEGMENT_TOKENS


def post(url: str, payload: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8"))


def count_tokens(base: str, text: str) -> int:
    return len(post(f"{base}/tokenize", {"content": text})["tokens"])


def filler(base: str, kind: str, target: int) -> str:
    """Sinh đoạn văn bản ổn định (deterministic) có khoảng `target` token."""
    templates = {
        "system": "Quy tắc hệ thống {i}: Bạn là agent CSKH của cửa hàng, trả lời lịch sự, ngắn gọn, "
                  "không bịa thông tin, luôn xác minh mã đơn trước khi thao tác.\n",
        "policy": "Điều khoản {i}: Khách được đổi trả trong 7 ngày nếu sản phẩm lỗi do nhà sản xuất; "
                  "phí vận chuyển nội thành 20.000đ, ngoại thành 35.000đ.\n",
        "tools": "Tool {i}: lookup_order(order_id) trả về trạng thái đơn; refund(order_id, amount) "
                 "tạo yêu cầu hoàn tiền.\n",
    }
    tpl = templates[kind]
    per_line = count_tokens(base, tpl.format(i=1000))
    lines = [tpl.format(i=1000 + i) for i in range(max(1, target // per_line))]
    return "".join(lines)


def build_prompt(segments: dict, order_id: str, stable_first: bool) -> tuple[str, str]:
    """Trả về (prompt, prefix trước cache breakpoint)."""
    order = f"Mã đơn: {order_id}\n"
    question = "Câu hỏi của khách: Đơn hàng của tôi đang ở đâu và bao giờ được giao?\nTrả lời:"
    stable = segments["system"] + segments["policy"] + segments["tools"]
    if stable_first:
        prefix = stable
        return prefix + order + question, prefix
    prefix = order + stable
    return prefix + question, prefix


def run_one(base: str, prompt: str) -> dict:
    """Gửi /completion dạng stream, đo TTFT phía client, lấy timings ở chunk cuối."""
    payload = {"prompt": prompt, "n_predict": 8, "temperature": 0, "cache_prompt": True, "stream": True}
    req = urllib.request.Request(f"{base}/completion", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    ttft = None
    final = {}
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            chunk = json.loads(line[5:])
            if ttft is None and chunk.get("content"):
                ttft = (time.perf_counter() - t0) * 1000
            if chunk.get("stop"):
                final = chunk
    timings = final.get("timings", {})
    return {
        "ttft_ms": ttft if ttft is not None else (time.perf_counter() - t0) * 1000,
        "prompt_ms": timings.get("prompt_ms"),
        "prefill_tokens": timings.get("prompt_n"),
        "cached_tokens": timings.get("cache_n", final.get("tokens_cached")),
    }


def evict(base: str) -> None:
    """Đẩy KV cache cũ ra bằng một prompt không liên quan, để mỗi layout bắt đầu lạnh."""
    post(f"{base}/completion", {"prompt": "Xin chào " * 50, "n_predict": 1, "cache_prompt": False})


def run_layout(base: str, segments: dict, stable_first: bool) -> dict:
    evict(base)
    rows = []
    for oid in ORDERS:
        prompt, prefix = build_prompt(segments, oid, stable_first)
        total = count_tokens(base, prompt)
        prefix_tok = count_tokens(base, prefix)
        r = run_one(base, prompt)
        cached = r["cached_tokens"] if r["cached_tokens"] is not None else total - (r["prefill_tokens"] or total)
        r.update(order_id=oid, prompt_tokens=total, prefix_tokens=prefix_tok, cached_tokens=cached,
                 hit=cached >= prefix_tok)
        rows.append(r)
    hits = sum(r["hit"] for r in rows)
    warm = rows[1:]  # bỏ request đầu tiên (luôn lạnh) khi so TTFT
    return {
        "layout": "prefix ổn định trước" if stable_first else "order ID lên đầu",
        "hits": hits,
        "misses": len(rows) - hits,
        "hit_rate": hits / len(rows),
        "token_reuse": sum(r["cached_tokens"] for r in rows) / sum(r["prompt_tokens"] for r in rows),
        "ttft_ms_median": statistics.median(r["ttft_ms"] for r in warm),
        "ttft_ms_mean": statistics.mean(r["ttft_ms"] for r in warm),
        "rows": rows,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--out", default="ex04_prompt_caching/llama_results.json")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    props = json.loads(urllib.request.urlopen(f"{base}/props").read())
    model = props.get("model_path", "?")
    segments = {k: filler(base, k, v) for k, v in TARGET_TOKENS.items()}

    run_one(base, "Khởi động GPU.")  # warm-up, không tính
    results = [run_layout(base, segments, True), run_layout(base, segments, False)]

    print(f"Model: {model}")
    print(f"{'layout':<22} | hit/miss | hit rate | token reuse | TTFT median | TTFT mean")
    for res in results:
        print(f"{res['layout']:<22} | {res['hits']:>2}/{res['misses']:<5} | {res['hit_rate']:>8.0%} | "
              f"{res['token_reuse']:>11.1%} | {res['ttft_ms_median']:>8.0f} ms | {res['ttft_ms_mean']:>6.0f} ms")
    print("\nChi tiết:")
    for res in results:
        print(f"[{res['layout']}]")
        for r in res["rows"]:
            print(f"  {r['order_id']}: prompt {r['prompt_tokens']} tok, cached {r['cached_tokens']}, "
                  f"prefill {r['prefill_tokens']}, TTFT {r['ttft_ms']:.0f} ms, {'HIT' if r['hit'] else 'miss'}")
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"model": model, "results": results}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
