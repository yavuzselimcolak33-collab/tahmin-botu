# Tahmin Botu: devir notu

Metaculus FutureEval bot turnuvası için tahmin botu. Kullanıcıyla Türkçe konuş. Kullanıcı rehberi `KURULUM.md` dosyasında.

Kaynak: github.com/Metaculus/metac-bot-template (Fall 2026 sürümü, 1 Aralık 2026'da indirildi), `forecasting-tools` paketiyle çalışıyor.

## Şablona eklediklerimiz (main.py)
- **BOT AYARLARI** (dosyanın üstü):
  - Model profilleri. `ekonomik` = `openrouter/openai/gpt-6.2-sol` + `openrouter/anthropic/claude-sonnet-5.5`. `guclu` = `gpt-6.2-astra` + `claude-fable-5.2`.
  - `reasoning_effort="high"`, `max_tokens=32000`.
  - Yardımcı model `claude-haiku-5.5`, web araştırması `perplexity/sonar-pro`.
  - Model adları 1 Aralık 2026'da OpenRouter `/api/v1/models` listesinden doğrulandı. Model değiştirmeden önce listeyi yeniden kontrol et.
- `TahminBotu._llm_config_defaults`: OpenRouter anahtarı varsa sabitlenmiş modeller kullanılır, yoksa kütüphanenin eski varsayılanları.
- `_siradaki_tahminci`: Tahminler iki model arasında sırayla dağıtılır. Birleştirmeyi kütüphane yapar (ikili sorularda medyan).
- `_cok_kaynakli_arastirma`: AskNews ve Perplexity paralel çalışır. Hata veren kaynak atlanır.
- Komut satırı seçenekleri: `--mode minibench`, `--dry-run` (yalnızca test_questions), `--max-questions` (yalnızca test_questions).
- 27 Aralık 2026 istem değişiklikleri (kullanıcı onayladı). Dayanak yalnızca sonuçlanmış sorular: 14 Aralık MiniBench turundaki 24 ikili soru.
  - O turda bot hep %18–64 arasında kaldı. Brier skoru 0,269'du, yani hep %50 demekten (0,25) kötü.
  - `_get_research_prompt`: araştırmacıdan tarihli son veriler, resmi tahminler/takvimler ve geçmiş oranlar isteniyor; isteme bugünün tarihi eklendi.
  - İkili istem: "mevcut duruma fazla ağırlık ver" cümlesi yerine "geçmiş orandan başla, güncel kanıtla düzelt; belli bir güne bağlı düzenli olaylarda geçmiş oran mevcut durumdur; kanıt netse %50'ye kaçma" yazıldı.
  - Sayısal ve çok seçenekli istemler değişmedi.
  - Etkisini birkaç turda ölç.
- İş akışlarına `ASKNEWS_API_KEY` eklendi. Metaculus Cup zamanlaması kapatıldı. Test Bot iş akışı 3 soruyla sınırlı.

## Kurulum araçları
- `kurulum.py` (yalnızca standart kütüphane). Alt komutlar:
  - `anahtarlar`: tkinter penceresi açar. Kutulara Ctrl+V ya da sağ tıkla yapıştırılır; değerler nokta olarak görünür, "Göster" ile açılır. `.env` dosyasına yazar. tkinter yoksa konsolda her harf `*` olarak gösterilir. Kullanıcı konsoldaki getpass ile yapıştıramamıştı (görünmez giriş kafa karıştırdı), pencere bu yüzden eklendi.
  - `github`: Sırasıyla gh ile giriş (`workflow` izniyle), boş public depo `tahmin-botu`, Secrets, push. Bot anahtarsız hiç çalışmasın diye Secrets push'tan önce gönderilir.
  - `gizli-gonder`, `kontrol`.
- `.bat` dosyaları: `anahtarlari_gir.bat`, `github_kur.bat`, `test_et.bat`. Kullanıcı çift tıklayarak çalıştırır.
- Git ve gh taşınabilir sürümler, `%LOCALAPPDATA%\Programs\MinGit\cmd` ve `%LOCALAPPDATA%\Programs\gh\bin` altında (1 Aralık 2026'da kuruldu, SHA-256 doğrulandı). `kurulum.py` bunları PATH'e kendisi ekler.
- Başlangıç ayarı: tournament iş akışı `--mode minibench` ile çalışıyor. Ücretsiz kredi başvuruları güz sezonunda kapalı (2 Aralık 2026); ocak sezonundan önce açılınca ana turnuvayı da ekle. `TAHMIN_SAYISI` varsayılanı 2. Kullanıcı 2 Aralık 2026'da bunu onayladı: 5$'lık bakiye ocaktaki kredilere kadar yetsin diye. Kredi gelince 4'e çıkar.
- 2 Aralık 2026 ilk gerçek test (`--dry-run`, 3 test sorusu, 2 tahmin): 3/3 başarılı, 0 hata, iki model de kullanıldı, Perplexity araştırması çalıştı. OpenRouter'daki gerçek harcama 0,11$ (soru başına ~0,04$). litellm'in tahmini 0,25$'dı, yani fazla tahmin ediyor.
- OpenRouter model bilgisi (2 Aralık 2026):
  - Claude 5.x: akıl yürütme zorunlu, varsayılanı "high". Akıl yürütme token'ları kullanım bilgisinde 0 görünüyor; bu bir raporlama eksikliği.
  - GPT-6.2 Sol: varsayılanı "medium". Bizim `reasoning_effort="high"` ayarımız işe yarıyor (akıl yürütme token'ları göründü).
- 2 Aralık 2026: Metaculus bot anahtarı `.env`'ye kaydedildi ve doğrulandı (bot-testing-area'dan okuma çalıştı).

## Yayın (2 Aralık 2026)
- Depo: https://github.com/yavuzselimcolak33-collab/tahmin-botu (public, `main` dalı). `gh` girişi kullanıcının hesabıyla yapıldı (`workflow` izni var).
- Secrets: `METACULUS_TOKEN`, `OPENROUTER_API_KEY`. AskNews henüz yok.
- Test Bot çalışması: 3 soruya bot-testing-area'da tahmin gönderildi, 0 hata. 4 tahminle gerçek maliyet soru başına ~0,07$ (OpenRouter `usage` alanından ölçüldü; litellm tahmini bunun yaklaşık 2 katı).
- OpenRouter: 5$ yüklendi (hesapta `total_credits` 5$ görünüyor). 2 Aralık'ta kalan 4,64$, anahtar limiti 15$. 2 tahminle MiniBench'te ayda ~4,5$ harcanması bekleniyor.
- 2 Aralık 2026: depo değişkeni `REVIEW_BOT_ENABLED=true` yapıldı. Haftalık isabet raporu her pazartesi 06:00 UTC'de çalışıyor (ücretsiz). AskNews başvurusu kullanıcıda.
- Zamanlanmış görev ilk kez 2 Aralık 15:59 UTC'de çalıştı (push'tan ~2,5 saat sonra; GitHub gecikmesi). İlk çalışmalarda açık soru yoktu.
- Ocakta yapılacaklar:
  - Metaculus kredi başvurusu yeniden açılınca formdan başvur.
  - Bahar 2027 sezonu için `run_bot_on_tournament.yaml`'daki `--mode minibench` kısmını kaldır.
- `kurulum.py github --onayli --test evet`: kullanıcı onayı sohbette alındığında etkileşimsiz yayın için.

## Kesin kurallar
- Canlı turnuva sorularına bakıp botu onlara göre ayarlama. `--dry-run`'ı canlı turnuvaya açma.
- `skip_previously_forecasted_questions=True` kalmalı: bot turnuvasında her soruya tek tahmin verilir.
- Döngüde insan olmaz. Bot yorumları gizli kalır (şablon bunu kendisi yapıyor).
- `.env` dosyasını asla commit etme. Anahtarları okuma veya ekrana yazdırma; kullanıcı kendisi girer.

## Windows notu
Uzun klasör yollarında `.venv` bozuluyor (MAX_PATH sınırı). Ortamı kısa bir yola kur: `UV_PROJECT_ENVIRONMENT=%LOCALAPPDATA%\tahmin-botu-venv` (`test_et.bat` bunu kendisi yapıyor).

## Kanıtlar (FutureEval Bahar 2026 sonuçları)
- Başarıyı en çok model seçimi belirliyor.
- Yüksek akıl yürütme 8 karşılaştırmanın 8'inde daha iyiydi.
- Birbirini tamamlayan iki modelin birleşimi tek modelden iyi.
- Birden çok araştırma kaynağı skorla ilişkili.
- Olasılıkları uçlara doğru itmek (extremizing) tartışmalı. Uygulanmadı.
