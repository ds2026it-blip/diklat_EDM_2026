from pathlib import Path
from docling.document_converter import DocumentConverter

PDF_PATH = Path("data/raw/iima_hr_policy.pdf")
OUTPUT_DIR = Path("data/parsed")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def main():
    print("[INFO] Starting PDF parsing with Docling...")
    converter = DocumentConverter()
    result = converter.convert(str(PDF_PATH))

    document = result.document

    markdown_text = document.export_to_markdown()

    output_file = OUTPUT_DIR / "iima_hr_policy_full.md"
    output_file.write_text(markdown_text, encoding="utf-8")

    print(f"[INFO] Parsing completed.")
    print(f"[INFO] Markdown saved to: {output_file}")

if __name__ == "__main__":
    main()