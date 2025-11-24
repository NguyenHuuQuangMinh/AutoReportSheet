# Ứng Dụng Đồng Bộ Báo Cáo 24/7

Ứng dụng tự động tải báo cáo Excel từ server và upload lên Google Sheets mỗi 5 phút, chạy liên tục 24/7.

## Tính năng

- ✅ Tự động đồng bộ báo cáo mỗi 5 phút
- ✅ Dashboard web để theo dõi trạng thái
- ✅ Lịch sử đồng bộ với thông tin chi tiết
- ✅ Nút chạy thủ công (manual trigger)
- ✅ Error handling và retry logic
- ✅ Production-ready với Gunicorn
- ✅ Concurrency protection (ngăn chặn chạy trùng lặp)

## Yêu cầu

- Python 3.11+
- Google OAuth credentials (credentials.json)
- Google OAuth token (token.json)
- NTLM credentials để truy cập báo cáo

## Cài đặt

Tất cả dependencies đã được cài đặt sẵn. Các packages chính:
- Flask (web framework)
- APScheduler (scheduler)
- Gunicorn (production WSGI server)
- gspread (Google Sheets API)
- pandas, openpyxl, xlrd (xử lý Excel)
- requests-ntlm (NTLM authentication)

## Cấu hình

### Environment Variables

Ứng dụng sử dụng các environment variables sau (đã được cấu hình trong Replit):

- `REPORT_URL`: URL của báo cáo cần tải
- `NTLM_USERNAME`: Username cho NTLM authentication
- `NTLM_PASSWORD`: Password cho NTLM authentication
- `GOOGLE_SHEET_ID`: ID của Google Sheet đích
- `FLASK_SECRET_KEY`: Secret key cho Flask session

### Files cần thiết

- `credentials.json`: Google OAuth client credentials
- `token.json`: Google OAuth access/refresh token

**Lưu ý**: Các file này đã được thêm vào `.gitignore` để bảo mật.

## Sử dụng

### Khởi động ứng dụng

Ứng dụng tự động khởi động khi bạn chạy Repl. Workflow "Flask Server" sẽ:
- Khởi động Gunicorn server trên port 5000
- Tự động bắt đầu scheduler
- Chạy đồng bộ lần đầu tiên sau 5 phút

### Truy cập Dashboard

Mở webview hoặc truy cập `https://[your-repl-url]/` để xem:
- Thống kê tổng quan (tổng số lần chạy, thành công, thất bại, tỷ lệ thành công)
- Trạng thái hiện tại
- Thời gian chạy gần nhất và lần tiếp theo
- Lịch sử đồng bộ (20 lần gần nhất)
- Nút chạy thủ công

### API Endpoints

- `GET /`: Dashboard
- `GET /api/status`: Lấy trạng thái hiện tại
- `GET /api/history`: Lấy lịch sử đồng bộ
- `POST /api/trigger`: Chạy đồng bộ ngay lập tức
- `GET /health`: Health check endpoint

## Kiến trúc

### Cấu trúc files

```
.
├── app.py                 # Flask application và scheduler
├── report_sync.py         # Logic đồng bộ báo cáo
├── gunicorn_config.py     # Cấu hình Gunicorn production server
├── templates/
│   └── index.html         # Dashboard HTML
├── credentials.json       # Google OAuth credentials (gitignored)
├── token.json            # Google OAuth token (gitignored)
└── .env.example          # Template cho environment variables
```

### Luồng hoạt động

1. **APScheduler** tự động trigger `scheduled_sync()` mỗi 5 phút
2. **Concurrency Lock** đảm bảo chỉ có 1 job chạy tại 1 thời điểm
3. **report_sync.py** thực hiện:
   - Download báo cáo Excel từ server (NTLM auth)
   - Parse Excel thành pandas DataFrames
   - Upload lên Google Sheets (OAuth)
4. **Status tracking** cập nhật dashboard real-time
5. **Error handling** log và báo cáo lỗi nếu có

## Production Deployment

### Gunicorn Configuration

- **Workers**: 1 (để tránh duplicate schedulers)
- **Worker class**: gthread (thread-based concurrency)
- **Threads**: 4 (đủ cho traffic thấp/trung bình)
- **Timeout**: 120s (cho phép sync jobs chạy lâu)

### Security

- ✅ Credentials được lưu trong environment variables
- ✅ `credentials.json` và `token.json` không commit vào git
- ✅ Flask secret key từ environment variable
- ✅ HTTPS tự động qua Replit

### Monitoring

- Xem logs trong Replit Console
- Dashboard hiển thị real-time status
- Health check endpoint: `/health`

## Troubleshooting

### Scheduler không chạy

Kiểm tra logs để đảm bảo scheduler đã khởi động:
```
INFO:app:✓ Scheduler đã khởi động - Sẽ chạy mỗi 5 phút
```

### Lỗi authentication

- **NTLM**: Kiểm tra `NTLM_USERNAME` và `NTLM_PASSWORD`
- **Google**: Token có thể đã hết hạn, refresh token sẽ tự động làm mới

### Manual trigger không hoạt động

Nếu sync job đang chạy, manual trigger sẽ trả về lỗi 409 (Conflict).
Đợi job hiện tại hoàn thành.

## Maintenance

### Cập nhật Google credentials

1. Thay thế `credentials.json` mới
2. Xóa `token.json` (sẽ tự động tạo lại khi authenticate)
3. Restart workflow

### Thay đổi tần suất đồng bộ

Sửa `app.py`, dòng:
```python
trigger=IntervalTrigger(minutes=5)  # Đổi số phút ở đây
```

Sau đó restart workflow.

## Giấy phép

Private project - Trails of Indochina
