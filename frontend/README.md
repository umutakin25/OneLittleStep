# OneLittleStep · Frontend

React + Vite + TypeScript ile yazılmış mobil PWA. İşletme yöneticisi, öğretmen ve veli rolleri aynı uygulamada çalışır; herkes e-postasına gelen 6 haneli kodla girer (sözleşme v4). Etkinlik kartı sözleşme v5'e göredir (başlık, yaklaşım etiketi, "Öğretmeninizin notuna göre" rozeti).

**Üretim adresi:** https://app.onelittlestep.app. Backend derlenmiş arayüzü aynı adresten sunar (Cloudflare Tunnel servisi); ayrıntı `backend/README.md`'de.

**Giriş (v4):** e-posta → "Kod gönder" → e-postaya gelen 6 haneli kod. Sabit kod ya da QR yok. Yönetici öğretmenleri, öğretmen kendi öğrencilerinin velilerini kişiye özel davet bağlantısıyla ekler. Sunucuda `DEMO_MODE=true` ise giriş ekranında "Demo hesapları" ile hazır hesaplara tek dokunuşla girilir (hesaplar aşağıdaki tabloda).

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

Tarayıcıda `http://localhost:5173` açılır. Mock istemcisi sözleşmeyi (v4 giriş ve davetler, v5 için `gen_` öneki) tarayıcıda taklit eder: durum kodları, hata gövdesi, dosya adı önekleri, mock not analizi ve deterministik seçim kuralı backend ile aynıdır. Katalog doğrudan `../backend/content/` altındaki dosyalardan okunur (malzeme, tehlike, yöntem ve ön tanıma `*.v1.json`; 10 hedef `goals.v2.json`). Veriler tarayıcının `localStorage` alanında tutulur.

**Giriş (mock):** e-posta → "Kod gönder" → kod. Kayıtlı adreslere gelen kod her zaman `000000`'dır. Kayıtlı olmayan adres için de "kod gönderildi" görünür ama kod çalışmaz.

Demo hesapları (mock'ta ve backend seed'inde aynı adresler):

| Rol | E-posta |
|---|---|
| Yönetici (Merkez Yöneticisi, Demo Rehabilitasyon Merkezi) | `yonetici@demo.test` |
| Öğretmen (Elif Hanım; öğrencileri Deniz ve Ela) | `elif@demo.test` |
| Veli (Ayşe Hanım, Deniz'in velisi) | `ayse@demo.test` |

Giriş ekranının altındaki "Demo hesapları" bağlantıları (`POST /auth/demo`) bu üç hesaba tek dokunuşla oturum açar. Gizlemek için `.env.local` dosyasına `VITE_MOCK_DEMO_MODE=false` yazın.

**KVKK onayı (mock):** Seed hesaplarında onay başta yoktur; kodla ya da demo girişiyle giren herkes önce `/onay` ekranına düşer (aydınlatma metni + veli için açık rıza, öğretmen/yönetici için taahhüt). Metin `../backend/content/kvkk.v1.json` dosyasından okunur (`GET /kvkk`). Onay verilene kadar korumalı uçlar `403 consent_required` döner ve istemci `/onay`'a yönlendirir. Aydınlatma metninin tamamı oturumsuz `/kvkk` adresindedir. Onayı sıfırlamak için Profil'deki "Demo verisini sıfırla"yı kullanın.

**Davet (mock):** Öğretmen Ela için "Veli davet et" ya da yönetici "Öğretmen davet et" ile bir adres girer; yanıttaki bağlantı (`/davet/{token}`) ekranda görünür ve "Bağlantıyı paylaş" ile paylaşılır. Gönderilen mailler (kod ve davetler) `GET /api/v1/test/outbox` karşılığı olarak mock veritabanında tutulur. Davetle oluşan hesap da sonraki girişlerde `000000` ile girer.

Sınırlar mock'ta da uygulanır: kod 10 dakika geçerli ve tek kullanımlık, 5 yanlış denemede geçersiz; aynı adrese 15 dakikada en fazla 3 kod (aşılırsa 429).

**Mock test kancaları**
- Fotoğraf dosya adı öneki: `safe_`, `scissors_`, `pair_`, `unsafe_`, `unknown_`, `invalid_`, `timeout_`, `open_` (v3.1: katalog dışı `d_mock_1` "Oyuncak dinozor" ve `d_mock_2` "Tahta kaşık"; "Kalem" güvenlik için dışarıda), `gen_` (v5: adaylar `safe_` ile aynı; plan sabit etkinlik `g_concepts` / `gen_play` "İçine, dışına", "Başka yöntem dene" → `gen_imitation` "Benim yaptığımı yap"). Önek yoksa `safe_` gibi davranır.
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

## 3 · Yerel geliştirme: telefonda deneme (Cloudflare Quick Tunnel)

Bu bölüm yalnız yerel geliştirme içindir; üretim adresi https://app.onelittlestep.app kalıcı Cloudflare Tunnel ile çalışır. Kamera, sesle dikte ve "Ana ekrana ekle" için HTTPS gerekir. `vite.config.ts` dosyasında `server.host: true` ve `server.allowedHosts: ['.trycloudflare.com']` ayarlıdır.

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

Üretimde (`app.onelittlestep.app`) tünel yalnız FastAPI portuna (8000) gider ve FastAPI derlenmiş arayüzü aynı adresten sunar (aşağıya bakın).

## 4 · Üretim derlemesi

```powershell
npm ci
npm run build
```

Çıktı `frontend/dist/` dizinine yazılır. Varsayılan derleme `live` modundadır: mock kodu pakete girmez, API istekleri göreli `/api/v1` yoluyla aynı adrese gider. Backend bu dizini `FRONTEND_DIST` ile sunar ve SPA yollarını (`/davet/{token}` gibi) `index.html` ile karşılar.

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
| `VITE_MOCK_DEMO_MODE` | Yalnız mock: `false` ise "Demo hesapları" gizlenir (`GET /health` `demo_mode: false`) |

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
