# Báo Cáo Cá Nhân — Lab 12
> **Student Name:** Trần Thanh Nguyên  
> **Student ID:** 2A202600311
> **Date:** 17/4/2026

---
## Phần 1: Localhost vs Production

### Exercise 1.1 — Xác định 5+ anti-pattern trong code cơ bản

Nguồn xem xét: `01-localhost-vs-production/develop/app.py`

**1. Hardcode secret trong source code**
- `OPENAI_API_KEY = "sk-hardcoded-..."` và `DATABASE_URL = "postgresql://admin:password123@..."`
- Rủi ro: lộ qua Git history, screenshot, log; khó rotate; vi phạm nguyên tắc 12-factor "config trong env".

**2. Log secret ra stdout (nghiêm trọng)**
- `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")`
- Rủi ro: secret xuất hiện trong hệ thống log tập trung (cloud log aggregation), tương đương bị lộ.

**3. Dùng `print` thay vì logging có cấu trúc**
- Không có log level, không có context, không thể filter.
- Rủi ro: khó debug và monitor trong production.

**4. Không có health check endpoint**
- Thiếu `/health` (liveness) và `/ready` (readiness).
- Rủi ro: platform không phát hiện được container không healthy, không thể rollout an toàn.

**5. Bind host sai**
- `host="localhost"` chỉ bind loopback interface.
- Rủi ro: container/cloud không thể reach service từ bên ngoài; phải dùng `0.0.0.0`.

**6. Hardcode port**
- `port=8000` thay vì đọc `PORT` từ environment.
- Rủi ro: Railway/Render/Cloud Run inject `PORT` động; hardcode gây lỗi khi deploy.

**7. Bật `reload=True` trong production**
- Tạo thêm process và overhead không cần thiết.

**8. Validation request yếu**
- `ask_agent(question: str)` mặc định FastAPI đọc là query param, không phải JSON body.
- Không validate payload rỗng hay sai định dạng.

**9. Config không được sử dụng**
- `DEBUG = True`, `MAX_TOKENS = 500` khai báo nhưng không ảnh hưởng đến runtime.
- Rủi ro: tạo cảm giác đã cấu hình nhưng thực tế không có tác dụng.

**10. Không có graceful shutdown**
- Không xử lý SIGTERM hay lifecycle hook.
- Rủi ro: request đang xử lý bị cắt ngang khi deploy/scale-down.

---

### Exercise 1.2 — Chạy thành công phiên bản cơ bản

Lệnh chạy:

```bash
cd 01-localhost-vs-production/develop
python app.py
```

Kiểm tra:

```bash
curl -X POST "http://localhost:8000/ask?question=Hello"
```

Kết quả mong đợi: HTTP 200, JSON `{"answer": "..."}`.

---

### Exercise 1.3 — Bảng so sánh develop vs production

Nguồn so sánh: `develop/app.py`, `production/app.py`, `production/config.py`

| Tính năng | Develop | Production | Tại sao quan trọng |
|---|---|---|---|
| Secrets/config | Hardcode trong code | Env-based qua `Settings` | Rotate an toàn, deploy theo môi trường không cần đổi code (12-factor) |
| Logging | `print` + log secret | Structured JSON, không log secret | Log cloud dùng chung; structured log tìm kiếm được (Loki/Datadog) |
| Request parsing | Query param | JSON body + validation | Hợp đồng API rõ ràng; reject payload sai với status code đúng |
| Health check | Không có | `/health` liveness + uptime | Platform cần probe để restart container unhealthy và verify deploy |
| Readiness | Không có | `/ready` với readiness flag | Tránh route traffic trước khi startup xong; giảm request lỗi khi rollout |
| Metrics | Không có | `/metrics` telemetry cơ bản | Hỗ trợ monitoring/alerting; theo dõi hiệu năng và ổn định |
| Host/Port | `localhost:8000` cố định | `0.0.0.0` + `PORT` env | Bắt buộc với container và PaaS |
| Shutdown | Không có lifecycle | Lifespan + SIGTERM hook | Giảm 5xx khi redeploy/scale-down |
| CORS | Không cấu hình | CORS middleware có thể cấu hình | Cần khi frontend gọi API từ browser |
| Fail-fast validation | Không có | Validate config lúc khởi động | Tốt hơn là crash sớm với lỗi rõ ràng thay vì chạy sai cấu hình |

---

## Phần 2: Docker

### Exercise 2.1 — Đọc Dockerfile cơ bản

