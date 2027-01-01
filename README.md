<div align="center">

<img src="docs/media/logo.png" width="104" alt="Suffer Launcher logosu">

# Suffer Launcher

**Kara delik temalı, sıvı cam arayüzlü Minecraft launcher'ı.**<br>
Aynı kara delik oyunun içinde de var: Minecraft'ın ana menüsü olur ve farenden çıkan ışıkları yutar.

[**⬇ Windows için indir**](https://github.com/demircanisci29-hash/suffer-launcher/releases) &nbsp;·&nbsp; [**Web sayfası**](https://demircanisci29-hash.github.io/suffer-launcher/) &nbsp;·&nbsp; [Oyunun içi](#oyunun-içinde) &nbsp;·&nbsp; [Launcher](#launcher) &nbsp;·&nbsp; [Kurulum](#indirme-ve-kurulum) &nbsp;·&nbsp; [Kaynak koddan çalıştırma](#kaynak-koddan-çalıştırma)

<img src="docs/media/game-opening.webp" width="800" alt="Minecraft açılırken kara delik beliriyor, düğmeler yerine kayıyor, fareden çıkan ışıklar deliğe doğru kıvrılıp yutuluyor">

*Minecraft 26.3'ün gerçek ana menüsü*

</div>

> **English:** Suffer Launcher is a Windows Minecraft launcher with a liquid glass interface and a black hole video background. For Fabric 26.3 and 1.21.11 it also turns
> the menus of Minecraft itself into the black hole: light leaves your mouse pointer and is swallowed. The interface is in English, this page is in Turkish.

**▶ Hepsi bir arada:** [tanıtım videosunu izle](https://demircanisci29-hash.github.io/suffer-launcher/#video) (1 dk 41 sn, 1080p, sessiz)

---

## Oyunun içinde

Oyunu launcher'dan başlatınca Minecraft'ın ana menüsü kara deliğe dönüşür. Arkada bir video döner. Fareyi oynattıkça imleçten ışıklar çıkar, deliğe yaklaştıkça hızlanıp
ipliğe dönüşür ve içine düşer; deliğin halkası o noktada parlar. Tıklayınca da ışık saçılır.

**Sinematik açılış:** Mojang ekranının yerinde kısa bir film var. Steve uzayda süzülen bir adada durur, ayağının dibinde küçük bir kara delik, karşısında dev Mojang logosu. Oyun yüklenirken kamera onu uzaktan,
omzunun üstünden ve önden gösterir. Her şey hazır olunca ağır çekimde tekme atar; kara delik logoyu yutar, adayı parçalar, Steve'i de içine çeker ve büyüyüp ana menünün arka planı olur. Beklemek istemezsen
tıkla ya da boşluk tuşuna bas.

<div align="center"><img src="docs/media/game-film.webp" width="800" alt="Steve küçük kara deliğe tekme atıyor; delik Mojang logosunu ve adayı yutup ana menünün arka planı oluyor"></div>

Düğmeler Minecraft'ın kendi düğmeleridir, yalnızca görünüşleri değişir. Başka modların eklediği düğmeler, ipuçları ve klavye kullanımı çalışmaya devam eder.

| Ayarlar ve dünya kurma | Dünyanın içinde |
|:---:|:---:|
| <img src="docs/media/game-menus.webp" width="420" alt="Ayarlar, görüntü ayarları ve dünya kurma ekranı cam düğmelerle"> | <img src="docs/media/game-world.webp" width="420" alt="Dünyanın içinde açılan duraklatma menüsü"> |

Renkler launcher temasından gelir: **Liquid Black Hole** mor, **Blueshift** mavi, **Redshift** turuncu.

<div align="center"><img src="docs/media/game-themes.webp" width="800" alt="Aynı menü mor, mavi ve turuncu temalarda"></div>

**Gerekenler:** Fabric ile Minecraft **26.3** ya da **1.21.11**. Başka mod gerekmez ve mods klasörüne hiçbir şey kopyalanmaz. Diğer sürümler ve Vanilla kendi menüsüyle açılır.<br>
**Kapatmak için:** Settings → Appearance → *Black hole menu in Minecraft*. Yalnızca açılış sahnesi için: *Opening scene in Minecraft*.<br>
Test bilgisayarında (RTX 3050 dizüstü, 1080p) menü 60 FPS verdi, Minecraft'ın kendi menüsüyle aynı. Nasıl çalıştığı: [docs/INGAME_MENU.md](docs/INGAME_MENU.md).

### Kara delik envanterin arkasında
Oyunun pencereleri için ayrı bir **kaynak paketi** de var. Envanter, sandık, üretim masası, ocak, büyü masası ve diğer bütün pencerelerin arkasında kara delik durur; yuvalar, sıcak çubuk, düğmeler ve ipuçları
koyu camdan olur, güneş bile küçük bir kara deliktir. Renkleri launcher temandan gelir.

<div align="center"><img src="docs/media/game-pack.webp" width="800" alt="Envanter, sandık ve yaratıcı envanterin arkasında turuncu, mor ve mavi kara delik"></div>

**Açmak için:** Resource Packs → **Add black hole pack**. Mod gerekmez, Vanilla profilde de çalışır. Minecraft **26.3** ve **1.21.11** içindir. Ayrıntılar: [docs/RESOURCE_PACK.md](docs/RESOURCE_PACK.md).

---

## Launcher

<div align="center"><img src="docs/media/launcher-tour.webp" width="800" alt="Launcher'da sayfalar arasında gezinti"></div>

### Oyunu başlat
Tek düğme: **Launch**. Launcher gerekli Java sürümünü bulur ya da indirir, Minecraft'ı ve yükleyiciyi kurar, her dosyayı doğrular ve oyunu açar. Aynı düğme hazırlığı iptal eder ya
da oyunu kapatır. Oyun çökerse nedeni okunabilir bir raporla gösterilir.

<div align="center"><img src="docs/media/launcher-launch.webp" width="800" alt="Launch düğmesine basılıyor, hazırlık ilerliyor ve Minecraft çalışıyor"></div>

### Profiller
Her profilin (instance) kendi modları, dünyaları ve ayarları vardır. Yeni profil penceresinde Minecraft'ın **bütün sürümleri** listelenir; istersen snapshot, beta ve alfalar da. **Vanilla, Fabric, Forge,
NeoForge** ve **Quilt** seçilebilir, seçtiğin sürüm için o yükleyici yoksa pencere bunu hemen söyler. Sürüm ya da yükleyici değişince modlar da kendiliğinden o sürümün setine geçer. Vanilla iken eklediğin
modlar, profile bir yükleyici seçince onunla birlikte gelir. Profiller çoğaltılabilir, yedeklenebilir, dışa ve içe aktarılabilir.

<div align="center"><img src="docs/media/launcher-new-instance.webp" width="800" alt="Yeni profil penceresinde Minecraft sürümlerinin listesi açık"></div>

### Mod mağazası
Modrinth'te arama yapar, seçili profile uyan modları gösterir ve gereken diğer modlarla birlikte kurar. Kurulu modların güncellemelerini bulur, uyumsuzlukları bildirir. CurseForge da
desteklenir, bunun için kendi (ücretsiz) API anahtarın gerekir.

<div align="center"><img src="docs/media/launcher-store.webp" width="800" alt="Mod mağazasında arama ve mod ayrıntıları"></div>

### Dünyalar ve ekran görüntüleri
Dünyaları tek tıkla yedekler, geri yükler ve taşır; geri yüklerken o anki dünyayı silmez, kenara ayırır. Ekran görüntülerine buradan bakabilir, onları dışa aktarabilir ya da silebilirsin.

<div align="center"><img src="docs/media/launcher-worlds.webp" width="800" alt="Dünya yedekleme ve ekran görüntüsü önizleme"></div>

### Görünüm
Üç tema, cam yoğunluğu, fare ışığı, arka plan videosu (kendi videolarını da ekleyebilirsin) ve düşük güç modu. Oyun çalışırken arka plan videosu durur ve belleği boşaltır.

<div align="center"><img src="docs/media/launcher-themes.webp" width="800" alt="Temalar arasında geçiş"></div>

<details>
<summary><b>Bütün sayfalar (büyük görüntüler)</b></summary>
<br>

| | |
|:---:|:---:|
| **Home**<br><img src="docs/media/page-home.webp" width="420" alt="Home sayfası"> | **Instances**<br><img src="docs/media/page-instances.webp" width="420" alt="Instances sayfası"> |
| **Mods**<br><img src="docs/media/page-mods.webp" width="420" alt="Mods sayfası"> | **Mod Store**<br><img src="docs/media/page-store.webp" width="420" alt="Mod Store sayfası"> |
| **Worlds**<br><img src="docs/media/page-worlds.webp" width="420" alt="Worlds sayfası"> | **Screenshots**<br><img src="docs/media/page-screenshots.webp" width="420" alt="Screenshots sayfası"> |
| **Downloads**<br><img src="docs/media/page-downloads.webp" width="420" alt="Downloads sayfası"> | **Cloud**<br><img src="docs/media/page-cloud.webp" width="420" alt="Cloud sayfası"> |
| **Resource Packs**<br><img src="docs/media/page-packs.webp" width="420" alt="Resource Packs sayfası"> | **Accounts**<br><img src="docs/media/page-accounts.webp" width="420" alt="Accounts sayfası"> |
| **Settings → General**<br><img src="docs/media/page-settings-general.webp" width="420" alt="Genel ayarlar"> | **Settings → Java**<br><img src="docs/media/page-settings-java.webp" width="420" alt="Java ayarları"> |
| **Settings → Downloads**<br><img src="docs/media/page-settings-downloads.webp" width="420" alt="İndirme ayarları"> | **Settings → Appearance**<br><img src="docs/media/page-settings-appearance.webp" width="420" alt="Görünüm ayarları"> |

</details>

<sub>Görüntüler launcher'ın ve Minecraft'ın kendisinden alındı. Profil adları, dünyalar ve indirme geçmişi tanıtım için hazırlanmış örneklerdir.</sub>

---

## İndirme ve kurulum

1. [Releases](https://github.com/demircanisci29-hash/suffer-launcher/releases) sayfasından `Suffer-Launcher-0.5.0-dev-win64.zip` dosyasını indir.
2. Zip'i bir klasöre çıkar (dosyaların hepsi birlikte kalmalı).
3. Klasördeki **Suffer Launcher.exe** dosyasını aç.

Python ya da Java kurman gerekmez. Launcher'ı kaldırmak için klasörü sil; oyun dosyaların ve ayarların `C:\Users\<adın>\.suffer_launcher` klasöründe durur.

> [!NOTE]
> **Windows uyarı verirse:** Program dijital olarak imzalı değil, bu yüzden Windows onu tanımaz. SmartScreen penceresinde *Ek bilgi → Yine de çalıştır* seçeneği vardır.
> **Akıllı Uygulama Denetimi** (Smart App Control) açık olan bilgisayarlarda Windows imzasız programları tamamen engelleyebilir; o zaman launcher'ı [kaynak koddan çalıştır](#kaynak-koddan-çalıştırma).
> Dosya bu sayfadaki koddan GitHub'ın kendi bilgisayarında derlenir ([derleme kayıtları](https://github.com/demircanisci29-hash/suffer-launcher/actions)); SHA-256 değeri sürümün yanındaki `SHA256SUMS.txt` dosyasındadır.

### İlk oyun
1. **Instances → New instance:** ad ver, Minecraft sürümünü ve yükleyiciyi seç. Kara delik menüsü için **Fabric** ile **26.3** ya da **1.21.11** seç.
2. **Accounts:** ilk açılışta "Player" adlı çevrimdışı bir hesap hazırdır. Microsoft hesabı eklemek için gerekenler: [docs/ACCOUNTS.md](docs/ACCOUNTS.md).
3. **Launch.** İlk açılışta oyun dosyaları indirilir, bu birkaç dakika sürebilir.

### Gerekenler
Windows 10 ya da 11 (64 bit). Test edilen: Windows 11, 8 GB bellek. Kara delik videosu ekran kartıyla çizilir; ekran kartı yetmezse launcher kendiliğinden sabit resme geçer.

---

## Kaynak koddan çalıştırma

[Python 3.12](https://www.python.org/downloads/) kurulu olmalı. Projeyi indirip klasöründe şunları çalıştır:

```powershell
pip install -r requirements.txt
```
```powershell
python main.py
```

| Ne için | Komut |
|---|---|
| Masaüstüne kısayol koymak | `python tools/make_shortcut.py` |
| Testler (kullanıcı verisine dokunmaz) | `python -m unittest discover -s tests -p "test_*.py"` |
| Windows programını derlemek | `pip install -r packaging/requirements-build.txt`, sonra `python tools/build_exe.py` |
| Oyun içi menüyü derlemek (JDK 25) | `cd ingame_menu`, sonra `gradlew` |
| Arayüz olmadan başlatmak, hata aramak | `python launch_cli.py "Profil adı"` |

## Sorun giderme

| Sorun | Çözüm |
|---|---|
| Launch oyunu açmıyor | Hata penceresindeki son satırlara bak. Kayıt dosyası: `%USERPROFILE%\.suffer_launcher\logs\launcher.log` |
| "This game needs Java 21 or newer" | Settings → Java → **Automatic** seç; launcher doğru Java'yı kendisi bulur |
| Oyunda kara delik yok | Home sayfasında profilin yanında **Black hole menu** yazmalı. **Original menu** yazıyorsa profil Vanilla ya da başka bir sürüm; Fabric ile 26.3 ya da 1.21.11 seç |
| Fabric seçtim ama oyun Vanilla gibi | Ana menüde sürümün yanında **FABRIC**, altta mod sayısı yazar. Sayı 0 ise Mods sayfasına bak: modları profil Vanilla iken eklediysen orada **Use … stored mods** düğmesi vardır |
| Menü bir modla çakışıyor | Settings → Appearance → *Black hole menu in Minecraft* anahtarını kapat |
| Launcher yavaş | Settings → Appearance → Performance mode → **Low power** |
| Ekran kartı sürücüsü sorunu | `SUFFER_BACKGROUND_SURFACE=software` ortam değişkeniyle başlat |

## Proje yapısı

```
main.py                   başlangıç noktası
suffer/                   launcher: ui/ ve pages/ arayüz, minecraft/ java/ downloads/ mods/ worlds/ motor
ingame_menu/              Minecraft'ın içindeki menü (Fabric modu, Java), hazır dosyaları assets/ingame/
suffer_cloud/, deploy/    isteğe bağlı bulut sunucusu
assets/                   arka plan videoları, oyun içi video ve kaynak paketi
packaging/, tools/        Windows programını, videoları ve simgeleri üreten araçlar
tests/                    otomatik testler
```

| Belge | |
|---|---|
| [Oyun içi menü](docs/INGAME_MENU.md) · [kaynak paketi](docs/RESOURCE_PACK.md) | nasıl çalışır, nasıl derlenir, ölçümler |
| [Tasarım sistemi](docs/DESIGN_SYSTEM.md) | renkler, cam, bileşenler |
| [Modlar](docs/MODS.md) · [İndirmeler](docs/DOWNLOADS.md) · [Dünyalar](docs/WORLDS_SCREENSHOTS.md) · [Hesaplar](docs/ACCOUNTS.md) | özelliklerin ayrıntıları |
| [Suffer Cloud](docs/CLOUD.md) · [sunucu kurulumu](docs/CLOUD_DEPLOY.md) | kendi sunucunda ayar ve yedek eşitleme; adres girmeden hiçbir şey gönderilmez |
| [Değişiklikler](CHANGELOG.md) · [teknik rapor](PHASE9_TECHNICAL_REPORT.md) · [plan](docs/PLAN.md) · [yeni sürüm yayınlama](docs/RELEASING.md) | |

## Durum

Bu bir **geliştirme sürümü** (0.5.0-dev). Günlük kullanımda Windows 11, Vanilla ve Fabric denendi. Henüz gerçek koşullarda denenmeyenler: Microsoft girişi (onaylı bir uygulama kimliği
ister), CurseForge, Forge/NeoForge/Quilt kurulumu, Windows 10. Linux ve macOS denenmedi. 535 otomatik testin 511'i Windows'ta geçiyor; 20'si Linux'a göre yazıldığı için başarısız,
4'ü bu yüzden atlanıyor ([ayrıntılar](PHASE9_TECHNICAL_REPORT.md#5-tests)).

## Lisanslar

Kullanılan yazılımlar ve lisansları: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Kara delik videoları bu projedeki araçlarla üretildi, hazır görüntü kullanılmadı.

Oynamak için bir Minecraft lisansın olmalı. **Suffer Launcher resmî bir Minecraft ürünü değildir; Mojang ya da Microsoft tarafından onaylanmamıştır ve onlarla bağlantılı değildir.**
