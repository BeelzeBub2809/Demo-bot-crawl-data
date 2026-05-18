# Run Commands

Các lệnh dưới đây giả định bạn đang ở thư mục project `D:\Demo AI crawl data` trên Windows PowerShell.

## 1. Kích Hoạt Môi Trường

```powershell
.\venv\Scripts\activate
```

Nếu chưa cài dependency hoặc muốn cài lại:

```powershell
.\venv\Scripts\pip.exe install -r requirements.txt
```

Nếu cần dùng Playwright crawl website sau này:

```powershell
.\venv\Scripts\python.exe -m playwright install chromium
```

## 2. Kiểm Tra Cấu Hình Cơ Bản

Kiểm tra Python và package import được:

```powershell
.\venv\Scripts\python.exe -c "import sqlalchemy, httpx, openai; print('imports ok')"
```

Kiểm tra app đọc settings được:

```powershell
.\venv\Scripts\python.exe -c "from config.settings import settings; print(settings.gbizinfo_base_url); print(settings.llm_provider); print(settings.openai_compatible_model)"
```

Kiểm tra syntax toàn bộ source:

```powershell
.\venv\Scripts\python.exe -m compileall config database sources email_tools analysis pipeline utils main.py
```

## 3. Khởi Tạo Database

```powershell
.\venv\Scripts\python.exe main.py init-db
```

Xem thống kê database:

```powershell
.\venv\Scripts\python.exe main.py stats
```

## 4. Demo Không Cần API Key

Nếu muốn chạy nhanh bằng demo seed data:

```powershell
.\venv\Scripts\python.exe main.py collect --limit 5
.\venv\Scripts\python.exe main.py emails --limit 5
.\venv\Scripts\python.exe main.py score --limit 5 --no-llm
.\venv\Scripts\python.exe main.py export
.\venv\Scripts\python.exe main.py stats
```

## 5. Thu Thập Công Ty Từ gBizINFO

Yêu cầu `.env` đã có:

```text
GBIZINFO_API_TOKEN=your_token_here
GBIZINFO_BASE_URL=https://api.info.gbiz.go.jp/hojin
```

Tìm công ty theo tên:

```powershell
.\venv\Scripts\python.exe main.py collect --limit 20 --name トヨタ
```

Tìm công ty theo tỉnh/thành phố Nhật bằng prefecture code. Ví dụ Tokyo là `13`:

```powershell
.\venv\Scripts\python.exe main.py collect --limit 20 --prefecture 13
```

Tìm theo tên + prefecture:

```powershell
.\venv\Scripts\python.exe main.py collect --limit 20 --name 株式会社 --prefecture 13
```

## 6. Enrich Công Ty Đã Có Bằng gBizINFO

Lấy chi tiết theo `corporate_number` của các công ty đã nằm trong DB:

```powershell
.\venv\Scripts\python.exe main.py enrich --limit 20
```

## 7. Crawl Website Công Ty

Yêu cầu `playwright install chromium` đã chạy thành công.

```powershell
.\venv\Scripts\python.exe main.py crawl --limit 10
```

Kết quả crawl (BOD, email, phone, tech stack) được lưu vào bảng `company_websites` và `bod_members`.

## 8. Tạo Và Validate Email Candidates

Tạo role-based email và predicted BOD emails, sau đó validate syntax + MX + SMTP RCPT TO an toàn. SMTP validation không gửi email thật vì không gọi lệnh `DATA`; catch-all detection dùng multi-probe random recipients và cache theo domain.

```powershell
.\venv\Scripts\python.exe main.py emails --limit 20
```

## 9. Scoring Không Dùng LLM

Chạy rule-based scoring:

```powershell
.\venv\Scripts\python.exe main.py score --limit 20 --no-llm
```

## 10. Scoring Có Dùng LLM Bên Thứ Ba

Yêu cầu `.env` đã có:

