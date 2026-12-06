import streamlit as st
import folium
from folium.plugins import Draw
from streamlit_folium import st_folium
from shapely.geometry import shape, Polygon
import math

st.set_page_config(page_title="ZeytinAI - 1. Adım: Parsel Seçimi", page_icon="🫒", layout="wide")

st.title("🫒 ZeytinAI: 1. Adım — Parsel Sınırı Seçimi")
st.markdown("Haritada ister **sol üstteki çokgen (poligon) aracıyla** tarlanızın sınırlarını çizin, ister **haritaya tek tık yaparak** seçtiğiniz noktanın **100 metre çapındaki** alanını otomatik belirleyin.")

# Kalıcı Hafıza (Session State)
if "parsel_poligon" not in st.session_state:
    st.session_state["parsel_poligon"] = None
if "secim_tipi" not in st.session_state:
    st.session_state["secim_tipi"] = None

# 100 Metre Çap (50 Metre Yarıçap) Dairesel Poligon Üretici
def cember_poligon_olustur(lat, lon, yaricap_metre=50, nokta_sayisi=64):
    koordinatlar = []
    # 1 derece enlem yaklaşık 111.320 metredir
    d_lat = yaricap_metre / 111320.0
    # 1 derece boylam enleme göre kosinüs ile değişir
    d_lon = yaricap_metre / (111320.0 * math.cos(math.radians(lat)))

    for i in range(nokta_sayisi):
        aci = 2 * math.pi * i / nokta_sayisi
        p_lat = lat + d_lat * math.sin(aci)
        p_lon = lon + d_lon * math.cos(aci)
        koordinatlar.append((p_lon, p_lat))  # Shapely (lon, lat) sırası kullanır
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

# Harita Oluşturma (Varsayılan: Edremit / Altınoluk zeytinlik bölgesi)
merkez = [39.5750, 26.8200]
if st.session_state["parsel_poligon"] is not None:
    merkez = [st.session_state["parsel_poligon"].centroid.y, st.session_state["parsel_poligon"].centroid.x]

harita = folium.Map(
    location=merkez,
    zoom_start=17,
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri Uydu Görüntüsü"
)

# Sol Üste Parsel Çizim Aracı (Sadece Poligon ve Dikdörtgen açık)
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
    edit_options={"edit": True, "remove": True}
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

# 1. Durum: Kullanıcı Kalemle Poligon Çizdiyse
if harita_cikti and harita_cikti.get("last_active_drawing"):
    cizim = harita_cikti["last_active_drawing"]["geometry"]
    yeni_poligon = shape(cizim)
    if st.session_state["parsel_poligon"] != yeni_poligon:
        st.session_state["parsel_poligon"] = yeni_poligon
        st.session_state["secim_tipi"] = "Kullanıcı Çizimi (Özel Parsel Poligonu)"
        st.rerun()

# 2. Durum: Kullanıcı Haritada Tek Noktaya Tıkladıysa (100 Metre Çap = 50m Yarıçap)
elif harita_cikti and harita_cikti.get("last_clicked"):
    tik_lat = harita_cikti["last_clicked"]["lat"]
    tik_lon = harita_cikti["last_clicked"]["lng"]
    yeni_daire = cember_poligon_olustur(tik_lat, tik_lon, yaricap_metre=50)
    if st.session_state["parsel_poligon"] != yeni_daire:
        st.session_state["parsel_poligon"] = yeni_daire
        st.session_state["secim_tipi"] = "Otomatik 100 Metre Çap Seçimi (50m Yarıçap)"
        st.rerun()

# Seçim Sonucu Özeti
if st.session_state["parsel_poligon"] is not None:
    alan_m2 = alan_hesapla_m2(st.session_state["parsel_poligon"])
    alan_donum = round(alan_m2 / 1000.0, 2)

    st.success(f"✅ Parsel Başarıyla Seçildi! — **{st.session_state['secim_tip
