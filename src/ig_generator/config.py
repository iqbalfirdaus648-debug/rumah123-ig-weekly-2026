"""Static configuration: feeds, keyword filter, validator rules."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = ROOT / "prompts"
OUTPUTS_DIR = ROOT / "outputs"
DATA_DIR = ROOT / "data"
SEEN_FILE = DATA_DIR / "seen_stories.json"

# Google News search RSS is the backbone: one feed aggregates detik, Kompas,
# Bisnis, Antara, CNBC Indonesia, etc. `when:7d` keeps it to the last week.
FEEDS = [
    "https://news.google.com/rss/search?q=(KPR+OR+properti+OR+%22rumah+subsidi%22+OR+perumahan)+when:7d&hl=id&gl=ID&ceid=ID:id",
    "https://news.google.com/rss/search?q=(%22harga+rumah%22+OR+apartemen+OR+%22pasar+properti%22+OR+BPHTB)+when:7d&hl=id&gl=ID&ceid=ID:id",
    # Direct publisher feeds: links resolve to the article, so full text can be fetched.
    "https://www.antaranews.com/rss/ekonomi-bisnis.xml",
]

# An item must mention at least one of these (title or summary) to be considered.
KEYWORDS = [
    "kpr", "properti", "rumah", "perumahan", "apartemen", "hunian", "rusun",
    "flpp", "tapera", "bphtb", "ppn dtp", "developer", "pengembang", "sewa",
    "kontrakan", "tanah", "suku bunga", "uang muka", "dp 0",
]

# Hard reject: never build a post on these, regardless of what the LLM thinks.
BLOCKLIST = [
    "tewas", "meninggal", "korban", "kebakaran", "banjir", "longsor", "gempa",
    "pembunuhan", "korupsi", "tersangka", "ditangkap", "penipuan", "sengketa",
]

MAX_CANDIDATES = 25        # items sent to the selection step
FULLTEXT_CHARS = 2500      # cap on article text sent to the LLM per story

# ---- validator rules (mirror prompts/write_post.md) ----
MAX_WORDS = 160
HOOK_MAX_WORDS = 12
HASHTAG_MIN, HASHTAG_MAX = 5, 6
REQUIRED_HASHTAG = "#Rumah123"
BANNED_PHRASES = [
    "komen di bawah ya", "menurut kamu gimana", "setuju?", "dijamin", "pasti acc",
    "auto acc", "100%", "solusi", "optimalkan", "wujudkan", "biaya tersembunyi",
    "hidden cost", "jangan sampai menyesal", "buruan",
]
REQUIRED_MARKERS = ["Catatan:", "Jawab A atau B", "Kalau berguna", "Sumber:"]
