from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from . import llm
from .config import AUDIENCES, env

def client():
    return SearchClient(env("AZURE_SEARCH_ENDPOINT"), env("AZURE_SEARCH_INDEX", "docs"),
                        AzureKeyCredential(env("AZURE_SEARCH_API_KEY")))

def retrieve(question, role):
    vector = VectorizedQuery(vector=llm.embed([question])[0], k_nearest_neighbors=5, fields="vector")
    allowed = ",".join(AUDIENCES[role])
    hits = client().search(search_text=question, vector_queries=[vector], top=5,
                           filter=f"search.in(audience, '{allowed}', ',')",
                           select=["id", "source", "content"])
    return [{"id": h["id"], "source": h["source"], "content": h["content"]} for h in hits]
