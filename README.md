# Sirius 🐾

Sirius: siyah French Bulldog'un pixel-art masaüstü evcil hayvanı.
Taskbarın üstünde yürür, koşar (zoomies!), oturur, koklar, uyur, havlar.

## Hızlı başlangıç (CachyOS)

```bash
sudo pacman -S --needed python-pyqt6 python-pillow
python3 pet.py
```

Kalıcı kurulum + oturum açılışında otomatik başlatma: `./install.sh`

## Kontroller
| Eylem | Sonuç |
|---|---|
| Sol tık | Havlar ya da zıplar (uyuyorsa gerinerek uyanır) |
| Sürükle & bırak | Tutar, fırlatırsan düşer (pencere üstüne de konabilir) |
| Sağ tık | Otur, Uyu, Kokla, Zoomies!, Havla, Bir pencereye çık, Peşimden gel, Ayarlar |

Menü komutlarını Sirius bölünmeden yerine getirir: **Uyu** sen tıklayana kadar (en fazla 30 dk), **Otur** 1,5 dk sürer. Komut verince "Peşimden gel" kapanır; uyurken ya da otururken bildirimlere havlamaz.
| Tepsi ikonu | Sol tık: göster/gizle. Sağ tık: Yanıma çağır, Peşimden gel, Ayarlar, Çıkış |

## Özellikler (hepsi Ayarlar menüsünden açılıp kapanır)
- **Mevsim kıyafetleri:** Kışın Noel şapkası, yazın güneş gözlüğü; ilkbahar ve sonbaharda
  kıyafetsiz. "Mevsim" alt menüsünden otomatik ya da elle seçilir.
- **Pencerelerin üstüne çıksın (KDE):** Açık pencerelerin üst kenarına zıplar, orada
  gezer ve uyur. Pencere taşınınca onunla gider; kapanınca, küçülünce ya da üstü
  başka pencereyle örtülünce düşer.
- **Panelin üstüne çıksın (KDE):** Yüzen (ekranın altına değmeyen) bir panelin varsa Sirius
  yürürken panele gelince üstüne zıplar, üstünde yürür, diğer uçtan iner. Panelin üstünde
  havada duruyor ya da panele gömülüyorsa `settings.json` içindeki `panel_inset` değerini
  değiştir (varsayılan 8; havada duruyorsa büyüt, gömülüyorsa küçült).
  Panelin otomatik gizleniyor ya da pencerelerden kaçıyorsa: panel içe çekilince Sirius aşağı
  iner (uyuyorsa uyumaya devam eder), panel geri gelince altında kalan Sirius'u yukarı kaldırır.
- **Oyun modu (KDE):** Aktif pencere tam ekran olunca (oyun, tam ekran video, kenarlıksız
  tam ekran oyunlar dahil) Sirius gizlenir, çıkınca geri gelir. Böylece oyunun önüne
  geçmez ve KWin'in tam ekran optimizasyonunu (direct scanout) bozmaz.
- **Gece uyusun, sabah gerinsin:** 23:00–07:00 arası çoğunlukla uyur; uyanınca gerinip esner.
- **Saat başı mola hatırlat:** 09:00–23:00 arası her saat başı ekranın sağına bir kapı çıkar,
  Sirius kapının önüne koşup havlar: "Mola zamanı! Biraz yürüyelim mi?" Sirius'a, kapıya
  ya da balona tıklayınca kapanır. "Mola hatırlatıcısını şimdi dene" ile test edebilirsin.
- **Bildirimlere havlasın:** Bir masaüstü bildirimi (e-posta, mesaj...) gelince "!" ile başını
  kaldırıp bir kere havlar. Şarkı değişince bildirim gönderen müzik çalarları (Spotify vb.)
  yok sayar; uyurken uyanmaz.

Saat aralıkları `~/.config/sirius-pet/settings.json` içinden değiştirilebilir
(`night_start`, `night_end`, `break_start`, `break_end`).


## Seçenekler
```
--scale 4            # daha büyük Sirius (varsayılan 3 → 120x96 px)
--ground-offset -48  # panel otomatik gizleniyorsa / Sirius yanlış yükseklikteyse
--managed            # pencere yöneticisi yönetsin (Masaüstünü göster Sirius'u da gizler)
--wayland            # XWayland yerine yerel Wayland (konum ayarlanamayabilir)
```

## Wayland notu
CachyOS'te KDE Plasma varsayılan olarak Wayland'de çalışır ve Wayland pencerelerin
kendi konumlarını belirlemesine izin vermez. `pet.py` bu yüzden kendini otomatik
olarak XWayland (`QT_QPA_PLATFORM=xcb`) ile açar; Plasma, GNOME ve Hyprland'de
XWayland varsayılan olarak açık olduğundan ek bir şey yapman gerekmez.

## KWin köprüsü
KDE'de imleç konumu ve açık pencereler küçük bir KWin betiğiyle (D-Bus üzerinden) alınır,
çünkü XWayland programları diğer pencereleri ve imleci kendi başına göremez.
Betik Sirius kapanınca otomatik kaldırılır. KDE dışındaki masaüstlerinde pencerelere
çıkma kapalıdır, diğer her şey çalışır.

## Masaüstünü göster (Meta+D)
Sirius pencere yöneticisinin dışında (X11 override-redirect) açılır; bu yüzden
"Masaüstünü göster" onu gizlemez, tüm sanal masaüstlerinde görünür ve hep en üstte kalır.

## Spriteları düzenlemek
- `make_sprites.py` spriteları kodla çizer → `spritesheet.png`, `sprites.json`, `preview.png`.
- İstersen `spritesheet.png`'yi Aseprite / LibreSprite ile elle düzenle: her satır bir
  animasyon, her kare 40×32 px, Sirius sağa bakar (sola bakış otomatik aynalanır).
  Satır/kare sayısını değiştirirsen `sprites.json`'u da güncelle.
- Mevsim sürümleri `spritesheet_winter.png` ve `spritesheet_summer.png` dosyalardadır; `door.png` mola kapısıdır.
- Animasyonlar: idle, walk, run, sit, sleep, sleep_sploot (yüzüstü yayılmış), sniff, bark, jump, held, stretch, alert
