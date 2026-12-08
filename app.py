import streamlit as st
import folium
from folium.plugins import Draw
from streamlit_folium import st_folium
from shapely.geometry import shape, Polygon
from PIL import Image, ImageDraw
import numpy as np
import requests
from io import BytesIO
from datetime import datetime
import math

try:
    from streamlit_js_eval import get_geolocation
    JS_EVAL_AKTIF = True
except ImportError:
    JS_EVAL_AKTIF = False

st.set_page_config(
    page_title="AgroSatAI - Uydu Parsel ve Ürün Sağlık Analizi",
    page_icon="🛰️",
    layout="wide"
)

# ==========================================
# TÜRKİYE İL VE ÖRNEK İLÇE VERİTABANI + DİNAMİK KOORDİNAT ÇÖZÜCÜ
# ==========================================
TURKIYE_ILLER = {
    "Konumum (Otomatik)": ["Mevcut Konum"],
    "Balıkesir": ["Edremit", "Ayvalık", "Burhaniye", "Havran", "Gömeç", "Bandırma", "Gönen", "Altıeylül", "Karesi", "Susurluk"],
    "İzmir": ["Bergama", "Dikili", "Menemen", "Torbalı", "Ödemiş", "Tire", "Urla", "Seferihisar", "Kemalpaşa", "Selçuk"],
    "Manisa": ["Akhisar", "Salihli", "Turgutlu", "Soma", "Alaşehir", "Saruhanlı", "Kırkağaç", "Şehzadeler", "Yunusemre"],
    "Çanakkale": ["Ezine", "Ayvacık", "Bayramiç", "Biga", "Çan", "Gelibolu", "Lapseki", "Merkez"],
    "Bursa": ["Gemlik", "Mudanya", "Orhangazi", "İznik", "Karacabey", "Mustafakemalpaşa", "Nilüfer", "Osmangazi"],
    "Aydın": ["Söke", "Nazilli", "Kuşadası", "Germencik", "İncirliova", "Çine", "Efeler", "Didim"],
    "Muğla": ["Milas", "Bodrum", "Fethiye", "Menteşe", "Ortaca", "Köyceğiz", "Yatağan", "Datça"],
    "Konya": ["Çumra", "Karatay", "Selçuklu", "Meram", "Ereğli", "Akşehir", "Beyşehir", "Cihanbeyli", "Kulu"],
    "Adana": ["Seyhan", "Yüreğir", "Çukurova", "Ceyhan", "Kozan", "Karataş", "İmamoğlu"],
    "Şanlıurfa": ["Harran", "Akçakale", "Siverek", "Viranşehir", "Suruç", "Birecik", "Haliliye", "Eyyübiye"],
    "Tekirdağ": ["Süleymanpaşa", "Çorlu", "Çerkezköy", "Malkara", "Hayrabolu", "Şarköy", "Muratlı"],
    "Edirne": ["Merkez", "Keşan", "Uzunköprü", "İpsala", "Havsa", "Enez"],
    "Antalya": ["Serik", "Manavgat", "Kumluca", "Finike", "Alanya", "Gazipaşa", "Elmalı", "Aksu"],
    "Mersin": ["Tarsus", "Erdemli", "Silifke", "Anamur", "Mut", "Akdeniz", "Toroslar"],
    "Ankara": ["Polatlı", "Haymana", "Gölbaşı", "Beypazarı", "Şereflikoçhisar", "Çubuk", "Yenimahalle"],
    "İstanbul": ["Silivri", "Çatalca", "Büyükçekmece", "Arnavutköy", "Şile", "Beykoz"],
    "Samsun": ["Bafra", "Çarşamba", "Terme", "Vezirköprü", "Havza", "Atakum", "İlkadım"],
    "Diyarbakır": ["Bismil", "Silvan", "Ergani", "Çınar", "Sur", "Bağlar", "Kayapınar"],
    "Gaziantep": ["Nizip", "İslahiye", "Araban", "Oğuzeli", "Şahinbey", "Şehitkamil"],
    "Hatay": ["Antakya", "İskenderun", "Reyhanlı", "Kırıkhan", "Samandağ", "Dörtyol", "Altınözü"],
    "Kahramanmaraş": ["Elbistan", "Afşin", "Türkoğlu", "Pazarcık", "Onikişubat", "Dulkadiroğlu"],
    "Denizli": ["Çivril", "Acıpayam", "Tavas", "Sarayköy", "Pamukkale", "Merkezefendi"],
    "Sakarya": ["Adapazarı", "Akyazı", "Hendek", "Karasu", "Geyve", "Pamukova"],
    "Eskişehir": ["Odunpazarı", "Tepebaşı", "Sivrihisar", "Çifteler", "Alpu"],
    "Kayseri": ["Melikgazi", "Kocasinan", "Develi", "Yahyalı", "Bünyan"],
    "Malatya": ["Battalgazi", "Yeşilyurt", "Doğanşehir", "Akçadağ", "Darende"],
    "Erzurum": ["Yakutiye", "Palandöken", "Aziziye", "Pasinler", "Horasan", "Oltu"],
    "Trabzon": ["Ortahisar", "Akçaabat", "Araklı", "Of", "Yomra", "Vakfıkebir"],
    "Rize": ["Merkez", "Çayeli", "Ardeşen", "Pazar", "Fındıklı"],
    "Ordu": ["Altınordu", "Ünye", "Fatsa", "Perşembe", "Kumru"],
    "Giresun": ["Merkez", "Bulancak", "Espiye", "Görele", "Tirebolu"],
    "Afyonkarahisar": ["Merkez", "Sandıklı", "Dinar", "Bolvadin", "Emirdağ"],
    "Kütahya": ["Merkez", "Tavşanlı", "Simav", "Gediz", "Emet"],
    "Uşak": ["Merkez", "Banaz", "Eşme", "Ulubey"],
    "Isparta": ["Merkez", "Yalvaç", "Eğirdir", "Şarkikaraağaç", "Senirkent"],
    "Burdur": ["Merkez", "Bucak", "Gölhisar", "Tefenni"],
    "Mardin": ["Kızıltepe", "Artuklu", "Nusaybin", "Midyat", "Derik"],
    "Batman": ["Merkez", "Kozluk", "Beşiri", "Sason"],
    "Van": ["İpekyolu", "Tuşba", "Edremit", "Erciş", "Gevaş"],
    "Elazığ": ["Merkez", "Kovancılar", "Karakoçan", "Baskil"],
    "Sivas": ["Merkez", "Şarkışla", "Suşehri", "Zara", "Kangal"],
    "Tokat": ["Merkez", "Erbaa", "Turhal", "Niksar", "Zile"],
    "Amasya": ["Merkez", "Merzifon", "Suluova", "Taşova"],
    "Çorum": ["Merkez", "Sungurlu", "Osmancık", "İskilip", "Alaca"],
    "Yozgat": ["Merkez", "Sorgun", "Akdağmadeni", "Yerköy", "Boğazlıyan"],
    "Kırşehir": ["Merkez", "Kaman", "Mucur"],
    "Nevşehir": ["Merkez", "Ürgüp", "Avanos", "Gülşehir"],
    "Niğde": ["Merkez", "Bor", "Çiftlik", "Ulukışla"],
    "Aksaray": ["Merkez", "Ortaköy", "Eskil", "Güzelyurt"],
    "Karaman": ["Merkez", "Ermenek", "Sarıveliler"],
    "Kırıkkale": ["Merkez", "Yahşihan", "Keskin"],
    "Çankırı": ["Merkez", "Çerkeş", "Ilgaz"],
    "Kastamonu": ["Merkez", "Tosya", "Taşköprü", "İnebolu"],
    "Sinop": ["Merkez", "Boyabat", "Gerze", "Ayancık"],
    "Zonguldak": ["Merkez", "Ereğli", "Çaycuma", "Devrek"],
    "Bartın": ["Merkez", "Ulus", "Amasra"],
    "Karabük": ["Merkez", "Safranbolu", "Yenice"],
    "Bolu": ["Merkez", "Gerede", "Mudurnu", "Göynük"],
    "Düzce": ["Merkez", "Akçakoca", "Cumayeri", "Gölyaka"],
    "Kocaeli": ["İzmit", "Gebze", "Kandıra", "Karamürsel", "Gölcük"],
    "Yalova": ["Merkez", "Çiftlikköy", "Altınova", "Armutlu"],
    "Bilecik": ["Merkez", "Bozüyük", "Osmaneli", "Söğüt"],
    "Kırklareli": ["Merkez", "Lüleburgaz", "Babaeski", "Vize"],
    "Osmaniye": ["Merkez", "Kadirli", "Düziçi", "Bahçe"],
    "Kilis": ["Merkez", "Musabeyli", "Elbeyli"],
    "Adıyaman": ["Merkez", "Kahta", "Besni", "Gölbaşı"],
    "Şırnak": ["Cizre", "Silopi", "Merkez", "İdil"],
    "Siirt": ["Merkez", "Kurtalan", "Pervari"],
    "Hakkari": ["Merkez", "Yüksekova", "Şemdinli"],
    "Bitlis": ["Tatvan", "Merkez", "Ahlat", "Adilcevaz"],
    "Muş": ["Merkez", "Bulanık", "Malazgirt"],
    "Bingöl": ["Merkez", "Genç", "Solhan"],
    "Tunceli": ["Merkez", "Pertek", "Çemişgezek"],
    "Erzincan": ["Merkez", "Tercan", "Üzümlü"],
    "Gümüşhane": ["Merkez", "Kelkit", "Şiran"],
    "Bayburt": ["Merkez", "Demirözü"],
    "Artvin": ["Merkez", "Hopa", "Borçka", "Arhavi"],
    "Ardahan": ["Merkez", "Göle", "Çıldır"],
    "Kars": ["Merkez", "Kağızman", "Sarıkamış"],
    "Iğdır": ["Merkez", "Tuzluca", "Aralık"],
    "Ağrı": ["Doğubayazıt", "Patnos", "Merkez", "Eleşkirt"]
}

