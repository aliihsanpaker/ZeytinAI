import streamlit as st
import folium
from streamlit_folium import st_folium
import requests
from PIL import Image
from google import genai
from datetime import datetime

# Sayfa ayarları
st.set_page_config(page_title="ZeytinAI - Akıllı Zeytinlik Analizi", page_icon="🫒", layout="wide")

# Kalıcı Hafıza (Session State) başlangıç değerleri
if "uydu_ozeti" not in st.session_state:
    st.session_state["uydu_ozeti"] = "Henüz uydu analizi yapılmadı."
if "uydu_sonuc_verisi" not in st.session_state:
    st.session_state["uydu_sonuc_verisi"] = None
if "secilen_konum" not in st.session_state:
    st.session_state["secilen_konum"] = None
if "teshis_raporu" not in st.session_state:
    st.session_state["teshis_raporu"] = None
if "arazi_hatasi" not in st.session_state:
    st.session_state["arazi_hatasi"] = None

# API Anahtarını gizli kasadan kontrol et
sistem_api_key = ""
try:
    if "GEMINI_API_KEY" in st.secrets:
        sistem_api_key = st.secrets["GEMINI_API_KEY"]
except Exception:
    pass

# Arazi Türü Doğrulama Fonksiyonu (Bina / Deniz Kontrolü)
def arazi_dogrula(lat, lon):
    try:
        # 1. Deniz / Su kütlesi kontrolü (Open-Meteo Elevation API - deniz seviyesi 0m veya altı)
        elev_url = f"https://api.open-meteo.com/v1/elevation?latitude={lat}&longitude={lon}"
        elev_res = requests.get(elev_url, timeout=5).json()
        rakim = elev_res.get("elevation", [10])[0]
        
        if rakim <= 0:
            return False, "🌊 **Geçersiz Parsel (Deniz / Su Alanı):** Seçtiğiniz koordinat deniz veya su kütlesi üzerindedir. Lütfen karadaki bir zeytinlik alanını seçin.", rakim

        # 2. Yerleşim / Bina / Yol Kontrolü (Nominatim Ters Coğrafi Kodlama)
        geo_url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&zoom=18&addressdetails=1"
        headers = {"User-Agent": "ZeytinAI-AkademikProje/1.0"}
        geo_res = requests.get(geo_url, headers=headers, timeout=5).json()
        
        kategori = geo_res.get("category", "")
        tip = geo_res.get("type", "")
        adres = geo_res.get("address", {})
        
        yasakli_kategoriler = ["building", "shop", "amenity", "tourism", "office", "industrial"]
        yasakli_tipler = ["house", "apartments", "commercial", "retail", "school", "hospital", "hotel", "residential", "parking"]
        
        if kategori in yasakli_kategoriler or tip in yasakli_tipler or "building" in adres:
            yer_adi = geo_res.get("display_name", "Yerleşim Alanı").split(",")[0]
            return False, f"🏢 **Geçersiz Parsel (Yapı / Yerleşim Alanı):** Seçtiğiniz noktada bina veya ticari yapı tespit edildi (*{yer_adi}*). Lütfen haritadan yeşil bir zeytinlik parseli seçin.", rakim

        return True, f"✅ Tarım / Kırsal Parsel Doğrulandı (Rakım: {int(rakim)}m)", rakim
    except Exception:
        # API zaman aşımına uğrarsa sistemi kilitleme, devam et
        return True, "✅ Parsel Koordinatı Alındı", 50

# Sol yan menü
with st.sidebar:
    st.markdown("# 🫒 ZeytinAI")
    st.caption("Uydu & Yapay Zeka Destekli Zeytinlik Karar Destek Sistemi")
    st.markdown("---")
    
    if sistem_api_key:
        st.success("🔑 Yapay Zeka Motoru Aktif")
        api_key = sistem_api_key
    else:
        api_key = st.text_input("🔑 Gemini API Anahtarı", type="password", help="Google AI Studio'dan aldığınız API anahtarını girin.")
    
    st.markdown("### 📋 Sistem Durumu")
    if st.session_state["uydu_sonuc_verisi"]:
        st.success("1. Adım: Uydu Analizi Tamam ✅")
    elif st.session_state["secilen_konum"]:
        st.info("1. Adım: Konum Seçildi 📍")
    else:
        st.warning("1. Adım: Parsel Seçimi Bekleniyor ⏳")
        
    if st.session_state["teshis_raporu"]:
        st.success("2. Adım: Hastalık Tanısı Tamam ✅")
    else:
        st.info("2. Adım: Fotoğraf Analizi Bekleniyor 📸")
        
    st.markdown("---")
    st.caption("Geliştirici: Ali İhsan Paker | Sistem Analizi ve Tasarımı Projesi")

