from pathlib import Path
import json
from tqdm import tqdm
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sentence_transformers import SentenceTransformer

CHUNKS_FILE = Path("data/chunks/iima_hr_policy_day1_chunks.json")
COLLECTION_NAME = "iima_hr_policy_day1"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"

def main():
    print("[INFO] Loading chunks...")
    chunks = json.loads(CHUNKS_FILE.read_text(encoding="utf-8"))

    print("[INFO] Loading embedding model...")
    embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    vector_size = embedding_model.get_sentence_embedding_dimension()

    print("[INFO] Connecting to Qdrant...")
    client = QdrantClient(host="localhost", port=6333)

    if client.collection_exists(COLLECTION_NAME):
        print(f"[INFO] Deleting existing collection: {COLLECTION_NAME}")
        client.delete_collection(COLLECTION_NAME)

    print(f"[INFO] Creating collection: {COLLECTION_NAME}")
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(
            size=vector_size,
            distance=Distance.COSINE
        )
    )

    points = []

    for idx, chunk in enumerate(tqdm(chunks), start=1):
        vector = embedding_model.encode(chunk["text"]).tolist()

        payload = {
            "chunk_id": chunk["chunk_id"],
            "document_id": chunk["document_id"],
            "document_title": chunk["document_title"],
            "content_type": chunk["content_type"],
            "chapter_title": chunk["chapter_title"],
            "source_file": chunk["source_file"],
            "text": chunk["text"]
        }

        points.append(
            PointStruct(
                id=idx,
                vector=vector,
                payload=payload
            )
        )

    print("[INFO] Upserting points to Qdrant...")
    client.upsert(
        collection_name=COLLECTION_NAME,
        points=points
    )

    print(f"[INFO] Indexed {len(points)} chunks into Qdrant collection: {COLLECTION_NAME}")

if __name__ == "__main__":
    main()