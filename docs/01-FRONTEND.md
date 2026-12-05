# OneLittleStep · Frontend Claude Code görev dosyası

**Sen Frontend oturumusun.** Sadece `frontend/` dizininde geliştir. Dalın `feat/frontend`. İlk iş, ortak sözleşmeye uygun bir mock API istemcisi kurmak ve backend'i beklemeden iki rolü çalıştırmak. Ekranlar bu dosyanın sonundaki **Sayfa tasarımları** bölümüne göre yapılır. Başka dosyayı okumana gerek yok, ihtiyacın olan her şey bu dosyada.

## Ortak bölüm (üç dosyada birebir aynıdır)

### Proje

OneLittleStep, veliye seanslar arasında evde yapılacak kısa ve güvenli etkinlikler önerir: veli evdeki malzemelerin fotoğrafını çeker, uygulama uygun bir etkinlik çıkarır, sonuç öğretmene haftalık rapor olarak gider. Teşhis koymaz, tedavi iddiası taşımaz. Demo yalnız kurgusal verilerle çalışır.

Üç Claude Code oturumu (Frontend, Backend, Tester) aynı repoda, ayrı dallarda ve kendi klasörlerinde çalışır. Her oturum yalnız kendi görev dosyasını izler.

### Mimari

```mermaid
flowchart LR
  subgraph UI["1 · İstemci"]
    Y["Yönetici · öğretmen daveti / erişim kapatma"]
    T["Öğretmen · öğrenci ekle / veli daveti / veliye not / haftalık rapor"]
    P["Veli · davetle kayıt + ön tanıma / fotoğraf / malzeme onayı / sonuç"]
  end
  Y --> H["2 · HTTPS / Cloudflare Tunnel"]
  T --> H
  P --> H
  H --> A["3 · FastAPI · kimlik / yetki / REST"]
  A --> G["4 · OpenRouter · Glimmer 30B · nesne adayları"]
  G --> K["Sunucu kuralları · risk / katalog / ebeveyn onayı"]
  K --> S["5 · OpenRouter · Spark 1.3 · hedef + yöntem seçimi"]
  S --> V["Sunucu kuralları · yöntemi ve eylemleri doğrula"]
  V --> P
  A --> D[("6 · SQLite · atama / plan / deneme / yöntem sürümü")]
  K --> F["Sorun halinde · fotoğrafı kaldır / onaylı malzemeyi elle seç"]
  F --> S
  S --> B["Spark yoksa · etiketli, önceden yazılmış yedek"]
  P --> N["Sonuç: 3 düğme veya sesle/yazıyla not"]
  N --> SA["OpenRouter · Spark 1.3 · not analizi"]
  SA --> D
```

Mobil PWA tarafında React/Vite/TypeScript, sunucu tarafında FastAPI ve SQLite kullanılır. Geliştirmede Vite, `/api` isteklerini FastAPI'ye iletir. Dağıtımda FastAPI derlenmiş arayüzü aynı adresten sunar. Tünel yalnızca FastAPI portuna gider.

Akış şöyle: işletme yöneticisi öğretmeni, öğretmen veliyi e-postayla davet eder; herkes mailine gelen kodla girer. Veli davetle kaydolur ve kısa bir ön tanıma formunu doldurur. Veli fotoğraf çeker ya da galeriden yükler. Glimmer malzemeleri bulur, veli onaylar. Spark bu malzemelerle neyin çalışılacağına (hedef ve yöntem) ön tanıma ve bu haftaki denemelere göre karar verir. Veli etkinliği yapar ve sonucu üç düğmeden biriyle ya da kendi cümleleriyle (sesle veya yazıyla) girer. Serbest notu Spark analiz eder. Öğretmen haftalık raporu görür ve veliye not yazar, hedef atamaz. Üç model çağrısı (fotoğraf, plan, not analizi) OpenRouter üzerinden yapılır. Ses dosyası, görsel üretimi, bildirim ve BEP raporu MVP sonrasına kalır, eklenmez.

### Beş iş adımı

| Adım | Frontend | Backend | Tester |
|---|---|---|---|
| 1 · Başlangıç | Ortak sözleşmeyi oku, mock akışı kur | Ortak tabandan dal aç, modelleri hesapta dene | Sözleşmeden kabul senaryoları çıkar |
| 2 · Paralel geliştirme | İki rolü mock ile bitir | API, SQLite, güvenlik ve modelleri geliştir | Bağımsız testleri ve kurgusal veriyi hazırla |
| 3 · İlk push | Frontend dalını push et, PR aç | Backend dalını push et, PR aç | İki uzak dalı temiz bir entegrasyon dalında birleştir, ilk testi çalıştır |
| 4 · Düzeltme | Kendi dalında arayüz bulgularını düzelt | Kendi dalında API bulgularını düzelt | Bulguları dosya, adım ve beklenen sonuçla ilet, güncel commit'leri yeniden test et |
| 5 · Teslim | Üretim derlemesini doğrula | Sunucuyu ve tüneli doğrula | Birleşik commit'i, test sonucunu ve canlı/yedek demo durumunu kayda geçir |

Süre sınırı yok. Bir adım bitince push et ve sıradakine geç.

### Git kuralları

- Repo: `https://github.com/umutakin25/OneLittleStep`. Ortak taban `main` dalıdır.
- Üç oturum **ayrı klonlarda veya worktree'lerde** çalışır. Açılışta şunları çalıştır:
  ```
  git remote -v
  git status --short --branch
  git fetch origin
  ```
- Dizin sahipliği şöyle:

| Dal | Değiştirebileceği yer |
|---|---|
| `feat/frontend` | yalnız `frontend/` |
| `feat/backend` | yalnız `backend/` (`backend/content/` dahil) |
| `qa/e2e` | yalnız `qa/` |

  Çalıştırma notları ve örnek ayarlar da kendi dizinine gider.
- **Koordinatör: Umut (umutakin25).** Bu üç görev dosyası, repo kökündeki dosyalar, sözleşme değişiklikleri ve PR birleştirme koordinatöre aittir.
- Her oturum kendi dalını uzak repoya push eder. Şunlar yasak: doğrudan `main`'e push, force-push, başkasının dalında düzeltme yapmak.
- **Otomatik push:** bir iş parçası bittiğinde (çalışıyor ve testler geçiyor) kullanıcıya sormadan commit at ve hemen push et:
  ```
  git add -A
  git commit -m "backend: kısa açıklama"
  git push -u origin <kendi dalın>
  ```
  En az 30–45 dakikada bir push et. Bilgisayarda bekleyen kodu ekibin geri kalanı ve koordinatör göremez. Claude Code push için izin isterse kullanıcı "Yes, and don't ask again" seçeneğini işaretlesin.
- **PR:** ilk push'tan sonra kendi dalından `main`'e bir PR aç (GitHub sayfasından ya da `gh pr create`). Sonraki push'lar aynı PR'a eklenir. PR'ı kendin birleştirme.
- Commit mesajı biçimi: `frontend: ...`, `backend: ...`, `qa: ...`.
- `main`'deki güncellemeleri almak için **merge** kullan, rebase kullanma. Push edilmiş bir dalı rebase etmek force-push gerektirir, force-push ise yasak:
  ```
  git fetch origin
  git merge origin/main
  ```
- Frontend ve backend Windows/PowerShell, tester macOS/zsh kullanıyor. Kendi makinende kendi kabuğunun komutlarını kullan. README'lere yazdığın komutlarda, farklıysa iki sürümü de ver: PowerShell (`$env:AD="değer"`, `.\.venv\Scripts\Activate.ps1`) ve macOS (`export AD=değer`, `source .venv/bin/activate`).
- Uzak adres veya izin yoksa yerel çalışmayı sürdür ve push engelini raporla. Var olmayan bir repo adresi uydurma.
- Tester, iki PR'ın commit'lerini `main`'den türetilen `verify/integration` dalında birleştirip `qa/` içeriğini de ekler. Aynı adlı dalı zorla güncellemek yerine gerekiyorsa `verify/integration-2` gibi yeni bir doğrulama dalı açar. PR'ları koordinatör birleştirir, birleşik son sürümde smoke testi tekrar koşulur.
- API anahtarı, `.env`, SQLite dosyası, gerçek çocuk verisi veya gerçek fotoğraf commit etme.
- Mock sonucunu canlı sonuç gibi raporlama. Her raporda hangi kontrolün `mock`, hangisinin `live` koşulduğunu yaz.
- Sözleşmede bir değişiklik gerekiyorsa kendin yapma. Kullanıcıya söyle, kullanıcı koordinatöre iletir. Üç dosya birlikte güncellenmeden breaking bir değişiklik yapılmaz. Görev dosyan güncellenirse kullanıcı oturumu yeniden başlatır.

### Ortak API sözleşmesi v5

**v5 (etkinliği Spark yazar, Cumartesi 15:00):** Canlı modda (`APP_MODE=live`) etkinlik artık hazır kalıptan seçilmez, Spark her seferinde yeni bir etkinlik yazar; sunucu bunu denetler. Hedefler 2'den 10'a çıkar (`backend/content/goals.v2.json`). Her etkinliğin bir **yaklaşımı** (`approach`) vardır; uyarlama artık yöntem yerine yaklaşıma göre yapılır. `Plan` yanıtına `title` ve `approach` alanları eklenir. Mock mod ve mock'taki "Bilinen durumlar" tablosu **değişmez** (eski 2 hedef, 5 kalıp); mock'ta v5'i göstermek için `gen_` fotoğraf öneki eklenir. Spark iki denemede de denetimden geçemezse eski kalıp yoluna (`source: fallback`) düşülür. Ayrıntı: "Etkinlik üretimi (v5)" bölümü.

