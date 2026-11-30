import sqlite3, glob

LQ, RQ = chr(171), chr(187)                      # yelochki: « »
DASHES = [chr(0x2014), chr(0x2013), chr(0x2212), chr(0x2011), "-"]

conn = sqlite3.connect("db/sto.db")
conn.execute("""CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY, category TEXT, title TEXT,
    source TEXT, kind TEXT, text TEXT)""")

files = glob.glob("rules/*.md")
print("Files found:", len(files))

loaded, digit_lines = 0, 0
for path in files:
    category = path.replace("rules/", "").replace(".md", "")
    for line in open(path, encoding="utf-8"):
        s = line.strip()
        if not (s and s[0].isdigit()):
            continue
        digit_lines += 1
        try:
            dot = s.find(".")
            rest = s[dot+1:]
            i1 = rest.find(LQ)
            i2 = rest.find(RQ, i1)
            i3 = rest.find("(", i2)
            i4 = rest.find(")", i3)
            if min(i1, i2, i3, i4) < 0:
                raise ValueError
            title = rest[i1+1:i2].strip()
            source = rest[i3+1:i4].strip()
            cuts = [rest.find(d, i4) for d in DASHES if rest.find(d, i4) != -1]
            if not cuts:
                raise ValueError
            text = rest[min(cuts)+1:].strip()
            conn.execute("INSERT OR REPLACE INTO rules VALUES (?,?,?,?,?,?)",
                         (int(s[:dot]), category, title, source,
                          "practice" if source == "practice"
                          or source == chr(1087)+chr(1088)+chr(1072)+chr(1082)+chr(1090)+chr(1080)+chr(1082)+chr(1072)
                          else "book", text))
            loaded += 1
        except (ValueError, IndexError):
            if loaded == 0 and digit_lines == 1:
                print("First problem line:", repr(s[:80]))

print("Digit lines:", digit_lines, "| Parsed:", loaded)
conn.commit()
print("Total in DB:", conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0])