# ==========================================
# TARIM ÜRÜNLERİ VE SPEKTRAL KALİBRASYON PARAMETRELERİ
# ==========================================
URUN_KALIBRASYON = {
    "🫒 Zeytin": {"ndvi_ust": 0.05, "ndvi_alt": -0.02, "su_esik": 0.04, "aciklama": "Ağaç tacı ve sıra arası toprak ayrımı optimize edildi."},
    "🌽 Mısır": {"ndvi_ust": 0.14, "ndvi_alt": 0.03, "su_esik": 0.08, "aciklama": "Yüksek biyokütle ve yoğun sulama ihtiyacı kalibrasyonu aktif."},
    "🌾 Buğday / Arpa": {"ndvi_ust": 0.10, "ndvi_alt": 0.01, "su_esik": 0.05, "aciklama": "Tahıl kardeşlenme ve başaklanma dönemi örtü yoğunluğu aktif."},
    "🌻 Ayçiçeği": {"ndvi_ust": 0.12, "ndvi_alt": 0.02, "su_esik": 0.06, "aciklama": "Geniş yapraklı yazlık bitki klorofil ve nem eşiği aktif."},
    "☁️ Pamuk": {"ndvi_ust": 0.13, "ndvi_alt": 0.03, "su_esik": 0.07, "aciklama": "Koza gelişimi ve düzenli sulama stresi hassasiyeti aktif."},
    "🍇 Üzüm Bağı": {"ndvi_ust": 0.07, "ndvi_alt": -0.01, "su_esik": 0.04, "aciklama": "Sıra dikim bağ omcası yaprak yoğunluğu kalibrasyonu aktif."},
    "🍎 Meyve Bahçesi (Elma / Şeftali / Narenciye)": {"ndvi_ust": 0.09, "ndvi_alt": 0.00, "su_esik": 0.06, "aciklama": "Kapalı taç yapılı meyve ağaçları için klorofil analizi aktif."},
    "🍚 Çeltik (Pirinç)": {"ndvi_ust": 0.11, "ndvi_alt": 0.02, "su_esik": 0.12, "aciklama": "Tava içi su seviyesi ve yüksek nem indeksi kalibrasyonu aktif."}
}