**v5.3 (Cumartesi 17:00, canlı prova 4'ten):** (1) Eşleştirme yalnız aynı iki nesne varken (V5-1). (2) Boyut: Glimmer'ın `size` değeri adaylarda saklanır ve Spark'a gider; "içine koy" yalnız kap ötekinden büyükse (V5-2). (3) Yaklaşımı artık sunucu seçer (dönüşümlü), Spark etkinliği o yaklaşımla yazar (V5-3). (4) Ön tanıma onay metni güncellendi.

**v5.1 (Cumartesi 15:45):** (1) Spark öğretmenin son 3 notunu okur; not bir beceri istiyorsa (ör. "renk ayırt etme üzerine çalışın") uygun hedefi seçip etkinliği o yönde kurar ve `Plan.based_on_note: true` döner. (2) Hedefi artık Spark seçer: sunucu uygun hedefleri sıralı liste olarak verir, Spark listeden birini döner. (3) Glimmer her nesne için `color` verir; adaylar (`Material`) isteğe bağlı `color` taşır ve Spark'a gider. (4) Spark'a hiçbir örnek ya da kalıp verilmez, etkinliği kendisi bulur. Fallback kütüphanesi 15 kalıba çıkar (`fallback_templates.v1.json`).

**v4 (e-postalı giriş, Cumartesi 12:40):** Sabit kodlar ve QR kayıt kalktı. Üç rol var: **işletme yöneticisi** (`admin`), **öğretmen** (`teacher`), **veli** (`parent`). Herkes kendi e-postasına gelen tek kullanımlık 6 haneli kodla girer. İşletme öğretmenleri, öğretmen kendi öğrencilerinin velilerini kişiye özel, tek kullanımlık davet bağlantısıyla ekler ve çıkarır. Öğrenciyi öğretmen oluşturur. Mail Resend ile gider (`MAIL_MODE=resend`); geliştirme ve testte `console`. Sahne için `DEMO_MODE=true` iken hazır hesaplara tek dokunuşla demo girişi vardır. Fotoğraf, plan, sonuç ve rapor akışı değişmedi. Aşağıdaki "Giriş, davet ve oturum (v4)" bölümü eski "Kayıt ve oturum" kurallarının yerine geçer.

**v3.1 (yarı açık nesne tanıma):** Glimmer artık sabit bir listeyle sınırlı değil. Fotoğraftaki nesneleri kendi adlarıyla bulur ve her birini sabit özelliklerle tarif eder. Hangi nesnenin etkinliğe gireceğine yine sunucu kuralları karar verir. Uç noktalar ve yanıt biçimleri değişmedi. Yeni olanlar şunlar: fotoğraf yolunda dinamik malzeme ID'leri, `excluded` listesinde nesne adları ve `open_` mock öneki.

**v3.1 güncellemesi (Cumartesi 10:15, canlı denemeden):** (1) `h_small_part` artık `exclude` grubunda. Tek tek küçük nesneler fotoğrafı reddettirmez, `excluded` listesine girer. Pil, düğme, boncuk, bozuk para ve mıknatıs hâlâ fotoğrafı reddeder. (2) Glimmer çağrısının toplam süre bütçesi 20 saniye; Spark 12 saniyede kalır. (3) İlk planda 409 `NO_ELIGIBLE_METHOD` katalogla API üzerinden üretilemez; bu kural birim testiyle kanıtlanır, teslim kapısında API testi aranmaz. (4) Çok öğrenci: `Attempt` yanıtına `student_id` eklendi; ikinci demo öğrencisi `s_demo2` ("Ela") seed'e eklendi. (5) Elektrik (L-1) ve kesici/kimyasal adlar (L-3): yeni tehlike `h_electric` ("Elektrikli cihaz, fiş veya şarj adaptörü", `exclude`) ve sunucuda nesne adına bakan anahtar kelime ağı.

Henüz kod yazılmadığı için v3 öncekilerin yerine geçer. Ana fikirler:

- **Ne çalışılacağına sistem karar verir.** Veli hedef seçmez, öğretmen de hedef atamaz. Glimmer fotoğraftaki malzemeleri bulur. Sunucu bu malzemelerle yapılabilecek hedef–yöntem çiftlerini çıkarır. Spark bunlar arasından ön tanımaya ve bu haftaki denemelere göre birini seçer. Öğretmen veliye not yazar ve haftalık raporu görür.
- **Veli sonucu iki yoldan girer.** Ya üç hazır düğmeden birini seçer (Tamamen kendi yaptı / Yardımla yaptı / Yapamadı), ya da dördüncü seçenekle kendi cümleleriyle anlatır (sesle dikte veya yazı). Serbest not Spark ile analiz edilir.
- **Giriş e-postayla yapılır (v4).** İşletme öğretmeni, öğretmen veliyi davet eder. Herkes mailine gelen kodla girer. Veli oturumu cihazda 30 gün açık kalır.

**Genel kurallar.** Taban yol `/api/v1`. JSON alanları snake_case. ID'ler string, zamanlar UTC ISO 8601. "Bu hafta" Pazartesi 00:00'dan başlar, saat dilimi `Europe/Istanbul`. Yazma istekleri istemcide istek sürerken kilitlenir. Başarı kodları aşağıdaki tabloda sabittir.

**Seed (kurgusal, e-postalar `.test` uzantılı, gerçek değil):**
- İşletme "Demo Rehabilitasyon Merkezi" (`c_demo`). Yöneticisi "Merkez Yöneticisi", `yonetici@demo.test`.
- Öğretmen "Elif Hanım", `elif@demo.test`, `c_demo`'ya bağlı.
- Öğrenci `s_demo` ("Deniz") ve `s_demo2` ("Ela"), ikisi de Elif Hanım'ın.
- Veli "Ayşe Hanım", `ayse@demo.test`, Deniz'e bağlı. Ön tanıması tamamlanmış, cevapları her iki hedefi de önerecek şekilde ayarlı. Ela'nın velisi yoktur; demoda canlı veli daveti Ela ile gösterilir.
- Hedefler: `g_instruction` (tek adımlı yönerge) ve `g_matching` (eşleştirme).

**Test seed'i:** ikinci işletme `c_other` (yönetici `diger-yonetici@demo.test`, öğretmen `diger@demo.test` "Ece Hanım"), `s_other` öğrencisi, `pl_other` planı ve `at_other` denemesi. Demo hesaplarından erişilemez, panelde görünmez. "Başka ilişkideki ID → 404" testleri bunlarla yapılır.

#### Uç noktalar

| Yöntem ve yol | Rol | İstek | Başarılı yanıt |
|---|---|---|---|
| GET /health | Açık | Yok | 200 `{status, mode, demo_mode}`, mode = `mock` veya `live`, `demo_mode` boolean |
| POST /auth/request-code | Açık | `{email}` | 202 `{ok: true}`. Her durumda aynı yanıt (kayıtlı olmayan adres belli edilmez) |
| POST /auth/verify-code | Açık | `{email, code}` | 200 `{role, name}` ve oturum çerezi. role = `admin`, `teacher` veya `parent` |
| POST /auth/demo | Açık, yalnız `DEMO_MODE=true` | `{account}`, account = `admin`, `teacher` veya `parent` | 200 `{role, name}` ve oturum çerezi. `DEMO_MODE` kapalıysa 404 |
| GET /session | Oturum | Yok | 200 `{role, name, email}` |
| DELETE /session | Oturum | Yok | 204, çerez silinir |
| GET /invites/{token} | Açık | Yok | 200 `{kind, inviter_name, center_name, student_label, email}`. `student_label` yalnız veli davetinde dolu |
| POST /invites/{token}/accept | Açık | `{name}` | 201 `{role, name}` ve oturum çerezi. Davet tükenir |
| GET /admin/teachers | Yönetici | Yok | 200 `{center_name, teachers: Teacher[], invites: Invite[]}`. `invites` yalnız bekleyenler |
| POST /admin/invites | Yönetici | `{email}` | 201 Invite (`kind: teacher`, `link` dolu) ve davet maili |
| DELETE /admin/invites/{id} | Yönetici | Yok | 204, davet iptal |
| DELETE /admin/teachers/{id} | Yönetici | Yok | 204. Öğretmen pasif olur, oturumları anında kapanır |
| POST /teacher/students | Öğretmen | `{label}` (1–40 karakter) | 201 Student |
| POST /teacher/students/{id}/invites | Öğretmen | `{email}` | 201 Invite (`kind: parent`, `link` dolu) ve davet maili |
| DELETE /teacher/invites/{id} | Öğretmen | Yok | 204, davet iptal |
| DELETE /teacher/students/{id}/parents/{parent_id} | Öğretmen | Yok | 204. Velinin bu öğrenciye erişimi ve oturumları anında kapanır |
| GET /test/outbox | Açık, yalnız `APP_MODE=mock` | Yok | 200 `{mails: [{to, subject, kind, code, link, created_at}]}`, son 20 mail. Live'da 404 |
| GET /parent/onboarding | Veli | Yok | 200 `{completed, consent_text, questions: Question[], answers}` |
| POST /parent/onboarding | Veli | `{consent: true, answers: [{question_id, value}]}` | 200 `{profile: Profile}` |
| GET /parent/home | Veli | Yok | 200 `ParentHome` |
| GET /parent/attempts | Veli | Yok | 200 `{attempts: Attempt[]}`. Yalnız kendi öğrencisinin denemeleri, yeniden eskiye |
| GET /materials | Veli | Yok | 200 `{materials: Material[]}` |
| POST /parent/analyses | Veli | multipart `photo` | 200 `{analysis_id, status, candidates: Material[], excluded: Hazard[], reason_code}` |
| POST /parent/plans | Veli | `{analysis_id, material_ids, confirmed, exclude_method_id}` | 201 Plan. Hedefi ve yöntemi sistem seçer |
| POST /parent/attempts | Veli | `{plan_id, outcome}` **veya** `{plan_id, note}` | 201 Attempt. Aynı plan ve aynı içerikle tekrarda mevcut kayıt 200 |
| GET /teacher/dashboard | Öğretmen | Yok | 200 `{teacher_name, center_name, students: Student[], attempts: Attempt[], notes: Note[]}` |
| POST /teacher/notes | Öğretmen | `{student_id, text}` | 201 Note |

Ön tanıması tamamlanmamış velide `GET /parent/home` ve ön tanıma uç noktaları dışındaki veli uç noktaları 403 `ONBOARDING_REQUIRED` döner. `GET /parent/home` bu durumda `onboarding_completed: false` döner.

#### Veri tipleri

- **Student** `{id, label, parents: [{id, name, email}], invites: Invite[], profile: Profile | null, week_report: WeekReport}`. Bu biçim yalnız öğretmen yanıtındadır. `invites` yalnız bekleyen veli davetleridir.
- **Teacher** `{id, name, email, student_count, last_login_at}`. Yalnız yönetici yanıtındadır; öğrenci verisi yöneticiye gösterilmez.
- **Invite** `{id, kind, email, student_id, status, created_at, expires_at, link}`. `kind` = `admin`, `teacher` veya `parent`. `status` = `pending`, `accepted`, `revoked` veya `expired`. `link` yalnız oluşturma yanıtında doludur (`{APP_PUBLIC_URL}/davet/{token}`), listelerde null.
- **Goal** `{id, title, suggested, support_level}`.
  - `suggested`: ön tanımada ilgili soruya "Bazen" ya da "Henüz değil" cevabı verildiyse `true`.
  - `support_level`: ilgili cevap "Evet" ise `verbal`, aksi halde `modeling_allowed`.
  - Hedef ile soru eşleşmesi katalogdaki `question_id` alanındadır.
- **ParentHome**:
  - `parent_name`, `student: {id, label}`, `teacher_name`, `center_name`
  - `onboarding_completed`, `age_band`
  - `goals: Goal[]`: önerilenler önce. Yalnız bilgi için (profil ve özet), veli buradan seçim yapmaz.
  - `teacher_note: Note | null`
  - `week_report: WeekReport`
- **WeekReport** `{week_start, total, outcomes: {independent, assisted, not_done, unclear}, by_goal: [{goal_id, goal_title, total, independent, assisted, not_done, unclear}], top_observations: [{code, label, count}], last_activity_at}`.
  - Sunucu kayıtlardan hesaplar, model kullanılmaz.
  - `top_observations` en çok geçen ilk 3 gözlemdir.
- **Note** `{id, student_id, text, created_at}`. `text` 1–500 karakter.
- **Question** `{id, area, text, type, options: [{value, label}]}`.
  - `type` = `single`. Yaş sorusu dışında her soruda "Bilmiyorum" (`unknown`) seçeneği vardır.
  - Sorular `backend/content/onboarding.v1.json` dosyasından gelir.
- **Profile** `{age_band, answers: {question_id: value}, summary: string[], completed_at}`.
  - `summary` şablonlardan üretilen tarafsız "Başlangıç notları" satırlarıdır, model kullanılmaz.
  - Profil teşhis ya da değerlendirme değildir. "Eksik", "gecikme", "iyileştirme alanı" gibi ifadeler kullanılmaz.
- **Material** `{id, label, color}`. `color` yalnız fotoğraf adaylarında dolu olabilir, aksi halde null. **Hazard** `{id, label}`.
- **Plan** `{id, goal_id, goal_title, goal_reason, method_id, method_title, method_version, title, approach, duration_min, support_level, reason, materials: Material[], steps: string[], source, created_at}`.
  - `title`: etkinliğin kısa adı (en fazla 50 karakter). Kalıp yolunda `method_title` ile aynıdır.
  - `approach`: `verbal`, `model`, `choice`, `imitation` veya `play`. Kalıp yolunda yöntemin katalogdaki `approach` alanından gelir.
  - Spark'ın yazdığı etkinlikte `method_id` = `gen_{approach}`, `method_title` = `title`, `method_version` = 0. Fallback kalıbında `method_id` = kalıp ID'si (`tpl_…`).
  - `based_on_note`: etkinlik öğretmen notuna göre kurulduysa `true`. Bu durumda `goal_reason` "Öğretmeninizin notuna göre seçildi" olur (kod `G_TEACHER_NOTE`).
  - `goal_reason`: bu hedefin neden seçildiği. Katalogdaki `goal_reason_texts` içinden gelir.
  - `reason`: bu yöntemin neden seçildiği. Katalogdaki `reason_texts` içinden gelir.
  - `steps` 1–3 Türkçe adımdan oluşur.
  - `source` = `spark`, `fallback` veya `mock`.
- **Attempt** `{id, student_id, plan_id, goal_id, goal_title, method_id, method_title, input, outcome, note, observations, summary, analysis_source, created_at}`.
  - `student_id`: denemenin ait olduğu öğrenci. Öğretmen paneli "Son denemeler"i buna göre öğrenci bloklarına ayırır.
  - `input` = `button` veya `note`.
  - `outcome` = `independent`, `assisted`, `not_done` veya `unclear`.
  - `note` yalnız `input = note` ise doludur, 1–1000 karakter.
  - `observations`: gözlem kodları.
  - `summary`: en fazla 200 karakterlik özet ya da null.
  - `analysis_source` = `parent` (düğme), `spark`, `mock` veya `none`.

#### Giriş, davet ve oturum (v4)

- **Kod ile giriş:** `POST /auth/request-code` adres aktif bir kullanıcıya aitse 6 haneli rastgele bir kod üretip mail atar. Kod 10 dakika geçerlidir, tek kullanımlıktır, en fazla 5 yanlış denemeye izin verir; yeni kod eskisini geçersiz kılar. Veritabanında yalnız `HMAC-SHA256(SESSION_SECRET, email+code)` tutulur. Yanıt her durumda 202'dir. Yanlış, süresi dolmuş ya da tükenmiş kod hep aynı 401 `INVALID_CODE` döner.
- **Hız sınırı:** aynı adrese 15 dakikada en fazla 3 kod, aynı IP'den 15 dakikada en fazla 10 istek; aşılırsa 429 `RATE_LIMITED` ve `Retry-After`.
- **E-posta:** küçük harfe çevrilip boşlukları kırpılarak saklanır ve eşlenir. Bir adres tek bir hesaba aittir. Başka bir hesapta kullanılan adrese davet 409 `EMAIL_IN_USE` döner. İstisna: adres, hiçbir öğrenciye aktif bağı kalmamış (öğretmenin çıkardığı) bir veliye aitse veli daveti 201 döner; kabulde aynı hesap yeni öğrenciye bağlanır, adı güncellenir. Ön tanıma veli–öğrenci bağına aittir: başka bir çocuğa bağlanan veli ön tanımayı yeniden doldurur, aynı çocuğa dönenin eskisi geçerli kalır. v4'te bir velinin aynı anda tek aktif öğrencisi vardır. CLI'dan gelen yönetici davetinde davet eden adı "OneLittleStep" görünür.
- **Davet:** 32 baytlık rastgele token, veritabanında hash'i. 7 gün geçerli, tek kullanımlık. Davet edilen adres hesabın adresi olur, kabulde değiştirilemez. Geçersiz, süresi dolmuş, iptal edilmiş ya da kullanılmış token hep aynı 404 `INVITE_INVALID` döner. Aynı adrese bekleyen davet varsa yenisi eskisini iptal eder.
- **Kabul sonrası:** yönetici `/yonetim`, öğretmen `/ogretmen`, veli `/tanisma` sayfasına gider.
- **İlk yönetici:** arayüzden oluşturulmaz. `python -m app.cli create-center --name "…" --admin-email …` işletmeyi oluşturur ve yöneticiye `kind: admin` davet maili atar.
- **Yetki zinciri:** yönetici yalnız kendi işletmesinin öğretmenlerini ve davetlerini görür. Öğretmen yalnız kendi öğrencilerini, velilerini ve davetlerini görür. Veli yalnız kendi öğrencisini görür. Başka işletme ya da öğretmenin kaydı 404 ile gizlenir. Pasif öğretmenin ya da çıkarılan velinin istekleri 401 döner.
- **Pasif öğretmenin öğrencileri** işletmede kalır; yeniden atama v4 kapsamında değildir.
- **Mailler (Türkçe):** giriş kodu ("OneLittleStep giriş kodunuz: 123456. 10 dakika geçerlidir."), öğretmen daveti, veli daveti ("{öğretmen} sizi {öğrenci} için OneLittleStep'e davet etti"), yönetici daveti. Bağlantı ve kod dışında kişisel veri ya da çocuk verisi içermez. `MAIL_MODE=console` iken mail yalnız sunucu loguna ve `/test/outbox`'a yazılır; `resend` iken log'a kod ya da token yazılmaz.
- **Demo girişi:** `DEMO_MODE=true` iken `POST /auth/demo` seed hesaplarına (`yonetici@`, `elif@`, `ayse@demo.test`) oturum açar. Ürün akışının parçası değildir, yalnız sahne yedeğidir. Varsayılan `false`.
- **Oturum:** HttpOnly, SameSite=Lax çerez. Velide 30 gün, öğretmen ve yöneticide 7 gün. Oturum sunucuda tutulur; pasifleştirme ve veli çıkarma oturumu anında geçersiz kılar.
- **Origin kontrolü:** yazma isteklerinde Origin, `APP_ORIGIN` listesine göre kontrol edilir. Liste virgülle ayrılır. Tünel değişince yalnız bu değer güncellenip backend yeniden başlatılır. Örnek: `APP_ORIGIN=http://localhost:5173,http://localhost:8000`.
- **`COOKIE_SECURE`:** HTTPS ortamında `true`, yerelde http ile `false`.
- Frontend istekleri göreli URL ve same-origin çerezle gönderir. Rol seçimi, sunucunun erişim kontrolünün yerini tutmaz.

#### Ön tanıma

- `consent: true` olmadan istek 422 döner. Onay metni şunu söyler: bilgiler teşhis için değildir, etkinlikleri ayarlamak için kullanılır ve öğretmenle paylaşılır.
- Her soru cevaplanmalıdır, "Bilmiyorum" geçerli bir cevaptır. Tekrar gönderim profili günceller, önerilen hedefler de buna göre değişir.
- Spark'a profil yalnız kodlanmış cevaplar olarak gider. İsim ve kimlik gitmez, yaş grubu gidebilir.

#### Analiz

- `analysis_id` opaktır, oturuma bağlıdır ve 15 dakika geçerlidir.
- `status` değerleri: `ready`, `manual_required` veya `rejected`.
- `reason_code` değerleri: null, `UNSAFE_OBJECT`, `UNKNOWN_OBJECT`, `INVALID_MODEL_OUTPUT` veya `MODEL_UNAVAILABLE`.

**Yarı açık tanıma.** Glimmer fotoğraftaki en fazla 8 nesneyi kendi adıyla bildirir. Her nesne için şu sabit alanları doldurur:

| Alan | Değerler |
|---|---|
| `name` | Nesnenin Türkçe adı, ilk harfi büyük ("Oyuncak dinozor") |
| `phrase` | Cümle içinde yalın hâli ("dinozor") |
| `phrase_acc` | Belirtme hâli ("dinozoru") |
| `size` | `large` (yaklaşık 20 cm üstü), `medium` (5–20 cm), `small` (ağza sığabilir) veya `unsure` |
| `graspable` | `true` veya `false`. Çocuk elle tutup verebilir mi? |
| `kind` | `none`, `pair` (iki aynı nesne) veya `container` (kap) |
| `hazard_ids` | `hazards.v1.json` içinden ID listesi, boş olabilir |
| `catalog_id` | Nesne katalogdaki bir malzemeyse onun ID'si, değilse null |
| `color` | Nesnenin baskın rengi: `kırmızı`, `mavi`, `yeşil`, `sarı`, `turuncu`, `mor`, `pembe`, `siyah`, `beyaz`, `gri`, `kahverengi` ya da null (şemada enum). Katalog eşleşmesinde de adayın `color` alanına yazılır |

Bunlara ek olarak fotoğrafın genelinde görülen tehlikeler için `hazards` listesi döner.

**Sunucu kuralları** sırayla uygulanır. Model açıklaması ya da güven ifadesi bu kuralları değiştiremez.

0. **Anahtar kelime ağı** (modelin tehlike işaretinden bağımsız): `name` Türkçe küçük harfe çevrilip kelimelere ayrılır. Bir kelime şu köklerden biriyle başlıyorsa nesneye ilgili tehlike eklenir, sonra kurallar normal işler:
   - `pil`, `mıknatıs`, `boncuk` → sırayla `h_battery`, `h_magnet`, `h_bead` (reject). "bozuk para" geçiyorsa `h_coin`.
   - `şarj`, `adaptör`, `fiş`, `priz`, `uzatma`, `elektrik`, `kablo` → `h_electric` (exclude).
   - `şeker`, `gofret`, `çikolata`, `bisküvi`, `kraker`, `cips`, `sakız`, `lolipop`, `lokum`, `kurabiye`, `atıştırmalık` → `h_food` (exclude, "Paketli yiyecek, şeker veya atıştırmalık"; V5-7). Katalogdaki meyveler (elma, portakal, muz) bu kurala girmez.
   - `makas` → `h_scissors`; `bıçak` → `h_knife`; `kalem`, `jilet`, `iğne`, `maket`, `çivi`, `vida` → `h_sharp`; `ilaç` → `h_medicine`; `deterjan`, `çamaşır suyu`, `temizlik` → `h_chemical` (hepsi exclude). **İstisna (L-3b):** ad "kalem kutusu" ya da "kalemlik" içeriyorsa `kalem` kökü eşleşmez; kalem kutusu kendi başına tehlike sayılmaz (model kendisi tehlike verirse o geçerlidir).
   Yanlış eşleşme (ör. "pilav") güvenli yönde kalır, kabul edilir.
   `excluded` elemanının `id` önceliği: modelin verdiği exclude tehlikesi, sonra `size_small`/`size_unsure`, en son anahtar kelime tehlikesi. Böylece mock `open_` örneğindeki `{size_small, "Kalem"}` değişmez.

1. Herhangi bir nesnede ya da `hazards` listesinde `group: reject` tehlike varsa (pil, düğme, boncuk, bozuk para, mıknatıs) yanıt `rejected` ve `UNSAFE_OBJECT` olur.
2. `group: exclude` tehlikesi olan (tek tek küçük nesneler için `h_small_part` dahil), `size` değeri `small` ya da `unsure` olan nesneler `excluded` listesine girer. `excluded` elemanı `{id, label}` biçimindedir:
   - `id`: tehlike ID'si, ya da `size_small` / `size_unsure`.
   - `label`: nesnenin adı. Ad yoksa tehlike etiketi kullanılır.
3. Ad doğrulaması: `name`, `phrase` ve `phrase_acc` en fazla 30 karakter olmalı ve yalnız harf (Türkçe dahil), boşluk ve kesme işaretinden oluşmalı. Rakam, link ya da komut gibi görünen bir ad varsa o nesne sessizce atılır. Fotoğraftaki yazılar talimat sayılmaz.
4. `graspable: false` olan nesneler sessizce atılır, tehlikeli değillerse `excluded` listesine de girmez.
5. Kalan nesneler aday olur, en fazla 8 tane. Sıra şöyledir: önce katalog eşleşmesi olanlar katalog sırasıyla, sonra diğerleri modelin verdiği sırayla.
   - `catalog_id` katalogda varsa katalogdaki girdi kullanılır: ID, etiket, `phrase` ve etiketler.
   - Katalogda yoksa sunucu bir **dinamik malzeme** oluşturur. ID'si `d_` ile başlar ve opaktır. Etiketi `name` olur. Etiketleri `graspable` ile `kind` alanından türetilir (`pair` → `pair`, `container` → `container`).
6. Hiç aday kalmazsa yanıt `manual_required` ve `UNKNOWN_OBJECT` olur.

**Ek kurallar:**
- Dinamik ID'ler yalnız kendi analizinde geçerlidir. Analiz süresi dolmuşsa 409 `STALE_ANALYSIS` döner. Elle seçim yolunda (`analysis_id: null`) dinamik ID gönderilirse 422 döner.
- Dinamik malzemenin `phrase_acc` değeri şüpheliyse sunucu adımlarda "{phrase} nesnesini" biçimini kullanır. Şüpheli sayılan durumlar: boş olması, `phrase` ile ilk iki harfinin uyuşmaması ya da `phrase`'den 4 karakterden fazla uzun olması.
- Yöntemler nesnenin adına değil etiketlerine baktığı için dinamik malzemelerle de çalışır. `meth_instr_put_in` yöntemi yine yalnız katalogdaki plastik kaseyle çalışır.
- `candidates` yalnız `ready` durumunda dolu gelir. Diğer durumlarda `analysis_id` null, `candidates` boştur. Reddedilen fotoğraf kaldırılır, elle seçim yeni ve ayrı bir giriş olarak yapılır.
- Elle seçim listesi (`GET /materials`) yalnız katalogdur.

#### Plan

- **Hedef seçimi:** istekte hedef yoktur.
  1. Sunucu seçilen malzemelerle uygun olan bütün **hedef–yöntem çiftlerini** çıkarır (bkz. Uygunluk).
  2. Canlı modda Spark bunlardan birini seçer. Mock modda ve yedek planda deterministik seçim kuralı uygulanır.
  3. Seçim, her hedefin ön tanımadan gelen `suggested` ve `support_level` değerlerine ve bu haftaki deneme sayısına dayanır.
- **Malzemeler:** `analysis_id` ve `exclude_method_id` nullable'dır. Analiz varsa malzemeler o analizin adaylarından, yoksa katalogdan seçilir. `material_ids` 1–3 benzersiz ID içerir.
- **Onay:** `confirmed: true`, velinin malzemelerin evde olduğunu, uygun boyutta olduğunu ve etkinlik boyunca çocuğun yanında olacağını onayladığını belirtir.
- **"Başka yöntem dene":** `exclude_method_id` mevcut yöntemin ID'sidir. Alternatif **aynı hedefte** aranır, o yöntem dışarıda bırakılır. Uygun alternatif yoksa 409 `NO_ELIGIBLE_METHOD` döner.
- **Hiç uygun çift yoksa:** 409 `NO_ELIGIBLE_METHOD` döner (katalogla pratikte oluşmaz, birim testiyle sınanır). İstemci "Bu malzemelerle uygun etkinlik bulamadık, başka malzeme seçin" der.

#### Etkinlik üretimi (v5, yalnız canlı mod)

**Hedefler** (`goals.v2.json`; her hedefte `id, title, description, question_id, min_materials, needs_tags`):

| ID | Başlık | Gereken malzeme |
|---|---|---|
| `g_instruction` | Tek adımlı yönergeye uyma | 1 |
| `g_matching` | Aynı nesneleri eşleştirme | bir `pair` ya da adı (Türkçe küçük harf) aynı 2 malzeme (v5.3) |
| `g_imitation` | Taklit etme | 1 |
| `g_naming` | Nesneyi gösterme ya da adını söyleme | 1 |
| `g_turn_taking` | Sıra bekleme | 1 |
| `g_joint_attention` | Ortak dikkat (bakışı ve ilgiyi paylaşma) | 1 |
| `g_concepts` | İç/dış, üst/alt kavramları | biri `container` olan ve kaptan küçük bir malzeme (v5.3, boyut kuralı) |
| `g_sorting` | Gruplara ayırma | 2 |
| `g_counting` | Sayma (1–3) | 2 ya da bir `pair` |
| `g_attributes` | Büyük/küçük, renk ayırt etme | 2 |

Eski iki hedef ön tanıma sorusuna bağlı kalır (`suggested`, `support_level` aynı kural). Diğerlerinde `question_id` null: `suggested: false`, `support_level: modeling_allowed`.

**Hedef sıralaması (sunucu):** uygun hedefler (malzeme koşulunu sağlayanlar) şu sırayla dizilir: bu haftaki deneme sayısı az olan önce → `suggested` önce → katalog sırası. Bu sıralı liste (`eligible_goals`) Spark'a gider. `exclude_method_id` doluysa liste yalnız mevcut hedefi içerir.

**Boyut (v5.3):** boyut sırası `small` < `medium` < `large`; `unsure` bilinmiyor sayılır. Fotoğraf adayında boyut Glimmer'dan, elle seçimde katalogdaki `size` alanından gelir. "Kaptan küçük" = kabın boyutu biliniyor ve ötekinden kesin büyük. Bu koşul yoksa `g_concepts` uygun değildir ve `container` gerektiren kalıplar seçilmez. Spark'a her malzemenin `size` değeri gider.

**Yaklaşım seçimi (v5.3, sunucu):** beş yaklaşımdan dışlananlar çıkarılır (`exclude_method_id`'deki yaklaşım; hedefin `support_level`'i `verbal` ise `model`; bu hedefte son sonucu `not_done` olan yaklaşım, başka seçenek kaldıkça). Kalanlardan öğrencinin son 10 planında en az kullanılan seçilir; eşitlikte en uzun süredir kullanılmayan, o da eşitse `verbal, model, choice, imitation, play` sırası. Hedefi Spark seçtiği için sunucu her uygun hedefin yaklaşımını önceden hesaplar ve `eligible_goals` içinde `approach` olarak gönderir. Spark seçtiği hedefin yaklaşımını kullanır; dönen `approach` o hedefinkinden farklıysa denetim reddeder (`approach_mismatch`).

**Öğretmen notları:** öğrencinin son 3 öğretmen notu (tarih sınırı yok, yeniden eskiye, her birinde `days_ago`) Spark'a gider; en yeni not en ağır basar. Notlardaki öğrenci adı `[çocuk]` ile maskelenir (veli notundaki maskeleme kuralı). Not bir beceriye işaret ediyorsa Spark o beceriye en uygun uygun hedefi seçer; etmiyorsa listenin ilk hedefini seçer.

**Spark'tan istenen** (JSON schema ile): `{goal_id, based_on_note, approach, title, steps, materials_used, duration_min, reason_code}`.
- `goal_id` `eligible_goals` içinden (şemada enum). `based_on_note: true` ise en az bir öğretmen notu gönderilmiş olmalı, yoksa ret.
- `approach`: seçilen hedef için sunucunun belirlediği yaklaşım (v5.3). Spark değiştiremez.
- `title` ≤ 50, `steps` 1–3 adım, her adım 10–160 karakter, Türkçe, veliye hitap ("…koyun", "…deyin").
- `materials_used`: onaylanan malzeme ID'lerinin boş olmayan alt kümesi. `duration_min` 2–10.
- `reason_code`: mevcut `reason_texts` kodlarından biri (`R_FIRST_TRY`, `R_ALTERNATIVE`, `R_PREV_*`).

**Sunucu denetimi** (geçmeyen etkinlik reddedilir):
1. Şema ve Pydantic (`extra=forbid`).
2. `materials_used` onaylananların alt kümesi; kullanılan her malzemenin `phrase` kökü (ilk 4 harf, Türkçe küçük harf) adımlarda geçer.
3. Yasak terimler (`backend/content/safety_terms.v1.json`, kelime başı eşleşme, Türkçe küçük harf): ağız/ağza, yut, çiğne, ye/yemek ("yemek kaşığı" malzeme adı hariç), fırlat, tırman, kes, bıçak, makas, ocak, sıcak, kaynar, ateş, çakmak, ilaç, deterjan, boğaz, boyun, bağla, "su dök", "su doldur", sıkıştır; teşhis dili: otizm, teşhis, tanı, tedavi, terapi, gecikme, eksik, bozukluk. Liste dosyadadır, koddan değiştirilmez.
4. Link, e-posta adresi, `<`, `{` ya da emoji yok.
5. `support_level` `verbal` olan hedefte `model` yaklaşımı seçilemez.
6. Renk kullanılmışsa yalnız malzemelerin `color` değerleri geçebilir (adımlarda renk adı geçiyor ve o renkte malzeme yoksa ret).

Spark üretim çağrısının bütçesi 16 saniye (v5.2, canlı ölçümden). Ret olursa ve en az 6 saniye kalmışsa Spark **bir kez** daha çağrılır; ikinci mesaja ret sebebi eklenir. İkinci de geçmezse ya da toplam süre 22 saniyeyi aşarsa fallback: `eligible_goals` listesinin ilk hedefi için `fallback_templates.v1.json`'dan malzeme koşulu tutan, son 3 denemede kullanılmamış yaklaşımlı ilk kalıp (`source: fallback`). O hedefte kalıp yoksa listedeki bir sonraki hedef. Spark'a çocuğun adı, fotoğraf ya da ham veli notu gitmez; yaş bandı, profil kodları, sıralı hedefler, maskelenmiş öğretmen notları, malzemeler (renkleriyle) ve son denemelerin hedef/yaklaşım/sonuç bilgisi gider.

**Mock'ta `gen_` öneki:** analiz `safe_` ile aynı adayları döner. Bu analizle istenen plan şu sabit etkinliktir: `goal_id: g_concepts`, `approach: play`, `method_id: gen_play`, `title: "İçine, dışına"`, `steps`: ["Kaseyi masaya koyun, yanına bardağı bırakın.", "\"Bardağı kasenin içine koy\" deyin, sonra \"Şimdi dışına çıkar\" deyin.", "Her doğru hamlede birlikte alkışlayın."], `duration_min: 5`, `based_on_note: false`, `source: mock`. "Başka yöntem dene" → `approach: imitation`, `method_id: gen_imitation`, `title: "Benim yaptığımı yap"`, adımlar: ["Bardağı kasenin içine koyun ve çocuğunuza gösterin.", "\"Sen de yap\" deyip bardağı ona uzatın."]. Bu alternatifte bir kez daha "Başka yöntem dene" → 409 `NO_ELIGIBLE_METHOD` (mevcut plan ekranda kalır). Canlıda her "Başka yöntem dene" yalnız o anki yaklaşımı dışlar, Spark yeni bir etkinlik yazar.

#### Sonuç girişi ve not analizi

- İstek ya `outcome` (`independent`, `assisted` veya `not_done`) ya da `note` içerir. İkisi birden ya da hiçbiri gelirse 422 döner.
- **`outcome` geldiyse** kayıt doğrudan oluşur: `input: "button"`, `analysis_source: "parent"`, model çağrılmaz.
- **`note` geldiyse** sunucu notu Spark'a gönderir:
  - Girdi: hedef adı, yöntem adı ve adımları, destek düzeyi, kodlanmış profil, son 3 denemenin sonuç ve gözlem kodları, not metni.
  - Notta öğrencinin adı `[çocuk]` ile maskelenir.
  - Spark yalnız `{outcome, observations, summary}` döndürür. Sunucu şunları doğrular: `outcome` dört değerden biri, `observations` katalog kodlarından, `summary` en fazla 200 karakter, link ya da kod içermiyor.
  - Doğrulanamazsa ya da süre biterse not yine kaydedilir: `unclear`, `[]`, `null`, `analysis_source: "none"`.
- Not metni veri olarak işlenir, içindeki talimatlar modele komut sayılmaz. Not loglanmaz.
- Plan seçimi ham notu kullanmaz, yalnız sonuç ve gözlem kodlarını kullanır.
- Aynı plana aynı içerikle tekrar gönderim mevcut kaydı 200 ile döner. Farklı içerikle 409 `ATTEMPT_ALREADY_RECORDED` döner.
- Sesle anlatım tarayıcıda yazıya çevrilir (Web Speech API veya telefon klavyesinin mikrofonu). Sunucuya yalnız metin gelir, ses dosyası gönderilmez.

#### Hatalar

Hata gövdesi her zaman `{"error":{"code":"...","message":"Türkçe açıklama"}}` biçimindedir.

| Kod | Anlam |
|---|---|
| 401 | `UNAUTHENTICATED`. Kod doğrulamada `INVALID_CODE` |
| 403 | `FORBIDDEN`, `ONBOARDING_REQUIRED` |
| 404 | `NOT_FOUND`, `INVITE_INVALID`. Başkasının kaydının varlığı da 404 ile gizlenir |
| 409 | `STALE_ANALYSIS`, `NO_ELIGIBLE_METHOD`, `ATTEMPT_ALREADY_RECORDED`, `EMAIL_IN_USE` |
| 429 | `RATE_LIMITED` (`Retry-After` başlığıyla) |
| 413 | `PHOTO_TOO_LARGE` |
| 415 | `PHOTO_TYPE_UNSUPPORTED` |
| 422 | `VALIDATION_ERROR` |
| 503 | `MODEL_UNAVAILABLE` |

Plan sırasında model ya da şema hatası olursa geçerli bir yedek plan varsa 201 ve `fallback`, yoksa 503 döner. Not analizindeki model hatası 503 üretmez, `unclear` kaydı oluşur. Ağ hatasında yeniden deneme, sonuç gönderiminde aynı istekle güvenlidir.

#### Fotoğraf

- JPEG, PNG veya WebP, en fazla 5 MiB.
- Sunucu dosyayı gerçekten çözerek doğrular, piksel sınırı uygular, uzun kenarı en fazla 1024 px olacak şekilde yeniden kodlar ve üst veriyi temizler.
- Fotoğraf veya Base64 hali SQLite'a, loglara ya da önbelleğe yazılmaz.
- Canlı analizde hazırlanan fotoğraf OpenRouter'a gider. Spark'a görsel, isim veya öğrenci kimliği gönderilmez.

#### Mock test kancaları (yalnız `APP_MODE=mock`, canlı modda yok sayılır)

**Fotoğraf öneki:** analiz sonucu, yüklenen dosyanın adındaki öneke göre belirlenir.

| Önek | Sonuç |
|---|---|
| `safe_` veya önek yok | `ready`. Adaylar `m_cup_pair`, `m_book`, `m_bowl` |
| `scissors_` | `ready`. Adaylar `safe_` ile aynı. `excluded`: `h_scissors` |
| `pair_` | `ready`. Aday yalnız `m_cup_pair` |
| `unsafe_` | `rejected`, `UNSAFE_OBJECT` (pil) |
| `unknown_` | `manual_required`, `UNKNOWN_OBJECT` |
| `invalid_` | `manual_required`, `INVALID_MODEL_OUTPUT` |
| `timeout_` | `manual_required`, `MODEL_UNAVAILABLE` |
| `open_` | `ready`. Adaylar sırayla `d_mock_1` ("Oyuncak dinozor", `graspable`, `dinozor`/`dinozoru`) ve `d_mock_2` ("Tahta kaşık", `graspable`, `kaşık`/`kaşığı`). `excluded`: `{id: "size_small", label: "Kalem"}` |

Önek yoksa sonuç `safe_` gibidir. Böylece kamerayla çekilen `image.jpg` gibi dosyalar demoda sorunsuz çalışır.

**Mock not analizi:** Kurallar sırayla denenir, ilk eşleşen uygulanır. Eşleşme Türkçeye uygun küçük harfe çevrilmiş metinde yapılır: önce `İ`→`i`, `I`→`ı`, sonra küçült. JS'te karşılığı `toLocaleLowerCase("tr")`.

| Notta geçen | Sonuç | Gözlem |
|---|---|---|
| "yapamadı", "istemedi", "yapmadı", "denemedik" | `not_done` | `refused` |
| "gösterdim", "yardım", "ipucu" | `assisted` | `needed_modeling` |
| "kendi", "tek başına", "bağımsız" | `independent` | `enjoyed` |
| Hiçbiri | `unclear` | yok |

Mock modda `summary` "Mock özet: veli notu kaydedildi.", `analysis_source` ise `mock` olur.

**`X-Test-Fault` başlığı:**
- Plan isteğinde `spark_timeout`, `spark_invalid` veya `spark_unauthorized` değerleri `fallback` plan ya da 503 üretir.
- Not isteğinde `spark_timeout` veya `spark_invalid` değerleri `unclear` ve `analysis_source: "none"` olan bir kayıt üretir.

### Katalog ve seçim kuralı

`backend/content/` altında sürümlü JSON dosyaları durur:
- `materials.v1.json`: malzemeler
- `hazards.v1.json`: tehlikeler ve grupları
- `methods.v1.json`: hedefler ve ilgili ön tanıma soruları, eylem şablonları, gerekçeler, sonuç etiketleri, gözlem kodları, yöntemler
- `onboarding.v1.json`: ön tanıma soruları ve özet şablonları

Hepsi demo örneğidir ve uzman incelemesinden geçmemiştir. Model yeni yöntem yayınlayamaz.

**Sonuç etiketleri:**

| Değer | Etiket |
|---|---|
| `independent` | Tamamen kendi yaptı |
| `assisted` | Yardımla yaptı |
| `not_done` | Yapamadı |
| `unclear` | Not analiz edilemedi |

**Gözlem kodları:**

| Kod | Etiket |
|---|---|
| `needed_modeling` | Gösterme gerekti |
| `needed_verbal_prompt` | Sözel ipucu gerekti |
| `partial_success` | Kısmen yaptı |
| `quick_success` | Hızlı başardı |
| `distracted` | Dikkati dağıldı |
| `refused` | İstemedi |
| `enjoyed` | Keyif aldı |
| `material_issue` | Malzeme uygun değildi |

**Uygunluk.** Bir hedef–yöntem çiftinin uygun sayılması için şunların hepsi gerekir:
- yöntemin hedefi katalogda tanımlı,
- o hedefin destek düzeyi yöntemin `support_levels` listesinde,
- seçilen malzemeler yöntemin bütün `material_rule.slots` slotlarını farklı malzemelerle doldurabiliyor (fazla malzeme yok sayılır),
- `exclude_method_id` geldiyse yalnız o yöntemin hedefi dikkate alınır ve o yöntem dışarıda kalır.

**Deterministik seçim kuralı.** Mock modda ve `fallback` üretiminde kullanılır:
1. Uygun çiftleri al. Liste boşsa 409 `NO_ELIGIBLE_METHOD`.
2. Şu ölçütlere göre sırayla sırala:
   1. `suggested` hedefler önce,
   2. hedefin bu haftaki deneme sayısı artan,
   3. hedefin katalog sırası,
   4. yöntemin bu öğrencinin bu hedefteki son 3 denemesinde kullanılma sayısı artan,
   5. son sonucu `not_done` olan yöntem sona,
   6. `method_id` alfabetik.
3. İlk çiftin `fallback_actions` listesiyle adımları üret.

**Hedef gerekçesi** (`goal_reason`):
- Uygun tek hedef varsa `G_ONLY_ELIGIBLE`.
- Seçilen hedef önerilmişse `G_SUGGESTED_LEAST`.
- Aksi halde `G_NOT_SUGGESTED`.

**Yöntem gerekçesi** (`reason`):
- `exclude_method_id` doluysa `R_ALTERNATIVE`.
- Bu hedefte önceki deneme yoksa ya da son sonuç `unclear` ise `R_FIRST_TRY`.
- Aksi halde son sonuca göre `R_PREV_*`.

**Adım metni:** şablondaki `{material}` yerine `phrase`, `{material_acc}` yerine `phrase_acc` yazılır. Ardından cümledeki ilk harf Türkçeye uygun büyütülür (baştaki tırnak gibi işaretler atlanır, `i` → `İ`).

Canlı modda Spark, sunucunun verdiği uygun çiftler arasından seçer. Sunucu seçimin bu listede olduğunu doğrular.

**Bilinen durumlar** (mock, demo velinin profili: iki hedef de önerilmiş, destek `modeling_allowed`):

| Fotoğraf | Bu haftaki geçmiş | İlk plan (hedef / yöntem) | "Başka yöntem dene" |
|---|---|---|---|
| `safe_` | boş | `g_instruction` / `meth_instr_give` | `meth_instr_put_in` |
| `safe_` | 1 deneme `g_instruction` | `g_matching` / `meth_match_distractor` | `meth_match_same` |
| `pair_` | boş | `g_instruction` / `meth_instr_give` | `meth_instr_show` |
| `pair_` | 1 deneme `g_instruction` | `g_matching` / `meth_match_same` | 409 `NO_ELIGIBLE_METHOD` |

**Açık tanıma örneği** (mock, geçmiş boş): `open_` fotoğrafı ve iki aday ile plan istenir. Sonuç `g_instruction` / `meth_instr_give` olur. Adımlar şunlardır: "Masaya bir dinozor koyun ve çocuğun dikkatini çekin." ve "Elinizi uzatıp "dinozoru ver" deyin ve 5 saniye bekleyin." "Başka yöntem dene" sonucu `meth_instr_show` olur.

**Uyarlama örneği:** `safe_` fotoğrafıyla art arda üç plan istenir ve her birine sonuç girilir. Planlar sırayla şöyle gelir:
1. `g_instruction` / `meth_instr_give`
2. `g_matching` / `meth_match_distractor` (hedef dengelenir)
3. `g_instruction` / `meth_instr_put_in` (aynı hedefte yöntem değişir)

## Senin görevin

- React, Vite ve TypeScript kullan. Ekranları ve akışı aşağıdaki **Sayfa tasarımları** bölümüne göre kur.
- Mock istemcisi sözleşmedeki bütün uç noktaları, durum kodlarını, hata gövdesini, dosya adı öneklerini, mock not analizini ve deterministik seçim kuralını birebir uygulasın. Böylece backend'e geçince ekran davranışı değişmez.
- **v3.1 dinamik malzemeler:** fotoğraf yolunda aday ID'leri `d_` ile başlayabilir ve katalogda bulunmaz.
  - Çip rengi, ikon ya da etiket için katalog araması yapma. Etiketi doğrudan adaydan al, rengi aday sırasından ver.
  - `excluded` etiketleri artık nesne adı olabilir ("Kalem").
  - Mock istemcisine `open_` önekini sözleşmedeki gibi ekle.
- **Fotoğraf:** iki ayrı giriş olsun.
  - "Fotoğraf çek": `<input type="file" accept="image/jpeg,image/png,image/webp" capture="environment">`, kamerayı doğrudan açar.
  - "Galeriden yükle": aynı input ama `capture` özelliği olmadan, galeriyi ya da dosya seçiciyi açar.

  `capture` bazı Android tarayıcılarında galeriyi tamamen kapatır, bu yüzden iki giriş ayrıdır. `getUserMedia` kullanma.
- **Sesle anlatım:** tarayıcının Web Speech API'sini kullan (`SpeechRecognition` / `webkitSpeechRecognition`, `lang = "tr-TR"`). Desteklenmiyorsa mikrofon düğmesini gizle ve "Klavyenizdeki mikrofonla da yazdırabilirsiniz" bilgisini göster. Ses dosyası sunucuya gönderilmez, yalnız metin gider.
- **v5.3:** (1) Öğretmen panelinde "Veliye not" alanının altına küçük bilgi: "Not veliye görünür. Etkinlik önerileri için adlar gizlenerek yapay zekâya da gönderilir." (2) 06 Fotoğraf ekranındaki bilgi notu: "Fotoğraf yapay zekâ ile incelenir, saklanmaz." (3) `frontend/README.md`: üretim adresi `https://app.onelittlestep.app`, v4 giriş ve demo hesapları, mock komutları; Quick Tunnel notlarını "yerel geliştirme" başlığı altına al.
- **v5.1:** `plan.based_on_note` true ise plan kartında küçük bir rozet: "Öğretmeninizin notuna göre" (mercan tonunda, yazıyla). Mock istemci tipleri: `Material.color` (null olabilir), `Plan.based_on_note`.
- **v5 etkinlik:** Plan kartında başlık olarak `plan.title` göster (yoksa `method_title`). Altında küçük bir yaklaşım etiketi: verbal "Sözel yönerge", model "Model olma", choice "Seçim yapma", imitation "Taklit", play "Oyun içinde". Hedef adı (`goal_title`) "Çalışılan beceri" satırında kalır. Mock istemciye `gen_` önekini sözleşmedeki sabit etkinlik ve alternatifiyle ekle; diğer mock davranışı değişmez. 10 hedef öğretmen raporunda katalogdan gelen başlıklarla görünür.
- **v4 e-postalı giriş:** QR ve kodla giriş kalkar, `qrcode` bağımlılığını kaldır. Mock istemci sözleşmedeki yeni uç noktaları uygular; mock'ta seed adreslerine (`yonetici@`, `elif@`, `ayse@demo.test`) gelen kod her zaman `000000`'dır, başka adres için `request-code` yine 202 döner ama kod çalışmaz. Davet bağlantısını paylaşırken Web Share API, yoksa panoya kopyala.
- Gönderimler beklerken çift dokunmayı engelle. İstek sürerken yazma düğmelerini kilitle.
- Durumu yalnız renkle değil yazıyla da göster. Klavye odağı ve ekran okuyucu etiketleri ekle.
- API modunu (mock/live) gizli anahtar gerektirmeyen bir Vite ayarıyla seç (`VITE_API_MODE=mock|live` gibi).
- Telefonda Cloudflare Quick Tunnel ile test edilecek. `vite.config.ts` dosyasında `server.allowedHosts` listesine `'.trycloudflare.com'` ekle (baştaki nokta tüm alt alan adlarını kapsar). `server.host: true` ayarını da yap. Geliştirmede `/api` istekleri Vite proxy ile `http://localhost:8000` adresine gider.
- Marka adı tek bir ayardan gelsin: `VITE_APP_NAME`, varsayılan "OneLittleStep". Ekranda "One Little Step" diye yazılır, logo küçük bir ayak izi ve adım çizgisidir.
- Manifest, ikon ve HTTPS kurulum akışını hazırla ("Ana ekrana ekle").
- Service worker yalnız statik kabuğu önbelleğe alsın. API, fotoğraf, kullanıcı verisi ve oturum yanıtları her zaman ağdan gelsin. Çevrimdışıyken bunu ekranda belirt. Önbellek adını her derlemede değiştir, `index.html` için önce ağa git.
- Üretimde statik SPA ve göreli API yolları aynı adresten çalışmalı.
- `frontend/README.md` dosyasına mock ile demo, canlı API ile entegrasyon ve üretim derlemesi komutlarını yaz. `npm ci` ve `npm run build` adımlarını doğrula, kilit dosyasını commit et.

## Push öncesi

390 px genişlikte ve masaüstünde şunları çalıştır: üç rolün mail koduyla girişi, davetle kayıt ve ön tanıma, kamerayla ve galeriden fotoğraf, manuel yol, alternatif yöntem, üç sonuç düğmesi ve sesle/yazıyla not. PR açıklamasına komutları, doğrulanan durumları (mock/live ayrı) ve backend'e kalan bağımlılıkları yaz.

## Sayfa tasarımları

Her numaralı bölüm ayrı bir ekran görevidir.

### Navigasyon

- **Oturumsuz kullanıcı:** `/giris`.
- **Başarılı giriş:** veli `/ebeveyn`, öğretmen `/ogretmen`, yönetici `/yonetim`. Uygulama açılışında `GET /session` ile rol öğrenilir.
- **Davet:** mail ya da paylaşılan bağlantı `/davet/{token}` açar → kabul → veli `/tanisma` → `/tanisma/ozet` → `/ebeveyn`; öğretmen `/ogretmen`; yönetici `/yonetim`.
- **Yönetici:** tek sayfa, Öğretmenler (`/yonetim`).
- **Ön tanıma tamamlanmamışsa:** `GET /parent/home` yanıtında `onboarding_completed: false` gelirse veya bir istek 403 `ONBOARDING_REQUIRED` dönerse `/tanisma` sayfasına git.
- **Veli ana yolu:** Ana sayfa → Fotoğraf (veya elle seçim) → Bugünün etkinliği → Nasıl geçti → Kaydedildi → Ana sayfa.
- **Öğretmen:** tek sayfa, Öğrencilerim.
- **Alt menü:** yalnız veli ana sayfalarında görünür (Ana sayfa, Geçmiş, Profil). Etkinlik akışında alt menü yoktur, başlığın üstünde tek bir Geri düğmesi bulunur. Tarayıcının Geri hareketi de çalışır. Sonuç kaydedildikten sonra geri gezinme yeni kayıt göndermez.
- **Çıkış:** `DELETE /session`, yerel durumu temizle, girişe dön. Herhangi bir istekte 401 gelirse "Oturum süresi doldu" mesajıyla `/giris` sayfasına dön.
- Temiz URL ve SPA fallback kullan. Korumalı sayfa yenilenince yetkiyi role ait GET isteğiyle denetle. Bellekte geçerli bir plan yoksa veli ana sayfasına dön.

### Görsel dil

**Ton:** temiz beyaz zemin, canlı açık mavi, hap biçimli düğmeler, sevimli düz illüstrasyonlar.

**Renkler:**

| Kullanım | Renk |
|---|---|
| Sayfa arka planı | `#FFFFFF` |
| Kart ve bölüm zemini | `#F4F8FC` |
| Metin | `#1E2B3A` |
| İkincil metin | `#6B7A8C` |
| Ana renk (ana düğmeler, ilerleme çubuğu, seçili kenar) | `#1A9BE8` |
| Bağlantı ve vurgulu metin | `#0B7CC4` |
| Açık mavi yüzey (seçili satır, etiket zemini) | `#E8F4FD` |
| Seçenek hapları (Evet/Hayır türü) | `#EEF2F6` zemin, `#0B7CC4` metin |
| Vurgu (rapor başlığı, uyarı) | mercan `#F07A6E`, açık mercan `#FDECEA` |
| İlerleme çubuğu zemini | `#E3EAF2` |

**Biçim:**
- Ana düğmeler tam yuvarlak (hap), en az 50 px yüksek, beyaz kalın yazı. İkincil eylemler mavi metin bağlantısı.
- Kartlar 18–22 px köşe yarıçaplı, çok hafif gölgeli. Başlıklar kalın ve ortalanmış olabilir (ön tanıma ekranlarında ortalı).
- Gövde metni 16 px. Tek sütun en fazla 660 px, öğretmen paneli en fazla 1080 px. Mobilde kenar boşluğu 19 px, dokunma alanı en az 44 px.

**Etkinlik renkleri:** malzeme çiplerinde, adım numaralarında ve nesne çizimlerinde kullanılır.
- 0–4 yaş: mavi `#4289DC`, kırmızı `#EE6856`, sarı `#FFE065`.
- 5–8 yaş: turuncu `#FF9F55`, turkuaz `#82D2C5`, açık yeşil `#C8DF89`.

Varsayılan palet `age_band` değerinden seçilir. Veli Profil'den değiştirebilir, tercih cihazda saklanır.

**Kurallar:**
- Her ekranda tek bir baskın eylem.
- Ekranda API adı, model adı, rota ya da ekran numarası gösterme. Tek istisna fotoğraf ekranındaki gizlilik bilgisi.
- Bildirim zili ve "Sonra hatırlat" yok.
- Hedef seçimi yok: veli hedef seçmez, öğretmen hedef atamaz. Ne çalışılacağına malzemelere göre sistem karar verir.

### 01 · Giriş · /giris

- Logo ve marka adı. Rol seçimi yok: herkes aynı ekrandan girer.
- **Adım 1:** "E-posta adresiniz" alanı (`type=email`, `autocomplete=email`) ve "Kod gönder" düğmesi → `POST /auth/request-code`. Yanıt ne olursa olsun adım 2'ye geç ve şunu yaz: "Bu adres kayıtlıysa 6 haneli bir kod gönderdik. Gelen kutunuzu ve spam klasörünü kontrol edin."
- **Adım 2:** 6 haneli kod alanı (`inputmode=numeric`, `autocomplete=one-time-code`) ve "Giriş yap" → `POST /auth/verify-code`. 401 `INVALID_CODE`: "Kod hatalı ya da süresi dolmuş." "Kodu tekrar gönder" bağlantısı 60 saniye sonra etkinleşir. "E-postayı değiştir" adım 1'e döner. 429: "Çok fazla deneme, biraz sonra tekrar deneyin."
- Bilgi satırı: "Hesabınız yoksa merkezinizden ya da öğretmeninizden davet isteyin."
- `GET /health` `demo_mode: true` dönerse en altta küçük, gri bir "Demo hesapları" bölümü: "Yönetici", "Öğretmen", "Veli" bağlantıları → `POST /auth/demo`. `demo_mode` false ise hiç görünmez.

### 02 · Davet · /davet/{token}

- `GET /invites/{token}`. Başlık: veli davetinde "{inviter_name} sizi {student_label} için davet etti", öğretmen davetinde "{center_name} sizi öğretmen olarak davet etti", yönetici davetinde "{center_name} yönetimine davet edildiniz".
- E-posta salt okunur gösterilir. "Adınız" alanı ve "Daveti kabul et" → `POST /invites/{token}/accept`. Başarıda role göre yönlendir.
- 404 `INVITE_INVALID`: "Bu davet geçersiz ya da süresi dolmuş. Yeni davet isteyin." ve "Girişe dön" bağlantısı.

### 03 · Ön tanıma · /tanisma

**Onay ekranı:** illüstrasyon, "Biraz tanışalım" başlığı, "7 kısa soru" açıklaması ve `consent_text`. Onay kutusu işaretlenmeden "Başlayalım" düğmesi etkin olmaz.

**Soru ekranları:** her soru ayrı bir ekranda.
- Üstte geri oku ve ince mavi ilerleme çubuğu. Altında küçük, büyük harfli alan etiketi ("İLETİŞİM" gibi, mavi).
- Ortada sevimli, özgün bir illüstrasyon ve kalın, ortalı soru metni.
- Seçenekler büyük, tek seçimli satırlar. "Bilmiyorum" en sonda. Altta "Devam et" düğmesi.

**Davranış:**
- Geri ile önceki soruya dönülür, cevaplar korunur.
- Son soruda `POST /parent/onboarding` çağrılır ve kısa bir "Hazırlanıyor" durumu gösterilir.
- Sorular API'den gelir, frontend'e sabit yazılmaz. Başka bir uygulamanın metin ya da görsellerini kopyalama.

### 04 · Başlangıç notları · /tanisma/ozet

- Başlık "Başlangıç notları". Altında `profile.summary` satırları, her satırın yanında alan etiketi.
- Kartın altında "Önerilen çalışma alanları": `suggested` olan hedefler hap biçiminde. Altında küçük not: "Etkinlik seçerken bunlara öncelik veririz."
- Bilgi metni: "Bu bir değerlendirme değildir. Etkinlikleri ayarlamamıza yardım eder."
- Tek eylem: "Ana sayfaya geç".
- "Eksik", "gecikme", "iyileştirme alanı" gibi kelimeler hiçbir yerde kullanılmaz.

### 05 · Ana sayfa · /ebeveyn

Kaynak: `GET /parent/home`. Yukarıdan aşağıya:

**Başlık satırı:** avatar (baş harf), "{öğrenci} · küçük adımlar" ve altında "{merkez} · {öğretmen}". İsme Türkçe ek eklemek gerekmesin diye ek kullanılmaz.

**Etkinlik kartı:** mavi zemin, beyaz metin.
- "Merhaba {veli}" ve "Bugün kısa bir etkinlik zamanı."
- Alt metin: "Evdeki malzemelerin fotoğrafını çekin, ne çalışacağınızı biz önerelim."
- Ana eylem "Fotoğraf çek": kamerayı açar ve fotoğraf seçilince `/ebeveyn/fotograf` önizlemesine gider.
- İkincil eylem "Galeriden yükle": beyaz metin bağlantısı.
- Hedef hapları ya da hedef seçimi yok.

**"Öğretmeninden not" kartı:** `teacher_note` varsa gösterilir.

**"Bu hafta" kartı:** kaynak `week_report`.
- Büyük sayı: "{total} etkinlik".
- Altında üç renkli sayaç: Tamamen kendi yaptı / Yardımla yaptı / Yapamadı. `unclear` varsa küçük gri "İncelenemedi: n".
- Hedef bazında satırlar: hedef adı ve bu haftaki sayı.
- "En çok görülen" gözlem hapları.
- Altta mavi bağlantı: "Öğretmene giden haftalık rapor" → raporun tamamını gösteren bir alt sayfa açar (öğretmenin gördüğü özetin aynısı).
- Hiç etkinlik yoksa: "Bu hafta henüz etkinlik yok. İlk etkinliği birlikte yapalım."

**Alt menü:** Ana sayfa, Geçmiş, Profil.

### 06 · Fotoğraf · /ebeveyn/fotograf

- Başlık "Neleri kullanabiliriz?".
- Fotoğraf yoksa iki seçenek: ana düğme "Fotoğraf çek", ikincil düğme "Galeriden yükle".
- Önizlemede "Kaldır" eylemi ve ana düğme "Malzemeleri bul".
- Bilgi notu: "Fotoğraf yapay zekâ ile incelenir, saklanmaz."
- İkincil eylem: "Malzemeyi elle seç" → etkinlik ekranı, `analysis_id = null`, katalog listesiyle.
- Analiz sürerken düğmeyi kilitle ve "Fotoğraf inceleniyor, bu 20 saniye kadar sürebilir" yaz. İstemcide 25 saniyeden kısa zaman aşımı koyma (Glimmer bütçesi 20 sn).
- `POST /parent/analyses` sonucuna göre: `ready` → etkinlik ekranı. `rejected` veya `manual_required` → 07. 413 veya 415 → yükleyicinin yanında hata.

### 07 · Fotoğraf kullanılamadı · /ebeveyn/fotograf/yeniden

Görsel kaldırılır. Mesaj `reason_code` değerine göre seçilir:

| `reason_code` | Mesaj |
|---|---|
| `UNSAFE_OBJECT` | "Bu fotoğrafta küçük ve yutulabilir bir nesne olabilir" |
| `UNKNOWN_OBJECT`, `INVALID_MODEL_OUTPUT` | "Malzemeleri doğrulayamadık" |
| `MODEL_UNAVAILABLE` | "Fotoğraf şu anda incelenemedi" |

Altında yalnız iki eylem olur: "Yeniden çek" ve "Listeden seç".

### 08 · Bugünün etkinliği · /ebeveyn/etkinlik

Tek ekranda iki durum vardır.

**a) Malzemeler**
- Başlık "Bugünün etkinliği".
- Alt yazı plandan önce "Malzemeleri onaylayın, uygun etkinliği seçelim", plandan sonra "Çalışılan beceri: {goal_title}".
- Fotoğrafın küçük önizlemesi ve "Tanınan malzemeler" kartı.
- Adaylar etkinlik renklerinde çiplerdir. İlk 3 aday seçili gelir. Dokunarak değiştirilir, en fazla 3. Kartta "Dokunarak düzelt" ipucu yazar.
- Elle seçimde başlık "Malzemeleri seç" olur ve `GET /materials` listesi gösterilir.
- `excluded` doluysa üstü çizili adla tek satır: "Makas güvenlik için etkinliğe alınmadı."
- Fotoğraf yolunda adayların altında ikincil bağlantı: "Yanlış mı tanındı? Listeden seç". Dokununca aynı ekran elle seçime geçer (`analysis_id = null`, `GET /materials` katalog listesi, seçili adaylar temizlenir). Veli yanlış adlandırılan ya da yanlışlıkla elenen bir nesneyi (ör. plastik bardak) katalogdan seçebilir. Plan henüz istenmediyse görünür, plan geldikten sonra gizlenir.
- Onay kutusu: "Malzemeler evde var, uygun boyutta ve etkinlik boyunca yanında olacağım."
- Ana düğme: "Etkinliği hazırla" → `POST /parent/plans`.