# Ana Başlık
st.title("🫒 ZeytinAI: Uydu Tabanlı Parsel & Hastalık Analiz Sistemi")
st.markdown("Zeytin bahçenizi önce uydudan analiz edin (arazi doğrulamalı), ardından şüpheli yaprak/meyve fotoğrafını yükleyerek yapay zeka teşhisi ve reçetesi alın.")

# ==========================================
# 1. ADIM: KONUMA GÖRE UYDU ANALİZİ
# ==========================================
st.header("1. Adım: Konuma Göre Uydu Analizi")
st.info("👇 Harita üzerinde analiz etmek istediğiniz **zeytin bahçesinin** üzerine tıklayın. *(Sistem deniz veya bina seçimlerini otomatik filtreler)*")

merkez = st.session_state["secilen_konum"] if st.session_state["secilen_konum"] else [39.5750, 26.8200]

harita = folium.Map(
    location=merkez,
    zoom_start=15 if st.session_state["secilen_konum"] else 14,
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri Uydu Görüntüsü"
)
harita.add_child(folium.LatLngPopup())

if st.session_state["secilen_konum"]:
    folium.Marker(
        location=st.session_state["secilen_konum"],
        popup="Seçili Koordinat",
        icon=folium.Icon(color="green", icon="leaf")
    ).add_to(harita)

harita_verisi = st_folium(harita, width=950, height=400)

if harita_verisi and harita_verisi.get("last_clicked"):
    yeni_konum = [harita_verisi["last_clicked"]["lat"], harita_verisi["last_clicked"]["lng"]]
    if st.session_state["secilen_konum"] != yeni_konum:
        st.session_state["secilen_konum"] = yeni_konum
        st.session_state["arazi_hatasi"] = None
        st.session_state["uydu_sonuc_verisi"] = None
        st.rerun()

