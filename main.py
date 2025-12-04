from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import io

from embedder import embed_text
from loader import extract_text, chunk_text
from graph import app_graph
from db import Base, engine
from auth.routes import router as auth_router
from chroma_client import get_user_collection

# ------------------ FASTAPI SETUP ------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)

@app.on_event("startup")
def create_tables_if_not_exist():
    Base.metadata.create_all(bind=engine)


# ------------------ UPLOAD DOCUMENT ------------------
@app.post("/upload")
async def upload(user_id: str, file: UploadFile = File(...)):
    try:
        data = await file.read()
        file_stream = io.BytesIO(data)

        # extract text
        text = extract_text(file_stream, file.filename)

        # chunk text
        chunks = chunk_text(text)

        # user-specific collection
        collection = get_user_collection(user_id)

        for i, chunk in enumerate(chunks):
            emb = embed_text(chunk)

            collection.add(
                ids=[f"{user_id}_{file.filename}_{i}"],
                documents=[chunk],
                embeddings=[emb],
                metadatas=[{
                    "user_id": user_id,
                    "filename": file.filename,
                    "chunk": i
                }]
            )

        return {"status": "ok", "chunks": len(chunks)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ------------------ ASK QUESTION ------------------
class Ask(BaseModel):
    user_id: str
    question: str

@app.post("/ask")
async def ask(req: Ask):
    result = app_graph.invoke({
        "user_id": req.user_id,
        "question": req.question
    })

    return {
        "answer": result["answer"],
        "context": result["context"]
    }


# ------------------ LIST DOCUMENTS ------------------
@app.get("/documents")
async def list_documents(user_id: str):
    try:
        collection = get_user_collection(user_id)
        results = collection.get(include=["metadatas"])

        docs = set()
        for meta in results["metadatas"]:
            if "filename" in meta:
                docs.add(meta["filename"])

        return {"documents": list(docs)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@app.delete("/documents/delete")
async def delete_document(user_id: str, filename: str):
    try:
        collection = get_user_collection(user_id)

        # Chroma Cloud returns ids automatically when include is omitted
        results = collection.get()

        ids_to_delete = []

        for doc_id, meta in zip(results["ids"], results["metadatas"]):
            if meta.get("filename") == filename:
                ids_to_delete.append(doc_id)

        if not ids_to_delete:
            return {"status": "not_found", "filename": filename}

        # delete all matching ids
        collection.delete(ids_to_delete)

        return {
            "status": "deleted",
            "filename": filename,
            "deleted_chunks": len(ids_to_delete)
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