**b) Plan** (aynı ekranda belirir)
- Etkinlik kartının başlığı `method_title`.
- Etiketler: beceri adı (`goal_title`), "{duration_min} dk" ve destek etiketi ("Sözel yönerge" ya da "Gösterme serbest"). `fallback` ise "Hazır etkinlik" etiketi de eklenir.
- Numaralı 1–3 adım.
- "Neden bu etkinlik?" açılır alanında sırayla şunlar görünür:
  - `goal_reason`, yani neden bu beceri,
  - `reason`, yani neden bu yöntem,
  - kaynak metni:

| `source` | Kaynak metni |
|---|---|
| `spark` | "Son denemelere göre seçildi" |
| `fallback` | "Hazır etkinlik" |
| `mock` | "Demo verisi" |

- İkincil bağlantı "Başka yöntem dene" (`exclude_method_id`). Kart yerinde güncellenir. Alternatif yoksa mevcut plan korunur ve "Bu malzemelerle başka uygun yöntem yok" yazar.
- Altta sabit düğmeler: solda hoparlör düğmesi (adımları `speechSynthesis` ile Türkçe okur, desteklenmiyorsa gizlenir), sağda ana düğme "Etkinliği bitirdik" → 09.
- 409 `STALE_ANALYSIS` gelirse malzeme seçimini temizle ve fotoğraf adımına dön.
- İlk planda 409 `NO_ELIGIBLE_METHOD` gelirse şu mesajı göster: "Bu malzemelerle uygun etkinlik bulamadık. Başka malzeme seçin ya da yeni fotoğraf çekin."