Nguồn: `02-docker/develop/Dockerfile`

**Base image là gì?**
`python:3.11` — bản đầy đủ, phù hợp học tập và demo nhưng nặng hơn slim.

**Working directory là gì?**
`WORKDIR /app` — các lệnh tiếp theo (COPY/RUN/CMD) mặc định chạy trong `/app`.

**Tại sao COPY `requirements.txt` trước?**
Để tận dụng Docker layer cache: nếu chỉ thay đổi code mà không đổi dependencies, layer `pip install` được cache lại, giúp build nhanh hơn. Nếu COPY toàn bộ source trước, mọi thay đổi code đều làm mất cache và phải `pip install` lại từ đầu.

**CMD vs ENTRYPOINT khác nhau thế nào?**
- `CMD`: lệnh mặc định khi container start, có thể bị override khi `docker run`.
- `ENTRYPOINT`: định nghĩa executable chính, không bị thay thế hoàn toàn; `CMD` đóng vai trò args mặc định cho `ENTRYPOINT`.
- Thực tế: dùng `ENTRYPOINT` khi muốn container luôn chạy một app cụ thể; dùng `CMD` khi muốn cho phép người dùng override dễ dàng.

---

### Exercise 2.2 — Build và chạy

```bash
docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .
docker run -p 8000:8000 my-agent:develop
curl http://localhost:8000/ask -X POST \
  -H "Content-Type: application/json" \
  -d '{"question": "What is Docker?"}'
```

Kích thước image đo được:
- Disk usage: `1.66 GB`
- Content size: `424 MB`

---

### Exercise 2.3 — Multi-stage build

Nguồn: `02-docker/production/Dockerfile`

**Stage 1 (builder) làm gì?**
Base `python:3.11-slim AS builder`. Cài build tools (`gcc`, `libpq-dev`) để compile dependencies. Chạy `pip install --user -r requirements.txt` vào `/root/.local` để stage 2 copy sang.

**Stage 2 (runtime) làm gì?**
Base `python:3.11-slim AS runtime`. Tạo non-root user `appuser`. Copy site-packages từ builder sang. Copy source cần thiết, thêm `HEALTHCHECK`, chạy `uvicorn --workers 2`.

**Tại sao image nhỏ hơn?**
Runtime stage không còn `gcc`, `libpq-dev`, apt cache. Chỉ copy output cần thiết thay vì mang cả toolchain. Dùng `python:3.11-slim` thay vì bản đầy đủ.

Kích thước sau khi tối ưu:
- Disk usage: `236 MB`
- Content size: `56.6 MB`

Ghi chú sửa lỗi: cần tạo file `02-docker/production/requirements.txt` vì Dockerfile có lệnh `COPY` đến file này.

---

### Exercise 2.4 — Docker Compose stack

Nguồn: `02-docker/production/docker-compose.yml`, `nginx/nginx.conf`

**Các service:**
- `agent`: FastAPI agent (build từ Dockerfile), không expose port trực tiếp ra host
- `redis`: Cache cho session/rate limiting, có volume `redis_data`
- `qdrant`: Vector database, có volume `qdrant_data`
- `nginx`: Reverse proxy, expose port `80:80` ra host

**Luồng giao tiếp:**

```
Client/Internet
      |
      | :80
      v
   [nginx]  →  [agent:8000]  →  [redis:6379]
                     |
                     └──────→  [qdrant:6333]
```

Lệnh chạy và kiểm tra:

```bash
cd 02-docker/production
docker compose up

curl http://localhost/health
curl http://localhost/ask -X POST \
  -H "Content-Type: application/json" \
  -d '{"question": "Explain microservices"}'
```

---

## Phần 3: Cloud Deployment

### Exercise 3.1 — Deploy lên Railway

Thư mục làm việc: `03-cloud-deployment/railway`

**Các file cấu hình:**
- `railway.toml`: chọn build theo Dockerfile (`builder = "DOCKERFILE"`)
- `Dockerfile`: build Python app, chạy `uvicorn --port $PORT`
- `app.py`: đọc `PORT` từ env, có endpoint `/health`

**Các bước deploy:**

```bash
cd 03-cloud-deployment/railway
npm i -g @railway/cli
railway login
railway init
railway variables set PORT=8000
railway variables set AGENT_API_KEY=my-secret-key
railway up
railway domain
```

**Public URL:** `https://lab12-production-bd2c.up.railway.app/`

Kiểm tra:

```bash
curl https://lab12-production-bd2c.up.railway.app/
# {"message":"AI Agent running on Railway!","docs":"/docs","health":"/health"}

curl https://lab12-production-bd2c.up.railway.app/health
# {"status":"ok","uptime_seconds":12.5,"platform":"Railway",...}

curl https://lab12-production-bd2c.up.railway.app/ask -X POST \
  -H "Content-Type: application/json" \
  -d '{"question":"Hello from cloud"}'
# {"question":"Hello from cloud","answer":"...","platform":"Railway"}
```

---

### Exercise 3.2 — So sánh Railway vs Render (tham khảo)

| Tiêu chí | Railway (`railway.toml`) | Render (`render.yaml`) |
|---|---|---|
| Cách khai báo | Tối giản, chủ yếu qua CLI/dashboard | Infrastructure-as-Code đầy đủ (Blueprint) |
| Health check | Cấu hình qua dashboard | Khai báo trực tiếp trong YAML |
| Redis add-on | Thêm qua dashboard | Khai báo luôn trong `render.yaml` |
| Phù hợp với | Deploy nhanh, prototype | Cấu hình phức tạp, nhiều service |

---

## Phần 4: API Security

### Exercise 4.1 — Xác thực API Key

Nguồn: `04-api-gateway/develop/app.py`

**API key được kiểm tra ở đâu?**
Trong hàm `verify_api_key`, hoạt động như một Dependency (`Depends(verify_api_key)`) được inject vào endpoint `/ask`. Nó đọc giá trị từ header `X-API-Key` qua `APIKeyHeader`.

**Điều gì xảy ra nếu sai key?**
- Thiếu API key trong header: `HTTP 401 Unauthorized` — "Missing API key. Include header: X-API-Key: `<your-key>`"
- API key sai: `HTTP 403 Forbidden` — "Invalid API key."

**Làm sao rotate key?**
Chỉ cần thay giá trị environment variable `AGENT_API_KEY` (trong `.env` hoặc cloud dashboard) và restart service. Service đọc key mới qua `os.getenv()`, từ chối client dùng key cũ.

Kết quả kiểm tra:

```bash
# Không có key → 401
curl http://localhost:8000/ask -X POST \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# {"detail": "Missing API key. Include header: X-API-Key: <your-key>"}

# Có key → 200
curl http://localhost:8000/ask -X POST \
  -H "X-API-Key: demo-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# {"question": "Hello", "answer": "MOCK_ANSWER_FOR: Hello"}
```

---

### Exercise 4.2 — Xác thực JWT

Nguồn: `04-api-gateway/production/auth.py`

**JWT Flow:**

1. **Đăng nhập lấy token:** Client POST username/password đến `/token`. Hàm `authenticate_user()` xác minh tài khoản (lưu in-memory trong `DEMO_USERS`) và kiểm tra mật khẩu.
2. **Tạo token:** Khi xác thực thành công, `create_token()` tạo JWT mang payload gồm `sub` (username), `role`, thời điểm ký và thời hạn. Token được ký bằng HMAC SHA-256 (`HS256`) với `SECRET_KEY`.
3. **Gọi API với token:** Client thêm token vào header `Authorization: Bearer <token>` cho các request tiếp theo.
4. **Xác minh token:** Hàm `verify_token()` giải mã, kiểm tra chữ ký và thời hạn. Vì token mang đủ thông tin, không cần truy vấn database — đây là bản chất stateless của JWT.

---

### Exercise 4.3 — Rate limiting

Nguồn: `04-api-gateway/production/rate_limiter.py`

**Thuật toán nào được dùng?**
Sliding Window Counter trên `deque` in-memory.

**Giới hạn bao nhiêu request/phút?**
- User thường: 10 requests / 60 giây
- Admin: 100 requests / 60 giây (qua `rate_limiter_admin`)

**Làm sao bypass limit cho admin?**
Backend giải mã token, nếu `role="admin"` thì dùng policy `rate_limiter_admin` với quota cao hơn thay vì `rate_limiter_user`.

Response khi vượt giới hạn:

```json
{
  "detail": {
    "error": "Rate limit exceeded",
    "limit": 10,
    "window_seconds": 60,
    "retry_after_seconds": 56
  }
}
```
HTTP status: `429 Too Many Requests`, header `Retry-After` chứa thời gian chờ.

---

### Exercise 4.4 — Cost Guard

Nguồn: `04-api-gateway/production/cost_guard.py`

File có 2 lớp kiểm soát chi phí:

**1. Monthly budget (Redis) — đúng spec Exercise 4.4**

Hàm `check_budget(user_id, estimated_cost) -> bool`:
- Tạo key theo tháng: `budget:{user_id}:{YYYY-MM}`
- Đọc `current` từ Redis; nếu `current + estimated_cost > 10.0` thì trả `False`
- Nếu còn budget: `INCRBYFLOAT` để cộng dồn, set `EXPIRE` 32 ngày để tự dọn key

Hàm `get_monthly_usage(user_id)` trả về thống kê used/remaining/used_pct theo tháng.

**2. Daily budget (in-memory) — dùng trong API**

Class `CostGuard` track theo ngày, reset tự động sang ngày mới:
- Per-user daily budget `$1.0/ngày` → vượt raise `HTTP 402`
- Global daily budget `$10.0/ngày` → vượt raise `HTTP 503`

Trong `app.py`, endpoint `/ask` gọi `cost_guard.check_budget()` trước khi gọi LLM và `cost_guard.record_usage()` sau khi có response.

---

## Phần 5: Scaling & Reliability

### Exercise 5.1 — Health checks

Nguồn: `05-scaling-reliability/develop/app.py`

**Liveness probe (`/health`):** Giúp container orchestrator (Docker/K8s/Railway) đánh giá tiến trình có bị treo không. Trả về status `"ok"` kèm uptime và memory footprint. Nếu không phản hồi hoặc trả 5xx, platform tự động restart container.

**Readiness probe (`/ready`):** Giúp load balancer quyết định có route traffic vào instance này không. Trả `HTTP 200` khi mọi thứ sẵn sàng. Trả `503 Service Unavailable` khi đang startup, đang shutdown, hoặc dependency (Redis/Database) mất kết nối.

---

### Exercise 5.2 — Graceful shutdown

Nguồn: `05-scaling-reliability/develop/app.py`

Khi nhận `SIGTERM` từ Docker/orchestrator, hệ thống đặt `_is_ready = False` để chặn request mới. Sau đó vào vòng lặp `while _in_flight_requests > 0` chờ các request đang xử lý hoàn thành (tối đa 30 giây) trước khi tắt process. Giúp giảm thiểu lỗi 5xx trong quá trình rolling update.

---

### Exercise 5.3 — Stateless design

Nguồn: `05-scaling-reliability/production/app.py`

**Tại sao anti-pattern in-memory thất bại khi scale?**
Khi scale ngang ra 3 instance, Request 1 của user vào Agent A thì Agent A lưu session. Request 2 vào Agent B (do load balancer điều phối) thì Agent B không có session đó — trả lời mất context.

**Giải pháp stateless:**
Toàn bộ conversation history lưu vào Redis với key `f"session:{session_id}"`. Mọi instance đều đọc cùng một data store, không nắm giữ trạng thái cục bộ. Instance nào nhận request cũng xử lý đúng.

---

### Exercise 5.4 — Load balancing

Nguồn: `05-scaling-reliability/advanced/docker-compose.yml`, `nginx.conf`

Service `agent` được deploy với `replicas: 3`, không expose port trực tiếp ra host. Service `nginx` (Alpine) làm load balancer nội bộ trong network `agent_net`, nhận request từ port 8080 và forward round-robin đến các container agent ẩn phía trong.

`nginx.conf` dùng Docker internal DNS (`resolver 127.0.0.11`) để tự resolve hostname `agent` thành các container IP — round-robin tự động mà không cần hardcode. `proxy_next_upstream` đảm bảo failover khi 1 instance chết, 2 instance còn lại tiếp tục phục vụ.

Lợi ích: tăng CCU đồng thời, High Availability — lỗi 1 agent còn 2 agent khác cover.

---

### Exercise 5.5 — Test stateless

Nguồn: `test_stateless.py`

Script thực hiện 3 giai đoạn:

1. **Phase 1:** Gửi 3 request đầu, quan sát `served_by` nhảy giữa các instance khác nhau — xác nhận round-robin hoạt động.
2. **Phase 2:** Kill 1 container agent ngẫu nhiên qua `docker kill`, chờ nginx phát hiện instance down.
3. **Phase 3:** Gửi tiếp 2 request sau khi kill — conversation history vẫn đầy đủ vì state lưu trong Redis, không phụ thuộc vào instance cụ thể nào.

Script có assertion kiểm tra số lượng message trong history đúng với expected, dùng được trong CI pipeline (`sys.exit(1)` nếu fail).