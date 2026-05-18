# Code Flow — Japanese Lead Intelligence System

Hướng dẫn đọc code từ entrypoint đến từng module, theo thứ tự luồng dữ liệu thực tế.

---

## 1. Bắt đầu: `main.py`

**File duy nhất chạy từ CLI.** Tất cả command đều đi qua đây.

```
main.py
├── imports các module (collector, exporter, finder, scorer, crawler, database...)
├── build_parser() → argparse với 8 subcommands
└── main() → setup_logging → args.func(args)
```

Đọc theo command bạn muốn chạy:
| Command | Hàm xử lý | Luồng chính |
|---|---|---|
| `init-db` | `cmd_init_db` | → `run_migrations()` → `connection.init_db()` → tạo bảng |
| `collect` | `cmd_collect` | → `collector.collect_initial_dataset()` |
| `enrich` | `cmd_enrich` | → `collector.enrich_existing_companies()` |
| `crawl` | `cmd_crawl` | → `company_website.crawl_batch()` |
| `emails` | `cmd_emails` | → `finder.find_emails_batch()` |
| `score` | `cmd_score` | → `lead_scorer.score_batch()` |
| `export` | `cmd_export` | → `exporter.export_all()` |
| `stats` | `cmd_stats` | → session.query(COUNT) từng bảng |

---

## 2. Database — đọc trước để hiểu schema

### File cần đọc (theo thứ tự):

```text
config/settings.py       → hiểu Settings dataclass, biến môi trường
config/constants.py      → industry keywords, email patterns
database/connection.py   → get_engine(), get_session() context manager
database/models.py       → 6 tables: Company, BodMember, CompanyWebsite, Email, LeadScore, PipelineLog
database/migrations.py   → run_migrations() = init_db() = create_all (idempotent)
```

### Quan hệ giữa các bảng:

```
Company (1) ──→ BodMember (n)
Company (1) ──→ CompanyWebsite (1-n)   (nhiều lần crawl)
Company (1) ──→ Email (n)
Company (1) ──→ LeadScore (1)           (unique)
Company (1) ──→ PipelineLog (n)         (tự do)
Email (n) ──→ BodMember (0-1)           (nullable, chỉ predicted email mới gắn BOD)
```

---

## 3. Data Collection (`collect` / `enrich`)

```
main.py: cmd_collect()
  → pipeline/collector.py: collect_initial_dataset()
      ├── [có GBIZINFO_API_TOKEN?]
      │   └── sources/gbizinfo_client.py: GbizInfoClient()
      │       ├── search_companies(name, prefecture, limit)
      │       │   → GET /v2/hojin?name=...&prefecture=...
      │       │   → _extract_hojin_infos() → lấy "hojin-infos" array
      │       └── normalize_company_info() → map API field → DB field
      │
      └── [không token / API fail]
          └── DEMO_COMPANIES (list 5 công ty hardcode)
      
      Kết quả → _upsert_company(data, source)
          ├── UPSERT Company theo corporate_number
          └── Nếu có representative_name → INSERT BodMember

main.py: cmd_enrich()
  → pipeline/collector.py: enrich_existing_companies()
      ├── Lấy corporate_numbers từ DB
      └── GbizInfoClient().enrich_batch(numbers)
          ├── get_company(number) → GET /v2/hojin/{number}
          ├── delay 0.15s giữa requests
          └── normalize_company_info() → _upsert_company()
```

**File cần đọc:** `pipeline/collector.py` → `sources/gbizinfo_client.py` → `utils/japanese.py`

---

## 4. Crawl (`crawl`)

