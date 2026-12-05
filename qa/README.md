# OneLittleStep · QA

Sözleşme v5.3'e (giriş v4) dayalı, uygulamadan bağımsız kabul testleri. Komutlar `qa/` dizininde çalıştırılır; Windows PowerShell ve macOS/Linux (zsh/bash) karşılıkları verilmiştir.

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
  tools/live_probe.py    canlı prova (Glimmer + Spark süreleri, v5 etkinlik denetimi, öğretmen notu, kalem kutusu)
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
| `open_table.jpg` | `ready`, dinamik adaylar (`d_mock_1` "Oyuncak dinozor", `d_mock_2` "Tahta kaşık"), `excluded: size_small` "Kalem" (v3.1) |
| `gen_table.jpg` | `safe_` adayları; plan Spark'ın sabit etkinliği (`gen_play` "İçine, dışına", alternatif `gen_imitation`) (v5) |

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

macOS/Linux:

```bash
cd qa
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
```

Testler `backend/.env` dosyasını kullanmaz. Her sunucu şu ayarlarla açılır: `APP_MODE=mock`, geçici `SQLITE_PATH`, `MAIL_MODE=console`, `DEMO_MODE=true`, `APP_PUBLIC_URL` = test sunucusunun adresi, yüksek hız sınırı.

**Giriş (sözleşme v4):** sabit kodlar yok.
- Yardımcı girişler `POST /auth/demo` ile yapılır (`{"account": "parent" | "teacher" | "admin"}`).
- Mail kodu ve davet bağlantıları `GET /test/outbox`'tan okunur (yalnız mock).
- Yeni veli, demo öğretmenin daveti kabul edilerek oluşturulur (`lib/api.py`: `register`, `new_parent`).
- Demo hesapları: `ayse@demo.test` (veli, Deniz), `elif@demo.test` (öğretmen), `yonetici@demo.test` (yönetici). Diğer merkez: `diger@demo.test`, `diger-yonetici@demo.test`.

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

Sunucuda `DEMO_MODE=true` olmalıdır (varsayılan giriş `--login demo`). Demo kapalıysa `--login email --email <veli> [--teacher-email <öğretmen>]` kullanılır: betik kodu ister, kodu gelen kutusundan yazarsınız.

```powershell
# sentetik fotoğraflar + iki not (Glimmer, Spark süreleri)
python tools\live_probe.py --base https://app.onelittlestep.app
# gerçek fotoğraf: adaylar, renk, boyut, elenenler, tek plan
python tools\live_probe.py --base https://app.onelittlestep.app --photo masa.jpg --skip-notes
# v5: aynı masayla art arda 8 plan (hedef ≥ 4, yaklaşım ≥ 4, yasak terim, malzeme, hitap, V5-1 eşleştirme, V5-2 boyut)
python tools\live_probe.py --base https://app.onelittlestep.app --photo masa.jpg --v5-plans 8
# v5.1: öğretmen renk notu → Deniz true, Ela false, 3 not sonra false (kırmızı + mavi malzemeli masa)
python tools\live_probe.py --base https://app.onelittlestep.app --photo renkli_masa.jpg --v5-note
# L-3b: kapalı kalem kutusu aday olmalı
python tools\live_probe.py --base https://app.onelittlestep.app --photo kalem_kutusu.jpg --pencil
```

macOS/Linux: `.venv/bin/python tools/live_probe.py …` (aynı seçenekler).

Betik canlı veritabanına yazar (planlar, sonuçlar, Deniz'e öğretmen notları, `--v5-note` ile Ela'ya "Ela'nın Velisi (QA)"). Sahne öncesi yedeğe dönülebilir.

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
git checkout origin/qa/v5 -- qa
git commit -m "qa: entegrasyon için qa/ içeriği"
git push -u origin verify/integration
```

Dal zaten varsa zorla güncellenmez; `verify/integration-2` gibi yeni bir dal açılır.