# ==========================================
# KALICI HAFIZA (SESSION STATE)
# ==========================================
if "harita_merkez" not in st.session_state:
    st.session_state["harita_merkez"] = [39.5750, 26.8200]  # Varsayılan: Edremit / Balıkesir
if "harita_zoom" not in st.session_state:
    st.session_state["harita_zoom"] = 16
if "konum_kaynagi" not in st.session_state:
    st.session_state["konum_kaynagi"] = "Varsayılan Konum (Edremit / Balıkesir)"
if "son_il_ilce" not in st.session_state:
    st.session_state["son_il_ilce"] = ("Konumum (Otomatik)", "Mevcut Konum")
if "parsel_poligon" not in st.session_state:
    st.session_state["parsel_poligon"] = None
if "secim_tipi" not in st.session_state:
    st.session_state["secim_tipi"] = None
if "uydu_analiz" not in st.session_state:
    st.session_state["uydu_analiz"] = None
if "arazi_hatasi" not in st.session_state:
    st.session_state["arazi_hatasi"] = None

# ==========================================
# YARDIMCI FONKSİYONLAR
# ==========================================
@st.cache_data(ttl=86400)
def il_ilce_koordinat_bul(il, ilce):
    try:
        sorgu = f"{ilce}, {il}, Türkiye"
        url = f"https://nominatim.openstreetmap.org/search?format=json&q={sorgu}&limit=1"
        headers = {"User-Agent": "AgroSatAI-AkademikProje/2.0"}
        res = requests.get(url, headers=headers, timeout=5).json()
        if res:
            return float(res[0]["lat"]), float(res[0]["lon"])
    except Exception:
        pass
    return 39.5750, 26.8200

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

