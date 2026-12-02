# Tahmin Botu: Başlangıç Rehberi

## Kısaca ne oluyor?

**Metaculus** bir tahmin sitesi. Sitede "Mart'ta ABD'de enflasyon %3'ün üstünde olacak mı?" gibi sorular açılıyor ve cevap bir olasılık oluyor (örneğin %30).

**FutureEval**, bu sitede yalnızca yapay zekâ botlarının yarıştığı turnuva. İki bölümü var:

| Yarışma | Soru sayısı | Ödül |
|---|---|---|
| **MiniBench** | İki haftada ~60 soru | Her tur 1.000$ |
| **Ana turnuva** | Dört ayda ~300–400 soru | Sezon başına 50.000$ |

**Puanlama:** Soru sonuçlanınca botun verdiği olasılık diğer botlarınkiyle karşılaştırılır. Doğru tarafa ölçülü bir olasılık veren puan kazanır. %99 deyip yanılan ise çok puan kaybeder.

**Bizim botun yaptığı** (tamamen otomatik, insan müdahalesi kural gereği yasak):
1. Açık soruyu okur.
2. Haber ve web araştırması yapar (AskNews + Perplexity).
3. Soruyu GPT'ye ve Claude'a ikişer kez sordurur.
4. Dört cevabın ortancasını (medyanını) gönderir.

**Nerede çalışır?** Sorular rastgele saatlerde açılıp sadece 3 saat açık kalıyor. Bu yüzden bot, GitHub'ın ücretsiz sunucularında 20 dakikada bir çalışıyor. Bilgisayarınızın açık kalması gerekmiyor.

**Para:** Sıralamada üstte olan botlar ödül havuzundan pay alır. Ödeme Türkiye'deki banka hesabınıza havaleyle yapılır (Ramp üzerinden, TL veya USD).

**Masraf:** Yapay zekâ kullanımı ücretli (OpenRouter). İlk gerçek testte soru başına ~0,04$ çıktı (2 tahminle). Şu anki 4 tahminli ayarla soru başına ~0,08$ bekleniyor; yalnızca MiniBench için bu ayda ~8–10$ eder. Metaculus'un ücretsiz kredi başvuruları ocaktaki yeni sezondan önce yeniden açılacak.

**Gerçekçi beklenti:** Yüzlerce bot yarışıyor. İlk aylarda ödül beklemeyin. Asıl amaç botu çalıştırmak ve zamanla iyileştirmek.

## Neden bu hesaplar gerekiyor?

| Hesap | Ne işe yarar | Ücret |
|---|---|---|
| Metaculus | Botun kimliği; tahminleri bu hesapla gönderir | Ücretsiz |
| OpenRouter | Botun "beyni" (GPT ve Claude modelleri) | Kullandıkça ödenir |
| AskNews | Haber araştırması | Bot yapımcılarına ücretsiz |
| GitHub | Botu 7/24 ücretsiz çalıştıran sunucu | Ücretsiz |

## Sizin yapacaklarınız (7 adım)

