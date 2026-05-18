# Features — Japanese Lead Intelligence System

## Mục Lục

1. [Tổng Quan](#1-t%E1%BB%95ng-quan)
2. [Data Collection — Thu Thập Dữ Liệu](#2-data-collection--thu-th%E1%BA%ADp-d%E1%BB%AF-li%E1%BB%87u)
3. [Data Enrichment — Làm Giàu Dữ Liệu](#3-data-enrichment--l%C3%A0m-gi%C3%A0u-d%E1%BB%AF-li%E1%BB%87u)
4. [Website Crawl — Crawl Website Công Ty](#4-website-crawl--crawl-website-c%C3%B4ng-ty)
5. [Email Discovery — Tìm Kiếm Email](#5-email-discovery--t%C3%ACm-ki%E1%BA%BFm-email)
6. [Email Validation — Xác Thực Email](#6-email-validation--x%C3%A1c-th%E1%BB%B1c-email)
7. [Lead Scoring — Chấm Điểm Lead](#7-lead-scoring--ch%E1%BA%A5m-%C4%91i%E1%BB%83m-lead)
8. [LLM Analysis — Phân Tích Bằng AI](#8-llm-analysis--ph%C3%A2n-t%C3%ADch-b%E1%BA%B1ng-ai)
9. [Export — Xuất Dữ Liệu](#9-export--xu%E1%BA%A5t-d%E1%BB%AF-li%E1%BB%87u)
10. [Database Schema — Cấu Trúc Database](#10-database-schema--c%E1%BA%A5u-tr%C3%BAc-database)
11. [Pipeline Overview — Luồng Xử Lý](#11-pipeline-overview--lu%E1%BB%93ng-x%E1%BB%AD-l%C3%BD)
12. [Configuration — Cấu Hình](#12-configuration--c%E1%BA%A5u-h%C3%ACnh)

---

## 1. Tổng Quan

Đây là một hệ thống **Lead Intelligence** (tình báo khách hàng tiềm năng) chạy local, được thiết kế cho các công ty outsourcing phần mềm muốn tìm kiếm và đánh giá khách hàng tại thị trường Nhật Bản.

**Mục tiêu:**

- Tự động thu thập dữ liệu công ty Nhật từ các nguồn chính thống (gBizINFO API, Houjin-Bangou).
- Crawl website công ty để lấy thông tin bổ sung (lãnh đạo, email, công nghệ).
- Dự đoán email của lãnh đạo cấp cao dựa trên pattern phổ biến.
- Xác thực email (syntax + DNS MX).
- Chấm điểm khả năng công ty có nhu cầu outsourcing IT/DX.
- Xuất danh sách lead ra CSV để đội sales sử dụng.

**Kiến trúc tổng thể:**

```
[Nguồn dữ liệu] → [Collector] → [Enrichment] → [Website Crawl]
                                                    ↓
                                              [Email Discovery]
                                                    ↓
                                              [Email Validation]
                                                    ↓
                                              [Lead Scoring]
                                                    ↓
                                              [Export CSV]
```

---

## 2. Data Collection — Thu Thập Dữ Liệu

**File:** `pipeline/collector.py`, `sources/gbizinfo_client.py`

### Mục đích

Thu thập danh sách công ty Nhật Bản để đưa vào hệ thống.

### Nguồn dữ liệu

#### a. gBizINFO API (ưu tiên)

**URL:** `https://api.info.gbiz.go.jp/hojin/v2/hojin`

**Yêu cầu:** `GBIZINFO_API_TOKEN` trong `.env`.

**Cách hoạt động:**

1. Gửi request GET tới gBizINFO API với header `X-hojinInfo-api-token`.
2. Hỗ trợ các tham số tìm kiếm:
   - `name`: Tên công ty (tìm kiếm partially match).
   - `prefecture`: Mã tỉnh/thành 2 chữ số (vd: `13` = Tokyo).
   - `corporate_type`: Loại hình doanh nghiệp (mặc định: `301,305` — 株式会社 + 合同会社).
   - `limit`: Số kết quả tối đa mỗi trang (tối đa 5000).
3. Response JSON có cấu trúc:
   ```json
   {
     "hojin-infos": [
       {
         "corporate_number": "1180301018771",
         "name": "トヨタ自動車株式会社",
         "name_en": "TOYOTA MOTOR CORPORATION",
         "location": "愛知県豊田市トヨタ町1番地",
         "industry": ["製造業", "自動車"],
         "capital_stock": 635401000,
         "employee_number": 70056,
         "business_summary": "自動車および関連部品の製造...",
         "company_url": "https://global.toyota/jp/",
         "representative_name": "佐藤 恒治",
         "update_date": "20240315"
       }
     ]
   }
   ```

**Rate limit:** 6,000 requests / 10 phút.

#### b. Demo Seed Data (fallback)

Khi không có `GBIZINFO_API_TOKEN`, hệ thống dùng 5 công ty mẫu có sẵn trong code:
- Toyota, Sony, Nintendo (công ty lớn)
- 2 công ty sample (logistics, manufacturing)

### Flow xử lý (hàm `collect_initial_dataset`)

1. Kiểm tra `settings.gbizinfo_api_token`.
2. Nếu có: gọi gBizINFO API search → `normalize_company_info()` → `_upsert_company()`.
3. Nếu không có hoặc API lỗi: fallback về demo seed.
4. `_upsert_company()` tự động:
   - Tìm company theo `corporate_number`.
   - Nếu chưa tồn tại: INSERT mới.
   - Nếu đã tồn tại: UPDATE các field không null.
   - Nếu có `representative_name`: tự động thêm vào bảng `bod_members`.

### Enrichment riêng (hàm `enrich_existing_companies`)

- Lấy danh sách `corporate_number` từ các company đã có trong DB.
- Gọi gBizINFO API detail (`/v2/hojin/{corporate_number}`) cho từng công ty.
- Delay 0.15s giữa các request để tránh rate limit.
- Update thông tin vào DB.

---

## 3. Data Enrichment — Làm Giàu Dữ Liệu

**File:** `sources/gbizinfo_client.py`

### Mục đích

Bổ sung thông tin chi tiết cho các công ty đã có trong database.

### Endpoint sử dụng

- **Search:** `GET /v2/hojin?name=...&prefecture=...`
- **Detail:** `GET /v2/hojin/{corporate_number}`

### Các field được map từ gBizINFO về DB

| API Field | DB Field | Ý nghĩa |
|---|---|---|
| `corporate_number` | `corporate_number` | Mã số doanh nghiệp 13 số |
| `name` | `name` | Tên công ty (tiếng Nhật) |
| `name_en` | `name_en` | Tên tiếng Anh (nếu có) |
| `location` | `address` | Địa chỉ trụ sở chính |
| `industry` | `industry_name` | Ngành nghề (join bằng dấu phẩy nếu mảng) |
| `capital_stock` | `capital_amount` | Vốn điều lệ |
| `employee_number` | `employee_count` | Số nhân viên |
| `company_size_male` | `employee_count_male` | Số nhân viên nam |
| `company_size_female` | `employee_count_female` | Số nhân viên nữ |
| `business_summary` | `business_description` | Mô tả hoạt động kinh doanh |
| `company_url` | `website_url` | URL website công ty |
| `date_of_establishment` / `founding_year` | `established_date` | Ngày thành lập |
| `representative_name` | `representative_name` | Tên người đại diện |

---

## 4. Website Crawl — Crawl Website Công Ty

**File:** `sources/company_website.py`

### Mục đích

Truy cập website của công ty để lấy thêm thông tin: BOD, email công khai, tech stack.

### Các bước

1. **Tìm domain:** Từ `website_url` trong DB, parse domain.
2. **Crawl trang:** Dùng Playwright (headless browser) để truy cập:
   - `/` (homepage)
   - `/company/`, `/company/profile/`
   - `/about/`
   - `/corporate/`
   - `/ir/`
   - `/contact/`
   - `/recruit/`
   - `/en/`, `/english/`
3. **Giới hạn:**
   - `CRAWL_TIMEOUT`: 30s mỗi trang
   - `CRAWL_DELAY`: 2s giữa các request
   - `MAX_PAGES_PER_SITE`: 8 trang tối đa
4. **Xử lý lỗi:** Nếu crawl lỗi, ghi `crawl_status = 'failed'` + `error_message`, không crash pipeline.

### Extraction

- **BOD (`extract_bod_from_text`):** Dùng regex tìm các pattern:
  - `代表取締役 山田 太郎`
  - `取締役会長 XXX`
  - `取締役 XXX`
- **Email (`extract_public_emails`):** Regex tìm email pattern trong text.
- **Phone (`extract_phone_numbers`):** Regex tìm số điện thoại Nhật.
- **Tech stack (`detect_tech_stack`):** Dựa vào:
  - JavaScript frameworks (React, Vue, Angular, jQuery)
  - CMS (WordPress, Drupal)
  - Cloud/analytics
- **English presence (`has_english_page`):** Kiểm tra link `/en/` hoặc `/english/`.

---

## 5. Email Discovery — Tìm Kiếm Email

**File:** `email_tools/finder.py`, `email_tools/pattern_generator.py`

### Mục đích

Tạo ra các email candidates cho mỗi công ty, bao gồm email role-based và email dự đoán từ tên BOD.

### Các loại email được tạo

#### a. Role-based emails

Prefix phổ biến gửi tới domain công ty:

```python
ROLE_BASED_EMAIL_PREFIXES = ("info", "contact", "sales", "support", "recruit")
```

Ví dụ: `info@company.co.jp`, `sales@company.co.jp`

#### b. Predicted emails (từ tên BOD)

Sử dụng các pattern phổ biến của doanh nghiệp Nhật:

| Pattern | Ví dụ (tên: 山田 太郎, domain: company.co.jp) |
|---|---|
| `{first}.{last}` | `taro.yamada@company.co.jp` |
| `{f}{last}` | `tyamada@company.co.jp` |
| `{first}{last}` | `taroyamada@company.co.jp` |
| `{first}` | `taro@company.co.jp` |
| `{last}.{first}` | `yamada.taro@company.co.jp` |
| `{f}.{last}` | `t.yamada@company.co.jp` |
| `{first}_{last}` | `taro_yamada@company.co.jp` |
| `{last}{first}` | `yamadataro@company.co.jp` |

### Cách xử lý tên tiếng Nhật (`utils/japanese.py`)

1. `split_japanese_name()`: Tách họ/tên.
2. `kanji_to_romaji()`: Chuyển Kanji → Romaji (dùng thư viện `pykakasi`).
3. `normalize_name_for_email()`: Convert lowercase, xóa ký tự đặc biệt.

### Flow `find_emails_for_company`

1. Lấy domain từ `website_url`.
2. Tạo role-based emails.
3. Load BOD members từ DB.
4. Với mỗi BOD member, tạo 8 pattern variants.
5. Dedup bằng `set()`.
6. Validate từng email.
7. INSERT vào bảng `emails`.

---

## 6. Email Validation — Xác Thực Email

**File:** `email_tools/validator.py`

### Mục đích

Kiểm tra email có khả năng tồn tại hay không, không gửi email thật.

### Các bước validation

#### a. Syntax check

Dùng thư viện `email-validator` kiểm tra định dạng:
- Đúng cấu trúc `local@domain`.
- TLD hợp lệ.
- Không có ký tự đặc biệt sai.

#### b. DNS MX record check

Dùng thư viện `dnspython`:

1. Lấy domain từ email (`user@domain.com` → `domain.com`).
2. Query DNS MX records.
3. Nếu không có MX record → email không thể gửi đến → `status: unknown`.
4. Nếu có MX record → tiếp tục SMTP handshake nếu `SMTP_ENABLE=true`.

#### c. SMTP RCPT TO check

Hệ thống kết nối tới MX server bằng SMTP và chỉ chạy các bước envelope:

```text
HELO/EHLO → MAIL FROM → RCPT TO → QUIT
```

Không bao giờ gửi lệnh `DATA`, nên không gửi subject/body/header và không tạo email thật tới domain đích.

#### d. Catch-all detection

Trước khi xác nhận `valid`, hệ thống kiểm tra catch-all bằng multi-probe: gửi `RCPT TO` tới nhiều địa chỉ ngẫu nhiên gần như chắc chắn không tồn tại. Nếu đủ số probe được accept, domain được coi là catch-all và email thật được đánh dấu `risky`. Nếu đủ số probe bị reject rõ, domain được coi là không catch-all. Các response mixed/policy/timeout được coi là `inconclusive` và vẫn không nâng email lên `valid`.

Latency của từng probe được lưu để phân tích phụ, nhưng không dùng làm kết luận cứng vì dễ nhiễu bởi network/gateway load.

Các status trả về:

| Status | Ý nghĩa |
|---|---|
| `invalid` | Syntax sai hoặc SMTP reject recipient |
| `valid` | SMTP xác nhận recipient trên domain không catch-all |
| `risky` | Domain catch-all hoặc catch-all detection inconclusive |
| `syntax_valid` | Syntax + MX đúng nhưng SMTP bị tắt hoặc không chạy được |
| `unknown` | Không có MX record hoặc SMTP không xác định được |
| `unchecked` | Chưa validate |

**Nguyên tắc:** `unknown` an toàn hơn `valid` — không bao giờ khẳng định email tồn tại nếu không chắc chắn.

---

## 7. Lead Scoring — Chấm Điểm Lead

**File:** `analysis/rules_engine.py`, `analysis/lead_scorer.py`

### Mục đích

Đánh giá mức độ tiềm năng của một công ty đối với dịch vụ outsourcing IT/DX.

### Công thức

```
Total Score = Industry × 25% + Size × 20% + Activity × 20% + Tech × 20% + English × 15%
```

Nếu có LLM: `Final Score = Rule Score × 0.6 + LLM Score × 0.4`

### Chi tiết từng tiêu chí

#### a. Industry Score (25%)

Điểm cao nhất cho các ngành có nhu cầu outsourcing cao.

| Ngành | Điểm | Lý do |
|---|---|---|
| Manufacturing (製造業) | 80 | Cần hệ thống quản lý sản xuất, IoT |
| Logistics (物流・運輸) | 80 | Cần hệ thống quản lý kho, vận tải |
| Finance/Insurance (金融・保険) | 75 | Hệ thống legacy cần nâng cấp |
| Retail (小売) | 65 | DX bán lẻ, e-commerce |
| Healthcare (医療) | 60 | Cần hệ thống quản lý bệnh viện |
| IT/Software (情報通信) | 35 | Có thể tự làm, không cần outsource |
| Khác | 50 | Trung bình |

#### b. Company Size Score (20%)

| Số nhân viên | Điểm | Lý do |
|---|---|---|
| 0-49 | 35 | Quá nhỏ, budget thấp |
| 50-500 | **80** | Sweet spot — có budget, cần hỗ trợ |
| 501-3000 | 65 | Có thể có IT nội bộ |
| 3000+ | 50 | Enterprise, thường tự làm hoặc dùng vendor lớn |

#### c. Activity Score (20%)

Dựa vào mô tả kinh doanh (`business_description`).

- Nếu có keywords: `DX`, `デジタル`, `モビリティ`, `品質管理`, `倉庫管理` → 70 điểm.
- Không có → 45 điểm.

#### d. Tech Maturity Score (20%)

Dựa vào tech stack crawl được từ website.

| Tech stack | Điểm | Lý do |
|---|---|---|
| jQuery, WordPress | 70 | Công nghệ cũ, cần nâng cấp |
| React, Vue | 45 | Đã hiện đại, ít nhu cầu hơn |
| Không phát hiện | 45 | Không rõ |
| Khác | 55 | Trung bình |

#### e. English Presence Score (15%)

- Có trang tiếng Anh → 70 (global mindset, dễ tiếp cận).
- Không → 45.

### Ngưỡng xếp hạng

| Điểm | Nhãn | Ý nghĩa |
|---|---|---|
| ≥ 65 | `high` | Ưu tiên cao nhất |
| 40-64 | `medium` | Tiềm năng trung bình |
| < 40 | `low` | Thấp |

### Output fields

Trong DB bảng `lead_scores`:

| Field | Mô tả |
|---|---|
| `total_score` | Điểm tổng hợp (0-100) |
| `industry_score` | Điểm ngành |
| `size_score` | Điểm quy mô |
| `activity_score` | Điểm hoạt động |
| `tech_score` | Điểm tech stack |
| `digital_maturity_score` | Điểm digital maturity |
| `outsourcing_likelihood` | `high` / `medium` / `low` |
| `recommended_services` | Danh sách dịch vụ đề xuất (JSON array) |
| `sales_angle` | Gợi ý cách tiếp cận sales |
| `llm_analysis` | JSON từ phân tích LLM (nếu có) |
| `llm_model` | Tên model LLM đã dùng |

---

## 8. LLM Analysis — Phân Tích Bằng AI

**File:** `analysis/llm_analyzer.py`

### Mục đích

Dùng Large Language Model để phân tích sâu hơn công ty, thay vì chỉ dựa vào rule cứng.

### Provider: OpenAI-compatible

Hiện hỗ trợ provider `openai_compatible`, mặc định trỏ tới:

```text
Base URL: https://llm.chiasegpu.vn/v1
Model: csu/pro/minimax-m2.7
```

### Cấu hình `.env`

```text
LLM_PROVIDER=openai_compatible
OPENAI_COMPATIBLE_API_KEY=your_key
OPENAI_COMPATIBLE_BASE_URL=https://llm.chiasegpu.vn/v1
OPENAI_COMPATIBLE_MODEL=csu/pro/minimax-m2.7
```

### Prompt

Prompt gồm:

1. **System instruction:** "You return strict JSON only."
2. **User message:** Gồm thông tin công ty (tên, ngành, quy mô, mô tả, website) + hướng dẫn format JSON.

**Yêu cầu JSON output:**

```json
{
  "outsourcing_score": 0,
  "digital_maturity": "low|medium|high",
  "recommended_services": ["service 1", "service 2"],
  "sales_angle": "short practical sales angle",
  "target_roles": ["CEO", "CTO", "DX manager"],
  "reasoning": "short explanation"
}
```

### Cách parse response

1. Lấy raw text từ `response.choices[0].message.content`.
2. Remove markdown code block (` ```json ... ``` `) nếu có.
3. `json.loads()` — nếu lỗi, fallback regex tìm `{...}`.
4. Validate `outsourcing_score` nằm trong 0-100.

### Fallback

Nếu LLM lỗi (network, API key, parse fail), hệ thống **log warning** và dùng **rule-based score** thuần túy — không crash pipeline.

---

## 9. Export — Xuất Dữ Liệu

**File:** `pipeline/exporter.py`

### Mục đích

Xuất dữ liệu ra CSV để đội sales sử dụng.

### Files output

#### a. `data/output/leads.csv`

Danh sách các công ty đã được score.

**Các field:**

| # | Field | Nguồn | Ý nghĩa |
|---|---|---|---|
| 1 | `company_id` | `companies.id` | ID nội bộ |
| 2 | `corporate_number` | `companies.corporate_number` | Mã số doanh nghiệp |
| 3 | `name` | `companies.name` | Tên công ty |
| 4 | `prefecture` | `companies.prefecture` | Tỉnh/thành |
| 5 | `industry` | `companies.industry_name` | Ngành nghề |
| 6 | `employees` | `companies.employee_count` | Số nhân viên |
| 7 | `website` | `companies.website_url` | URL website |
| 8 | `representative` | `companies.representative_name` | Người đại diện |
| 9 | `score` | `lead_scores.total_score` | **Feature score** tổng (0-100) |
| 10 | `likelihood` | `lead_scores.outsourcing_likelihood` | `high` / `medium` / `low` |
| 11 | `recommended_services` | `lead_scores.recommended_services` | Dịch vụ đề xuất |
| 12 | `sales_angle` | `lead_scores.sales_angle` | Gợi ý tiếp cận sales |

#### b. `data/output/emails.csv`

Danh sách email đã tạo.

**Các field:**

| # | Field | Nguồn | Ý nghĩa |
|---|---|---|---|
| 1 | `company_id` | `emails.company_id` | ID công ty |
| 2 | `email` | `emails.email` | Địa chỉ email |
| 3 | `type` | `emails.email_type` | `found` / `predicted` / `role_based` |
| 4 | `status` | `emails.validation_status` | `invalid` / `syntax_valid` / `unknown` / `unchecked` |
| 5 | `detail` | `emails.validation_detail` | Chi tiết validation |

### Encoding

CSV được export dưới dạng UTF-8 with BOM (`utf-8-sig`) để Excel mở được tiếng Nhật.

---

## 10. Database Schema — Cấu Trúc Database

**File:** `database/models.py`

DB: **SQLite** (file `data/jp_leads.db`)

### Tables

#### `companies` — Công ty

| Column | Type | Ý nghĩa |
|---|---|---|
| `id` | Integer PK | ID nội bộ |
| `corporate_number` | String(13) UNIQUE | Mã số doanh nghiệp 13 số |
| `name` | String(255) | Tên công ty tiếng Nhật |
| `name_en` | String(255) | Tên tiếng Anh |
| `address` | Text | Địa chỉ |
| `prefecture` | String(32) INDEX | Tỉnh/thành |
| `industry_code` | String(64) INDEX | Mã ngành |
| `industry_name` | String(255) | Tên ngành |
| `capital_amount` | Integer | Vốn (triệu yên) |
| `employee_count` | Integer | Số nhân viên |
| `employee_count_male` | Integer | Nhân viên nam |
| `employee_count_female` | Integer | Nhân viên nữ |
| `business_description` | Text | Mô tả kinh doanh |
| `established_date` | String(32) | Ngày thành lập |
| `website_url` | String(512) | URL website |
| `phone` | String(64) | Số điện thoại |
| `representative_title` | String(128) | Chức danh người đại diện |
| `representative_name` | String(255) | Tên người đại diện |
| `last_updated` | String(64) | Lần cập nhật cuối |
| `source` | String(64) | Nguồn dữ liệu (`gbizinfo`/`demo_seed`) |
| `created_at` | String(64) | Thời gian tạo |

#### `bod_members` — Board of Directors / Lãnh đạo

| Column | Type | Ý nghĩa |
|---|---|---|
| `id` | Integer PK | ID |
| `company_id` | FK → companies.id | Công ty |
| `full_name` | String(255) | Họ tên đầy đủ |
| `title` | String(128) | Chức danh |
| `title_en` | String(128) | Chức danh tiếng Anh |
| `name_romaji` | String(255) | Tên romaji |
| `source` | String(64) | Nguồn |

#### `company_websites` — Dữ liệu crawl

| Column | Type | Ý nghĩa |
|---|---|---|
| `id` | Integer PK | ID |
| `company_id` | FK → companies.id | Công ty |
| `url` | String(512) | URL đã crawl |
| `crawl_status` | String(32) | `pending` / `crawled` / `failed` |
| `raw_html` | Text | HTML gốc (truncated) |
| `extracted_text` | Text | Text đã extract |
| `tech_stack` | Text | Công nghệ phát hiện được (JSON/comma-separated) |
| `has_english_page` | Integer Boolean | Có trang tiếng Anh? |
| `error_message` | Text | Lỗi nếu crawl fail |

#### `emails` — Email

| Column | Type | Ý nghĩa |
|---|---|---|
| `id` | Integer PK | ID |
| `company_id` | FK → companies.id | Công ty |
| `bod_member_id` | FK → bod_members.id (nullable) | Lãnh đạo (nếu là predicted) |
| `email` | String(255) UNIQUE per company | Địa chỉ email |
| `email_type` | String(32) | `found` / `predicted` / `role_based` |
| `pattern` | String(64) | Pattern đã dùng (`first.last`, `flast`, etc.) |
| `validation_status` | String(32) | `unchecked` / `invalid` / `syntax_valid` / `unknown` |
| `validation_detail` | Text | Chi tiết kết quả validation |
| `is_catch_all` | Integer Boolean | Domain có catch-all? |

#### `lead_scores` — Điểm Lead

| Column | Type | Ý nghĩa |
|---|---|---|
| `id` | Integer PK | ID |
| `company_id` | FK UNIQUE | Công ty |
| `total_score` | Float | Feature score tổng (0-100) |
| `industry_score` | Float | Điểm ngành |
| `size_score` | Float | Điểm quy mô |
| `activity_score` | Float | Điểm hoạt động |
| `tech_score` | Float | Điểm tech |
| `digital_maturity_score` | Float | Điểm digital maturity |
| `outsourcing_likelihood` | String(32) | `high` / `medium` / `low` |
| `recommended_services` | Text | JSON array services |
| `sales_angle` | Text | Gợi ý sales |
| `llm_analysis` | Text | JSON từ LLM |
| `llm_model` | String(128) | Model LLM đã dùng |

#### `pipeline_log` — Log Pipeline

| Column | Type | Ý nghĩa |
|---|---|---|
| `id` | Integer PK | ID |
| `run_id` | String(64) | ID run |
| `step` | String(64) | Tên step |
| `status` | String(32) | `running` / `completed` / `failed` |
| `records_processed` | Integer | Số records đã xử lý |
| `error_message` | Text | Lỗi (nếu có) |

---

## 11. Pipeline Overview — Luồng Xử Lý

**File:** `pipeline/orchestrator.py`

### CLI entry point

**File:** `main.py`

Sử dụng `argparse` với các subcommands.

### Danh sách commands

| Command | Mô tả | Yêu cầu API key |
|---|---|---|
| `init-db` | Tạo database SQLite + tables | Không |
| `collect --limit N` | Thu thập công ty từ gBizINFO hoặc demo seed | Không bắt buộc |
| `enrich --limit N` | Làm giàu dữ liệu bằng gBizINFO | **Có** (`GBIZINFO_API_TOKEN`) |
| `crawl --limit N` | Crawl website công ty | Không |
| `emails --limit N` | Tạo + validate email | Không |
| `score --limit N --no-llm` | Rule-based scoring | Không |
| `score --limit N --use-llm` | Scoring có LLM | **Có** (`OPENAI_COMPATIBLE_API_KEY`) |
| `export` | Xuất CSV | Không |
| `stats` | Thống kê DB | Không |
| `company --id N` | Xem chi tiết 1 công ty | Không |

### Flow full pipeline

```
Step 1: init-db
         Tạo file .db + 6 tables.
Step 2: collect
         Lấy danh sách công ty từ gBizINFO hoặc demo seed.
Step 3: enrich
         Gọi gBizINFO detail API, cập nhật thông tin.
Step 4: crawl
         Crawl website, extract BOD/email/tech stack.
Step 5: emails
         Generate + validate email candidates.
Step 6: score
         Tính feature score + LLM analysis (nếu có).
Step 7: export
         Xuất CSV.
```

---

## 12. Configuration — Cấu Hình

**File:** `.env`, `config/settings.py`

### Danh sách biến môi trường

| Biến | Mặc định | Bắt buộc | Mô tả |
|---|---|---|---|
| `GBIZINFO_API_TOKEN` | — | Nếu dùng gBizINFO | Token gBizINFO API |
| `GBIZINFO_BASE_URL` | `https://api.info.gbiz.go.jp/hojin` | Không | Base URL gBizINFO |
| `LLM_PROVIDER` | `openai_compatible` | Không | Provider LLM |
| `OPENAI_COMPATIBLE_API_KEY` | — | Nếu dùng LLM | API key LLM bên thứ 3 |
| `OPENAI_COMPATIBLE_BASE_URL` | `https://llm.chiasegpu.vn/v1` | Không | Base URL LLM |
| `OPENAI_COMPATIBLE_MODEL` | `csu/pro/minimax-m2.7` | Không | Model ID |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Không | Ollama base URL (fallback) |
| `COMPANY_LIMIT` | `100` | Không | Giới hạn mặc định |
| `DATABASE_PATH` | `data/jp_leads.db` | Không | File DB |
| `LOG_LEVEL` | `INFO` | Không | Log level |
| `CRAWL_TIMEOUT` | `30` | Không | Timeout crawl (giây) |
| `CRAWL_DELAY` | `2` | Không | Delay giữa requests (giây) |
| `SMTP_TIMEOUT` | `10` | Không | Timeout SMTP (giây) |
| `OUTPUT_DIR` | `data/output` | Không | Thư mục output |

---

## Tổng kết — Các khái niệm chính

| Thuật ngữ | Ý nghĩa |
|---|---|
| **Feature Score** | Điểm 0-100 đánh giá tiềm năng outsourcing của công ty |
| **Lead** | Công ty có khả năng là khách hàng tiềm năng |
| **Enrichment** | Bổ sung thông tin chi tiết từ API |
| **BOD** | Board of Directors — hội đồng quản trị / lãnh đạo cấp cao |
| **gBizINFO** | Nguồn dữ liệu doanh nghiệp chính thống của chính phủ Nhật (METI) |
| **Houjin-Bangou** | Hệ thống mã số doanh nghiệp Nhật Bản (NTA) |
| **Digital Maturity** | Mức độ trưởng thành số của công ty |
| **Catch-all** | Domain chấp nhận mọi email → khó xác thực chính xác |
| **Role-based email** | Email theo chức năng (info@, sales@) |
| **Predicted email** | Email dự đoán từ pattern (taro.yamada@) |