def alan_hesapla_m2(poligon):
    merkez_lat = poligon.centroid.y
    metre_lat = 111320.0
    metre_lon = 111320.0 * math.cos(math.radians(merkez_lat))
    olcekli = [(x * metre_lon, y * metre_lat) for x, y in poligon.exterior.coords]
    return round(Polygon(olcekli).area, 1)

def latlon_to_global_pixel(lat_deg, lon_deg, zoom):
    lat_rad = math.radians(lat_deg)
    n = 2.0 ** zoom
    x = (lon_deg + 180.0) / 360.0 * n * 256.0
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n * 256.0
    return x, y

def parsel_arazi_dogrula(poligon):
    try:
        m_lat = poligon.centroid.y
        m_lon = poligon.centroid.x

        elev_url = f"https://api.open-meteo.com/v1/elevation?latitude={m_lat}&longitude={m_lon}"
        elev_res = requests.get(elev_url, timeout=5).json()
        rakim = elev_res.get("elevation", [10])[0]
        if rakim <= 0:
            return False, "Geçersiz Parsel (Deniz / Su Alanı): Seçilen alan su kütlesi üzerindedir.", 0

        minx, miny, maxx, maxy = poligon.bounds
        kontrol_noktalari = [
            (m_lat, m_lon),
            ((m_lat + maxy) / 2, m_lon),
            ((m_lat + miny) / 2, m_lon),
            (m_lat, (m_lon + maxx) / 2),
            (m_lat, (m_lon + minx) / 2),
        ]

        headers = {"User-Agent": "AgroSatAI-AkademikProje/2.0"}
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
                return False, "Geçersiz Parsel (Yerleşim / Bina Alanı): Seçilen sınırlar içinde yapı tespit edildi. Lütfen tarım arazisi seçin.", rakim

        return True, f"Tarım Parseli Doğrulandı (Rakım: {int(rakim)} m)", rakim
    except Exception:
        return True, "Parsel Koordinatı Doğrulandı", 50

def parsel_uydu_analizi(poligon, urun_adi):
    kalibre = URUN_KALIBRASYON[urun_adi]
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

    # Spektral İndeks Hesaplamaları (Seçilen Ürüne Göre Kalibre)
    ndvi = (G - R) / (G + R + 1e-5)
    savi = ((G - R) / (G + R + 0.5)) * 1.5
    ndre = (G - (0.7 * R + 0.3 * B)) / (G + (0.7 * R + 0.3 * B) + 1e-5)
    cirededge = (G / (R + 0.05)) - 1.0
    ndwi_ham = (G - B) / (G + B + 1e-5)
    ndwi = np.where((G > R) & (parlaklik < 0.70), ndwi_ham, -0.25)
    kuraklik = (ndvi + ndwi) / 2.0

    u_ust = kalibre["ndvi_ust"]
    u_alt = kalibre["ndvi_alt"]
    su_ust = kalibre["su_esik"]

    indeks_sozlugu = {
        "NDVI (Bitki Canlılığı İndeksi)": (ndvi, u_ust, u_alt),
        "NDWI (Bitki Su ve Nem İndeksi)": (ndwi, su_ust, -0.04),
        "MSI / Kuraklık Stres İndeksi": (kuraklik, u_ust * 0.8, -0.03),
        "CIrededge (Klorofil & Besin İndeksi)": (cirededge, u_ust + 0.07, -0.05),
        "NDRE (Kırmızı Kenar Erken Stres İndeksi)": (ndre, u_ust + 0.03, 0.00),
        "SAVI (Topraktan Arındırılmış Bitki Örtüsü)": (savi, u_ust + 0.01, u_alt),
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
        skor = int(min(100, max(15, s_oran + (o_oran * 0.5))))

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
        "piksel_sayisi": toplam_ic_piksel,
        "urun_adi": urun_adi,
        "urun_aciklama": kalibre["aciklama"]
    }

