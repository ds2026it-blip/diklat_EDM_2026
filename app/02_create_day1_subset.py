from pathlib import Path
import re

INPUT_FILE = Path("data/parsed/iima_hr_policy_full.md")
OUTPUT_FILE = Path("data/parsed/iima_hr_policy_day1_subset.md")

# Match chapter headings at the start of a line ("## CHAPTER 6"), so the
# table of contents (which also mentions "Chapter 6 ...") is not matched.
START_PATTERN = re.compile(r"^#+\s*CHAPTER 6\s*$", re.IGNORECASE | re.MULTILINE)
END_PATTERN = re.compile(r"^#+\s*CHAPTER 7\s*$", re.IGNORECASE | re.MULTILINE)

def find_start(text: str) -> int:
    match = START_PATTERN.search(text)
    if not match:
        raise ValueError("Start marker not found.")
    return match.start()

def find_end(text: str, start: int) -> int:
    match = END_PATTERN.search(text, start)
    return match.start() if match else len(text)

def main():
    text = INPUT_FILE.read_text(encoding="utf-8")

    start = find_start(text)
    end = find_end(text, start)

    subset = text[start:end].strip()
    OUTPUT_FILE.write_text(subset, encoding="utf-8")

    print(f"[INFO] Subset created: {OUTPUT_FILE}")
    print(f"[INFO] Subset length: {len(subset)} characters")

if __name__ == "__main__":
    main()