"""Code tables that JMA's bosai JSON refers to but does not spell out.

The warning table follows the system JMA introduced on 2026-05-28 (warnings with alert levels, and
the new 危険警報 / urgent warning tier). Tables here were ported from the MIT-licensed
mcp-server-jma (https://github.com/b84330808/mcp-server-jma), checked against JMA's own pages.
"""

SEVERITY_EN = {
    "advisory": "Advisory",
    "warning": "Warning",
    "urgent_warning": "Urgent Warning",
    "emergency_warning": "Emergency Warning",
}
SEVERITY_RANK = {"advisory": 1, "warning": 2, "urgent_warning": 3, "emergency_warning": 4}


def _w(ja: str, element: str, severity: str, alert_level: int | None = None) -> dict:
    prefix = f"Level {alert_level} " if alert_level else ""
    return {
        "ja": ja,
        "en": f"{prefix}{element} {SEVERITY_EN[severity]}",
        "severity": severity,
        "alert_level": alert_level,
    }


# Only heavy rain, landslide and storm surge carry an official 警戒レベル (alert level).
WARNING_CODES = {
    "10": _w("レベル２大雨注意報", "Heavy Rain", "advisory", 2),
    "03": _w("レベル３大雨警報", "Heavy Rain", "warning", 3),
    "43": _w("レベル４大雨危険警報", "Heavy Rain", "urgent_warning", 4),
    "33": _w("レベル５大雨特別警報", "Heavy Rain", "emergency_warning", 5),
    "29": _w("レベル２土砂災害注意報", "Landslide", "advisory", 2),
    "09": _w("レベル３土砂災害警報", "Landslide", "warning", 3),
    "49": _w("レベル４土砂災害危険警報", "Landslide", "urgent_warning", 4),
    "39": _w("レベル５土砂災害特別警報", "Landslide", "emergency_warning", 5),
    "19": _w("レベル２高潮注意報", "Storm Surge", "advisory", 2),
    "08": _w("レベル３高潮警報", "Storm Surge", "warning", 3),
    "48": _w("レベル４高潮危険警報", "Storm Surge", "urgent_warning", 4),
    "38": _w("レベル５高潮特別警報", "Storm Surge", "emergency_warning", 5),
    "15": _w("強風注意報", "Gale", "advisory"),
    "05": _w("暴風警報", "Storm", "warning"),
    "35": _w("暴風特別警報", "Storm", "emergency_warning"),
    "13": _w("風雪注意報", "Gale and Snow", "advisory"),
    "02": _w("暴風雪警報", "Snowstorm", "warning"),
    "32": _w("暴風雪特別警報", "Snowstorm", "emergency_warning"),
    "12": _w("大雪注意報", "Heavy Snow", "advisory"),
    "06": _w("大雪警報", "Heavy Snow", "warning"),
    "36": _w("大雪特別警報", "Heavy Snow", "emergency_warning"),
    "16": _w("波浪注意報", "High Wave", "advisory"),
    "07": _w("波浪警報", "High Wave", "warning"),
    "37": _w("波浪特別警報", "High Wave", "emergency_warning"),
    "14": _w("雷注意報", "Thunderstorm", "advisory"),
    "17": _w("融雪注意報", "Snow Melting", "advisory"),
    "20": _w("濃霧注意報", "Dense Fog", "advisory"),
    "21": _w("乾燥注意報", "Dry Air", "advisory"),
    "22": _w("なだれ注意報", "Avalanche", "advisory"),
    "23": _w("低温注意報", "Low Temperature", "advisory"),
    "24": _w("霜注意報", "Frost", "advisory"),
    "25": _w("着氷注意報", "Ice Accretion", "advisory"),
    "26": _w("着雪注意報", "Snow Accretion", "advisory"),
    # Codes from the system before 2026-05-28 that can still appear in old data.
    "04": _w("洪水警報", "Flood", "warning"),
    "18": _w("洪水注意報", "Flood", "advisory"),
}

# JIS X 0401 prefecture codes, as used in earthquake bulletins: code -> (Japanese, English).
PREFECTURES = {
    "01": ("北海道", "Hokkaido"),
    "02": ("青森県", "Aomori"),
    "03": ("岩手県", "Iwate"),
    "04": ("宮城県", "Miyagi"),
    "05": ("秋田県", "Akita"),
    "06": ("山形県", "Yamagata"),
    "07": ("福島県", "Fukushima"),
    "08": ("茨城県", "Ibaraki"),
    "09": ("栃木県", "Tochigi"),
    "10": ("群馬県", "Gunma"),
    "11": ("埼玉県", "Saitama"),
    "12": ("千葉県", "Chiba"),
    "13": ("東京都", "Tokyo"),
    "14": ("神奈川県", "Kanagawa"),
    "15": ("新潟県", "Niigata"),
    "16": ("富山県", "Toyama"),
    "17": ("石川県", "Ishikawa"),
    "18": ("福井県", "Fukui"),
    "19": ("山梨県", "Yamanashi"),
    "20": ("長野県", "Nagano"),
    "21": ("岐阜県", "Gifu"),
    "22": ("静岡県", "Shizuoka"),
    "23": ("愛知県", "Aichi"),
    "24": ("三重県", "Mie"),
    "25": ("滋賀県", "Shiga"),
    "26": ("京都府", "Kyoto"),
    "27": ("大阪府", "Osaka"),
    "28": ("兵庫県", "Hyogo"),
    "29": ("奈良県", "Nara"),
    "30": ("和歌山県", "Wakayama"),
    "31": ("鳥取県", "Tottori"),
    "32": ("島根県", "Shimane"),
    "33": ("岡山県", "Okayama"),
    "34": ("広島県", "Hiroshima"),
    "35": ("山口県", "Yamaguchi"),
    "36": ("徳島県", "Tokushima"),
    "37": ("香川県", "Kagawa"),
    "38": ("愛媛県", "Ehime"),
    "39": ("高知県", "Kochi"),
    "40": ("福岡県", "Fukuoka"),
    "41": ("佐賀県", "Saga"),
    "42": ("長崎県", "Nagasaki"),
    "43": ("熊本県", "Kumamoto"),
    "44": ("大分県", "Oita"),
    "45": ("宮崎県", "Miyazaki"),
    "46": ("鹿児島県", "Kagoshima"),
    "47": ("沖縄県", "Okinawa"),
}

INTENSITY_SCALE = ("1", "2", "3", "4", "5-", "5+", "6-", "6+", "7")
_INTENSITY_LABELS = {
    "1": ("震度1", "1"),
    "2": ("震度2", "2"),
    "3": ("震度3", "3"),
    "4": ("震度4", "4"),
    "5-": ("震度5弱", "5 Lower"),
    "5+": ("震度5強", "5 Upper"),
    "6-": ("震度6弱", "6 Lower"),
    "6+": ("震度6強", "6 Upper"),
    "7": ("震度7", "7"),
}


def intensity_rank(value: str | None) -> int:
    """Rank on the JMA scale (1 -> 1 ... 7 -> 9); 0 for empty or unknown values."""
    return INTENSITY_SCALE.index(value) + 1 if value in INTENSITY_SCALE else 0


def intensity(value: str | None) -> dict | None:
    """A JMA seismic intensity as ``{value, ja, en}``; None when there is none."""
    if not value:
        return None
    ja, en = _INTENSITY_LABELS.get(value, (value, value))
    return {"value": value, "ja": ja, "en": en}