if st.session_state["secilen_konum"]:
    enlem, boylam = st.session_state["secilen_konum"]
    st.write(f"📍 Seçilen Koordinatlar: **Enlem:** `{enlem:.5f}` | **Boylam:** `{boylam:.5f}`")
    
    if st.button("🛰️ Seçili Parsel İçin Uydu Analizini Başlat", type="primary"):
        with st.spinner("Arazi türü doğrulanıyor ve uydu verileri çekiliyor..."):
            gecerli_mi, mesaj, rakim = arazi_dogrula(enlem, boylam)
            
            if not gecerli_mi:
                st.session_state["arazi_hatasi"] = mesaj
                st.session_state["uydu_sonuc_verisi"] = None
                st.rerun()
            else:
                st.session_state["arazi_hatasi"] = None
                url = f"https://api.open-meteo.com/v1/forecast?latitude={enlem}&longitude={boylam}&current=temperature_2m,relative_humidity_2m,precipitation,shortwave_radiation&hourly=soil_moisture_0_to_1cm,et0_fao_evapotranspiration&forecast_days=1"
                cevap = requests.get(url).json()
                
                guncel = cevap.get("current", {})
                saatlik = cevap.get("hourly", {})
                
                sicaklik = guncel.get("temperature_2m", 0)
                nem = guncel.get("relative_humidity_2m", 0)
                radyasyon = guncel.get("shortwave_radiation", 0)
                toprak_nemi = saatlik.get("soil_moisture_0_to_1cm", [0])[0]
                
                # Dinamik ve Çok Faktörlü Sağlık Puanı Algoritması
                saglik_puani = 100
                uyarilar = [mesaj]
                
                # 1. Mantar / Halkalı Leke İklim Riski (Serin ve Nemli Hava)
                if nem >= 70 and 8 <= sicaklik <= 22:
                    saglik_puani -= 22
                    uyarilar.append("⚠️ **Yüksek Halkalı Leke (Spilocaea oleagina) Riski:** Serin ve nemli hava koşulları mantar sporlarının çimlenmesi için kritik seviyede.")
                elif nem >= 55 and sicaklik < 15:
                    saglik_puani -= 10
                    uyarilar.append("🟡 **Orta Düzey Nem & Mantar Takibi:** Mevsim sıcaklığı ve bağıl nem oranı yaprak ıslaklığı oluşturabilir, havalandırma budamasına dikkat edilmeli.")
                
                # 2. Toprak Nemi Dengesi (Çok kuru veya aşırı doygun/kök çürüklüğü riski)
                if toprak_nemi < 0.14:
                    saglik_puani -= 18
                    uyarilar.append("💧 **Su Stresi Uyarısı:** Üst toprak tabakasında nem düşük, genç zeytin ağaçlarında kuraklık stresi oluşabilir.")
                elif toprak_nemi > 0.35:
                    saglik_puani -= 12
                    uyarilar.append("💦 **Yüksek Toprak Doygunluğu:** Taban suyunun yükselmesi kök bölgesinde havasızlık (kök çürüklüğü) riski yaratabilir.")
                
                # 3. Soğuk / Don ve Sıcaklık Stresi
                if sicaklik <= 2:
                    saglik_puani -= 25
                    uyarilar.append("❄️ **Zirai Don Riski:** Sıcaklık 2°C ve altında! Genç sürgünlerde don yanığı riski yüksek.")
                elif sicaklik < 10:
                    saglik_puani -= 6
                    uyarilar.append("🌡️ **Düşük Sıcaklık / Vejetatif Durgunluk:** Ağaç kış dinlenme evresinde; bakırlı koruyucu uygulamalar için uygun dönem.")
                elif sicaklik > 32:
                    saglik_puani -= 15
                    uyarilar.append("☀️ **Yüksek Sıcaklık Stresi:** Yapraklarda terleme yoluyla aşırı su kaybı riski.")
                
                # 4. Güneş Radyasyonu / Işıklanma Faktörü
                if radyasyon < 150:
                    saglik_puani -= 4
                    uyarilar.append("☁️ **Düşük Güneş Radyasyonu:** Bulutlu/kapalı hava nedeniyle taç içi nem kuruma süresi uzayabilir.")

                saglik_puani = max(10, min(100, saglik_puani))

                ozet_metni = f"Konum: ({enlem:.5f}, {boylam:.5f}) | Rakım: {int(rakim)}m | Sıcaklık: {sicaklik}°C | Bağıl Nem: %{nem} | Toprak Nemi: {toprak_nemi:.2f} m³/m³ | Sağlık Skoru: {saglik_puani}/100"
                st.session_state["uydu_ozeti"] = ozet_metni
                st.session_state["uydu_sonuc_verisi"] = {
                    "saglik_puani": saglik_puani,
                    "sicaklik": sicaklik,
                    "nem": nem,
                    "toprak_nemi": toprak_nemi,
                    "rakim": int(rakim),
                    "uyarilar": uyarilar
                }
                st.rerun()

if st.session_state["arazi_hatasi"]:
    st.error(st.session_state["arazi_hatasi"])

if st.session_state["uydu_sonuc_verisi"]:
    veri = st.session_state["uydu_sonuc_verisi"]
    st.subheader("📊 Parsel Uydu & İklim Raporu")
    kolon1, kolon2, kolon3, kolon4, kolon5 = st.columns(5)
    kolon1.metric("Bahçe Sağlık Skoru", f"{veri['saglik_puani']} / 100")
    kolon2.metric("Parsel Rakımı", f"{veri['rakim']} m")
    kolon3.metric("Hava Sıcaklığı", f"{veri['sicaklik']} °C")
    kolon4.metric("Bağıl Nem", f"%{veri['nem']}")
    kolon5.metric("Toprak Nemi", f"{veri['toprak_nemi']:.2f} m³/m³")
    
    for uyari in veri["uyarilar"]:
        st.write(uyari)

