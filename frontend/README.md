# OneLittleStep · Frontend

React + Vite + TypeScript ile yazılmış mobil PWA. Veli ve öğretmen rolleri aynı uygulamada çalışır.
Komutlar Windows PowerShell içindir. Tüm komutlar `frontend/` dizininde çalıştırılır.

Gereken sürüm: Node 20 veya üstü (Node 24 ile denendi).

## Kurulum

```powershell
cd frontend
npm ci
```

## 1 · Mock ile demo (backend gerekmez)

```powershell
npm run dev
```

Tarayıcıda `http://localhost:5173` açılır. Mock istemcisi sözleşme v3'ü tarayıcıda taklit eder: durum kodları, hata gövdesi, dosya adı önekleri, mock not analizi ve deterministik seçim kuralı backend ile aynıdır. Katalog doğrudan `../backend/content/*.v1.json` dosyalarından okunur. Veriler tarayıcının `localStorage` alanında tutulur.

| Rol | Kod |
|---|---|
| Öğretmen | `246810` |
| Demo veli (Ayşe Hanım) | `135790` |
| Davet kodu (`s_demo`, Deniz) | `DENIZ2026` |
| Davet kodu (`s_demo2`, Ela; hazır velisi ve denemesi yok) | `ELA2026` |

Bu kodlar `backend/.env.example` ile aynıdır; mock ve canlı (backend `APP_MODE=mock`) aynı kodlarla denenebilir.

Kodları değiştirmek için `.env.local` dosyasına `VITE_MOCK_TEACHER_CODE`, `VITE_MOCK_PARENT_CODE`, `VITE_MOCK_INVITE_CODE` ve `VITE_MOCK_INVITE_CODE_2` yazın (bkz. `.env.example`).

Kayıt bağlantısı: `http://localhost:5173/kayit?davet=DENIZ2026`

**Mock test kancaları**
- Fotoğraf dosya adı öneki: `safe_`, `scissors_`, `pair_`, `unsafe_`, `unknown_`, `invalid_`, `timeout_`, `open_` (v3.1: katalog dışı `d_mock_1` "Oyuncak dinozor" ve `d_mock_2` "Tahta kaşık"; "Kalem" güvenlik için dışarıda). Önek yoksa `safe_` gibi davranır.
- Not analizi: "kendi", "tek başına" → `independent`; "gösterdim", "yardım" → `assisted`; "yapamadı", "istemedi" → `not_done`; hiçbiri → `unclear`.
- `X-Test-Fault`: adres çubuğuna `?test_fault=spark_timeout` (ya da `spark_invalid`, `spark_unauthorized`) ekleyin. Değer o sekmede plan ve not isteklerine başlık olarak eklenir. Kaldırmak için `?test_fault=` kullanın.
- Demo verisini sıfırlamak için Profil sayfasındaki "Demo verisini sıfırla" bağlantısını kullanın (yalnız mock modunda görünür).

## 2 · Canlı API ile entegrasyon

Backend `http://localhost:8000` adresinde çalışırken:

```powershell
npm run dev:live
```

Vite, `/api` isteklerini `http://localhost:8000` adresine iletir. Farklı bir adres için:

```powershell
$env:VITE_API_PROXY_TARGET="http://localhost:9000"
npm run dev:live
```

Backend'in `APP_ORIGIN` listesinde `http://localhost:5173` bulunmalıdır.

## 3 · Telefonda deneme (Cloudflare Quick Tunnel)

Kamera, sesle dikte ve "Ana ekrana ekle" için HTTPS gerekir. `vite.config.ts` dosyasında `server.host: true` ve `server.allowedHosts: ['.trycloudflare.com']` ayarlıdır.

Mock ile, yalnız Vite:

```powershell
npm run dev
cloudflared tunnel --url http://localhost:5173
```

Canlı API ile, Vite üzerinden (Vite `/api`'yi backend'e iletir):

```powershell
npm run dev:live
cloudflared tunnel --url http://localhost:5173
```

Bu durumda tünel adresini (`https://xxxx.trycloudflare.com`) backend'in `APP_ORIGIN` listesine ekleyip backend'i yeniden başlatın.

Dağıtımda tünel yalnız FastAPI portuna (8000) gider ve FastAPI derlenmiş arayüzü aynı adresten sunar (aşağıya bakın).

## 4 · Üretim derlemesi

```powershell
npm ci
npm run build
```

Çıktı `frontend/dist/` dizinine yazılır. Varsayılan derleme `live` modundadır: mock kodu pakete girmez, API istekleri göreli `/api/v1` yoluyla aynı adrese gider. Backend bu dizini `FRONTEND_DIST` ile sunar ve SPA yollarını (`/kayit?davet=…` gibi) `index.html` ile karşılar.

Derlemeyi yerelde denemek için:

```powershell
npm run preview
```

Backend olmadan, mock modunda üretim derlemesi (ör. tünelle PWA kurulumunu denemek için):

```powershell
npm run build:mock
npm run preview
```

## Diğer komutlar

```powershell
npm test            # mock istemcisinin birim testleri (vitest)
npm run typecheck   # TypeScript denetimi
npm run icons       # PWA ikonlarını yeniden üretir (public/icons)
```

## Ayarlar

| Ayar | Açıklama |
|---|---|
| `VITE_API_MODE` | `mock` veya `live`. Belirtilmezse `npm run dev` için mock, `dev:live` ve `build` için live kullanılır |
| `VITE_APP_NAME` | Marka adı, varsayılan `OneLittleStep`. Ekranda "One Little Step" olarak yazılır |
| `VITE_API_PROXY_TARGET` | Geliştirmede `/api` vekil adresi, varsayılan `http://localhost:8000` |
| `VITE_MOCK_*` | Yalnız mock modunda geçerli giriş ve davet kodları |

Hiçbir ayar gizli anahtar içermez. API anahtarları yalnız backend'dedir.

## PWA ve önbellek

- Service worker yalnız üretim derlemesinde kaydedilir.
- Yalnız statik kabuk (JS, CSS, ikonlar, manifest) önbelleğe alınır. `/api` istekleri, fotoğraflar ve oturum yanıtları önbelleğe alınmaz, her zaman ağdan gelir.
- `index.html` için önce ağa gidilir.
- Önbellek adı her derlemede değişir, eski önbellekler silinir.
- Çevrimdışıyken ekranın üstünde bir uyarı görünür.

## Fotoğraf

İki ayrı giriş vardır:
- "Fotoğraf çek": `capture="environment"` ile kamerayı açar.
- "Galeriden yükle": `capture` olmadan galeriyi ya da dosya seçiciyi açar.

5 MiB'ı aşan bir fotoğraf, gönderilmeden önce tarayıcıda küçültülüp JPEG olarak yeniden kodlanır. Dosya adı ve test öneki korunur. Küçültülemezse dosya olduğu gibi gider ve sunucu 413 döner.

## Dizin yapısı

```
src/api/        sözleşme tipleri, istemci (mock/live), uç noktalar
src/mock/       mock sunucu, seçim kuralı, not analizi, birim testleri
src/pages/      ekranlar (her ekran bir dosya)
src/components/ ortak bileşenler (logo, illüstrasyon, rapor, gezinme)
src/state/      oturum, etkinlik akışı, palet
src/lib/        etiketler, tarayıcı API kancaları, fotoğraf küçültme
```
