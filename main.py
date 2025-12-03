from fastapi import FastAPI, UploadFile, File, HTTPException

from embedder import embed_text
from loader import extract_text, chunk_text
from graph import app_graph
from pydantic import BaseModel
from db import Base,engine
from auth.routes import router as auth_router
from chroma_client import get_user_collection
app = FastAPI()
app.include_router(auth_router)

# ---- Upload & Store Documents ----
@app.on_event("startup")
def create_tables_if_not_exist():
    Base.metadata.create_all(bind=engine)   # <-- TABLE AUTO-CREATION

@app.post("/upload")
async def upload(user_id: str, file: UploadFile = File(...)):
    try:
        data = await file.read()

        # Convert raw bytes → stream (fix for .seek errors)
        import io
        file_stream = io.BytesIO(data)

        # Extract text
        text = extract_text(file_stream, file.filename)

        # Chunk document
        chunks = chunk_text(text)

        # User-specific collection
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
        raise HTTPException(500, str(e))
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
