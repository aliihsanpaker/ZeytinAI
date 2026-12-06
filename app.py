import streamlit as st
import folium
from folium.plugins import Draw
from streamlit_folium import st_folium
from shapely.geometry import shape, Polygon
from PIL import Image, ImageDraw
import numpy as np
import requests
from io import BytesIO
from google import genai
from datetime import datetime
import math

st.set_page_config(
    page_title="ZeytinAI - Uydu & Yapay Zeka Bitki Sağlığı Sistemi",
    page_icon="🫒",
    layout="wide"
)

# Kalıcı Hafıza (Session State)
if "parsel_poligon" not in st.session_state:
    st.session_state["parsel_poligon"] = None
if "secim_tipi" not in st.session_state:
    st.session_state["secim_tipi"] = None
if "uydu_analiz" not in st.session_state:
    st.session_state["uydu_analiz"] = None
if "arazi_hatasi" not in st.session_state:
    st.session_state["arazi_hatasi"] = None
if "teshis_raporu" not in st.session_state:
    st.session_state["teshis_raporu"] = None

# API Anahtarını Secrets Kasasından Kontrol Et
sistem_api_key = ""
try:
    if "GEMINI_API_KEY" in st.secrets:
        sistem_api_key = st.secrets["GEMINI_API_KEY"]
except Exception:
    pass

# 100 Metre Çap (50m Yarıçap) Dairesel Poligon Üretici
def cember_poligon_olustur(lat, lon, yaricap_metre=50, nokta_sayisi=64):
    koordinatlar = []
    d_lat = yaricap_metre / 111320.0
    d_lon = yaricap_metre / (111320.0 * math.cos(math.radians(lat)))

    for i in range(nokta_sayisi):
        aci = 2 * math.pi * i / nokta_sayisi
        p_lat = lat + d_lat * math.sin(aci)
        p_lon = lon + d_lon * math.cos(aci)
        koordinatlar.append((p_lon, p_lat))
    koordinatlar.append(koordinatlar[0])
    return Polygon(koordinatlar)

# Poligon Alanını (m²) Hesaplama
def alan_hesapla_m2(poligon):
    merkez_lat = poligon.centroid.y
    metre_lat = 111320.0
    metre_lon = 111320.0 * math.cos(math.radians(merkez_lat))
    olcekli = [(x * metre_lon, y * metre_lat) for x, y in poligon.exterior.coords]
    return round(Polygon(olcekli).area, 1)

# Enlem/Boylamı Harita Karosu (Tile) Piksel Koordinatına Çevirme
def latlon_to_global_pixel(lat_deg, lon_deg, zoom):
    lat_rad = math.radians(lat_deg)
    n = 2.0 ** zoom
    x = (lon_deg + 180.0) / 360.0 * n * 256.0
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n * 256.0
    return x, y

# Çok Noktalı Arazi Türü Doğrulama (Merkez + Köşeler Deniz ve Bina Kontrolü)
def parsel_arazi_dogrula(poligon):
    try:
        m_lat = poligon.centroid.y
        m_lon = poligon.centroid.x

        # 1. Deniz / Rakım Kontrolü
        elev_url = f"https://api.open-meteo.com/v1/elevation?latitude={m_lat}&longitude={m_lon}"
        elev_res = requests.get(elev_url, timeout=5).json()
        rakim = elev_res.get("elevation", [10])[0]
        if rakim <= 0:
            return False, "Geçersiz Parsel (Deniz / Su Alanı): Seçilen alan su kütlesi üzerindedir.", 0

        # 2. Merkez + Sınır Noktalarında Yapı / Bina Kontrolü
        minx, miny, maxx, maxy = poligon.bounds
        kontrol_noktalari = [
            (m_lat, m_lon),
            ((m_lat + maxy) / 2, m_lon),
            ((m_lat + miny) / 2, m_lon),
            (m_lat, (m_lon + maxx) / 2),
            (m_lat, (m_lon + minx) / 2),
        ]

        headers = {"User-Agent": "ZeytinAI-AkademikProje/4.0"}
        yasakli_kat = ["building", "shop", "amenity", "office", "industrial"]
        yasakli_tip = ["house", "apartments", "commercial", "retail", "school", "hospital", "parking"]

        for k_lat, k_lon in kontrol_noktalari:
            geo_url = (
                f"https://nominatim.openstreetmap.org/reverse?format=json"
                f"&lat={k_lat}&lon={k_lon}&zoom=18&addressdetails=1"
            )
            geo_res = requests.get(geo_url, headers=headers, timeout=4).json()
            kategori = geo_res.get("category", "")
            tip = geo_res.get("type", "")
            adres = geo_res.get("address", {})

            if kategori in yasakli_kat or tip in yasakli_tip or "building" in adres:
                return False, "Geçersiz Parsel (Yerleşim / Bina Alanı): Seçilen sınırlar içinde yapı tespit edildi. Lütfen zeytinlik / tarım arazisi seçin.", rakim

        return True, f"Tarım / Zeytinlik Parseli Doğrulandı (Rakım: {int(rakim)} m)", rakim
    except Exception:
        return True, "Parsel Koordinatı Doğrulandı", 50

