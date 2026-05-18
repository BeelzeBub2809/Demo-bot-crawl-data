HIGH_VALUE_INDUSTRY_KEYWORDS = (
    "製造",
    "物流",
    "運輸",
    "金融",
    "保険",
    "小売",
    "医療",
    "建設",
)

LOW_VALUE_INDUSTRY_KEYWORDS = (
    "情報通信",
    "ソフトウェア",
    "システム開発",
)

EMAIL_PATTERNS = (
    "first.last",
    "flast",
    "firstlast",
    "first",
    "last.first",
    "f.last",
    "first_last",
    "lastfirst",
    "last.f",
    "lastfirstinitial",
    "first-last",
    "firstl",
    "lfirst",
    "l.first",
)

ROLE_BASED_EMAIL_PREFIXES = (
    "info",
    "contact",
    "sales",
    "support",
    "recruit",
)

CRAWL_PATHS = (
    "/",
    "/company/",
    "/company/profile/",
    "/about/",
    "/about/company/",
    "/corporate/",
    "/ir/",
    "/contact/",
    "/recruit/",
    "/en/",
    "/english/",
)

TECH_SIGNATURES = {
    "jQuery": ["jquery", "jquery.min.js", "jquery-"],
    "React": ["react", "react.js", "react.production.min.js", "_reactRoot"],
    "Vue.js": ["vue", "vue.js", "vue.min.js", "__vue__", "nuxt"],
    "Angular": ["angular", "ng-app", "ng-controller", "angular.min.js"],
    "WordPress": ["wp-content", "wp-includes", "wordpress"],
    "Drupal": ["drupal", "drupal.js", "sites/default/files"],
    "Next.js": ["_next/", "next.js", "__NEXT_DATA__"],
    "Laravel": ["laravel", "laravel_session"],
    "Bootstrap": ["bootstrap", "bootstrap.min.css", "bootstrap.min.js"],
    "Google Analytics": ["google-analytics.com", "gtag", "ga(", "_gaq"],
    "Shopify": ["shopify", "cdn.shopify.com"],
}