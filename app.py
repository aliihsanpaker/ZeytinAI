import streamlit as st
import folium
from folium.plugins import Draw
from streamlit_folium import st_folium
from shapely.geometry import shape, Polygon
import math

st.set_page_config(page_title="ZeytinAI - 1. Adım: Parsel Seçimi", page_icon="🫒", layout="wide")

st.title("🫒 ZeytinAI: 1. Adım — Parsel Sınırı Seçimi")

# Kalıcı Hafıza (Session State)
if "parsel_poligon" not in st.session_state:
    st.session_state["parsel_poligon"] = None
if "secim_tipi" not in st.session_state:
    st.session_state["secim_tipi"] = None

# 100 Metre Çap (50 Metre Yarıçap) Dairesel Poligon Üretici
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

# Poligonun Gerçek Dünya Alanını (m² ve Dönüm) Hesaplama
def alan_hesapla_m2(poligon):
    merkez_lat = poligon.centroid.y
    metre_lat = 111320.0
    metre_lon = 111320.0 * math.cos(math.radians(merkez_lat))

    olcekli_noktalar = [
        (x * metre_lon, y * metre_lat) for x, y in poligon.exterior.coords
    ]
    olcekli_poligon = Polygon(olcekli_noktalar)
    return round(olcekli_poligon.area, 1)

# Kullanıcıya Net Seçim Modu Sun
secim_modu = st.radio(
    "Parsel Seçim Yöntemini Belirleyin:",
    [
        "📍 Tek Nokta İşaretle (Otomatik 100 Metre Çap)",
        "✏️ Tarla Sınırlarını Kendim Çizeceğim (Poligon)"
    ],
    horizontal=True
)

if "Tek Nokta" in secim_modu:
    st.info("Harita üzerinde zeytin bahçenizin ortasına **tek bir kez tıklayın**; sistem 100 metre çapında dairesel alanı otomatik belirleyecektir.")
else:
    st.info("Sol üstteki **beşgen (Poligon)** veya **kare** aracına tıklayın, tarlanızın köşelerini tek tek işaretleyin ve ilk noktaya tekrar tıklayarak çizimi tamamlayın.")

# Harita Merkezi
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

# Sadece "Poligon Çiz" modu seçiliyse çizim aracını haritaya ekle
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

# Seçili Parsel Varsa Haritada Yeşil Sınırla Göster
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

# Haritayı Ekrana Bas
harita_cikti = st_folium(harita, width=1000, height=480)

# MOD 1: Tek Nokta Seçimi (100 Metre Çap)
if "Tek Nokta" in secim_modu:
    if harita_cikti and harita_cikti.get("last_clicked"):
        tik_lat = harita_cikti["last_clicked"]["lat"]
        tik_lon = harita_cikti["last_clicked"]["lng"]
        yeni_daire = cember_poligon_olustur(tik_lat, tik_lon, yaricap_metre=50)
        if st.session_state["parsel_poligon"] != yeni_daire:
            st.session_state["parsel_poligon"] = yeni_daire
            st.session_state["secim_tipi"] = "Otomatik 100 Metre Çap Seçimi (50m Yarıçap)"
            st.rerun()

# MOD 2: Kullanıcı Poligon Çizimi
else:
    if harita_cikti and harita_cikti.get("last_active_drawing"):
        cizim = harita_cikti["last_active_drawing"]["geometry"]
        yeni_poligon = shape(cizim)
        if st.session_state["parsel_poligon"] != yeni_poligon:
            st.session_state["parsel_poligon"] = yeni_poligon
            st.session_state["secim_tipi"] = "Kullanıcı Çizimi (Özel Parsel Poligonu)"
            st.rerun()

# Seçim Sonucu Özeti
if st.session_state["parsel_poligon"] is not None:
    alan_m2 = alan_hesapla_m2(st.session_state["parsel_poligon"])
    alan_donum = round(alan_m2 / 1000.0, 2)
    tip_yazisi = st.session_state["secim_tipi"]

    st.success(f"✅ Parsel Başarıyla Seçildi! — **{tip_yazisi}**")
    c1, c2, c3 = st.columns(3)
    c1.metric("Seçim Yöntemi", "Poligon" if "Çizimi" in tip_yazisi else "100m Çap Daire")
    c2.metric("Parsel Alanı (m²)", f"{alan_m2} m²")
    c3.metric("Parsel Alanı (Dönüm)", f"{alan_donum} Dönüm")

    if st.button("🗑️ Seçimi Temizle"):
        st.session_state["parsel_poligon"] = None
        st.session_state["secim_tipi"] = None
        st.rerun()
