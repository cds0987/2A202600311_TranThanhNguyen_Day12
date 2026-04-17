> **Student Name:** Trần Thanh Nguyên  
> **Student ID:** 2A202600311
> **Date:** 17/4/2026

---


# Thông tin triển khai (Deployment)

## Public URL
https://lab12-production-bd2c.up.railway.app/

## Nền tảng
Railway

## Lệnh kiểm thử

### Kiểm tra Health
```bash
curl https://lab12-production-bd2c.up.railway.app/health
# Kết quả mong đợi: {"status":"ok"}
```

### Kiểm thử API (chat)
> Lưu ý: Endpoint này trả dữ liệu dạng stream (SSE). Dùng `-N` để tắt buffer của curl.

```bash
curl -N -X POST https://lab12-production-bd2c.up.railway.app/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"test123","message":"hi"}'
```

### Kiểm thử API (có xác thực)
```bash
curl -N -X POST https://lab12-production-bd2c.up.railway.app/chat \
  -H "X-API-Key: YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"session_id":"test123","message":"hi"}'
```

## Biến môi trường đã cấu hình
- PORT
- REDIS_URL
- AGENT_API_KEY
- LOG_LEVEL

## Ảnh chụp màn hình (Screenshots)
- [Bảng điều khiển triển khai](screenshots/dashboard.png)
- [Dịch vụ đang chạy](screenshots/running.png)
- [Kết quả kiểm thử](screenshots/test.png)


---

## Tự kiểm tra (Self-Test)
```bash
# 1. Health check
curl https://lab12-production-bd2c.up.railway.app/health
StatusCode        : 200
StatusDescription :
Content           : {"status":"ok"}
RawContent        : HTTP/1.1 200
                    Connection: keep-alive
                    x-railway-cdn-edge: fastly/cache-sin-wsss1830086-SIN
                    x-railway-edge: railway/asia-southeast1-eqsg3a
                    x-railway-request-id: 5vUFZgq-TtyKqLU5ipRofQ
                    x-cache: MISS...
Forms             : {}
Headers           : {[Connection, keep-alive], [x-railway-cdn-edge, fastly/cache-sin-wsss1830086-SIN], [x-railway-edge, railway/asia-southeast1-eqsg3a],
                    [x-railway-request-id, 5vUFZgq-TtyKqLU5ipRofQ]...}
# 2. Endpoint chat (sẽ chạy nếu không bắt buộc xác thực)
curl -N -H "Content-Type: application/json" https://lab12-production-bd2c.up.railway.app/chat \
  -X POST -d '{"session_id":"test","message":"Hi"}'
data: {"text": "Hello"}

data: {"text": "!"}

data: {"text": " How"}

data: {"text": " can"}

data: {"text": " I"}

data: {"text": " assist"}

data: {"text": " you"}

data: {"text": " today"}

data: {"text": "?"}

data: {"text": " If"}

data: {"text": " you"}

data: {"text": " have"}

data: {"text": " any"}

data: {"text": " health"}

data: {"text": "-related"}

data: {"text": " questions"}

data: {"text": " or"}

data: {"text": " concerns"}

data: {"text": ","}

data: {"text": " feel"}

data: {"text": " free"}

data: {"text": " to"}

data: {"text": " ask"}

data: {"text": "."}

data: [DONE]

