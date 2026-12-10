from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

COLLECTION_NAME = "iima_hr_policy_day1"
EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"

def search(query: str, limit: int = 5):
    embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    client = QdrantClient(host="localhost", port=6333)

    query_vector = embedding_model.encode(query).tolist()

    # results = client.search(
    #    collection_name=COLLECTION_NAME,
    #    query_vector=query_vector,
    #    limit=limit
    # )

    results = client.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,
        limit=5,
        with_payload=True,
    ).points

    print(f"\nQUERY: {query}")
    print("=" * 80)

    for i, result in enumerate(results, start=1):
        payload = result.payload
        print(f"\nRESULT #{i}")
        print(f"Score: {result.score}")
        print(f"Chunk ID: {payload.get('chunk_id')}")
        print(f"Content Type: {payload.get('content_type')}")
        print(f"Chapter: {payload.get('chapter_title')}")
        print("-" * 80)
        print(payload.get("text", "")[:700])

if __name__ == "__main__":
    search("How many days of Casual Leave are allowed in a calendar year?")