# from fastapi import FastAPI, File, UploadFile

# import tempfile

# import sys
# sys.path.insert(0, "./whisper")  # doğru klasörü import yoluna ekle
# import whisper
# model = whisper.load_model("large")


# app = FastAPI()


# @app.post("/transcribe/")
# async def transcribe(file: UploadFile = File(...)):
#     # Dosyayı geçici dosyaya kaydet
#     with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
#         tmp.write(await file.read())
#         tmp_path = tmp.name

#     # Transkripsiyon işlemi
#     result = model.transcribe(tmp_path)
#     return {"text": result["text"]}


import sys
sys.path.insert(0, "./whisper")

import whisper
from fastapi import FastAPI, File, UploadFile
import tempfile

app = FastAPI()
model = whisper.load_model("large")

@app.post("/transcribe/")
async def transcribe(file: UploadFile = File(...)):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name

    result = model.transcribe(tmp_path)
    return {"text": result["text"]}
