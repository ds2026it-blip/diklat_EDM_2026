from pathlib import Path
import json
from tqdm import tqdm
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, PayloadSchemaType
from sentence_transformers import SentenceTransformer

OBJECTS_FILE = Path("data/objects/iima_day2_knowledge_objects.json")
COLLECTION_NAME = "iima_hr_policy_day2"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"

# Fields used as filters at query time (content routing, access control, priority).
FILTER_FIELDS = ["content_type", "access_level", "retrieval_priority"]


def build_embedding_text(obj: dict) -> str:
    """Enrich the embedded text with metadata keywords so tables, forms and visuals
    can be matched by their table/row/form/visual names, not only by body text."""
    lines = [
        f"Content Type: {obj.get('content_type')}",
        f"Domain: {obj.get('policy_domain')}",
        f"Chapter: {obj.get('chapter_title')}",
        f"Section: {obj.get('section_title')}",
    ]
    for label, key in [("Table", "table_name"), ("Row", "row_key"),
                       ("Form", "form_name"), ("Visual", "visual_title")]:
        if obj.get(key):
            lines.append(f"{label}: {obj[key]}")
    lines.append(f"Text: {obj.get('text')}")
    return "\n".join(lines)


def main():
    print("[INFO] Loading knowledge objects...")
    objects = json.loads(OBJECTS_FILE.read_text(encoding="utf-8"))

    print("[INFO] Loading embedding model...")
    embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    vector_size = embedding_model.get_embedding_dimension()

    print("[INFO] Connecting to Qdrant...")
    client = QdrantClient(host="localhost", port=6333)

    if client.collection_exists(COLLECTION_NAME):
        print(f"[INFO] Deleting existing collection: {COLLECTION_NAME}")
        client.delete_collection(COLLECTION_NAME)

    print(f"[INFO] Creating collection: {COLLECTION_NAME}")
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE)
    )

    for field in FILTER_FIELDS:
        client.create_payload_index(
            collection_name=COLLECTION_NAME,
            field_name=field,
            field_schema=PayloadSchemaType.KEYWORD
        )

    points = []
    for idx, obj in enumerate(tqdm(objects), start=1):
        vector = embedding_model.encode(build_embedding_text(obj)).tolist()
        points.append(PointStruct(id=idx, vector=vector, payload=obj))

    client.upsert(collection_name=COLLECTION_NAME, points=points)

    print(f"[INFO] Indexed {len(points)} objects into Qdrant collection: {COLLECTION_NAME}")


if __name__ == "__main__":
    main()
