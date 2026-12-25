"""Creates the Azure AI Search index and uploads docs/. File name: audience__name.md"""
import hashlib, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (HnswAlgorithmConfiguration, SearchField, SearchFieldDataType as T,
    SearchIndex, SearchableField, SimpleField, VectorSearch, VectorSearchProfile)
from app import llm, search
from app.config import AUDIENCES, env

index = SearchIndex(name=env("AZURE_SEARCH_INDEX", "docs"), fields=[
    SimpleField(name="id", type=T.String, key=True),
    SimpleField(name="audience", type=T.String, filterable=True),
    SimpleField(name="source", type=T.String),
    SearchableField(name="content", type=T.String),
    SearchField(name="vector", type=T.Collection(T.Single), searchable=True, vector_search_dimensions=1536, vector_search_profile_name="p")],
    vector_search=VectorSearch(algorithms=[HnswAlgorithmConfiguration(name="h")],
                               profiles=[VectorSearchProfile(name="p", algorithm_configuration_name="h")]))
SearchIndexClient(env("AZURE_SEARCH_ENDPOINT"), AzureKeyCredential(env("AZURE_SEARCH_API_KEY"))).create_or_update_index(index)

docs = []
for path in sorted(pathlib.Path("docs").glob("*.md")):
    audience, name = path.stem.split("__", 1)
    assert audience in AUDIENCES, f"Unknown audience in {path.name}"
    text = path.read_text()
    for n, start in enumerate(range(0, len(text), 1200)):
        chunk = text[start:start + 1400]
        docs.append({"id": hashlib.sha1(f"{path.name}:{n}".encode()).hexdigest()[:16], "audience": audience,
                     "source": f"{name} part {n + 1}", "content": chunk})
for d, v in zip(docs, llm.embed([d["content"] for d in docs])):
    d["vector"] = v
results = search.client().upload_documents(docs)
assert all(r.succeeded for r in results), "Some chunks failed to upload"
print(f"Uploaded {len(docs)} chunks")
