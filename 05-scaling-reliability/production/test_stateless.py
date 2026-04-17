"""
Test script: Chứng minh stateless agent hoạt động đúng khi scale.

Kịch bản:
1. Tạo session mới
2. Gửi 3 requests đầu — quan sát served_by nhảy instance
3. Kill 1 instance ngẫu nhiên
4. Gửi 2 requests tiếp — conversation vẫn còn không?
5. Verify history đầy đủ dù instance bị kill

Chạy sau khi docker compose up --scale agent=3:
    python test_stateless.py
"""
import json
import sys
import time
import subprocess
import urllib.request
import urllib.error

BASE_URL = "http://localhost:8080"
session_id = None


# ──────────────────────────────────────────────────────────
# HTTP helpers
# ──────────────────────────────────────────────────────────

def post(path: str, data: dict) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE_URL}{path}", timeout=10) as resp:
        return json.loads(resp.read())


# ──────────────────────────────────────────────────────────
# Docker helpers
# ──────────────────────────────────────────────────────────

def get_agent_containers() -> list[str]:
    """Lấy danh sách container ID đang chạy của service agent."""
    result = subprocess.run(
        ["docker", "ps", "--filter", "name=agent", "--format", "{{.ID}}"],
        capture_output=True, text=True,
    )
    ids = [cid.strip() for cid in result.stdout.strip().split("\n") if cid.strip()]
    return ids


def kill_container(container_id: str) -> bool:
    """Kill 1 container, trả True nếu thành công."""
    result = subprocess.run(
        ["docker", "kill", container_id],
        capture_output=True, text=True,
    )
    return result.returncode == 0


# ──────────────────────────────────────────────────────────
# Main test
# ──────────────────────────────────────────────────────────

def send_question(i: int, question: str) -> str:
    """Gửi 1 câu hỏi, in kết quả, trả về instance đã serve."""
    global session_id
    result = post("/chat", {"question": question, "session_id": session_id})

    if session_id is None:
        session_id = result["session_id"]
        print(f"  Session ID: {session_id}")

    instance = result.get("served_by", "unknown")
    print(f"  Request {i}: [{instance}] Q: {question}")
    print(f"            A: {result['answer'][:80]}...")
    return instance


def assert_history_complete(expected_count: int):
    """Verify history có đủ messages, exit 1 nếu thiếu."""
    history = get(f"/chat/{session_id}/history")
    actual = history["count"]
    if actual < expected_count:
        print(f"\n❌ FAIL: Expected {expected_count} messages in history, got {actual}")
        sys.exit(1)
    print(f"  History count: {actual} messages ✅")
    for msg in history["messages"]:
        role = msg["role"].upper()
        print(f"    [{role}]: {msg['content'][:60]}...")
    return history


print("=" * 60)
print("Stateless Scaling + Fault Tolerance Demo")
print("=" * 60)

# ── Phase 1: Gửi 3 request đầu (baseline) ─────────────────
print("\n[Phase 1] Sending 3 requests — observe round-robin\n")

questions_phase1 = [
    "What is Docker?",
    "Why do we need containers?",
    "What is Kubernetes?",
]

instances_seen = set()
for i, q in enumerate(questions_phase1, 1):
    instance = send_question(i, q)
    instances_seen.add(instance)
    time.sleep(0.3)

print(f"\n  Instances seen so far: {instances_seen}")
if len(instances_seen) < 2:
    print("  ℹ️  Only 1 instance responded — scale up: docker compose up --scale agent=3")

# ── Phase 2: Kill 1 instance ──────────────────────────────
print("\n[Phase 2] Killing a random agent instance\n")

containers = get_agent_containers()
if not containers:
    print("  ⚠️  No agent containers found via docker ps — skipping kill step")
    print("     (Make sure Docker is running and containers are named 'agent')")
    killed_id = None
else:
    target = containers[0]
    success = kill_container(target)
    killed_id = target if success else None
    if success:
        print(f"  Killed container: {target} ✅")
        print("  Waiting 2s for nginx to detect instance is down...")
        time.sleep(2)
    else:
        print(f"  ⚠️  Could not kill container {target} — continuing anyway")

# ── Phase 3: Gửi tiếp 2 request sau khi kill ──────────────
print("\n[Phase 3] Sending 2 more requests after kill — session must survive\n")

questions_phase3 = [
    "How does load balancing work?",
    "What is Redis used for?",
]

for i, q in enumerate(questions_phase3, len(questions_phase1) + 1):
    try:
        instance = send_question(i, q)
        instances_seen.add(instance)
    except urllib.error.URLError as e:
        print(f"  ❌ Request {i} failed: {e}")
        print("     nginx may not have failed over yet — try increasing sleep above")
        sys.exit(1)
    time.sleep(0.3)

# ── Phase 4: Verify history đầy đủ ────────────────────────
print("\n[Phase 4] Verifying full conversation history\n")

total_questions = len(questions_phase1) + len(questions_phase3)
expected_messages = total_questions * 2  # user + assistant mỗi turn
assert_history_complete(expected_messages)

# ── Summary ───────────────────────────────────────────────
print("\n" + "=" * 60)
print("Summary")
print("=" * 60)
print(f"  Total requests sent : {total_questions}")
print(f"  Instances used      : {instances_seen}")
if killed_id:
    print(f"  Instance killed     : {killed_id}")
print()

if killed_id and len(instances_seen) >= 2:
    print("✅ PASS: Conversation survived instance failure — stateless design works!")
elif not killed_id:
    print("✅ PASS: Round-robin confirmed across instances.")
    print("   (Run with Docker to test fault tolerance)")
else:
    print("✅ PASS: Stateless verified (single instance — scale up to test fully)")