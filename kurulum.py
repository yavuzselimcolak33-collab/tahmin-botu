"""Tahmin botu kurulum aracı (yalnızca Python standart kütüphanesi kullanır).

Genelde .bat dosyaları çağırır:
    python kurulum.py anahtarlar    -> anahtarları gizli olarak sorar, .env dosyasına yazar
    python kurulum.py github        -> GitHub'a giriş, depo oluşturma, gizli anahtarlar, yükleme
    python kurulum.py gizli-gonder  -> .env'deki anahtarları GitHub'daki depoya yeniden gönderir
    python kurulum.py kontrol       -> zorunlu anahtarlar .env'de var mı (çıkış kodu 0 = tamam)

Güvenlik: Anahtarlar ekrana yazılmaz ve komut satırında taşınmaz. GitHub'a stdin ile
gönderilir. .env dosyası hiçbir zaman GitHub'a yüklenmez.
"""
from __future__ import annotations

import argparse
import getpass
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PROJE = Path(__file__).resolve().parent
ENV_DOSYASI = PROJE / ".env"
SABLON = PROJE / ".env.template"
DEPO_ADI = "tahmin-botu"
YER_TUTUCULAR = {"", "REPLACE_ME", "1234567890", "your-token-here", "your-api-key-here"}

# (ad, açıklama, zorunlu mu)
ANAHTARLAR: list[tuple[str, str, bool]] = [
    ("METACULUS_TOKEN", "Metaculus bot anahtarı", True),
    ("OPENROUTER_API_KEY", "OpenRouter anahtarı", True),
    ("ASKNEWS_CLIENT_ID", "AskNews Client ID", False),
    ("ASKNEWS_SECRET", "AskNews Client Secret", False),
    ("ASKNEWS_API_KEY", "AskNews API Key (yeni tip tek anahtar)", False),
]

# Taşınabilir Git ve GitHub CLI'nin yeri (kurulum için yönetici izni gerekmez).
_PROGRAMLAR = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs"
ARAC_KLASORLERI = [_PROGRAMLAR / "MinGit" / "cmd", _PROGRAMLAR / "gh" / "bin"]


def _path_genislet() -> None:
    ek = [str(p) for p in ARAC_KLASORLERI if p.is_dir()]
    if ek:
        os.environ["PATH"] = os.pathsep.join(ek + [os.environ.get("PATH", "")])