```
main.py: cmd_crawl()
  → sources/company_website.py: crawl_batch(limit)
      ├── SELECT Company.id, website_url WHERE website_url IS NOT NULL
      │
      └── crawl_and_save(company_id)
          ├── Lấy website_url từ Company (hoặc CompanyWebsite cũ)
          │
          ├── crawl_website(url)
          │   ├── Playwright headless Chromium
          │   ├── Crawl 8 đường dẫn: /, /company/, /about/, /contact/, ...
          │   ├── Mỗi trang:
          │   │   ├── page.goto() với timeout 30s
          │   │   ├── page.inner_text("body") → text
          │   │   ├── page.content() → html
          │   │   └── delay 2s giữa mỗi request
          │   │
          │   ├── extract_bod_from_text(text)     → regex tìm 代表取締役...
          │   ├── extract_public_emails(text)      → regex email
          │   ├── extract_phone_numbers(text)      → regex số điện thoại
          │   ├── _detect_tech_stack(html)         → jQuery, React, WordPress...
          │   └── _check_english_page(links)       → /en/, /english/, ...
          │
          └── Lưu vào DB:
              ├── UPSERT CompanyWebsite (crawl_status, text, html, tech_stack...)
              ├── Cập nhật Company.phone
              ├── INSERT BodMember mới (nếu chưa có)
              └── save_found_emails() → INSERT Email (type='found')
```

**File cần đọc:** `sources/company_website.py`

---

## 5. Email (`emails`)

```
main.py: cmd_emails()
  → email_tools/finder.py: find_emails_batch(limit)
      ├── SELECT Company.id FROM companies
      │
      └── find_emails_for_company(company_id)
          ├── Lấy domain từ company.website_url
          │
          ├── [1] Đọc CompanyWebsite.extracted_text/PDF text → extract_public_emails()
          │   → Lưu EmailEvidence (nguồn, page_type, person-like, excerpt)
          │   → Suy ra canonical email domain
          │   → Phát hiện pattern email công ty bằng voting (detect_company_pattern_from_emails)
          │   → INSERT Email (type='found' hoặc 'role_based', pattern='found_on_website')
          │
          ├── [2] Role-based emails
          │   → info@, contact@, sales@, support@, recruit@
          │   → validate_email_address(syntax + MX + safe SMTP RCPT TO)
          │   → INSERT Email (type='role_based')
          │
          └── [3] Predicted BOD emails
              → email_tools/pattern_generator.py: generate_priority_variants()
                  ├── split_japanese_name() → tách họ/tên
                  ├── kanji_to_romaji() → chữ Kanji → romaji
                  │   (dùng pykakasi)
                  └── 14 patterns: first.last, flast, firstlast, last.first, ...
               → validate_email_address(syntax + MX + safe SMTP RCPT TO)
               → gắn confidence_score dựa trên evidence + pattern + validation
               → INSERT Email (type='predicted', bod_member_id=gắn với BOD)
```

`validator.py` không gửi email thật: SMTP validation chỉ chạy `HELO/EHLO`, `MAIL FROM`, `RCPT TO`, rồi `QUIT`; tuyệt đối không gọi `DATA`. Catch-all detection dùng multi-probe random recipients theo domain, có cache để không probe lại nhiều lần. Nếu domain catch-all hoặc inconclusive, status là `risky` thay vì `valid`.

**File cần đọc:** `email_tools/finder.py` → `email_tools/pattern_generator.py` → `email_tools/validator.py` → `utils/japanese.py`

---

## 6. Scoring (`score`)

```
main.py: cmd_score()
  → analysis/lead_scorer.py: score_batch(limit, use_llm)
      ├── SELECT Company.id
      │
      └── score_company(company_id, use_llm)
          ├── Lấy Company data
          │
          ├── [Rule-based] analysis/rules_engine.py
          │   ├── score_industry()         → 80/50/35 (cao cho Manufacturing, thấp cho IT)
          │   ├── score_company_size()     → 80 cho 50-500 employees
          │   ├── score_activity()         → 70 nếu text có "DX", "デジタル"
          │   ├── score_tech_maturity()    → 70 nếu jQuery/WordPress, 45 nếu React/Vue
          │   └── score_english_presence() → 70 nếu có /en/, 45 nếu không
          │
          │   Công thức: total = industry*25% + size*20% + activity*20% + tech*20% + english*15%
          │   Ngưỡng: high ≥ 65, medium ≥ 40, low < 40
          │
          ├── [Nếu --use-llm] analysis/llm_analyzer.py
          │   ├── build_prompt() → prompt chứa thông tin công ty
          │   ├── call_openai_compatible() → OpenAI SDK
          │   │   ├── Chỉ hỗ trợ provider 'openai_compatible'
          │   │   └── parse_llm_json() → xử lý response JSON
          │   └── Final = rule * 0.6 + llm * 0.4
          │
          └── UPSERT LeadScore (total, industry_score, size_score, ...)
```

