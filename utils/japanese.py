from __future__ import annotations

import re


PREFECTURES = (
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県", "茨城県", "栃木県", "群馬県",
    "埼玉県", "千葉県", "東京都", "神奈川県", "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県",
    "岐阜県", "静岡県", "愛知県", "三重県", "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県",
    "鳥取県", "島根県", "岡山県", "広島県", "山口県", "徳島県", "香川県", "愛媛県", "高知県", "福岡県",
    "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
)


def extract_prefecture_from_address(address: str | None) -> str | None:
    if not address:
        return None
    for prefecture in PREFECTURES:
        if prefecture in address:
            return prefecture
    return None


def clean_japanese_text(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def split_japanese_name(full_name: str) -> tuple[str, str]:
    parts = clean_japanese_text(full_name).replace("　", " ").split()
    if len(parts) >= 2:
        return parts[0], parts[1]
    return full_name, ""


def kanji_to_romaji(text: str) -> str:
    try:
        import pykakasi

        kakasi = pykakasi.kakasi()
        return "".join(item["hepburn"] for item in kakasi.convert(text)).lower()
    except Exception:
        return re.sub(r"[^a-zA-Z0-9]", "", text).lower()


def normalize_name_for_email(name: str) -> str:
    romaji = kanji_to_romaji(name)
    return re.sub(r"[^a-z0-9]", "", romaji.lower())
