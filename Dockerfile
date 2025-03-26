FROM python:3.10-slim

# Gerekli sistem paketlerini yükle
RUN apt-get update && apt-get install -y \
    ffmpeg \
    git \
 && rm -rf /var/lib/apt/lists/*

# Çalışma dizinine geç
WORKDIR /app

# Uygulama dosyalarının tamamını konteynere kopyala
COPY . .

# Python bağımlılıklarını yükle
RUN pip install --no-cache-dir -r requirements.txt

# Servisi başlat
CMD ["uvicorn", "serve:app", "--host", "0.0.0.0", "--port", "8000"]
