# Whisper API · Windows başlangıç rehberi

Bir ses kaydını tarayıcıdan yükleyebilir, metni indirebilir veya SRT ve WebVTT altyazısı oluşturabilirsin. Türkçe konuşmayı Türkçe yazıya çevirmek için **Turkish** ve **Transcribe** seç. **Translate** İngilizce çıktı üretir.

## PowerShell ile yerel deneme

Python 3.12 kullan. Proje klasöründe şu komutları çalıştır.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MODEL_SIZE = "tiny"
$env:DEVICE = "cpu"
$env:COMPUTE_TYPE = "int8"
$env:ALLOW_ANONYMOUS = "1"
.\.venv\Scripts\python.exe -m uvicorn serve:app --host 127.0.0.1
```

İlk çalıştırmada model indirilir. [Tarayıcı arayüzünü aç](http://127.0.0.1:8000/). Bu örnekte anahtar alanını boş bırak. CTranslate2 DLL hatası alırsan [Microsoft Visual C++ x64 çalışma paketini](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) kontrol et.

Başka bir PowerShell penceresinden zaman damgalı JSON almak için aşağıdaki örnekte dosya yolunu değiştir.

```powershell
curl.exe --fail-with-body http://127.0.0.1:8000/transcribe/ -F "file=@kayit.wav" -F "language=tr" -F "response_format=verbose_json"
```

## RunPod kullanımı

Anonim erişimi yalnız yerel denemede kullan. Sunucuda güçlü bir `API_KEY` belirle. İsteklerde `X-API-Key` başlığını gönder. Docker varsayılan olarak GPU üzerinde large-v3 çalıştırır. İlk denemeyi kısa ve içeriğini bildiğin bir kayıtla yap.

[Kurulum, ortam değişkenleri ve hata kodları](../README.md#runpod-deployment)
