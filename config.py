import os

BASE_DIR = os.path.expanduser("~/business-rules")
DB_PATH = os.path.join(BASE_DIR, "db", "sto.db")
RULES_DIR = os.path.join(BASE_DIR, "rules")
TOP_K = 16

DEBUG = False
USE_EMBEDDING_RANK = False
USE_GIGACHAT = True
