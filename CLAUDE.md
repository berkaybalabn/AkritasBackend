# CLAUDE.md — Akritas Backend

Ürün/teknik spesifikasyon: `docs/akritas-proje-dokumani-v2.md` (güncel; §9 uygulama kararlarını içerir), eski sürüm `docs/akritas-proje-dokumani.md`. Frontend repo: `/Users/berkaybalaban/PycharmProjects/AkritasFrontend` (Ebeveyn* projeleri bununla ilgisiz).

## Çalıştırma
- `.venv` Python 3.13 (Docker imajı 3.12). `pip install -r requirements-dev.txt`
- `python manage.py migrate && python manage.py seed_questions && python manage.py runserver`
- Test: `python -m pytest`. Yerelde `DATABASE_URL` yoksa SQLite; production PostgreSQL.
- API dokümanı: `/api/docs/`. Kimlik: `Authorization: Bearer <session_token>`.

## Mimari kararlar
- **Kurallar `apps/matches/engine.py` içinde.** View'lar yalnızca kilitle (`select_for_update`) → `mark_seen` → `advance` → eylem → kaydet → `build_state` yapar.
- **Arka plan işçisi yok; zaman aşımları tembel işlenir** (`engine.advance(match, now)`, her istekte). Bot hamleleri de `Match.bot_act_at` ile planlanıp aynı yolla uygulanır.
- **Gerçek zamanlılık: polling.** İstemci `GET /state/?since=<version>` çağırır (1–2 sn); değişmediyse `{"changed": false}`. Aynı zamanda "bağlı" sinyalidir: 35 sn istek gelmeyen oyuncu hükmen mağlup olur.
- **Maç adımları** (`Match.step`): `idle` (sıradaki oyuncu soruyu başlatır) → `answering` → `selecting` (fetih / ceza devri seçimi) → `idle`.
- Süreler `apps/matches/rules.py` (ayarlarda `GAME_<ISIM>` ile ezilir): cevap 15 sn (+1.5 tolerans), tur başlatma 20 sn (aşılırsa tur cezasız rakibe geçer), ilçe seçimi 15 sn (aşılırsa rastgele), kopma 35 sn, boş oda 10 dk, maç 300 sn.
- Faz 2'de iki oyuncu da cevaplar. Çoktan seçmelide sonucu yalnızca saldıranın doğruluğu belirler; `closest_guess`'te mutlak farkı küçük olan kazanır (eşitlikte hızlı, ikisi de cevapsızsa saldıran kaybeder).
- Doğru cevap yalnızca tur bittikten sonra `last_turn.correct_answer` ile döner.
- Bilgisayar modu: `POST /matches/ {"mode":"bot","difficulty":"easy|normal|hard"}`. Tek paylaşılan bot `Player` (`is_bot=True`), token ile giriş yapamaz.
- `closest_guess`: tolerans `numeric_tolerance_abs` doluysa o, değilse `oran × |cevap|`.
- Ayarlar tek dosya (`config/settings.py`), ortam değişkenleriyle yönetilir.

- **Piyon karakteri:** `Player.avatar` (`players/models.py` içindeki `AVATARS`; `bot` yalnızca bilgisayara ayrılmış). Guest girişte `avatar` verilir, `GET/PATCH /players/me/` ile değişir, durumdaki `players[].avatar` ile döner. Karakterler: yeniceri, sipahi, lagimci, akinci, topcu, mehter, seyhulislam (dini), kazasker (hukuk). Frontend listesi `src/data/avatars.ts` ile aynı anahtarları kullanmalı.

- **v2.0 kuralları:** komşuluk (`constants.ADJACENCY`), 8 piyon yeteneği (`abilities.py` tanımlar, `engine.activate_ability` kurallar, durum `Match.effects`), Başkent Kuşatması (`Phase.CAPITAL_SIEGE`, `MatchCapitalGate`, `selection_kind=retake`). Tur başına süre `MatchTurn.time_limit_seconds`. Ayrıntı: `docs/akritas-proje-dokumani-v2.md` §9.

- **Zorluk ve joker:** `Question.difficulty` (1 kolay, 2 orta, 3 zor). `engine.question_difficulty`: kuşatmada kapı sırasına göre 1,1,2,2,3; normal oyunda tur 1-4 kolay, 5-11 orta, sonrası zor (seviyede soru yoksa en yakın seviye). Joker: oyuncu başına maçta 1 kez, `POST /matches/{id}/joker/`; çoktan seçmelide 2 yanlış şıkkı eler, sayısal tahminde doğru cevabı içeren ±%50'lik aralık verir; ipucu yalnızca kullanan oyuncunun `state.joker.hint` alanında görünür. Soru havuzu `seed_data.py` (kategori `pop_culture` = "Kültür & Sanat": edebiyat, müzik, sinema/tiyatro, sanat); `seed_questions` tekrar çalıştırılabilir.

## Bekleyen işler
- Seed soruları (`apps/questions/seed_data.py`) içerik olarak gözden geçirilmeli, havuz büyütülmeli.
- Frontend ve App Platform deploy (spec §8, adım 3-4).
