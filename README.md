# 🔬 Optik Kalite Mercimek Kontrol Sistemi
### AI Destekli Bakliyat Görüntü İşleme & Color Sorter Simülatörü (PoC)

> Akyürek Teknoloji'nin **Color Sorter (Renk Ayırma)** ve eleme makinelerinden ilham alınarak geliştirilmiş,
> kırmızı ve yeşil mercimek hatları için gerçek zamanlı yapay zekâ destekli optik kalite kontrol sistemi.

---

## 🎯 Proje Özeti

Bu proje, endüstriyel bakliyat işleme hatlarında kullanılan optik ayırma makinelerinin yapay zekâ destekli bir **kavram kanıtı (PoC)** simülasyonudur. OpenCV görüntü işleme ile CIE-Lab renk analizi birleştirilerek kırmızı ve yeşil mercimek taneleri tek tek tespit edilip sınıflandırılmaktadır.

---

## ✨ Özellikler

### 🧠 AI / Görüntü İşleme Motoru
- **Watershed Segmentasyonu** ile birbirine değen taneleri tek tek ayırma
- **CIE-Lab ΔE Renk Analizi** ile lekeli/renk bozuk tane tespiti
- **Dairesellik & Bütünlük Analizi** ile kırık/ezilmiş tane tespiti
- **HSV + Lab a* Renk Profili** ile yeşil/kırmızı mercimek karışım tespiti
- Kare başına **~35–75 ms** gerçek zamanlı işleme hızı

### 🏭 Color Sorter Simülasyonu (PLC / Endüstriyel)
- 8–32 sanal **hava valfi kanalı** simülasyonu
- Her kusurlu tane için otomatik **valf kanalı (CH-xx)** ve **üfleme süresi (ms)** hesaplama
- Gerçek zamanlı **PLC Reject Logu**

### 📊 4 Sınıflı Kusur Tespiti

| Renk | Sınıf | Tespit Yöntemi |
|------|-------|----------------|
| 🟢 Yeşil | **OK — Sağlam** | Referans profil içinde |
| 🔴 Kırmızı | **Kırık / Ezilmiş** | Dairesellik < 0.72, bütünlük < 0.86 |
| 🟠 Turuncu | **Lekeli / Renk Bozuk** | ΔE > 28 veya leke oranı > %18 |
| 🟣 Mor | **Yabancı Madde / Karışım** | Renk profili dışı (taş, karışım ürün) |

### 📋 Raporlama
- Otomatik **Excel (.xlsx)** raporu — Fotoğraf: 2 sayfa, Video: 3 sayfa
- **CSV** dışa aktarma
- Video analizinde **kare bazlı** ve **tespite göre** ayrı sekmeler

---

## 🖥️ Arayüz

| Bölüm | Açıklama |
|-------|----------|
| **Sol Panel** | Ürün profili, zemin tipi, AI tolerans ayarları, valf kanal sayısı |
| **Ana Ekran** | Orijinal görüntü / AI tespit & valf kanal haritası yan yana |
| **KPI Kartları** | Toplam tane, OK, Kusurlu, Saflık (%), İşlem süresi (ms) |
| **Sınıf Grafiği** | Anlık kusur dağılımı bar grafiği |
| **PLC Reject Logu** | Kusurlu tanelerin valf kanalı, üfleme süresi, güven skoru tablosu |

### Görüntü Kaynakları
- 📸 **Hazır Demo** — Seed numarasıyla değiştirilebilen sentetik numune
- 📷 **Fotoğraf Yükle** — JPG/PNG kendi çekiminiz
- 🎥 **Video/MP4 Akışı** — Konveyör bant veya masaüstü test videosu + canlı oynatma

---

## 🚀 Kurulum ve Çalıştırma

### Gereksinimler
- Python 3.9+
- İnternet bağlantısı (ilk kurulum için)

### Windows — Kolay Başlatma
```
1. Kurulum.bat → Çift tıkla (sadece ilk kez)
2. Baslat.bat  → Çift tıkla (her kullanımda)
```

### Manuel Kurulum
```bash
git clone https://github.com/KULLANICI_ADIN/akyurek-vision-qc.git
cd akyurek-vision-qc
pip install -r requirements.txt
streamlit run app.py
```
Tarayıcıda `http://localhost:8501` açılır.

---

## 📁 Proje Yapısı

```
akyurek-vision-qc/
├── app.py                  # Streamlit dashboard (ana arayüz)
├── requirements.txt        # Python bağımlılıkları
├── Baslat.bat              # Windows kolay başlatma
├── Kurulum.bat             # Windows ilk kurulum
├── src/
│   ├── qc_engine.py        # AI/CV kalite kontrol motoru
│   ├── sample_generator.py # Sentetik numune & konveyör video üretici
│   └── excel_reporter.py   # Excel (.xlsx) rapor üretici
├── tests/
│   └── test_qc_engine.py   # Smoke testler
├── samples/                # Üretilen örnek videolar
└── reports/                # Otomatik kaydedilen Excel raporları
```

---

## 🔬 Teknik Detaylar

### Görüntü İşleme Pipeline

```
Kamera/Fotoğraf/Video
        ↓
Gaussian Blur + Otsu Eşikleme
        ↓
Doygunluk (Saturation) Maskesi
        ↓
Watershed Segmentasyonu (Birleşik taneleri ayırır)
        ↓
Her tane için:  Alan · Dairesellik · Bütünlük
                CIE-Lab ΔE · HSV Renk Profili · Leke Oranı
        ↓
Sınıflandırma: OK / Kırık / Lekeli / Yabancı
        ↓
Valf Kanal Ataması + PLC Reject Logu
        ↓
Streamlit Dashboard + Excel Rapor
```

### Kullanılan Teknolojiler

| Teknoloji | Kullanım Amacı |
|-----------|----------------|
| **OpenCV** | Görüntü segmentasyonu, renk uzayı dönüşümü, Watershed |
| **NumPy** | Matris işlemleri, istatistiksel analiz |
| **CIE-Lab Renk Uzayı** | İnsan algısına yakın renk farkı (ΔE) hesaplama |
| **Streamlit** | Endüstriyel web arayüzü |
| **pandas + openpyxl** | Veri tablosu ve çok sayfalı Excel raporu |

---

## 📄 Lisans

MIT License — Eğitim ve PoC amaçlıdır.
