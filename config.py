import os
import logging
from dotenv import load_dotenv

load_dotenv()


def _require(key):
    val = os.getenv(key)
    if not val or "your_" in val:
        logging.warning(f"⚠ {key} is not configured. Set it in .env")
    return val or ""


GOOGLE_API_KEY = _require("GOOGLE_API_KEY")
GOOGLE_CSE_ID = _require("GOOGLE_CSE_ID")

WA_PHONE_NUMBER_ID = _require("WA_PHONE_NUMBER_ID")
WA_ACCESS_TOKEN = _require("WA_ACCESS_TOKEN")
WA_API_VERSION = os.getenv("WA_API_VERSION", "v22.0")
WA_API_BASE = f"https://graph.facebook.com/{WA_API_VERSION}"

BUSINESS_NAME = os.getenv("BUSINESS_NAME", "Our Trading Company")
YOUR_NAME = os.getenv("YOUR_NAME", "Sales Team")
MESSAGE_LANGUAGE = os.getenv("MESSAGE_LANGUAGE", "en")

MAX_MESSAGES_PER_DAY = int(os.getenv("MAX_MESSAGES_PER_DAY", "50"))
SEARCH_INTERVAL_MINUTES = int(os.getenv("SEARCH_INTERVAL_MINUTES", "120"))
MESSAGE_INTERVAL_SECONDS = int(os.getenv("MESSAGE_INTERVAL_SECONDS", "30"))
MAX_SEARCH_RESULTS_PER_QUERY = int(os.getenv("MAX_SEARCH_RESULTS_PER_QUERY", "10"))

DATABASE_PATH = os.getenv("DATABASE_PATH", "data/leads.db")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE = os.getenv("LOG_FILE", "logs/outreach.log")

SEARCH_QUERIES = [
    "GPU wholesale supplier contact",
    "CPU distributor wholesale contact",
    "SSD wholesale supplier contact",
    "HDD distributor wholesale contact",
    "data center hardware supplier contact",
    "computer hardware wholesale distributor contact",
    "server hardware reseller contact",
    "refurbished GPU SSD wholesaler contact",
    "semiconductor distributor contact phone",
    "IT hardware trading company contact",
]

MESSAGE_TEMPLATES = {
    "en": (
        f"Hi, I'm {YOUR_NAME} from {BUSINESS_NAME}. "
        f"We specialize in GPU / CPU / SSD / HDD wholesale trading. "
        f"I found your contact on your company website and wanted to explore "
        f"potential cooperation. Would you be open to a brief chat?"
    ),
    "zh": (
        f"您好，我是{BUSINESS_NAME}的{YOUR_NAME}。"
        f"我们专注于GPU/CPU/SSD/HDD的批发贸易，"
        f"在贵公司官网上看到了联系方式，想探讨一下是否有合作机会。"
        f"方便聊几句吗？"
    ),
}
