"""Synthetic dataset definitions. All names and values are invented.

DEVELOPMENT is used while tuning. FINAL covers other subjects and column names and is only scored
for the published result.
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

FINAL = (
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