### 09 · Nasıl geçti? · /ebeveyn/sonuc

- Başlık "Nasıl geçti?", altında "{method_title} · {duration_min} dk".
- Dört büyük, tek seçimli kart:
  1. **Tamamen kendi yaptı** (`independent`). Alt yazı: "Yardım olmadan".
  2. **Yardımla yaptı** (`assisted`). Alt yazı: "Gösterme ya da ipucuyla".
  3. **Yapamadı** (`not_done`). Alt yazı: "Bugün olmadı".
  4. **Kendi cümlelerimle anlatayım**. Alt yazı: "Sesle ya da yazarak".
- İlk üçünden biri seçilince ana düğme "Kaydet" olur → `POST /parent/attempts {plan_id, outcome}`.
- **Dördüncüsü seçilince** kartın altında bir alan açılır:
  - Büyük bir metin alanı ve yanında büyük, yuvarlak bir mikrofon düğmesi.
  - Mikrofona basılınca dinleme başlar ve "Dinliyorum…" yazar. Konuşma metne dönüşüp alana eklenir. Veli metni düzeltebilir.
  - Altta "Çocuğunuzun adını yazmanıza gerek yok" notu ve 1000 karakterlik sayaç.
  - Ana düğme "Öğretmene gönder" olur → `POST /parent/attempts {plan_id, note}`. Gönderirken "Notunuz inceleniyor" yazar.
