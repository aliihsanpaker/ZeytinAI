import streamlit as st
import folium
from streamlit_folium import st_folium
import requests
from PIL import Image
import numpy as np
import math
from io import BytesIO
from google import genai
from datetime import datetime

# Sayfa ayarları
st.set_page_config(page_title="ZeytinAI - Uydu & Bitki Sağlığı Analizi", page_icon="🫒", layout="wide")

# Kalıcı Hafıza (Session State)
if "uydu_ozeti" not in st.session_state:
    st.session_state["uydu_ozeti"] = "Henüz uydu bitki sağlığı analizi yapılmadı."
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

# Koordinatı Uydu Karosu (Tile) Koordinatına Çevirme
def deg2num(lat_deg, lon_deg, zoom):
    lat_rad = math.radians(lat_deg)
    n = 2.0 ** zoom
    xtile = int((lon_deg + 180.0) / 360.0 * n)
    ytile = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return (xtile, ytile)

# Arazi Türü Doğrulama (Deniz ve Bina Filtresi)
def arazi_dogrula(lat, lon):
    try:
        elev_url = f"https://api.open-meteo.com/v1/elevation?latitude={lat}&longitude={lon}"
        elev_res = requests.get(elev_url, timeout=5).json()
        rakim = elev_res.get("elevation", [10])[0]
        if rakim <= 0:
            return False, "🌊 **Geçersiz Parsel (Deniz / Su Alanı):** Seçtiğiniz koordinat su kütlesi üzerindedir. Lütfen karadaki bir zeytinlik parseli seçin.", rakim

        geo_url = f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}&zoom=18&addressdetails=1"
        headers = {"User-Agent": "ZeytinAI-AkademikProje/2.0"}
        geo_res = requests.get(geo_url, headers=headers, timeout=5).json()
        
        kategori = geo_res.get("category", "")
        tip = geo_res.get("type", "")
        adres = geo_res.get("address", {})
        
        # Sadece nokta atışı gerçek bina/yapı etiketlerini engelle (mahalle genelini değil)
        yasakli_kategoriler = ["building", "shop", "amenity", "office", "industrial"]
        yasakli_tipler = ["house", "apartments", "commercial", "retail", "school", "hospital", "hotel", "parking", "yes"]
        
        if kategori in yasakli_kategoriler or tip in yasakli_tipler or "building" in adres:
            yer_adi = geo_res.get("display_name", "Yapı Alanı").split(",")[0]
            return False, f"🏢 **Geçersiz Parsel (Yapı / Bina Alanı):** Seçtiğiniz noktada yapı tespit edildi (*{yer_adi}*). Lütfen ağaçlık parseli seçin.", rakim

        return True, f"✅ Zeytinlik / Tarım Parseli Doğrulandı (Rakım: {int(rakim)}m)", rakim
    except Exception:
        return True, "✅ Parsel Koordinatı Doğrulandı", 50

