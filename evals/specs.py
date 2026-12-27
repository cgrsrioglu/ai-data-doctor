"""Synthetic dataset definitions. All names and values are invented.

DEVELOPMENT is used while tuning. FINAL covers other subjects and column names and is only scored
for the published result. FIRST_FINAL was the final set until the agent failed on it. The agent was
improved after that, so it is no longer unseen and serves as a regression test.

SECOND_FINAL replaced it and also became a regression test after a failed run. It added traps: rare but
correct values that are close in meaning to a frequent one (Pony, Karton, Weekly, Premium economy).
FINAL is the third set. It has the same structure and traps of the same kind (Tandem, Kamyonet, Mocktail, Heykelcik).
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Col:
    name: str
    kind: str  # key, date, money, count, category, text, optional, closing
    values: tuple[str, ...] = ()
    weights: tuple[int, ...] = ()
    prefix: str = ""
    low: float = 0
    high: float = 0
    depends: str = ""  # closing: the status column
    open_values: tuple[str, ...] = ()  # closing: statuses for which an empty cell is correct
    # Category spellings that mean the same but need knowledge, not spelling rules: {variant: canonical}
    synonyms: dict[str, str] = field(default_factory=dict)
    spelling: bool = True  # may receive case, accent and punctuation variants


@dataclass(frozen=True)
class Spec:
    name: str
    language: str
    format: str  # csv or xlsx
    rows: int
    seed: int
    columns: tuple[Col, ...]
    date_format: str = "%Y-%m-%d"
    decimal: str = "."
    delimiter: str = ","
    encoding: str = "utf-8"
    damaged: bool = True


_TR_CITIES = ("İstanbul", "Ankara", "İzmir", "Bursa", "Karabük", "Karaman", "Eskişehir")

DEVELOPMENT = (
    Spec(
        "dev_orders_tr", "tr", "csv", 180, 11,
        (
            Col("sipariş_no", "key", prefix="SP-"),
            Col("şehir", "category", _TR_CITIES, (9, 7, 6, 4, 3, 3, 3),
                synonyms={"İST": "İstanbul", "ANK": "Ankara", "Eskişehr": "Eskişehir"}),
            Col("tutar", "money", low=40, high=4800),
            Col("adet", "count", low=1, high=40),
            Col("sipariş_tarihi", "date"),
            Col("durum", "category", ("Teslim edildi", "Hazırlanıyor", "İptal"), (7, 2, 1),
                synonyms={"Teslim Olundu": "Teslim edildi"}),
            Col("teslim_tarihi", "closing", depends="durum", open_values=("Hazırlanıyor", "İptal")),
            Col("not", "optional", ("Kapıya bırakın", "Hediye paketi", "Öğleden sonra")),
        ),
        "%d.%m.%Y", ",", ";", "cp1254",
    ),
    Spec(
        "dev_tickets_en", "en", "csv", 180, 12,
        (
            Col("ticket_id", "key", prefix="T"),
            Col("country", "category", ("Germany", "France", "Spain", "Austria", "Australia"), (6, 5, 4, 3, 3),
                synonyms={"DE": "Germany", "Deutschland": "Germany", "Frnace": "France"}),
            Col("escalation", "category", ("None", "Team lead", "Manager"), (6, 3, 2), spelling=False),
            Col("opened_on", "date"),
            Col("status", "category", ("Closed", "Open"), (8, 2), spelling=False),
            Col("closed_on", "closing", depends="status", open_values=("Open",)),
            Col("cost", "money", low=5, high=900),
            Col("subject", "text", ("Café login", "Résumé upload", "Invoice copy", "Password reset", "Naïve filter")),
        ),
    ),
    Spec(
        "dev_products_en", "en", "xlsx", 150, 13,
        (
            Col("SKU", "key", prefix="A-"),
            Col("category", "category", ("Kitchen", "Garden", "Office", "Décor"), (5, 4, 4, 2),
                synonyms={"Kitchn": "Kitchen", "Gardening": "Garden"}),
            Col("size", "category", ("S", "M", "L", "XL"), (3, 5, 4, 2), spelling=False),
            Col("price", "money", low=3, high=450),
            Col("stock", "count", low=0, high=300),
            Col("added on", "date"),
        ),
    ),
    Spec(
        "dev_clean_tr", "tr", "csv", 150, 14,
        (
            Col("kayıt_no", "key", prefix="K"),
            Col("ilçe", "category", ("Çankaya", "Kadıköy", "Konak", "Osmangazi"), (4, 4, 3, 3)),
            Col("alerji", "category", ("Yok", "Polen", "Toz"), (7, 2, 2), spelling=False),
            Col("ücret", "money", low=100, high=2500),
            Col("başvuru", "date"),
            Col("açıklama", "optional", ("Tekrar aranacak", "Evrak eksik")),
        ),
        "%d.%m.%Y", ",", ";", "utf-8-sig", damaged=False,
    ),
)  # fmt: skip

_LOANS = (
    Col("ödünç_no", "key", prefix="OD"),
    Col("tür", "category", ("Roman", "Tarih", "Çocuk", "Şiir", "Bilim"), (7, 4, 4, 3, 3),
        synonyms={"Novel": "Roman", "Çocuk Kitabı": "Çocuk", "Tarihh": "Tarih"}),
    Col("şube", "category", ("Beşiktaş", "Üsküdar", "Şişli", "Beykoz"), (5, 5, 4, 3),
        synonyms={"BJK Şubesi": "Beşiktaş", "Üsküdr": "Üsküdar"}),
    Col("alış_tarihi", "date"),
    Col("iade_durumu", "category", ("İade edildi", "Üyede"), (8, 2), spelling=False),
    Col("iade_tarihi", "closing", depends="iade_durumu", open_values=("Üyede",)),
    Col("depozito", "money", low=20, high=1900),
    Col("gecikme_nedeni", "optional", ("Tatil", "Hastalık", "Unutuldu")),
)  # fmt: skip
_EVENTS = (
    Col("registration id", "key", prefix="REG-"),
    Col("ticket type", "category", ("Standard", "Student", "VIP", "Press"), (7, 4, 2, 2),
        synonyms={"Std": "Standard", "Studnet": "Student"}),
    Col("home country", "category", ("United Kingdom", "Netherlands", "Ireland", "Iceland", "Türkiye"), (6, 4, 3, 3, 4),
        synonyms={"UK": "United Kingdom", "Holland": "Netherlands", "Turkey": "Türkiye"}),
    Col("dietary need", "category", ("None", "Vegetarian", "Vegan", "Gluten free"), (8, 3, 2, 2), spelling=False),
    Col("registered", "date"),
    Col("fee", "money", low=30, high=1400),
    Col("guests", "count", low=0, high=6),
    Col("session", "text", ("Café networking", "Opening talk", "Piñata workshop", "Data clinic", "Closing panel")),
)  # fmt: skip

FIRST_FINAL = (
    Spec("loans_tr", "tr", "csv", 220, 101, _LOANS, "%d.%m.%Y", ",", ";", "utf-8"),
    Spec("events_en", "en", "csv", 220, 102, _EVENTS, "%Y-%m-%d"),
    Spec(
        "meters_tr", "tr", "xlsx", 200, 103,
        (
            Col("Sayaç No", "key", prefix="SY"),
            Col("Bölge", "category", ("Marmara", "Ege", "Akdeniz", "İç Anadolu", "Karadeniz"), (6, 5, 4, 4, 3),
                synonyms={"Marmra": "Marmara", "Aegean": "Ege"}),
            Col("Tarife", "category", ("Mesken", "Ticarethane", "Sanayi"), (7, 4, 2),
                synonyms={"Konut": "Mesken", "Tic.": "Ticarethane"}),
            Col("Okuma Tarihi", "date"),
            Col("Tüketim", "money", low=60, high=2600),
            Col("Tüketici Sayısı", "count", low=1, high=9),
        ),
    ),
    Spec(
        "repairs_en", "en", "csv", 220, 104,
        (
            Col("Job No", "key", prefix="J/"),
            Col("Vehicle", "category", ("Van", "Truck", "Bus", "Trailer"), (7, 5, 3, 3),
                synonyms={"Lorry": "Truck", "Trk": "Truck", "Coach": "Bus"}),
            Col("Workshop", "category", ("North", "South", "East", "West"), (5, 5, 4, 4)),
            Col("Received", "date"),
            Col("Stage", "category", ("Finished", "In progress", "Waiting for parts"), (8, 1, 1), spelling=False),
            Col("Finished on", "closing", depends="Stage", open_values=("In progress", "Waiting for parts")),
            Col("Labour cost", "money", low=45, high=3200),
            Col("Remark", "optional", ("Second visit", "Customer waits", "Rust")),
        ),
        "%m/%d/%Y", ".", "\t", "utf-8",
    ),
    Spec(
        "instruments_en", "en", "xlsx", 200, 105,
        (
            Col("asset code", "key", prefix="LAB"),
            Col("instrument", "category", ("Microscope", "Centrifuge", "Balance", "Pipette"), (4, 4, 4, 5),
                synonyms={"Scale": "Balance", "Microscpe": "Microscope"}),
            Col("grade", "category", ("A", "B", "C"), (5, 4, 3), spelling=False),
            Col("bought", "date"),
            Col("purchase price", "money", low=90, high=5200),
            Col("supplier", "category", ("Müller", "Nordström", "Atlas", "Orion"), (4, 4, 4, 3)),
        ),
    ),
    Spec(
        "donations_tr", "tr", "csv", 220, 106,
        (
            Col("bağış_kodu", "key", prefix="B"),
            Col("yöntem", "category", ("Havale", "Kredi kartı", "Nakit"), (5, 6, 2),
                synonyms={"KK": "Kredi kartı", "Cash": "Nakit", "Banka havalesi": "Havale"}),
            Col("proje", "category", ("Eğitim", "Sağlık", "Çevre", "Barınma"), (6, 5, 4, 3),
                synonyms={"Egitm": "Eğitim"}),
            Col("tarih", "date"),
            Col("miktar", "money", low=25, high=3900),
            Col("bağış_notu", "text", ("Aylık bağış", "Yıl sonu bağışı", "İlk bağış", "Şirket desteği", "Özel gün")),
        ),
        "%Y-%m-%d", ",", ";", "cp1254",
    ),
    Spec(
        "bookings_en", "en", "csv", 220, 107,
        (
            Col("booking_ref", "key", prefix="BK"),
            Col("room", "category", ("Single", "Double", "Twin", "Suite"), (4, 7, 4, 2),
                synonyms={"Dbl": "Double", "Sngle": "Single"}),
            Col("source", "category", ("Website", "Phone", "Agency", "Walk-in"), (7, 3, 4, 2),
                synonyms={"Web": "Website", "Telephone": "Phone"}),
            Col("arrival", "date"),
            Col("state", "category", ("Checked out", "Reserved", "Cancelled"), (8, 1, 1), spelling=False),
            Col("departure", "closing", depends="state", open_values=("Reserved", "Cancelled")),
            Col("total", "money", low=70, high=2800),
            Col("nights", "count", low=1, high=14),
        ),
        "%d/%m/%Y",
    ),
    Spec(
        "sensors_tr", "tr", "csv", 220, 108,
        (
            Col("ölçüm_id", "key", prefix="M-"),
            Col("istasyon", "category", ("Kuzey", "Güney", "Doğu", "Batı"), (5, 5, 4, 4),
                synonyms={"North": "Kuzey", "Güeny": "Güney"}),
            Col("arıza", "category", ("Yok", "Sensör", "Bağlantı"), (9, 2, 2), spelling=False),
            Col("ölçüm_günü", "date"),
            Col("basınç", "money", low=300, high=1300),
            Col("nem", "count", low=20, high=90),
            Col("bakım_notu", "optional", ("Kalibre edildi", "Pil değişti")),
        ),
        "%Y-%m-%d", ".", ",", "utf-8",
    ),
    Spec("clean_loans_tr", "tr", "csv", 200, 109, _LOANS, "%d.%m.%Y", ",", ";", "utf-8", damaged=False),
    Spec("clean_events_en", "en", "csv", 200, 110, _EVENTS, "%Y-%m-%d", damaged=False),
)  # fmt: skip

_VET = (
    Col("visit id", "key", prefix="V-"),
    Col("animal", "category", ("Dog", "Cat", "Rabbit", "Horse", "Pony"), (35, 30, 10, 10, 2),
        synonyms={"Canine": "Dog", "Bunny": "Rabbit", "Hors": "Horse"}),
    Col("clinic", "category", ("Harbour Street", "Old Mill", "Station Road"), (5, 4, 4),
        synonyms={"Harbour St.": "Harbour Street"}),
    Col("chronic illness", "category", ("None", "Diabetes", "Arthritis"), (8, 2, 2), spelling=False),
    Col("seen on", "date"),
    Col("treatment", "category", ("Completed", "Ongoing"), (8, 2), spelling=False),
    Col("discharged on", "closing", depends="treatment", open_values=("Ongoing",)),
    Col("bill", "money", low=25, high=2100),
    Col("vet comment", "optional", ("Bring sample", "Nervous", "Weigh again")),
)  # fmt: skip
_HARVEST = (
    Col("parti_no", "key", prefix="HS"),
    Col("ürün", "category", ("Domates", "Salatalık", "Biber", "Patlıcan", "Çilek"), (6, 4, 4, 3, 3),
        synonyms={"Tomato": "Domates", "Hıyar": "Salatalık", "Patlcan": "Patlıcan"}),
    Col("sera", "category", ("Kuzey Sera", "Göl Sera", "Tepe Sera"), (5, 4, 3)),
    Col("hasat_günü", "date"),
    Col("ağırlık", "money", low=15, high=1200),
    Col("kasa", "count", low=1, high=60),
    Col("hastalık", "category", ("Yok", "Külleme", "Mildiyö"), (8, 2, 2), spelling=False),
)  # fmt: skip

SECOND_FINAL = (
    Spec("vet_en", "en", "csv", 220, 201, _VET, "%d/%m/%Y"),
    Spec("harvest_tr", "tr", "csv", 220, 202, _HARVEST, "%d.%m.%Y", ",", ";", "cp1254"),
    Spec(
        "courses_en", "en", "xlsx", 200, 203,
        (
            Col("enrolment", "key", prefix="EN"),
            Col("language", "category", ("Spanish", "Japanese", "Italian", "Portuguese"), (6, 4, 4, 3),
                synonyms={"Español": "Spanish", "Italan": "Italian"}),
            Col("level", "category", ("A1", "A2", "B1", "B2"), (5, 4, 4, 2), spelling=False),
            Col("format", "category", ("Online", "Classroom"), (5, 4), synonyms={"In person": "Classroom"}),
            Col("begins", "date"),
            Col("tuition", "money", low=80, high=1900),
        ),
    ),
    Spec(
        "applications_tr", "tr", "csv", 220, 204,
        (
            Col("aday_kodu", "key", prefix="AD-"),
            Col("öğrenim", "category", ("Lisans", "Yüksek lisans", "Ön lisans", "Lise"), (7, 4, 3, 3),
                synonyms={"Bachelor": "Lisans", "Master": "Yüksek lisans"}),
            Col("departman", "category", ("Muhasebe", "İnsan Kaynakları", "Lojistik", "Üretim"), (5, 4, 4, 4),
                synonyms={"İK": "İnsan Kaynakları", "Lojistk": "Lojistik"}),
            Col("ilk_görüşme", "date"),
            Col("aşama", "category", ("Sonuçlandı", "Değerlendiriliyor"), (8, 2), spelling=False),
            Col("karar_günü", "closing", depends="aşama", open_values=("Değerlendiriliyor",)),
            Col("ücret_beklentisi", "money", low=900, high=8400),
        ),
        "%d.%m.%Y", ",", ";", "utf-8",
    ),
    Spec(
        "flights_en", "en", "csv", 220, 205,
        (
            Col("leg", "key", prefix="F"),
            Col("cabin", "category", ("Economy", "Business", "First", "Premium economy"), (45, 15, 10, 2),
                synonyms={"Eco": "Economy", "Coach class": "Economy"}),
            Col("destination", "category", ("Copenhagen", "Munich", "Zürich", "Lisbon"), (5, 5, 4, 4),
                synonyms={"München": "Munich", "CPH": "Copenhagen", "Lisbn": "Lisbon"}),
            Col("departs", "date"),
            Col("fuel", "money", low=700, high=9200),
            Col("crew", "count", low=3, high=14),
            Col("delay cause", "optional", ("Weather", "Late crew", "Air traffic")),
        ),
        "%m/%d/%Y", ".", "\t", "utf-8",
    ),
    Spec(
        "recycling_tr", "tr", "xlsx", 200, 206,
        (
            Col("Fiş No", "key", prefix="GD"),
            Col("Malzeme", "category", ("Kâğıt", "Cam", "Plastik", "Metal", "Karton"), (25, 20, 25, 15, 2),
                synonyms={"Paper": "Kâğıt", "Glass": "Cam", "Plastk": "Plastik"}),
            Col("Toplama Noktası", "category", ("Pazar Yeri", "Okul Önü", "Sahil"), (4, 4, 4)),
            Col("Toplama Tarihi", "date"),
            Col("Kilogram", "money", low=5, high=740),
            Col("Torba", "count", low=1, high=30),
        ),
    ),
    Spec(
        "gym_en", "en", "csv", 220, 207,
        (
            Col("member no", "key", prefix="GM"),
            Col("plan", "category", ("Monthly", "Annual", "Day pass", "Weekly"), (30, 25, 10, 2),
                synonyms={"Yearly": "Annual", "Montly": "Monthly"}),
            Col("joined", "date"),
            Col("membership", "category", ("Ended", "Active", "Paused"), (7, 2, 1), spelling=False),
            Col("ended on", "closing", depends="membership", open_values=("Active", "Paused")),
            Col("paid", "money", low=12, high=980),
            Col("visits", "count", low=0, high=220),
        ),
        "%Y-%m-%d", ",", ";", "utf-8-sig",
    ),
    Spec(
        "theatre_tr", "tr", "csv", 220, 208,
        (
            Col("bilet", "key", prefix="TY-"),
            Col("salon", "category", ("Büyük Salon", "Küçük Salon", "Açık Hava"), (6, 4, 3)),
            Col("bilet_türü", "category", ("Tam", "Öğrenci", "Davetli"), (7, 5, 2),
                synonyms={"Student": "Öğrenci", "Öğr.": "Öğrenci", "Davetl": "Davetli"}),
            Col("temsil_günü", "date"),
            Col("fiyat", "money", low=35, high=620),
            Col("oyun", "text", ("Gölge", "Kış Bahçesi", "Üç Kapı", "Şehir Işıkları", "Son İstasyon")),
        ),
        "%Y-%m-%d", ".", ",", "utf-8",
    ),
    Spec("clean_vet_en", "en", "csv", 200, 209, _VET, "%d/%m/%Y", damaged=False),
    Spec("clean_harvest_tr", "tr", "csv", 200, 210, _HARVEST, "%d.%m.%Y", ",", ";", "utf-8", damaged=False),
)  # fmt: skip

_BIKES = (
    Col("rental", "key", prefix="RB-"),
    Col("bike type", "category", ("City bike", "Electric bike", "Mountain bike", "Tandem"), (30, 25, 15, 2),
        synonyms={"E-bike": "Electric bike", "MTB": "Mountain bike"}),
    Col("pickup point", "category", ("Railway Square", "Lakeside", "Castle Gate"), (5, 4, 4),
        synonyms={"Railway Sq.": "Railway Square"}),
    Col("damage reported", "category", ("None", "Flat tyre", "Brakes"), (8, 2, 2), spelling=False),
    Col("picked up", "date"),
    Col("rental state", "category", ("Returned", "Out"), (8, 2), spelling=False),
    Col("brought back", "closing", depends="rental state", open_values=("Out",)),
    Col("charge", "money", low=8, high=640),
    Col("staff note", "optional", ("Lost helmet", "Group booking", "Called twice")),
)  # fmt: skip
_PARKING = (
    Col("abone_no", "key", prefix="OT"),
    Col("araç_sınıfı", "category", ("Otomobil", "Motosiklet", "Kamyon", "Kamyonet"), (35, 15, 12, 3),
        synonyms={"Car": "Otomobil", "Motorsiklet": "Motosiklet"}),
    Col("otopark", "category", ("Çarşı", "Stadyum", "Üniversite"), (5, 4, 3)),
    Col("başlangıç", "date"),
    Col("aylık_ücret", "money", low=60, high=1700),
    Col("giriş_sayısı", "count", low=1, high=62),
    Col("indirim", "category", ("Yok", "Emekli", "Engelli"), (8, 2, 2), spelling=False),
)  # fmt: skip

FINAL = (
    Spec("bikes_en", "en", "csv", 220, 301, _BIKES, "%m/%d/%Y"),
    Spec("parking_tr", "tr", "csv", 220, 302, _PARKING, "%d.%m.%Y", ",", ";", "cp1254"),
    Spec(
        "catering_en", "en", "xlsx", 200, 303,
        (
            Col("event code", "key", prefix="CT"),
            Col("menu", "category", ("Barbecue", "Buffet", "Finger food"), (5, 6, 3),
                synonyms={"BBQ": "Barbecue", "Bufet": "Buffet"}),
            Col("drink", "category", ("Cocktail", "Juice", "Water", "Mocktail"), (25, 20, 20, 2), spelling=False),
            Col("venue", "category", ("Garden Hall", "Rooftop", "Café Lumière"), (5, 4, 3)),
            Col("served on", "date"),
            Col("invoice", "money", low=150, high=6800),
        ),
    ),
    Spec(
        "museum_tr", "tr", "csv", 220, 304,
        (
            Col("envanter", "key", prefix="MZ-"),
            Col("eser_türü", "category", ("Tablo", "Heykel", "Seramik", "Heykelcik"), (30, 20, 15, 2),
                synonyms={"Painting": "Tablo", "Ceramic": "Seramik"}),
            Col("dönem", "category", ("Osmanlı", "Roma", "Bizans", "Selçuklu"), (5, 5, 4, 3),
                synonyms={"Ottoman": "Osmanlı", "Bizanz": "Bizans"}),
            Col("ödünç_verildi", "date"),
            Col("ödünç_hali", "category", ("Geri geldi", "Sergide"), (8, 2), spelling=False),
            Col("dönüş", "closing", depends="ödünç_hali", open_values=("Sergide",)),
            Col("sigorta", "money", low=700, high=9400),
        ),
        "%d.%m.%Y", ",", ";", "utf-8",
    ),
    Spec(
        "podcast_en", "en", "csv", 220, 305,
        (
            Col("episode", "key", prefix="EP"),
            Col("genre", "category", ("History", "Science", "Comedy", "True crime"), (5, 5, 4, 3),
                synonyms={"Humour": "Comedy", "Sciense": "Science"}),
            Col("platform", "category", ("Television", "Radio", "Web player"), (4, 6, 4),
                synonyms={"TV": "Television"}),
            Col("published", "date"),
            Col("ad revenue", "money", low=20, high=2900),
            Col("guests booked", "count", low=0, high=5),
            Col("editor remark", "optional", ("Cut intro", "Loud music", "Re-record")),
        ),
        "%d/%m/%Y", ".", "\t", "utf-8",
    ),
    Spec(
        "energy_tr", "tr", "xlsx", 200, 306,
        (
            Col("Rapor No", "key", prefix="EN-"),
            Col("Bina Tipi", "category", ("Apartman", "Okul", "Hastane", "Fabrika"), (5, 4, 3, 3),
                synonyms={"School": "Okul", "Hospital": "Hastane"}),
            Col("Isıtma", "category", ("Doğalgaz", "Elektrik", "Kömür"), (7, 4, 2),
                synonyms={"Natural gas": "Doğalgaz", "Elektirk": "Elektrik"}),
            Col("Denetim Tarihi", "date"),
            Col("Yıllık Gider", "money", low=400, high=8800),
            Col("Kat", "count", low=1, high=18),
        ),
    ),
    Spec(
        "parcels_en", "en", "csv", 220, 307,
        (
            Col("tracking", "key", prefix="PX"),
            Col("service", "category", ("Express", "Economy post", "Same day"), (5, 6, 2),
                synonyms={"Expres": "Express"}),
            Col("receiver country", "category", ("United States", "Switzerland", "Poland", "Norway"), (6, 4, 4, 3),
                synonyms={"USA": "United States", "Schweiz": "Switzerland", "Polnad": "Poland"}),
            Col("shipped", "date"),
            Col("progress", "category", ("Handed over", "On the way", "Held at customs"), (8, 1, 1), spelling=False),
            Col("handed over on", "closing", depends="progress", open_values=("On the way", "Held at customs")),
            Col("postage", "money", low=4, high=310),
        ),
        "%Y-%m-%d", ",", ";", "utf-8-sig",
    ),
    Spec(
        "choir_tr", "tr", "csv", 220, 308,
        (
            Col("üye_kodu", "key", prefix="KR-"),
            Col("ses_grubu", "category", ("Soprano", "Alto", "Tenor", "Bas"), (6, 5, 4, 4), spelling=False),
            Col("prova_yeri", "category", ("Kültür Merkezi", "Lise Salonu", "Belediye"), (6, 4, 3),
                synonyms={"Kültür Mrk.": "Kültür Merkezi", "Beledye": "Belediye"}),
            Col("katıldığı_gün", "date"),
            Col("aidat", "money", low=30, high=540),
            Col("parça", "text", ("Güz Şarkısı", "İlk Işık", "Çınar Altı", "Gökyüzü", "Son Vapur")),
        ),
        "%Y-%m-%d", ".", ",", "utf-8",
    ),
    Spec("clean_bikes_en", "en", "csv", 200, 309, _BIKES, "%m/%d/%Y", damaged=False),
    Spec("clean_parking_tr", "tr", "csv", 200, 310, _PARKING, "%d.%m.%Y", ",", ";", "utf-8", damaged=False),
)  # fmt: skip

SETS = {"development": DEVELOPMENT, "first_final": FIRST_FINAL, "second_final": SECOND_FINAL, "final": FINAL}