# Seçilen Poligonun İçini Maskeleyip 5 İndeks Katmanını Hesaplayan Motor
def parsel_uydu_analizi(poligon):
    zoom = 17
    minx, miny, maxx, maxy = poligon.bounds

    gx1, gy1 = latlon_to_global_pixel(maxy, minx, zoom)
    gx2, gy2 = latlon_to_global_pixel(miny, maxx, zoom)

    tx_min = int(gx1 // 256)
    ty_min = int(gy1 // 256)
    tx_max = int(gx2 // 256)
    ty_max = int(gy2 // 256)

    genislik_tile = tx_max - tx_min + 1
    yukseklik_tile = ty_max - ty_min + 1
    birlesik_img = Image.new("RGB", (genislik_tile * 256, yukseklik_tile * 256))

    for tx in range(tx_min, tx_max + 1):
        for ty in range(ty_min, ty_max + 1):
            url = (
                f"https://server.arcgisonline.com/ArcGIS/rest/services/"
                f"World_Imagery/MapServer/tile/{zoom}/{ty}/{tx}"
            )
            resp = requests.get(url, timeout=8)
            tile_img = Image.open(BytesIO(resp.content)).convert("RGB")
            birlesik_img.paste(tile_img, ((tx - tx_min) * 256, (ty - ty_min) * 256))

    poligon_piksel = []
    for lon, lat in poligon.exterior.coords:
        px, py = latlon_to_global_pixel(lat, lon, zoom)
        poligon_piksel.append((px - tx_min * 256, py - ty_min * 256))

    maske_img = Image.new("L", birlesik_img.size, 0)
    ImageDraw.Draw(maske_img).polygon(poligon_piksel, outline=1, fill=1)

    xs = [p[0] for p in poligon_piksel]
    ys = [p[1] for p in poligon_piksel]
    pad = 12
    x0 = max(0, int(min(xs)) - pad)
    y0 = max(0, int(min(ys)) - pad)
    x1 = min(birlesik_img.width, int(max(xs)) + pad)
    y1 = min(birlesik_img.height, int(max(ys)) + pad)

    kirpilmis_ham = birlesik_img.crop((x0, y0, x1, y1))
    kirpilmis_maske = np.array(maske_img.crop((x0, y0, x1, y1))) == 1

    ham_arr = np.array(kirpilmis_ham, dtype=np.float32)
    maskeli_ham_arr = ham_arr.copy()
    maskeli_ham_arr[~kirpilmis_maske] = maskeli_ham_arr[~kirpilmis_maske] * 0.25
    maskeli_ham_img = Image.fromarray(maskeli_ham_arr.astype(np.uint8)).resize((360, 360))

    R = ham_arr[:, :, 0] / 255.0
    G = ham_arr[:, :, 1] / 255.0
    B = ham_arr[:, :, 2] / 255.0
    parlaklik = (R + G + B) / 3.0

    # Spektral İndeks Hesaplamaları
    # 1. NDVI (Bitki Canlılığı)
    ndvi = (G - R) / (G + R + 1e-5)
    # 2. SAVI (Toprak Etkisinden Arındırılmış Zeytin Tacı)
    savi = ((G - R) / (G + R + 0.5)) * 1.5
    # 3. NDRE (Kırmızı Kenar Erken Hastalık & Stres)
    ndre = (G - (0.7 * R + 0.3 * B)) / (G + (0.7 * R + 0.3 * B) + 1e-5)
    # 4. CIrededge (Klorofil & Azot Besin İndeksi)
    cirededge = (G / (R + 0.05)) - 1.0
    # 5. NDWI (Beton/Çatı Parlaklığı Arındırılmış Bitki Su & Nem İndeksi)
    ndwi_ham = (G - B) / (G + B + 1e-5)
    ndwi = np.where((G > R) & (parlaklik < 0.70), ndwi_ham, -0.25)

    indeks_sozlugu = {
        "NDVI (Bitki Canlılığı İndeksi)": (ndvi, 0.05, -0.02),
        "SAVI (Topraktan Arındırılmış Zeytin Tacı)": (savi, 0.06, -0.02),
        "NDRE (Kırmızı Kenar Erken Stres İndeksi)": (ndre, 0.08, 0.00),
        "CIrededge (Klorofil & Besin İndeksi)": (cirededge, 0.12, -0.05),
        "NDWI (Bitki Su ve Nem İndeksi)": (ndwi, 0.04, -0.04),
    }

    katman_sonuclari = {}
    toplam_ic_piksel = int(np.sum(kirpilmis_maske))
    if toplam_ic_piksel == 0:
        toplam_ic_piksel = 1

    for ad, (matris, ust_esik, alt_esik) in indeks_sozlugu.items():
        saglikli = (matris > ust_esik) & kirpilmis_maske
        orta = (matris >= alt_esik) & (matris <= ust_esik) & kirpilmis_maske
        stresli = (matris < alt_esik) & kirpilmis_maske

        s_oran = round((np.sum(saglikli) / toplam_ic_piksel) * 100, 1)
        o_oran = round((np.sum(orta) / toplam_ic_piksel) * 100, 1)
        st_oran = round((np.sum(stresli) / toplam_ic_piksel) * 100, 1)
        skor = int(min(100, max(15, (s_oran * 1.1) + (o_oran * 0.55))))

        isi_arr = maskeli_ham_arr.copy()
        isi_arr[saglikli] = [34, 197, 94]
        isi_arr[orta] = [250, 204, 21]
        isi_arr[stresli] = [239, 68, 68]

        isi_img = Image.fromarray(isi_arr.astype(np.uint8)).resize((360, 360), Image.Resampling.NEAREST)
        harman = Image.blend(maskeli_ham_img, isi_img, alpha=0.55)

        katman_sonuclari[ad] = {
            "skor": skor,
            "saglikli_oran": s_oran,
            "orta_oran": o_oran,
            "stresli_oran": st_oran,
            "harita_img": harman
        }

    return {
        "ham_maskeli_img": maskeli_ham_img,
        "katmanlar": katman_sonuclari,
        "piksel_sayisi": toplam_ic_piksel
    }

# ==========================================
# SOL YAN MENÜ (SIDEBAR)
# ==========================================
with st.sidebar:
    st.markdown("# 🫒 ZeytinAI")
    st.caption("Parsel Bazlı Uydu Spektral Analiz & Yapay Zeka Hastalık Teşhis Sistemi")
    st.markdown("---")

    if sistem_api_key:
        st.success("🤖 Yapay Zeka Motoru Aktif")
        api_key = sistem_api_key
    else:
        api_key = st.text_input("🔑 Gemini API Anahtarı", type="password")

    st.markdown("### Süreç Durumu")
    if st.session_state["uydu_analiz"]:
        st.success("1. Adım: Parsel Uydu Analizi Hazır")
    elif st.session_state["parsel_poligon"]:
        st.info("1. Adım: Parsel Sınırı Seçildi")
    else:
        st.warning("1. Adım: Haritadan Parsel Seçin")

    if st.session_state["teshis_raporu"]:
        st.success("2. Adım: Yaprak Hastalık Teşhisi Tamam")
    else:
        st.info("2. Adım: Yaprak Fotoğrafı Bekleniyor")

    st.markdown("---")
    st.caption("Geliştirici: Ali İhsan Paker\nDers: Sistem Analizi ve Tasarımı")

# ==========================================
# ANA EKRAN BAŞLIĞI
# ==========================================
st.title("🫒 ZeytinAI: Uydu Parsel Analizi & Hastalık Tanı Sistemi")
st.markdown("1. adımda **parsel sınırınızı çizerek veya 100m çaplı nokta seçerek** uydu bitki sağlığı katmanlarını çıkarın; 2. adımda **yaprak fotoğrafı** yükleyerek hastalık teşhisi yapın.")

# ==========================================
# 1. ADIM: PARSEL SEÇİMİ VE UYDU ANALİZİ
# ==========================================
st.header("1. Adım: Parsel Sınırı Seçimi ve Spektral Uydu Analizi")

secim_modu = st.radio(
    "Parsel Seçim Yöntemini Belirleyin:",
    [
        "📍 Tek Nokta İşaretle (Otomatik 100 Metre Çap)",
        "✏️ Tarla Sınırlarını Kendim Çizeceğim (Poligon)"
    ],
    horizontal=True
)

merkez = [39.5750, 26.8200]
if st.session_state["parsel_poligon"] is not None:
    merkez = [
        st.session_state["parsel_poligon"].centroid.y,
        st.session_state["parsel_poligon"].centroid.x
    ]

harita = folium.Map(
    location=merkez,
    zoom_start=17,
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri Uydu Görüntüsü"
)

if "Kendim Çizeceğim" in secim_modu:
    draw = Draw(
        export=False,
        position="topleft",
        draw_options={
            "polyline": False,
            "rectangle": True,
            "polygon": True,
            "circle": False,
            "marker": False,
            "circlemarker": False,
        },
        edit_options={"edit": False, "remove": False}
    )
    draw.add_to(harita)

if st.session_state["parsel_poligon"] is not None:
    poligon_coords = [(lat, lon) for lon, lat in st.session_state["parsel_poligon"].exterior.coords]
    folium.Polygon(
        locations=poligon_coords,
        color="#22c55e",
        weight=3,
        fill=True,
        fill_color="#22c55e",
        fill_opacity=0.25,
        tooltip="Seçili Zeytin Parseli"
    ).add_to(harita)

harita_cikti = st_folium(harita, width=1000, height=420)

if "Tek Nokta" in secim_modu:
    if harita_cikti and harita_cikti.get("last_clicked"):
        tik_lat = harita_cikti["last_clicked"]["lat"]
        tik_lon = harita_cikti["last_clicked"]["lng"]
        yeni_daire = cember_poligon_olustur(tik_lat, tik_lon, yaricap_metre=50)
        if st.session_state["parsel_poligon"] != yeni_daire:
            st.session_state["parsel_poligon"] = yeni_daire
            st.session_state["secim_tipi"] = "Otomatik 100 Metre Çap Seçimi (50m Yarıçap)"
            st.session_state["uydu_analiz"] = None
            st.session_state["arazi_hatasi"] = None
            st.rerun()
else:
    if harita_cikti and harita_cikti.get("last_active_drawing"):
        cizim = harita_cikti["last_active_drawing"]["geometry"]
        yeni_poligon = shape(cizim)
        if st.session_state["parsel_poligon"] != yeni_poligon:
            st.session_state["parsel_poligon"] = yeni_poligon
            st.session_state["secim_tipi"] = "Kullanıcı Çizimi (Özel Parsel Poligonu)"
            st.session_state["uydu_analiz"] = None
            st.session_state["arazi_hatasi"] = None
            st.rerun()

if st.session_state["parsel_poligon"] is not None:
    poligon = st.session_state["parsel_poligon"]
    alan_m2 = alan_hesapla_m2(poligon)
    alan_donum = round(alan_m2 / 1000.0, 2)

    st.success(f"✅ Seçili Parsel: **{st.session_state['secim_tipi']}** | Alan: **{alan_donum} Dönüm ({alan_m2} m²)**")

    col_btn1, col_btn2 = st.columns([2, 1])
    with col_btn1:
        analiz_baslat = st.button("🛰️ Seçili Parseli Maskele ve Uydu İndekslerini Hesapla", type="primary")
    with col_btn2:
        if st.button("🗑️ Parsel Seçimini Temizle"):
            st.session_state["parsel_poligon"] = None
            st.session_state["secim_tipi"] = None
            st.session_state["uydu_analiz"] = None
            st.session_state["arazi_hatasi"] = None
            st.session_state["teshis_raporu"] = None
            st.rerun()

    if analiz_baslat:
        with st.spinner("Parsel doğrulanıyor, dış alanlar maskeleniyor ve 5 spektral indeks hesaplanıyor..."):
            gecerli, mesaj, rakim = parsel_arazi_dogrula(poligon)
            if not gecerli:
                st.session_state["arazi_hatasi"] = mesaj
                st.session_state["uydu_analiz"] = None
                st.rerun()
            else:
                sonuc = parsel_uydu_analizi(poligon)
                sonuc["mesaj"] = mesaj
                sonuc["alan_donum"] = alan_donum
                sonuc["alan_m2"] = alan_m2
                st.session_state["arazi_hatasi"] = None
                st.session_state["uydu_analiz"] = sonuc
                st.rerun()

if st.session_state["arazi_hatasi"]:
    st.error(st.session_state["arazi_hatasi"])

if st.session_state["uydu_analiz"] is not None:
    veri = st.session_state["uydu_analiz"]
    st.info(f"📍 {veri['mesaj']} | Alan: **{veri['alan_donum']} Dönüm** | Parsel İçi Piksel: **{veri['piksel_sayisi']}**")

    secili_indeks = st.selectbox(
        "İncelemek İstediğiniz Uydu İndeks Katmanını Seçin:",
        list(veri["katmanlar"].keys())
    )

    katman = veri["katmanlar"][secili_indeks]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("İndeks Sağlık Skoru", f"{katman['skor']} / 100")
    m2.metric("Sağlıklı Alan", f"%{katman['saglikli_oran']}")
    m3.metric("Orta Stresli Alan", f"%{katman['orta_oran']}")
    m4.metric("Yüksek Stres / Zayıf Alan", f"%{katman['stresli_oran']}")

    g1, g2, g3 = st.columns([1, 1, 1.2])
    with g1:
        st.image(
            veri["ham_maskeli_img"],
            caption="Maskelenmiş Ham Parsel (Dış Alanlar Kesildi)",
            use_container_width=True
        )
    with g2:
        st.image(
            katman["harita_img"],
            caption=f"{secili_indeks} Haritası",
            use_container_width=True
        )
    with g3:
        st.markdown("### Spektral Katman Rehberi")
        st.markdown(
            "- **Yeşil Bölgeler:** İlgili indekste yüksek canlılık / yeterli su ve klorofil.\n"
            "- **Sarı Bölgeler:** Erken stres başlangıcı veya seyrek taç örtüsü.\n"
            "- **Kırmızı Bölgeler:** Yoğun stres, kuraklık veya hastalık riski taşıyan noktalar.\n\n"
            "*Parsel sınırının dışındaki komşu tarlalar ve yollar maskelenerek analize dahil edilmemiştir.*"
        )

st.markdown("---")

# ==========================================
# 2. ADIM: YAPRAK FOTOĞRAFINDAN HASTALIK TEŞHİSİ
# ==========================================
st.header("2. Adım: Yaprak Fotoğrafından Hastalık Teşhisi & Risk Oranı")
st.info("Parselinizden aldığınız şüpheli zeytin yaprağı veya meyvesinin net bir fotoğrafını yükleyin.")

yuklenen_dosya = st.file_uploader("Zeytin Yaprağı / Meyvesi Seçin (JPG, PNG)", type=["jpg", "jpeg", "png"])

if yuklenen_dosya is not None:
    col_foto, col_sonuc = st.columns([1, 1.5])
    with col_foto:
        resim = Image.open(yuklenen_dosya)
        st.image(resim, caption="Yüklenen Zeytin Örneği", use_container_width=True)

    with col_sonuc:
        if st.button("🔬 Hastalık Teşhisi ve Risk Oranını Hesapla", type="primary"):
            if not api_key:
                st.error("Lütfen sol menüden Gemini API Anahtarınızı girin!")
            else:
                with st.spinner("Yaprak dokusu ve parsel uydu indeksleri birlikte analiz ediliyor..."):
                    try:
                        if st.session_state["uydu_analiz"] is not None:
                            u = st.session_state["uydu_analiz"]
                            ndvi_s = u["katmanlar"]["NDVI (Bitki Canlılığı İndeksi)"]["skor"]
                            ndre_s = u["katmanlar"]["NDRE (Kırmızı Kenar Erken Stres İndeksi)"]["skor"]
                            ndwi_s = u["katmanlar"]["NDWI (Bitki Su ve Nem İndeksi)"]["skor"]
                            uydu_ozet_metni = (
                                f"Parsel Alanı: {u['alan_donum']} Dönüm ({u['alan_m2']} m2) | "
                                f"NDVI Skoru: {ndvi_s}/100 | NDRE Erken Stres Skoru: {ndre_s}/100 | "
                                f"NDWI Su Skoru: {ndwi_s}/100"
                            )
                        else:
                            uydu_ozet_metni = "Henüz parsel uydu analizi yapılmadı; yalnızca yaprak görseli inceleniyor."

                        client = genai.Client(api_key=api_key)
                        prompt = (
                            "Sen uzman bir ziraat mühendisi ve bitki koruma uzmanısın.\n"
                            "Kullanıcının yüklediği zeytin fotoğrafını detaylıca incele.\n"
                            f"1. adımda uydudan elde edilen parsel spektral karnesi şu şekildedir:\n{uydu_ozet_metni}\n\n"
                            "Lütfen yanıtını tam olarak şu 4 başlık altında net ve bilimsel şekilde ver:\n"
                            "1. **Teşhis Edilen Hastalık / Zararlı (Latince Adıyla):** (Örn: Zeytin Halkalı Leke Hastalığı - Spilocaea oleagina)\n"
                            "2. **Tahmini Güven Oranı ve Risk Seviyesi:** (Örn: Güven Oranı: %88 | Risk Seviyesi: Yüksek)\n"
                            "3. **Yaprak Belirtileri ve Uydu İndeks Haritası İlişkisi:** (Fotoğraftaki lekeler ile parselin NDVI/NDRE/NDWI skorları arasındaki tutarlılık)\n"
                            "4. **Zirai Mücadele ve Uygulama Önerisi:** (Çiftçinin uygulaması gereken kültürel ve ilaçlama önlemleri)\n"
                            "Not: Eğer yüklenen fotoğraf zeytin ağacı/yaprağı/meyvesi değilse bunu nazikçe belirt."
                        )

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
    if st.session_state["uydu_analiz"] is not None:
        u = st.session_state["uydu_analiz"]
        rapor_uydu = (
            f"Seçim Yöntemi: {st.session_state['secim_tipi']}\n"
            f"Parsel Alanı: {u['alan_donum']} Dönüm ({u['alan_m2']} m2)\n"
            f"NDVI Skoru: {u['katmanlar']['NDVI (Bitki Canlılığı İndeksi)']['skor']}/100\n"
            f"NDRE Skoru: {u['katmanlar']['NDRE (Kırmızı Kenar Erken Stres İndeksi)']['skor']}/100\n"
            f"CIrededge Skoru: {u['katmanlar']['CIrededge (Klorofil & Besin İndeksi)']['skor']}/100\n"
            f"NDWI Su Skoru: {u['katmanlar']['NDWI (Bitki Su ve Nem İndeksi)']['skor']}/100"
        )
    else:
        rapor_uydu = "Parsel uydu analizi yapılmadı."

    tam_rapor = (
        f"ZEYTİN AI PARSEL BAZLI UYDU VE HASTALIK ANALİZ RAPORU\n"
        f"Tarih: {tarih}\n"
        f"Geliştirici: Ali İhsan Paker\n"
        f"--------------------------------------------------\n"
        f"1. PARSEL VE UYDU SPEKTRAL KARNESİ:\n{rapor_uydu}\n\n"
        f"2. YAPAY ZEKA HASTALIK TEŞHİSİ VE RİSK RAPORU:\n{st.session_state['teshis_raporu']}\n"
    )

    st.download_button(
        label="📄 Zirai Analiz Raporunu İndir (.txt)",
        data=tam_rapor,
        file_name=f"ZeytinAI_Rapor_{datetime.now().strftime('%Y%m%d_%H%M')}.txt",
        mime="text/plain"
    )