**File cần đọc:** `analysis/lead_scorer.py` → `analysis/rules_engine.py` → `analysis/llm_analyzer.py` → `config/constants.py`

---

## 7. Export (`export`)

```
main.py: cmd_export()
  → pipeline/exporter.py: export_all()
      ├── export_high_leads_csv()
      │   → SELECT Company + LeadScore (JOIN)
      │   → Ghi data/output/leads.csv (UTF-8 BOM)
      │
      ├── export_emails_csv()
      │   → SELECT Email
      │   → Ghi data/output/emails.csv (UTF-8 BOM)
      │
      └── export_email_evidence_csv()
          → SELECT EmailEvidence
          → Ghi data/output/email_evidence.csv (UTF-8 BOM)
```

**File cần đọc:** `pipeline/exporter.py`

---

## 8. Sơ đồ tổng thể

```
                    ┌─────────────┐
                    │  .env file  │
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │   config/   │
                    │  settings   │
                    │  constants  │
                    └─────────────┘
                           
         ┌────────────────┬────────────────┬─────────────────┐
         │                │                │                  │
    ┌────▼────┐   ┌──────▼──────┐  ┌───────▼────────┐  ┌─────▼──────┐
    │  utils/ │   │  database/  │  │ sources/       │  │  CLi       │
    │ japanese│   │  connection │  │ gbizinfo_client│  │  main.py   │
    │ logging │   │  models     │  │ company_website│  └────────────┘
    └─────────┘   │  migrations │  └────────────────┘
                  └─────────────┘         │
                                          │
            ┌─────────────────────────────┼──────────────────┐
            │                             │                  │
      ┌─────▼──────┐           ┌──────────▼─────────┐  ┌────▼──────┐
      │email_tools/ │          │   pipeline/        │  │ analysis/ │
      │finder      │          │   collector        │  │lead_scorer│
      │validator   │          │   exporter         │  │rules_engine│
      │pattern_gen │          └────────────────────┘  │llm_analyzer│
      └────────────┘                                  └───────────┘
```

---

## 9. Thứ tự đề xuất đọc code

Nếu bạn mới bắt đầu, đọc theo thứ tự này:

| Bước | File | Lý do |
|---|---|---|
| 1 | `main.py` | Entrypoint, thấy hết các commands |
| 2 | `config/settings.py` | Hiểu cấu hình từ .env |
| 3 | `database/models.py` | Biết schema trước khi đọc logic |
| 4 | `database/connection.py` | Biết cách DB kết nối |
| 5 | `pipeline/collector.py` | Luồng thu thập dữ liệu đầu vào |
| 6 | `sources/gbizinfo_client.py` | API client gọi gBizINFO |
| 7 | `sources/company_website.py` | Crawl website (thêm mới nhất) |
| 8 | `email_tools/validator.py` | Email validation trước |
| 9 | `email_tools/pattern_generator.py` | Pattern generation |
| 10 | `email_tools/finder.py` | Email orchestrator |
| 11 | `analysis/rules_engine.py` | Scoring rule-based |
| 12 | `analysis/llm_analyzer.py` | Scoring LLM |
| 13 | `analysis/lead_scorer.py` | Scoring tổng hợp |
| 14 | `pipeline/exporter.py` | Output cuối cùng |
| 15 | `utils/japanese.py` | Helper xử lý tiếng Nhật |

---

## 10. Ghi chú quan trọng

- **Không có orchestrator**: Chưa có `pipeline/orchestrator.py`, mỗi command chạy độc lập
- **Không có website search**: `find_company_website()` chỉ là stub, không tự tìm URL
- **LLM chỉ hỗ trợ OpenAI-compatible**: Ollama/Gemini config có nhưng code chưa xử lý
- **DB tự động tạo**: Mọi command đều gọi `run_migrations()` đầu tiên
- **Fallback chain**: collect → gBizINFO → demo seed → không crash
- **Email validation dùng SMTP an toàn**: Có RCPT TO handshake nhưng không gửi DATA/email content
- **Pattern priority**: Email tìm thấy trên website → detect pattern → ưu tiên pattern đó khi predict