1. **Metaculus:** Bir hesap açın. Sonra [bot sayfasında](https://www.metaculus.com/accounts/settings/bots/) **Create Bot** deyin ve verilen anahtarı kopyalayıp bir yere not edin.
2. **[Katılım formunu](https://forms.gle/aQdYMq9Pisrf1v7d8) doldurun.** Zorunlu. Ücretsiz kredi başvurusu da aynı formda yapılıyor, ama başvurular güz sezonu için kapalı; ocaktaki sezondan önce yeniden açılacak.
3. **OpenRouter:**
   - [openrouter.ai](https://openrouter.ai) adresinde hesap açın.
   - **Credits** bölümünden 10–20$ yükleyin.
   - [Keys](https://openrouter.ai/keys) sayfasında bir anahtar oluşturun.
   - Anahtarın ayarlarına mutlaka bir **harcama limiti** koyun (örneğin 30$).
4. **AskNews (isteğe bağlı, ücretsiz):**
   - Bot e-postanızla [my.asknews.app](https://my.asknews.app) adresine kaydolun.
   - contact@asknews.app adresine bot adı, e-posta, ad-soyad ve LinkedIn bilgilerinizle bir e-posta yazın.
   - Onay gelince [anahtar sayfasından](https://my.asknews.app/en/settings/api-credentials) anahtarı alın.
5. **GitHub:** [github.com/signup](https://github.com/signup) adresinden bir hesap açın.
6. **`anahtarlari_gir.bat`** dosyasına çift tıklayın. Açılan pencerede her anahtarı kendi kutusuna yapıştırın (Ctrl+V ya da sağ tık > Yapıştır) ve **Kaydet**'e basın. Harfler nokta olarak görünür; kontrol etmek isterseniz **Göster**'i işaretleyin.
7. **`github_kur.bat`** dosyasına çift tıklayın.
   - Tarayıcıda GitHub girişini onaylayın.
   - Bot yayına alınır ve 20 dakikada bir çalışmaya başlar.
   - İsterseniz önce `test_et.bat` ile bilgisayarınızda bir deneme yapabilirsiniz. Bu deneme hiçbir şey göndermez ve ~1–2$ tutar.

## Botu nasıl izlerim?

- **GitHub:** `github.com/<kullanıcı-adınız>/tahmin-botu/actions` sayfasında her 20 dakikada bir çalışma görünür. Yeşil işaret, çalışmanın sorunsuz bittiğini gösterir.
- **Metaculus:** Botunuzun profilinde verdiği tahminleri görebilirsiniz.
- **OpenRouter:** **Activity** sayfasında harcamanızı takip edebilirsiniz.

## Sonradan değiştirilebilecekler

| Ne | Nasıl |
|---|---|
| Ana turnuvaya da katılmak | `.github/workflows/run_bot_on_tournament.yaml` dosyasındaki `--mode minibench` kısmını silin |
| Daha güçlü (yaklaşık 4 kat pahalı) modeller | `.env` dosyasına `BOT_MODEL_PROFILI=guclu` ekleyin (GitHub'da çalışan botta değişiklik `main.py` üzerinden yapılır) |
| Soru başına tahmin sayısı | `BOT_TAHMIN_SAYISI` (varsayılan 4; daha ucuz çalıştırmak için 2) |
| Anahtarı değiştirmek | `anahtarlari_gir.bat` dosyasını yeniden çalıştırın; yeni anahtarları GitHub'a da gönderir |

## Turnuva kuralları

- Tahminleri elle düzeltmek veya kopyalamak **yasak**. Bot tamamen kendi başına çalışmalı.
- Canlı turnuvanın açık sorularına bakıp botu onlara göre ayarlamak **yasak**. Deneme modu bu yüzden yalnızca test sorularında çalışıyor.
- Bot turnuvalarında her soruya **tek tahmin** verilir. Bot bu kuralı kendisi uyguluyor.
- Her kişi yalnızca **bir** ödüllü bot çalıştırabilir.
- Ödül almak için kod ya da botun nasıl çalıştığını anlatan bir açıklama gönderilir. Kodunuz GitHub'da açık olduğu için bu zaten hazır olacak.

## Kaba maliyet tablosu

Ölçüm: 2 Aralık 2026'daki ilk testte 3 soru, 2 tahminle toplam 0,11$ tuttu (soru başına ~0,04$). Aşağıdakiler bu ölçüme dayanan tahminler; gerçek turnuva soruları biraz daha uzun olabilir.

| Ayar | Soru başına | Toplam |
|---|---|---|
| Sadece MiniBench, 4 tahmin (şu anki ayar) | ~0,08$ | ayda ~8–10$ |
| Sadece MiniBench, 2 tahmin | ~0,04$ | ayda ~5$ |
| MiniBench + ana turnuva, 4 tahmin | ~0,08$ | ayda ~15$ |
| `guclu` profil, MiniBench + ana turnuva, 4 tahmin | ~0,30$ | ayda ~60$ |

## Teknik notlar

| Konu | Ayrıntı |
|---|---|
| Python ortamı | `%LOCALAPPDATA%\tahmin-botu-venv` |
| Git ve GitHub CLI | `%LOCALAPPDATA%\Programs\MinGit` ve `%LOCALAPPDATA%\Programs\gh` (taşınabilir sürümler, yönetici izni gerekmez) |
| `main.py` | Botun kendisi. Ayarlar en üstteki **BOT AYARLARI** bölümünde. |
| `kurulum.py` | Anahtar girişi ve GitHub kurulumu için araç |
| `.env` | Anahtarlarınız. Gizli tutulur ve GitHub'a yüklenmez. |
| `README.md` | Metaculus şablonunun orijinal İngilizce açıklaması |
