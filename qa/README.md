# OneLittleStep · QA

Sözleşme v3'e dayalı, uygulamadan bağımsız kabul testleri. Komutlar Windows PowerShell içindir ve `qa/` dizininde çalıştırılır.

## İçerik

```
qa/
  conftest.py            ortak fixture'lar (sunucu başlatma, temiz seed)
  pytest.ini             işaretler: fresh, e2e, live
  lib/oracle.py          katalogdan bağımsız kâhin: uygunluk, deterministik seçim, gerekçeler, mock not kuralları
  lib/server.py          backend'i alt süreç olarak, geçici SQLite ile APP_MODE=mock başlatır
  lib/api.py             httpx istemcisi ve hata gövdesi doğrulaması
  api/                   API kabul testleri (pytest + httpx)
  e2e/                   Playwright testleri (390 px, ayrı öğretmen ve veli oturumları)
  e2e/ui.py              bütün arayüz seçicileri tek yerde
  fixtures/photos/       sabit sentetik test görselleri (gerçek fotoğraf değil)
  tools/make_photos.py   görselleri yeniden üretir (Pillow)
  tools/live_probe.py    canlı prova (Glimmer + Spark süreleri)
  RESULTS.md             koşu sonuçları, bulgular
```

### Fixture görselleri

| Dosya | Amaç |
|---|---|
| `safe_table.jpg`, `.png`, `.webp`, `image.jpg` | `ready`; `image.jpg` öneksiz kamera dosyası gibi davranır |
| `scissors_table.jpg` | `ready`, `excluded: h_scissors` |
| `pair_table.jpg` | `ready`, yalnız `m_cup_pair` |
| `unsafe_table.jpg` | `rejected`, `UNSAFE_OBJECT` |
| `unknown_table.jpg`, `invalid_table.jpg`, `timeout_table.jpg` | `manual_required` (sırasıyla `UNKNOWN_OBJECT`, `INVALID_MODEL_OUTPUT`, `MODEL_UNAVAILABLE`) |
| `safe_badtype.gif` | hatalı tür → 415 |
| `safe_fake.jpg` | uzantısı JPEG, içeriği metin → 415 (gerçek çözme kontrolü) |
| `safe_oversize.jpg` | 5 MiB üstü → 413 (dolgu sıfır, git'te küçük) |

Mock modda sonucu yalnız dosya adı öneki belirler. Görseller canlı model kalitesinin kanıtı değildir.

## Kurulum

Python 3.12 (backend ile aynı). Testler backend'i kendisi başlatır; backend'in sanal ortamı `backend\.venv` içinde kurulu olmalıdır (bkz. `backend/README.md`).

```powershell
cd qa
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
```

Test sunucusu her zaman `backend\.venv` yorumlayıcısıyla açılır. Başka bir yerdeyse:

```powershell
$env:QA_BACKEND_DIR="C:\yol\onelittlestep\backend"
$env:QA_BACKEND_PYTHON="C:\yol\onelittlestep\backend\.venv\Scripts\python.exe"
```

Testler `backend\.env` dosyasını kullanmaz: her sunucu `APP_MODE=mock`, geçici `SQLITE_PATH`, sabit kodlar (`246810` öğretmen, `135790` veli, `DENIZ2026` davet) ve yüksek hız sınırıyla açılır. Kodlar `$env:QA_TEACHER_CODE`, `$env:QA_PARENT_CODE`, `$env:QA_INVITE_CODE` ile değiştirilebilir.

## Çalıştırma

API kabul testleri (mock):

```powershell
python -m pytest api -q
```

Arayüz testleri (mock). Önce frontend derlenir, backend bu klasörü aynı origin'den sunar:

```powershell
cd ..\frontend
npm ci
npm run build
cd ..\qa
python -m pytest e2e -q
```

Derlenmiş arayüz başka yerdeyse `$env:QA_FRONTEND_DIST="..\frontend\dist"`. Klasör yoksa e2e testleri atlanır. Tarayıcıyı görmek için `python -m pytest e2e --headed --slowmo 300`.

Hepsi:

```powershell
python -m pytest -q
```

Harici bir sunucuya (ör. tünel) yalnız durumdan bağımsız testleri koşmak için:

```powershell
$env:QA_BASE_URL="https://ornek.trycloudflare.com"
python -m pytest api -q
Remove-Item Env:QA_BASE_URL
```

`fresh` işaretli testler (temiz haftalık geçmiş isteyenler) bu durumda atlanır.

## Canlı prova

Backend live modda, anahtar yalnız sunucu ortamında:

```powershell
python tools\live_probe.py --base http://127.0.0.1:8000 --parent-code <PARENT_CODE>
```

Çıktıdaki süreleri ve `source` / `analysis_source` işaretlerini `RESULTS.md` içinde "live" bölümüne yazın. Anahtar değerlerini rapora yazmayın.

## Fixture görsellerini yeniden üretme

```powershell
python tools\make_photos.py
```

## Entegrasyon dalı

```powershell
git fetch origin
git switch -c verify/integration origin/main
git merge --no-ff origin/feat/backend
git merge --no-ff origin/feat/frontend
git checkout origin/qa/e2e -- qa
git commit -m "qa: entegrasyon için qa/ içeriği"
git push -u origin verify/integration
```

Dal zaten varsa zorla güncellenmez; `verify/integration-2` gibi yeni bir dal açılır.
