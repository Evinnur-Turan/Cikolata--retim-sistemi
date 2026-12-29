# 🍫 Üretim Hattı Görev, Kilo ve Mola Yönetim Sistemi

## Kurulum (Windows)
1. Python 3.10 veya üstünü kurun (kurulumda **Add python.exe to PATH** işaretli olsun).
2. ZIP'i bir klasöre çıkarın.
3. `baslat.bat` dosyasına çift tıklayın. İlk açılışta kütüphaneler yüklenir (internet gerekir).

Diğer sistemlerde: `pip install -r requirements.txt` ve `streamlit run app.py --server.address 0.0.0.0`

## Telefondan bağlanma
1. Telefon ve bilgisayar aynı Wi-Fi ağında olmalı.
2. `baslat.bat` penceresindeki **IPv4** adresini alın (örn. `192.168.1.25`).
3. Telefonda `http://192.168.1.25:8501` adresini açın.
4. Açılmazsa Windows Güvenlik Duvarı sorusunda "Özel ağlar" için izin verin.

## Günlük kullanım
Sol menüden birim, tarih ve vardiyayı seçin.
1. **Yoklama:** Çalışıyor / Rahatsız (Hafif İş) / İzinli seçip kaydedin.
2. **Plan:** Ürünleri sırayla ve hedef kilolarıyla ekleyin.
3. **Mola:** Üç mola saatini seçip **Günlük Mola Planını Kilitle**.
4. **Görev:** O günkü seçenekleri (çikolata taşıma, külah temizleme 2/3) ayarlayıp **Adil Dağıt**. Gerekirse takas edin, onaylayıp WhatsApp metnini alın.
5. **Kilo:** Tartılan kiloyu girdikçe ekleyin.
6. **Devir:** Duruşları ve notu girin. Sonraki şef kartı ekranın üstünde görür.

## Sesli anons
- Anons duyulacak cihazda (hat başındaki bilgisayar/tablet) **Sesli Uyarıları Aktifleştir** butonuna dokunun.
  Sayfa yenilenirse tekrar dokunmak gerekir.
- O cihazda sayfa açık, ekran açık ve **doğru birim/tarih/vardiya** seçili kalmalı. Kilitli ekranda
  veya arka plandaki sekmede tarayıcı sesi durdurabilir.
- Türkçe ses yoksa: Windows'ta *Ayarlar > Zaman ve dil > Konuşma* bölümünden Türkçe sesi ekleyin.
- Mola anonsu saatinden sonraki 2 dakika, hedef anonsu 10 dakika içinde duyurulur.
- Mola saatleri sunucu bilgisayarın saatine göredir.

## Adalet kuralı
- Puan: son 7-14 günde (Tanımlar'dan ayarlanır) **görev başına ortalama zorluk**. Toplam yerine ortalama
  kullanılır; böylece izinli kalan kişi dönüşte otomatik olarak ağır işe itilmez.
- En düşük ortalamalı kişi ağır işi alır; eşitlikte en uzun süredir ağır/orta iş yapmayan önceliklidir.
- Geçmişi olmayan yeni personel ekip ortalamasıyla başlar.
- Rahatsız personel yalnızca 1 puanlık işlere atanır (takasta da engellenir).
- Puan, dağıtılmış atamalardan hesaplanır. Denemek için yapılan dağıtımlar da sayılır.

## Notlar
- Veriler `uretim.db` dosyasındadır. Yedek için uygulamayı kapatıp dosyayı kopyalayın.
  Sıfırlamak için `uretim.db*` dosyalarını silin.
- 13 personel adı **örnektir**; Tanımlar bölümünden kendi ekibinizi ekleyip örnekleri pasif yapın.
- Şifre yoktur: aynı ağdaki herkes değişiklik yapabilir. İnternete açmayın.
- Test: `pip install pytest` ve `python -m pytest tests`