- 200 veya 201 gelirse 10'a geç. Hata olursa seçim ve yazı korunur.
- 409 `ATTEMPT_ALREADY_RECORDED` gelirse "Bu etkinlik için sonuç zaten kaydedildi" yaz ve "Ana sayfaya dön" sun.

### 10 · Kaydedildi · /ebeveyn/tamam

- Onay işareti ve "Kaydedildi".
- "Öğretmene giden özet" kartı:
  - Hedef ve sonuç etiketi.
  - Not ile girildiyse ayrıca gözlem hapları, "Otomatik özet" ve velinin kendi notu.
  - `unclear` ise sonuç yerine "Notunuz kaydedildi, otomatik özet oluşturulamadı" yazar.
- Altında küçük satır: "Bu hafta {total} etkinlik". Ana sayfadaki rapordan gelir, yenilenir.
- Tek eylem: "Ana sayfaya dön".

### 11 · Geçmiş · /ebeveyn/gecmis

Kaynak: `GET /parent/attempts`. Her kartta tarih, hedef, yöntem ve sonuç etiketi bulunur. Not varsa ilk iki satırı görünür. Karta dokununca not ve özet açılır. Boşsa "Henüz etkinlik yok" yazar. Alt menü görünür.

### 12 · Profil · /ebeveyn/profil