def _calistir(komut: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(komut, cwd=PROJE, text=True, **kw)


def _evet_mi(soru: str) -> bool:
    return input(soru).strip().lower() in ("e", "evet")


# ------------------------------------------------------------------ .env işlemleri
def env_oku(yol: Path | None = None) -> dict[str, str]:
    """Yorum olmayan ANAHTAR=değer satırlarını okur."""
    yol = yol or ENV_DOSYASI
    degerler: dict[str, str] = {}
    if not yol.exists():
        return degerler
    for satir in yol.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([A-Z][A-Z0-9_]*)\s*=\s*(.*?)\s*$", satir)
        if m:
            degerler[m.group(1)] = m.group(2).strip('"').strip("'")
    return degerler


def gercek_mi(deger: str | None) -> bool:
    return bool(deger) and deger.strip() not in YER_TUTUCULAR


def env_yaz(yeni: dict[str, str], yol: Path | None = None) -> None:
    """Anahtarın satırını (yorum satırı olsa bile) günceller, yoksa sona ekler."""
    yol = yol or ENV_DOSYASI
    satirlar = yol.read_text(encoding="utf-8").splitlines() if yol.exists() else []
    kalan = dict(yeni)
    for i, satir in enumerate(satirlar):
        m = re.match(r"^\s*#?\s*([A-Z][A-Z0-9_]*)\s*=", satir)
        if m and m.group(1) in kalan:
            ad = m.group(1)
            satirlar[i] = f"{ad}={kalan.pop(ad)}"
    satirlar.extend(f"{ad}={deger}" for ad, deger in kalan.items())
    yol.write_text("\n".join(satirlar) + "\n", encoding="utf-8")


def eksik_zorunlular(yol: Path | None = None) -> list[str]:
    degerler = env_oku(yol)
    return [ad for ad, _, zorunlu in ANAHTARLAR if zorunlu and not gercek_mi(degerler.get(ad))]


# ------------------------------------------------------------------ anahtar girişi
def anahtarlari_sor() -> int:
    """Önce pencereli giriş (kutulara yapıştırma), olmazsa konsolda yıldızlı giriş."""
    if not ENV_DOSYASI.exists():
        shutil.copyfile(SABLON, ENV_DOSYASI)
    try:
        import tkinter  # noqa: F401
    except ImportError:
        kod = _anahtarlari_konsolda_sor()
    else:
        print("Açılan pencereye anahtarlarınızı yapıştırın, sonra 'Kaydet'e basın.")
        kod = anahtar_penceresi()
        print("Kaydedildi." if kod == 0 else "Zorunlu anahtarlardan eksik olan var.")
    if kod == 0 and _github_hazir_mi() and _evet_mi(
        "\nAnahtarlar GitHub'daki botunuza da gönderilsin mi? (E/H): "
    ):
        return gizli_anahtarlari_gonder()
    return kod


def _pencere_kur():
    """Anahtar penceresini kurar. (kök, kutular, kaydet, sonuç) döndürür; testte de kullanılır."""
    import tkinter as tk
    from tkinter import messagebox

    mevcut = env_oku()
    kok = tk.Tk()
    kok.title("Tahmin Botu - Anahtarlar")
    kok.resizable(False, False)
    sonuc = {"kod": 1}

    tk.Label(kok, justify="left", wraplength=560, text=(
        "Anahtarlarınızı ilgili kutuya yapıştırın: Ctrl+V ya da sağ tık > Yapıştır.\n"
        "Güvenlik için harfler nokta olarak görünür; kontrol etmek için 'Göster'i işaretleyin.\n"
        "Boş bıraktığınız kutudaki eski anahtar olduğu gibi korunur."
    )).grid(row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(12, 8))

    menu = tk.Menu(kok, tearoff=0)
    hedef: dict = {"kutu": None}
    menu.add_command(label="Yapıştır", command=lambda: hedef["kutu"] and hedef["kutu"].event_generate("<<Paste>>"))
    menu.add_command(label="Temizle", command=lambda: hedef["kutu"] and hedef["kutu"].delete(0, "end"))

    def sag_tik(olay) -> None:
        hedef["kutu"] = olay.widget
        olay.widget.focus_set()
        menu.tk_popup(olay.x_root, olay.y_root)

    kutular: dict = {}
    for satir, (ad, aciklama, zorunlu) in enumerate(ANAHTARLAR, start=1):
        if gercek_mi(mevcut.get(ad)):
            durum, renk = "kayıtlı", "green"
        elif zorunlu:
            durum, renk = "ZORUNLU", "red"
        else:
            durum, renk = "isteğe bağlı", "gray"
        tk.Label(kok, text=aciklama).grid(row=satir, column=0, sticky="w", padx=(12, 6), pady=4)
        kutu = tk.Entry(kok, width=50, show="•")
        kutu.grid(row=satir, column=1, pady=4)
        kutu.bind("<Button-3>", sag_tik)
        tk.Label(kok, text=durum, fg=renk).grid(row=satir, column=2, sticky="w", padx=(6, 12))
        kutular[ad] = kutu

    goster = tk.BooleanVar(value=False)

    def gorunurluk() -> None:
        for kutu in kutular.values():
            kutu.config(show="" if goster.get() else "•")

    tk.Checkbutton(kok, text="Göster", variable=goster, command=gorunurluk).grid(
        row=len(ANAHTARLAR) + 1, column=1, sticky="w")

    def kaydet() -> None:
        yeni: dict[str, str] = {}
        for ad, kutu in kutular.items():
            deger = kutu.get().strip()
            if not deger:
                continue
            if any(c.isspace() for c in deger):
                messagebox.showerror("Hata", f"{ad} kutusundaki değerde boşluk var. "
                                     "Anahtarı yeniden kopyalayıp yapıştırın.", parent=kok)
                return
            yeni[ad] = deger
        if yeni:
            env_yaz(yeni)
        eksik = eksik_zorunlular()
        mesaj = f"{len(yeni)} anahtar kaydedildi."
        if eksik:
            messagebox.showwarning("Kaydedildi", mesaj + "\n\nHâlâ eksik zorunlu anahtar:\n"
                                   + "\n".join(eksik), parent=kok)
            sonuc["kod"] = 1
        else:
            messagebox.showinfo("Tamam", mesaj + "\n\nZorunlu anahtarların hepsi tamam.", parent=kok)
            sonuc["kod"] = 0
        kok.destroy()

    dugmeler = tk.Frame(kok)
    dugmeler.grid(row=len(ANAHTARLAR) + 2, column=0, columnspan=3, pady=(8, 12))
    tk.Button(dugmeler, text="Kaydet", width=14, command=kaydet).pack(side="left", padx=6)
    tk.Button(dugmeler, text="Vazgeç", width=14, command=kok.destroy).pack(side="left", padx=6)

    kutular[ANAHTARLAR[0][0]].focus_set()
    kok.lift()
    kok.attributes("-topmost", True)
    kok.after(600, lambda: kok.attributes("-topmost", False))
    return kok, kutular, kaydet, sonuc


def anahtar_penceresi() -> int:
    kok, _, _, sonuc = _pencere_kur()
    kok.mainloop()
    return sonuc["kod"]


def _gizli_oku(soru: str) -> str:
    """Konsolda her karakter için * gösteren gizli giriş (Windows); diğerlerinde getpass."""
    if os.name != "nt":
        return getpass.getpass(soru)
    import msvcrt

    print(soru, end="", flush=True)
    harfler: list[str] = []
    while True:
        c = msvcrt.getwch()
        if c in ("\r", "\n"):
            print()
            return "".join(harfler)
        if c == "\x03":
            raise KeyboardInterrupt
        if c in ("\x00", "\xe0"):  # ok tuşları vb.
            msvcrt.getwch()
            continue
        if c == "\b":
            if harfler:
                harfler.pop()
                print("\b \b", end="", flush=True)
            continue
        harfler.append(c)
        print("*", end="", flush=True)


def _anahtarlari_konsolda_sor() -> int:
    mevcut = env_oku()
    print("Anahtarlarınızı tek tek yapıştırıp Enter'a basın (her harf * olarak görünür).")
    print("Bir anahtarı değiştirmek istemiyorsanız boş bırakıp Enter'a basın.\n")
    yeni: dict[str, str] = {}
    for ad, aciklama, zorunlu in ANAHTARLAR:
        durum = "kayıtlı" if gercek_mi(mevcut.get(ad)) else "boş"
        tur = "zorunlu" if zorunlu else "isteğe bağlı"
        deger = _gizli_oku(f"{aciklama} [{tur}, şu an: {durum}]: ").strip()
        if not deger:
            print("   değiştirilmedi")
            continue
        if any(c.isspace() for c in deger):
            print("   UYARI: anahtar boşluk içeremez; bu değer kaydedilmedi.")
            continue
        yeni[ad] = deger
        print(f"   alındı ({len(deger)} karakter)")
    if yeni:
        env_yaz(yeni)
        print(f"\n{len(yeni)} anahtar .env dosyasına kaydedildi.")
    eksik = eksik_zorunlular()
    if eksik:
        print("Hâlâ eksik zorunlu anahtar: " + ", ".join(eksik))
        return 1
    print("Zorunlu anahtarların hepsi tamam.")
    return 0


# ------------------------------------------------------------------ GitHub
def _github_hazir_mi() -> bool:
    gh, git = shutil.which("gh"), shutil.which("git")
    if not gh or not git or not (PROJE / ".git").exists():
        return False
    if _calistir([gh, "auth", "status"], capture_output=True).returncode != 0:
        return False
    return _calistir([git, "remote", "get-url", "origin"], capture_output=True).returncode == 0


def gizli_anahtarlari_gonder(depo: str | None = None) -> int:
    """.env'deki anahtarları GitHub Secrets'a stdin ile gönderir (ekrana yazmadan)."""
    gh = shutil.which("gh")
    if not gh:
        print("GitHub CLI bulunamadı.")
        return 1
    degerler = env_oku()
    hata = 0
    for ad, _, _ in ANAHTARLAR:
        deger = degerler.get(ad)
        if not gercek_mi(deger):
            continue
        komut = [gh, "secret", "set", ad] + (["--repo", depo] if depo else [])
        r = _calistir(komut, input=deger, capture_output=True)
        if r.returncode == 0:
            print(f"   {ad}: GitHub'a gönderildi")
        else:
            hata += 1
            print(f"   {ad}: GÖNDERİLEMEDİ -> {r.stderr.strip()[:300]}")
    return 1 if hata else 0


BILGI = f"""Bu araç sırasıyla şunları yapar:
  1) GitHub hesabınıza giriş (tarayıcıda size gösterilen kodu girersiniz)
  2) Hesabınızda HERKESE AÇIK "{DEPO_ADI}" adlı bir depo oluşturur
     (botun kodu herkese görünür; .env dosyanız ve anahtarlarınız YÜKLENMEZ)
  3) Anahtarlarınızı deponun gizli ayarlarına (Secrets) gönderir
  4) Botu yükler. GitHub, botu her 20 dakikada bir MiniBench için ücretsiz çalıştırır.
"""


def github_kur(onayli: bool = False, test: str | None = None) -> int:
    """onayli=True: kullanıcı onayı sohbette alındı, E sorusu sorulmaz (etkileşimsiz çalıştırma).
    test: "evet"/"hayir" verilirse sondaki deneme sorusu sorulmaz."""
    git, gh = shutil.which("git"), shutil.which("gh")
    if not git or not gh:
        print("Git veya GitHub CLI bulunamadı. Claude'dan kurmasını isteyin.")
        return 1
    eksik = eksik_zorunlular()
    if eksik:
        print("Önce anahtarları girin (anahtarlari_gir.bat). Eksik: " + ", ".join(eksik))
        return 1
    print(BILGI)
    if not onayli and not _evet_mi("Devam etmek için E yazıp Enter'a basın: "):
        print("İptal edildi.")
        return 1

    # 1) Giriş. İş akışı dosyalarını yüklemek için 'workflow' izni gerekir.
    durum = _calistir([gh, "auth", "status"], capture_output=True)
    if durum.returncode != 0 and onayli:
        print("GitHub girişi yapılmamış. Önce giriş gerekli.")
        return 1
    if durum.returncode != 0:
        _calistir([gh, "auth", "login", "--hostname", "github.com",
                   "--git-protocol", "https", "--web", "--scopes", "workflow"])
    elif "workflow" not in (durum.stdout + durum.stderr):
        _calistir([gh, "auth", "refresh", "--hostname", "github.com", "--scopes", "workflow"])
    if _calistir([gh, "auth", "status"], capture_output=True).returncode != 0:
        print("GitHub girişi tamamlanmadı.")
        return 1
    _calistir([gh, "auth", "setup-git"], capture_output=True)
    kullanici = _calistir([gh, "api", "user", "--jq", ".login"], capture_output=True).stdout.strip()
    kimlik = _calistir([gh, "api", "user", "--jq", ".id"], capture_output=True).stdout.strip()
    if not kullanici:
        print("GitHub kullanıcı adı alınamadı.")
        return 1
    depo = f"{kullanici}/{DEPO_ADI}"

    # 2) Yerel kayıt. Güvenlik: .env asla yüklenmemeli.
    if not (PROJE / ".git").exists():
        _calistir([git, "init", "-b", "main"], capture_output=True)
    _calistir([git, "config", "user.name", kullanici])
    _calistir([git, "config", "user.email", f"{kimlik}+{kullanici}@users.noreply.github.com"])
    if _calistir([git, "check-ignore", "-q", ".env"]).returncode != 0:
        print("GÜVENLİK: .env dosyası .gitignore içinde değil; işlem durduruldu.")
        return 1
    _calistir([git, "add", "-A"])
    _calistir([git, "commit", "-m", "Tahmin botu"], capture_output=True)  # değişiklik yoksa sorun değil
    if _calistir([git, "ls-files", ".env"], capture_output=True).stdout.strip():
        print("GÜVENLİK: .env kayda girmiş; işlem durduruldu.")
        return 1

    # 3) Depo (boş) -> gizli anahtarlar -> yükleme. Böylece bot anahtarsız hiç çalışmaz.
    if _calistir([git, "remote", "get-url", "origin"], capture_output=True).returncode != 0:
        r = _calistir([gh, "repo", "create", DEPO_ADI, "--public",
                       "--description", "Metaculus FutureEval tahmin botu"])
        if r.returncode != 0:
            print(f"Depo oluşturulamadı (hesabınızda '{DEPO_ADI}' adlı bir depo zaten olabilir).")
            return 1
        _calistir([git, "remote", "add", "origin", f"https://github.com/{depo}.git"])
    print("\nAnahtarlar GitHub'ın gizli ayarlarına gönderiliyor...")
    if gizli_anahtarlari_gonder(depo) != 0:
        print("Bazı anahtarlar gönderilemedi; yükleme yapılmadı.")
        return 1
    if _calistir([git, "push", "-u", "origin", "main"]).returncode != 0:
        print("Yükleme başarısız.")
        return 1

    adres = f"https://github.com/{depo}"
    print(f"\nTAMAM! Deponuz: {adres}")
    print(f"Botun çalışmalarını buradan izleyebilirsiniz: {adres}/actions")
    print("Bot her 20 dakikada bir açık MiniBench sorularını kontrol edecek.")
    if test == "evet" or (test is None and _evet_mi(
        "\nŞimdi 3 test sorusuyla bir deneme çalıştırılsın mı? (maliyet birkaç sent) (E/H): "
    )):
        _calistir([gh, "workflow", "run", "test_bot.yaml", "--repo", depo])
        print(f"Deneme başlatıldı. Birkaç dakika sonra sonuca bakın: {adres}/actions")
    return 0


# ------------------------------------------------------------------ giriş noktası
def main() -> int:
    for akis in (sys.stdout, sys.stderr):
        if hasattr(akis, "reconfigure"):
            akis.reconfigure(errors="replace")
    _path_genislet()
    p = argparse.ArgumentParser(description="Tahmin botu kurulum aracı")
    p.add_argument("islem", choices=["anahtarlar", "github", "gizli-gonder", "kontrol"])
    p.add_argument("--onayli", action="store_true",
                   help="github: onay sohbette alındı; E sorusunu sorma (etkileşimsiz)")
    p.add_argument("--test", choices=["evet", "hayir"], default=None,
                   help="github: sondaki deneme çalıştırması sorusunun cevabı")
    args = p.parse_args()
    islem = args.islem
    if islem == "anahtarlar":
        return anahtarlari_sor()
    if islem == "github":
        return github_kur(onayli=args.onayli, test=args.test)
    if islem == "gizli-gonder":
        return gizli_anahtarlari_gonder()
    eksik = eksik_zorunlular()
    print("Eksik zorunlu anahtar: " + ", ".join(eksik) if eksik else "Zorunlu anahtarlar tamam.")
    return 1 if eksik else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nİptal edildi.")
        sys.exit(1)