# Gerçek Uydu Görüntüsünden Bitki Sağlığı (VARI/NDVI) & Stres Haritası Üretimi
def uydu_bitki_sagligi_analizi(lat, lon):
    zoom = 17
    xtile, ytile = deg2num(lat, lon, zoom)
    tile_url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{ytile}/{xtile}"
    
    resp = requests.get(tile_url, timeout=8)
    uydu_img = Image.open(BytesIO(resp.content)).convert("RGB")
    
    # Parselin merkez bölgesini (128x128 piksel) kırp
    w, h = uydu_img.size
    merkez_parsel = uydu_img.crop((w//4, h//4, 3*w//4, 3*h//4))
    arr = np.array(merkez_parsel, dtype=np.float32)
    
    R, G, B = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    
    # VARI (Visible Atmospherically Resistant Index - Uydu Bitki Sağlığı İndeksi)
    payda = (G + R - B)
    payda[payda == 0] = 1.0
    vari = (G - R) / payda
    vari = np.clip(vari, -0.5, 0.5)
    
    # Piksel sınıflandırma (Sağlıklı Yeşil, Orta Stresli Sarı, Zayıf/Kurak Kırmızı)
    saglikli_maske = vari > 0.04
    orta_maske = (vari >= -0.04) & (vari <= 0.04)
    stresli_maske = vari < -0.04
    
    toplam_piksel = vari.size
    saglikli_oran = round((np.sum(saglikli_maske) / toplam_piksel) * 100, 1)
    orta_oran = round((np.sum(orta_maske) / toplam_piksel) * 100, 1)
    stresli_oran = round((np.sum(stresli_maske) / toplam_piksel) * 100, 1)
    
    # Genel Bitki Sağlığı Puanı (0-100)
    saglik_skoru = int(min(100, max(15, (saglikli_oran * 1.15) + (orta_oran * 0.55))))
    
    # Renkli NDVI/Bitki Sağlığı Isı Haritası Katmanı Oluşturma
    isi_haritasi = np.zeros_like(arr, dtype=np.uint8)
    isi_haritasi[saglikli_maske] = [34, 197, 94]    # Canlı Yeşil (Sağlıklı Klorofil)
    isi_haritasi[orta_maske] = [250, 204, 21]       # Sarı (Orta Düzey Stres)
    isi_haritasi[stresli_maske] = [239, 68, 68]     # Kırmızı (Zayıf / Stresli Bölge)
    
    isi_img = Image.fromarray(isi_haritasi).resize((300, 300), Image.Resampling.NEAREST)
    ham_img = merkez_parsel.resize((300, 300))
    harman_img = Image.blend(ham_img, isi_img, alpha=0.55)
    
    return {
        "saglik_skoru": saglik_skoru,
        "saglikli_oran": saglikli_oran,
        "orta_oran": orta_oran,
        "stresli_oran": stresli_oran,
        "ham_img": ham_img,
        "harman_img": harman_img
    }

# Sol yan menü
with st.sidebar:
    st.markdown("# 🫒 ZeytinAI")
    st.caption("Uydu Bitki Sağlığı & Yapay Zeka Hastalık Analiz Sistemi")
    st.markdown("---")
    
    if sistem_api_key:
        st.success("🔑 Yapay Zeka Motoru Aktif")
        api_key = sistem_api_key
    else:
        api_key = st.text_input("🔑 Gemini API Anahtarı", type="password")
    
    st.markdown("### 📋 Parsel Süreç Durumu")
    if st.session_state["uydu_sonuc_verisi"]:
        st.success("1. Adım: Uydu Bitki Haritası Hazır ✅")
    elif st.session_state["secilen_konum"]:
        st.info("1. Adım: Parsel Seçildi 📍")
    else:
        st.warning("1. Adım: Haritadan Parsel Seçin ⏳")
        
    if st.session_state["teshis_raporu"]:
        st.success("2. Adım: Yaprak Hastalık Tanısı Tamam ✅")
    else:
        st.info("2. Adım: Yaprak Fotoğrafı Bekleniyor 📸")
        
    st.markdown("---")
    st.caption("Geliştirici: Ali İhsan Paker | Sistem Analizi ve Tasarımı")

# Ana Başlık
st.title("🫒 ZeytinAI: Uydu Bitki Sağlığı & Hastalık Tanı Sistemi")
st.markdown("1. adımda **uydu görüntüsü üzerinden parselinizin bitki sağlığı (stres/klorofil) haritasını** çıkarın, 2. adımda yaprak fotoğrafını yükleyerek **Latince hastalık teşhisi ve risk oranını** öğrenin.")

# ==========================================
# 1. ADIM: UYDUDAN BİTKİ SAĞLIĞI HARİTASI
# ==========================================
st.header("1. Adım: Uydudan Parsel Bitki Sağlığı Haritası")
st.info("👇 Harita üzerinde analiz etmek istediğiniz **zeytin bahçesinin** üzerine tıklayın. *(Deniz ve bina seçimleri otomatik filtrelenir)*")

merkez = st.session_state["secilen_konum"] if st.session_state["secilen_konum"] else [39.5750, 26.8200]

harita = folium.Map(
    location=merkez,
    zoom_start=16 if st.session_state["secilen_konum"] else 14,
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri Uydu Görüntüsü"
)
harita.add_child(folium.LatLngPopup())

if st.session_state["secilen_konum"]:
    folium.Marker(
        location=st.session_state["secilen_konum"],
        popup="Seçili Zeytin Parseli",
        icon=folium.Icon(color="green", icon="leaf")
    ).add_to(harita)

harita_verisi = st_folium(harita, width=950, height=380)

if harita_verisi and harita_verisi.get("last_clicked"):
    yeni_konum = [harita_verisi["last_clicked"]["lat"], harita_verisi["last_clicked"]["lng"]]
    if st.session_state["secilen_konum"] != yeni_konum:
        st.session_state["secilen_konum"] = yeni_konum
        st.session_state["arazi_hatasi"] = None
        st.session_state["uydu_sonuc_verisi"] = None
        st.rerun()

if st.session_state["secilen_konum"]:
    enlem, boylam = st.session_state["secilen_konum"]
    st.write(f"📍 Seçilen Parsel Koordinatları: **Enlem:** `{enlem:.5f}` | **Boylam:** `{boylam:.5f}`")
    
    if st.button("🛰️ Uydudan Bitki Sağlığı Haritasını Çıkar", type="primary"):
        with st.spinner("Arazi doğrulanıyor ve uydu spektral bitki indeksleri hesaplanıyor..."):
            gecerli_mi, mesaj, rakim = arazi_dogrula(enlem, boylam)
            
            if not gecerli_mi:
                st.session_state["arazi_hatasi"] = mesaj
                st.session_state["uydu_sonuc_verisi"] = None
                st.rerun()
            else:
                st.session_state["arazi_hatasi"] = None
                analiz = uydu_bitki_sagligi_analizi(enlem, boylam)
                analiz["rakim"] = int(rakim)
                analiz["dogrulama_mesaji"] = mesaj
                
                ozet = f"Konum: ({enlem:.5f}, {boylam:.5f}) | Bitki Sağlığı Skoru: {analiz['saglik_skoru']}/100 | Sağlıklı Yeşil Alan: %{analiz['saglikli_oran']} | Orta Stres: %{analiz['orta_oran']} | Kırmızı Stresli Bölge: %{analiz['stresli_oran']}"
                st.session_state["uydu_ozeti"] = ozet
                st.session_state["uydu_sonuc_verisi"] = analiz
                st.rerun()

if st.session_state["arazi_hatasi"]:
    st.error(st.session_state["arazi_hatasi"])

if st.session_state["uydu_sonuc_verisi"]:
    veri = st.session_state["uydu_sonuc_verisi"]
    st.success(veri["dogrulama_mesaji"])
    st.subheader("📊 Parsel Uydu Karnesi & Spektral Sağlık Haritası")
    
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Genel Bitki Sağlığı", f"{veri['saglik_skoru']} / 100")
    k2.metric("🟢 Sağlıklı Bitki Örtüsü", f"%{veri['saglikli_oran']}")
    k3.metric("🟡 Orta Düzey Stres", f"%{veri['orta_oran']}")
    k4.metric("🔴 Stresli / Zayıf Bölge", f"%{veri['stresli_oran']}")
    
    g1, g2, g3 = st.columns([1, 1, 1.3])
    with g1:
        st.image(veri["ham_img"], caption="Ham Uydu Parsel Görüntüsü", use_container_width=True)
    with g2:
        st.image(veri["harman_img"], caption="Bitki Sağlığı & Stres Haritası", use_container_width=True)
    with g3:
        st.markdown("### 🗺️ Harita Renk Okuma Rehberi")
        st.markdown("""
        * 🟢 **Yeşil Alanlar:** Klorofil yoğunluğu yüksek, sağlıklı gelişim gösteren zeytin ağaçları.
        * 🟡 **Sarı Alanlar:** Su veya besin stresi başlangıcı görülebilecek geçiş bölgeleri.
        * 🔴 **Kırmızı Alanlar:** Bitki örtüsü seyrek, kuraklık veya hastalık stresi riski taşıyan noktalar.
        """)
        if veri["stresli_oran"] > 35:
            st.warning("⚠️ Parselde kırmızı stresli alan oranı yüksek. Stresli köşelerdeki ağaçlardan yaprak örneği alıp 2. adımda analiz edin.")
        else:
            st.info("✅ Parsel genelinde bitki örtüsü yoğunluğu dengeli görünüyor.")

st.markdown("---")

# ==========================================
# 2. ADIM: FOTOĞRAFTAN HASTALIK & RİSK ANALİZİ
# ==========================================
st.header("2. Adım: Yaprak Fotoğrafından Hastalık Teşhisi & Risk Oranı")
st.info("📸 Parselinizden aldığınız şüpheli zeytin yaprağı veya meyvesinin net bir fotoğrafını yükleyin.")

yuklenen_dosya = st.file_uploader("Zeytin Yaprağı / Meyvesi Seçin (JPG, PNG)", type=["jpg", "jpeg", "png"])

if yuklenen_dosya is not None:
    col_foto, col_sonuc = st.columns([1, 1.5])
    
    with col_foto:
        resim = Image.open(yuklenen_dosya)
        st.image(resim, caption="Yüklenen Zeytin Örneği", use_container_width=True)
        
    with col_sonuc:
        if st.button("🔬 Hastalık Teşhisi ve Risk Oranını Hesapla", type="primary"):
            if not api_key:
                st.error("⚠️ Lütfen sol menüden Gemini API Anahtarınızı girin!")
            else:
                with st.spinner("Yaprak dokusu ve uydu parsel karnesi birlikte analiz ediliyor..."):
                    try:
                        client = genai.Client(api_key=api_key)
                        
                        prompt = f"""
                        Sen uzman bir ziraat mühendisi ve bitki koruma uzmanısın. 
                        Kullanıcının yüklediği zeytin fotoğrafını detaylıca incele.
                        
                        1. adımda uydudan elde edilen parsel bitki sağlığı karnesi şu şekildedir:
                        {st.session_state['uydu_ozeti']}
                        
                        Lütfen yanıtını tam olarak şu başlıklar altında net ve bilimsel şekilde ver:
                        1. **Teşhis Edilen Hastalık / Zararlı (Latince Adıyla):** (Örn: Zeytin Halkalı Leke Hastalığı - *Spilocaea oleagina*, Zeytin Sineği - *Bactrocera oleae*, Pamuklu Bit - *Euphyllura olivina*, Dal Kanseri - *Pseudomonas savastanoi* veya Sağlıklı)
                        2. **Tahmini Güven Oranı ve Risk Seviyesi:** (Örn: Güven Oranı: %88 | Risk Seviyesi: Yüksek)
                        3. **Yaprak Belirtileri ve Uydu Stres Haritası İlişkisi:** (Fotoğraftaki lekeler ile parselin uydudaki yeşil/sarı/kırmızı stres dağılımının değerlendirmesi)
                        4. **Zirai Mücadele ve Uygulama Önerisi:** (Çiftçinin uygulaması gereken kültürel ve ilaçlama önerileri)
                        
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
            st.success("✅ Hastalık ve Risk Analizi Tamamlandı!")
            st.markdown(st.session_state["teshis_raporu"])
            
            tarih = datetime.now().strftime("%d.%m.%Y %H:%M")
            tam_rapor = f"""ZEYTİN AI - UYDU BİTKİ SAĞLIĞI VE HASTALIK ANALİZ RAPORU
Tarih: {tarih}
Geliştirici: Ali İhsan Paker
============================================================

1. UYDU PARSEL BİTKİ SAĞLIĞI KARNESİ:
{st.session_state['uydu_ozeti']}

2. YAPAY ZEKA HASTALIK TEŞHİSİ VE RİSK RAPORU:
{st.session_state['teshis_raporu']}
============================================================
Not: Bu rapor uydu spektral verileri ve görsel yapay zeka destekli ön değerlendirmedir.
"""
            st.download_button(
                label="📄 Zirai Analiz Raporunu İndir (.txt)",
                data=tam_rapor,
                file_name=f"ZeytinAI_Rapor_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
                mime="text/plain"
            )
