# OneLittleStep

Meta-YTÜ Startup House hackathon projesi.

OneLittleStep, veliye seanslar arasında evde yapılacak kısa ve güvenli etkinlikler önerir ve sonuçları öğretmene haftalık rapor olarak taşır. Teşhis koymaz, tedavi iddiası taşımaz.

## Üç Claude Code oturumu

| Oturum | Görev dosyası | Dal | Klasör |
|---|---|---|---|
| Frontend | `docs/01-FRONTEND.md` | `feat/frontend` | `frontend/` |
| Backend | `docs/02-BACKEND.md` | `feat/backend` | `backend/` |
| Tester | `docs/03-TESTER.md` | `qa/e2e` | `qa/` |

Her dosya kendi içinde tamdır. Mimari, git kuralları ve API sözleşmesi üç dosyada birebir aynıdır. Demo katalog `backend/content/` altında durur.

## Başlatma

Her oturum ayrı bir klasörde açılır (örnek: Frontend):

```
git clone https://github.com/umutakin25/OneLittleStep.git onelittlestep-frontend
cd onelittlestep-frontend
git checkout -b feat/frontend
claude
```

Claude Code'a verilecek ilk mesaj:

```
docs/01-FRONTEND.md dosyasını baştan sona oku ve görevine başla.
```

Backend için `onelittlestep-backend`, `feat/backend` ve `docs/02-BACKEND.md`, Tester için `onelittlestep-qa`, `qa/e2e` ve `docs/03-TESTER.md` kullan.