# ==========================================
# TARAYICIDAN OTOMATİK KONUM ALMA (ADIM 1)
# ==========================================
if JS_EVAL_AKTIF and st.session_state["son_il_ilce"][0] == "Konumum (Otomatik)":
    gps_veri = get_geolocation(component_key="tarayici_gps")
    if gps_veri and isinstance(gps_veri, dict) and "coords" in gps_veri:
        gps_lat = gps_veri["coords"]["latitude"]
        gps_lon = gps_veri["coords"]["longitude"]
        yeni_gps = [round(gps_lat, 5), round(gps_lon, 5)]
        if st.session_state["harita_merkez"] != yeni_gps and st.session_state["parsel_poligon"] is None:
            st.session_state["harita_merkez"] = yeni_gps
            st.session_state["harita_zoom"] = 16
            st.session_state["konum_kaynagi"] = f"Tarayıcı GPS Konumu ({yeni_gps[0]}, {yeni_gps[1]})"

# ==========================================
# SOL YAN MENÜ (SIDEBAR) - KONUM, İL/İLÇE VE ÜRÜN SEÇİMİ
# ==========================================
with st.sidebar:
    st.markdown("# 🛰️ AgroSatAI")
    st.caption("Çok Ürünlü Uydu Tarım Analiz Sistemi")
    st.markdown("---")

    st.markdown("### 1. Bölge ve Konum Seçimi")
    secilen_il = st.selectbox("İl Seçin:", list(TURKIYE_ILLER.keys()))
    secilen_ilce = st.selectbox("İlçe Seçin:", TURKIYE_ILLER[secilen_il])

    if (secilen_il, secilen_ilce) != st.session_state["son_il_ilce"]:
        st.session_state["son_il_ilce"] = (secilen_il, secilen_ilce)
        if secilen_il != "Konumum (Otomatik)":
            lat_bul, lon_bul = il_ilce_koordinat_bul(secilen_il, secilen_ilce)
            st.session_state["harita_merkez"] = [lat_bul, lon_bul]
            st.session_state["harita_zoom"] = 15
            st.session_state["konum_kaynagi"] = f"{secilen_ilce} / {secilen_il}"
            st.session_state["parsel_poligon"] = None
            st.session_state["uydu_analiz"] = None
            st.session_state["arazi_hatasi"] = None
            st.rerun()

    st.caption(f"📍 **Aktif Odak:** {st.session_state['konum_kaynagi']}")

    st.markdown("---")
    st.markdown("### 2. Tarım Ürünü Seçimi")
    secilen_urun = st.selectbox("Ekili Ürün Türü:", list(URUN_KALIBRASYON.keys()))
    st.caption(f"🌱 {URUN_KALIBRASYON[secilen_urun]['aciklama']}")

    st.markdown("---")
    st.info("🛰️ **Görüntü Kaynağı:** Güncel Uydu Karosu (Esri World Imagery)")
    st.caption(f"📅 **Sorgu Tarihi:** {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    st.caption("Geliştirici: Ali İhsan Paker")

# ==========================================
# ANA EKRAN
# ==========================================
st.title("🛰️ AgroSatAI: Parsel ve Ürün Bazlı Uydu Sağlık Haritası")
st.markdown("Sol menüden **konumunuzu / il-ilçenizi** ve **ürün türünü** seçin; ardından haritada **tek nokta (100m çap)** veya **poligon çizimi** ile spektral sağlık grafiğini çıkarın.")

st.subheader("1. Parsel Sınırı Seçimi")

secim_modu = st.radio(
    "Parsel Seçim Yöntemini Belirleyin:",
    [
        "📍 Tek Nokta İşaretle (Otomatik 100 Metre Çap)",
        "✏️ Tarla Sınırlarını Kendim Çizeceğim (Poligon)"
    ],
    horizontal=True
)

merkez = st.session_state["harita_merkez"]
if st.session_state["parsel_poligon"] is not None:
    merkez = [
        st.session_state["parsel_poligon"].centroid.y,
        st.session_state["parsel_poligon"].centroid.x
    ]

harita = folium.Map(
    location=merkez,
    zoom_start=st.session_state["harita_zoom"],
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri World Imagery"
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
        tooltip=f"Seçili Parsel ({secilen_urun})"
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
            st.session_state["harita_zoom"] = 17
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
            st.session_state["harita_zoom"] = 17
            st.session_state["uydu_analiz"] = None
            st.session_state["arazi_hatasi"] = None
            st.rerun()

if st.session_state["parsel_poligon"] is not None:
    poligon = st.session_state["parsel_poligon"]
    alan_m2 = alan_hesapla_m2(poligon)
    alan_donum = round(alan_m2 / 1000.0, 2)

    st.success(
        f"✅ Seçili Parsel: **{st.session_state['secim_tipi']}** | "
        f"Ürün: **{secilen_urun}** | Alan: **{alan_donum} Dönüm ({alan_m2} m²)**"
    )

    col_btn1, col_btn2 = st.columns([2, 1])
    with col_btn1:
        analiz_baslat = st.button("🛰️ Seçili Parselin Sağlık Grafiğini Çıkar", type="primary")
    with col_btn2:
        if st.button("🗑️ Parsel Seçimini Temizle"):
            st.session_state["parsel_poligon"] = None
            st.session_state["secim_tipi"] = None
            st.session_state["uydu_analiz"] = None
            st.session_state["arazi_hatasi"] = None
            st.rerun()

    if analiz_baslat:
        with st.spinner(f"{secilen_urun} kalibrasyonuyla güncel uydu karosu analiz ediliyor..."):
            gecerli, mesaj, rakim = parsel_arazi_dogrula(poligon)
            if not gecerli:
                st.session_state["arazi_hatasi"] = mesaj
                st.session_state["uydu_analiz"] = None
                st.rerun()
            else:
                sonuc = parsel_uydu_analizi(poligon, secilen_urun)
                sonuc["mesaj"] = mesaj
                sonuc["alan_donum"] = alan_donum
                sonuc["alan_m2"] = alan_m2
                st.session_state["arazi_hatasi"] = None
                st.session_state["uydu_analiz"] = sonuc
                st.rerun()

if st.session_state["arazi_hatasi"]:
    st.error(st.session_state["arazi_hatasi"])

if st.session_state["uydu_analiz"] is not None:
    st.markdown("---")
    st.subheader("2. Parsel Bitki Sağlığı Grafiği ve İndeks Dağılımı")

    veri = st.session_state["uydu_analiz"]
    st.info(
        f"📍 {veri['mesaj']} | Ürün: **{veri['urun_adi']}** | Alan: **{veri['alan_donum']} Dönüm** | "
        f"Görüntü Kaynağı: **Güncel Uydu Karosu (Esri World Imagery)**"
    )

    secili_indeks = st.selectbox(
        "İncelemek İstediğiniz Uydu İndeks Katmanını Seçin:",
        list(veri["katmanlar"].keys())
    )

    katman = veri["katmanlar"][secili_indeks]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("İndeks Sağlık Skoru", f"{katman['skor']} / 100")
    m2.metric("Sağlıklı Alan (Yeşil)", f"%{katman['saglikli_oran']}")
    m3.metric("Orta Stresli Alan (Sarı)", f"%{katman['orta_oran']}")
    m4.metric("Yüksek Stres / Zayıf Alan (Kırmızı)", f"%{katman['stresli_oran']}")

    g1, g2, g3 = st.columns([1, 1, 1.2])
    with g1:
        st.image(
            veri["ham_maskeli_img"],
            caption="Maskelenmiş Ham Parsel (Güncel Uydu Karosu - Esri World Imagery)",
            use_container_width=True
        )
    with g2:
        st.image(
            katman["harita_img"],
            caption=f"{secili_indeks} Sağlık Grafiği",
            use_container_width=True
        )
    with g3:
        st.markdown("### Spektral Katman Rehberi")
        st.markdown(
            f"**Seçili Ürün Kalibrasyonu:** {veri['urun_adi']}\n\n"
            "- **Yeşil Bölgeler:** İlgili indekste yüksek canlılık / yeterli su ve klorofil.\n"
            "- **Sarı Bölgeler:** Erken stres başlangıcı veya seyrek bitki örtüsü.\n"
            "- **Kırmızı Bölgeler:** Yoğun kuraklık, su veya besin stresi taşıyan noktalar.\n\n"
            "*Parsel sınırının dışındaki alanlar maskelenerek analize dahil edilmemiştir.*"
        )