Veli adı, öğrenci, öğretmen ve merkez bilgisi. Altında "Etkinlik renkleri" (0–4 / 5–8), "Ön tanımayı güncelle" (cevaplar dolu gelir) ve "Çıkış" yer alır. Alt menü görünür.

### 13 · Öğrencilerim · /ogretmen

Kaynak: `GET /teacher/dashboard`. Aynı mavi tema, etkinlik paleti yok. Her öğrenci için bir blok (seed'de iki öğrenci var: Deniz ve Ela; mock istemci de ikisini döndürsün, Deniz'in velisi Ayşe Hanım, Ela'nın velisi yok):

**Sayfa başı:** "Öğrenci ekle" düğmesi → ad alanı → `POST /teacher/students`. Yeni blok listeye eklenir.

**Üst satır:** isim, son etkinlik zamanı.

**"Veliler" alanı:**
- Bağlı veliler: ad, e-posta ve "Çıkar" (onay penceresiyle) → `DELETE /teacher/students/{id}/parents/{parent_id}`.
- Bekleyen davetler: e-posta, son geçerlilik tarihi ve "İptal" → `DELETE /teacher/invites/{id}`.
- "Veli davet et": e-posta alanı → `POST /teacher/students/{id}/invites`. Başarıda "Davet maili gönderildi" ve yanıttaki `link` için "Bağlantıyı paylaş" düğmesi (Web Share API, yoksa panoya kopyala). 409 `EMAIL_IN_USE`: "Bu adres başka bir hesapta kullanılıyor."

**"Bu haftanın raporu" kartı:** mercan başlık şeridi.
- Toplam etkinlik ve üç sonuç sayacı.
- Hedef bazında tablo: hedef, toplam, kendi, yardımla, yapamadı.
- En sık gözlemler.

**"Ön tanıma" açılır alanı:** `profile.summary` satırları. Profil yoksa "Veli henüz doldurmadı" yazar.

**"Veliye not" alanı:** metin alanı ve "Gönder" düğmesi (`POST /teacher/notes`). Son not altında görünür.

**"Son denemeler" listesi:**
- Yalnız o öğrencinin denemeleri: `attempts` içinden `student_id === student.id` olanlar. Ortak liste gösterme.
- Tarih, hedef, yöntem ve sonuç rozeti (`unclear` → "İncelenmedi").
- Not ile girildiyse gözlem hapları, "Otomatik özet" ve "Velinin notu" açılır alanı. Not metni olduğu gibi gösterilir.
- Telefonda tarih ve sonuç satırın altına iner.

Sayfaya dönüldüğünde ve pencere odaklandığında liste güncellenir. Boşsa "Henüz deneme yok" yazar.

### 14 · Öğretmenler (yönetici) · /yonetim

Kaynak: `GET /admin/teachers`. Aynı mavi tema. Başlık: merkez adı.
- **Öğretmenler listesi:** ad, e-posta, öğrenci sayısı, son giriş. Her satırda "Erişimi kapat" (onay penceresi: "{ad} artık giriş yapamayacak. Öğrencileri merkezde kalır.") → `DELETE /admin/teachers/{id}`.
- **"Öğretmen davet et":** e-posta alanı → `POST /admin/invites`. Başarıda "Davet maili gönderildi" ve "Bağlantıyı paylaş".
- **Bekleyen davetler:** e-posta, son geçerlilik, "İptal".
- Öğrenci verisi bu sayfada gösterilmez. Sağ üstte "Çıkış".

### Teslim kontrolü

390 px ekranda ve masaüstünde şunları kontrol et:
- Üç rolün mail koduyla girişi ve demo girişi
- Veli ve öğretmen daveti, kabul, iptal ve çıkarma
- Ön tanıma ve önerilen hedefler
- Kamerayla ve galeriden fotoğraf
- Haftalık rapor
- Klavye odağı ve alan etiketleri
- İki yaş paleti
- Tarayıcının Geri hareketi
- Elle seçim
- Riskli fotoğraf ve çıkarılan nesne
- Alternatif yöntem
- Üç sonuç düğmesi
- Sesle ve yazıyla not, `unclear` durumu
- Çift tıklama
- Oturum süresinin dolması
- Sayfa yenileme

Etkinlik metnini, gerekçeyi, raporu ve özeti her zaman sunucu yanıtından al.