```text
LLM_PROVIDER=openai_compatible
OPENAI_COMPATIBLE_API_KEY=your_llm_key_here
OPENAI_COMPATIBLE_BASE_URL=https://llm.chiasegpu.vn/v1
OPENAI_COMPATIBLE_MODEL=csu/pro/minimax-m2.7
```

Chạy LLM scoring:

```powershell
.\venv\Scripts\python.exe main.py score --limit 10 --use-llm
```

Nên test với limit nhỏ trước để kiểm tra key và response:

```powershell
.\venv\Scripts\python.exe main.py score --limit 1 --use-llm
```

## 11. Export CSV

```powershell
.\venv\Scripts\python.exe main.py export
```

Output:

```text
data/output/leads.csv
data/output/emails.csv
```

## 12. Full Demo Flow Với gBizINFO + LLM

```powershell
.\venv\Scripts\python.exe main.py init-db
.\venv\Scripts\python.exe main.py collect --limit 20 --name 株式会社 --prefecture 13
.\venv\Scripts\python.exe main.py enrich --limit 20
.\venv\Scripts\python.exe main.py crawl --limit 10
.\venv\Scripts\python.exe main.py emails --limit 10
.\venv\Scripts\python.exe main.py score --limit 10 --use-llm
.\venv\Scripts\python.exe main.py export
.\venv\Scripts\python.exe main.py stats
```

## 13. Full Demo Flow Không Dùng LLM

```powershell
.\venv\Scripts\python.exe main.py init-db
.\venv\Scripts\python.exe main.py collect --limit 20 --name 株式会社 --prefecture 13
.\venv\Scripts\python.exe main.py enrich --limit 20
.\venv\Scripts\python.exe main.py crawl --limit 10
.\venv\Scripts\python.exe main.py emails --limit 20
.\venv\Scripts\python.exe main.py score --limit 20 --no-llm
.\venv\Scripts\python.exe main.py export
.\venv\Scripts\python.exe main.py stats
```

## 14. Test Riêng LLM API Key

Chạy trực tiếp OpenAI-compatible SDK với config trong `.env`:

```powershell
.\venv\Scripts\python.exe -c "from config.settings import settings; from openai import OpenAI; client=OpenAI(api_key=settings.openai_compatible_api_key, base_url=settings.openai_compatible_base_url); r=client.chat.completions.create(model=settings.openai_compatible_model, messages=[{'role':'user','content':'Return only JSON: {\"ok\": true}'}]); print(r.choices[0].message.content)"
```

## 15. Test Riêng gBizINFO API Key

Tìm 1 công ty bằng API:

```powershell
.\venv\Scripts\python.exe -c "from sources.gbizinfo_client import GbizInfoClient; c=GbizInfoClient(); items=c.search_companies(name='トヨタ', limit=1); print(items[0] if items else 'no results')"
```

## 15. Single-Company Pipeline (Crawl → Emails → Score → Export)

Chạy full pipeline cho 1 URL bất kỳ, không cần collect/enrich:

```powershell
.\venv\Scripts\python.exe main.py single --url https://www.toyota.co.jp/ --name "トヨタ自動車" --no-llm
```

```powershell
.\venv\Scripts\python.exe main.py single --url https://www.sony.com/ja/ --name "ソニー" --use-llm
```

## 16. Khi Có Lỗi Thường Gặp

Thiếu package:

```powershell
.\venv\Scripts\pip.exe install -r requirements.txt
```

Kiểm tra `.env` có được đọc không:

```powershell
.\venv\Scripts\python.exe -c "from config.settings import settings; print(bool(settings.gbizinfo_api_token)); print(bool(settings.openai_compatible_api_key))"
```

Nếu muốn chạy lại từ đầu với database mới, đóng app đang dùng DB rồi xóa file `data/jp_leads.db` thủ công hoặc đổi `DATABASE_PATH` trong `.env` sang file khác, ví dụ:

```text
DATABASE_PATH=data/jp_leads_dev2.db
```