st.markdown("---")

# ==========================================
# 2. ADIM: FOTOĞRAFTAN ZEYTİN HASTALIĞI TANISI
# ==========================================
st.header("2. Adım: Fotoğraftan Zeytin Hastalığı Tanısı")
st.info("📸 Hastalıklı olduğunu düşündüğünüz zeytin yaprağı, dalı veya meyvesinin net bir fotoğrafını yükleyin.")

yuklenen_dosya = st.file_uploader("Zeytin Fotoğrafı Seçin (JPG, PNG)", type=["jpg", "jpeg", "png"])

if yuklenen_dosya is not None:
    col_foto, col_sonuc = st.columns([1, 1.5])
    
    with col_foto:
        resim = Image.open(yuklenen_dosya)
        st.image(resim, caption="Yüklenen Zeytin Görseli", use_container_width=True)
        
    with col_sonuc:
        if st.button("🔬 Yapay Zeka ile Hastalık Teşhisi Yap", type="primary"):
            if not api_key:
                st.error("⚠️ Lütfen sol menüden Gemini API Anahtarınızı girin!")
            else:
                with st.spinner("Yaprak dokusu ve belirtiler analiz ediliyor..."):
                    try:
                        client = genai.Client(api_key=api_key)
                        
                        prompt = f"""
                        Sen uzman bir ziraat mühendisi ve bitki koruma uzmanısın. 
                        Kullanıcının yüklediği zeytin fotoğrafını detaylıca incele.
                        
                        Ayrıca bahçenin 1. adımda alınan uydu ve iklim verisi şu şekildedir:
                        {st.session_state['uydu_ozeti']}
                        
                        Lütfen yanıtını şu başlıklar altında net, anlaşılır ve profesyonel şekilde ver:
                        1. **Teşhis Edilen Hastalık / Zararlı:** (Örn: Zeytin Halkalı Leke Hastalığı, Zeytin Sineği, Pamuklu Bit, Dal Kanseri veya Sağlıklı)
                        2. **Tahmini Güven Oranı ve Risk Seviyesi:** (Yüzde ve Düşük/Orta/Yüksek olarak)
                        3. **Görülen Belirtiler ve Uydu Verisiyle İlişkisi:** (Fotoğraftaki lekeler/bozulmalar ile bahçenin nem/sıcaklık/rakım verisinin bağlantısı)
                        4. **Zirai Mücadele ve Bakım Önerisi:** (Çiftçinin uygulaması gereken kültürel ve kimyasal/organik önlemler)
                        
                        Not: Eğer yüklenen fotoğraf zeytin ağacı/yaprağı/meyvesi değilse bunu nazikçe belirt.
                        """
                        
                        response = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=[resim, prompt]
                        )
                        
                        st.session_state["teshis_raporu"] = response.text
                        st.rerun()
                        
                    except Exception as e:
                        st.error(f"Bir hata oluştu: {e}")

        if st.session_state["teshis_raporu"]:
            st.success("✅ Analiz Tamamlandı!")
            st.markdown(st.session_state["teshis_raporu"])
            
            tarih = datetime.now().strftime("%d.%m.%Y %H:%M")
            tam_rapor = f"""ZEYTİN AI - ZİRAİ PARSEL VE HASTALIK ANALİZ RAPORU
Tarih: {tarih}
Geliştirici: Ali İhsan Paker
============================================================

1. UYDU VE İKLİM VERİLERİ:
{st.session_state['uydu_ozeti']}

2. YAPAY ZEKA HASTALIK TEŞHİSİ VE REÇETESİ:
{st.session_state['teshis_raporu']}
============================================================
Not: Bu rapor yapay zeka destekli ön değerlendirme niteliğindedir.
"""
            st.download_button(
                label="📄 Zirai Analiz Raporunu İndir (.txt)",
                data=tam_rapor,
                file_name=f"ZeytinAI_Rapor_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
                mime="text/plain"
            )
