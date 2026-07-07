import os
import json
from typing import List, Dict, Any, Optional
from langchain_core.documents import Document
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from config.settings import logger

# Global vector store reference
_vector_store: Optional[FAISS] = None
_embeddings: Optional[HuggingFaceEmbeddings] = None
_is_loaded = False

def get_embeddings_model() -> HuggingFaceEmbeddings:
    """Returns the local embeddings model singleton."""
    global _embeddings
    if _embeddings is None:
        logger.info("Initializing HuggingFaceEmbeddings (all-MiniLM-L6-v2)...")
        try:
            _embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
            logger.info("HuggingFaceEmbeddings initialized successfully.")
        except Exception as e:
            logger.error(f"Failed to initialize HuggingFaceEmbeddings: {str(e)}", exc_info=True)
            raise e
    return _embeddings

def init_knowledge_base():
    """Loads knowledge_base.json and indexes it using FAISS."""
    global _vector_store, _is_loaded
    json_path = os.path.join("data", "knowledge_base.json")
    
    if not os.path.exists(json_path):
        logger.error(f"Knowledge base file not found at: {json_path}")
        _is_loaded = False
        return

    logger.info(f"Loading troubleshooting guides from: {json_path}")
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            entries = json.load(f)

        documents = []
        for idx, entry in enumerate(entries):
            # Format documentation content for high quality semantic mapping
            content = (
                f"Category: {entry['category']}\n"
                f"Issue: {entry['issue']}\n"
                f"Symptoms: {', '.join(entry['symptoms'])}\n"
                f"Diagnostic Questions: {', '.join(entry['diagnostic_questions'])}\n"
                f"Troubleshooting Steps:\n" + "\n".join(f"- {step}" for step in entry['troubleshooting_steps']) + "\n"
                f"Escalation Recommendation: {entry['escalation_recommendation']}"
            )
            
            metadata = {
                "id": idx,
                "category": entry["category"],
                "issue": entry["issue"],
                "diagnostic_questions": entry["diagnostic_questions"],
                "escalation_recommendation": entry["escalation_recommendation"]
            }
            
            documents.append(Document(page_content=content, metadata=metadata))

        embeddings = get_embeddings_model()
        logger.info(f"Indexing {len(documents)} documents into FAISS vector store...")
        _vector_store = FAISS.from_documents(documents, embeddings)
        _is_loaded = True
        logger.info("FAISS vector store initialized and cached in-memory.")

    except Exception as e:
        logger.error(f"Error initializing knowledge base: {str(e)}", exc_info=True)
        _is_loaded = False

def get_vector_store() -> FAISS:
    """Returns the loaded FAISS vector store, initializing it if necessary."""
    global _vector_store
    if _vector_store is None:
        init_knowledge_base()
    if _vector_store is None:
        raise ValueError("FAISS vector store is not initialized.")
    return _vector_store

def is_kb_ready() -> bool:
    """Checks if the knowledge base has been successfully loaded."""
    return _is_loaded

def search_knowledge_base(query: str, category: Optional[str] = None, k: int = 2) -> List[Dict[str, Any]]:
    """
    Searches the FAISS vector store for relevant troubleshooting steps.
    Applies an L2 distance similarity threshold of 1.25.
    Filters results by the detected category if provided.
    """
    try:
        db = get_vector_store()
        logger.info(f"Querying knowledge base: '{query}' | Category filter: {category}")
        
        # Search with score (L2 distance)
        results = db.similarity_search_with_score(query, k=k*2)
        
        filtered_results = []
        for doc, score in results:
            # Check similarity threshold (L2 distance <= 1.25 is relevant)
            if score > 1.25:
                logger.info(f"Skipping document '{doc.metadata.get('issue')}' - similarity score {score:.4f} > 1.25 threshold.")
                continue
                
            # Match category filter if set
            if category and doc.metadata.get("category", "").lower() != category.lower():
                continue
            
            filtered_results.append({
                "category": doc.metadata.get("category"),
                "issue": doc.metadata.get("issue"),
                "diagnostic_questions": doc.metadata.get("diagnostic_questions", []),
                "content": doc.page_content,
                "escalation_recommendation": doc.metadata.get("escalation_recommendation"),
                "score": score
            })
            
            if len(filtered_results) >= k:
                break
                
        return filtered_results
    except Exception as e:
        logger.error(f"Error searching knowledge base: {str(e)}", exc_info=True)
        return []

# Run setup
init_knowledge_base()
