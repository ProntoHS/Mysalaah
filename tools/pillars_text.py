"""The sentence added to each pillar's old one for its own page (2.96). Mine: not reviewed.

The old sentence for each pillar (the board's column text) is kept as it was shipped; this is
what follows it. Shahada's also has its Arabic and how it is said, on the page's own fields.
"""
LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh")

EXTRA = {
    "shahada": {
        "en": "It means: there is no god but Allah, and Muhammad is the messenger of Allah.",
        "fr": "Cela signifie : il n'y a de dieu qu'Allah, et Muhammad est le messager d'Allah.",
        "es": "Significa: no hay más dios que Allah, y Muhammad es el mensajero de Allah.",
        "pt": "Significa: não há deus senão Allah, e Muhammad é o mensageiro de Allah.",
        "ru": "Это значит: нет бога, кроме Аллаха, и Мухаммад — посланник Аллаха.",
        "ur": "اس کا مطلب ہے: اللہ کے سوا کوئی معبود نہیں، اور محمد (صلی اللہ علیہ وسلم) اللہ کے رسول ہیں۔",
        "hi": "इसका मतलब है: अल्लाह के सिवा कोई माबूद नहीं, और मुहम्मद (सल्लल्लाहु अलैहि व सल्लम) अल्लाह के रसूल हैं।",
        "bn": "এর অর্থ: আল্লাহ ছাড়া কোনো ইলাহ নেই, আর মুহাম্মদ (সাল্লাল্লাহু আলাইহি ওয়া সাল্লাম) আল্লাহর রাসূল।",
        "zh": "意思是：除真主外没有应受崇拜的，穆罕默德是真主的使者。",
    },
    "salah": {
        "en": "The five prayers are Fajr, Dhuhr, Asr, Maghrib and Isha.",
        "fr": "Les cinq prières sont Fajr, Dhuhr, Asr, Maghrib et Isha.",
        "es": "Las cinco oraciones son Fayr, Dhuhr, Asr, Maghrib e Isha.",
        "pt": "As cinco orações são Fajr, Dhuhr, Asr, Maghrib e Isha.",
        "ru": "Пять молитв: Фаджр, Зухр, Аср, Магриб и Иша.",
        "ur": "پانچ نمازیں یہ ہیں: فجر، ظہر، عصر، مغرب اور عشاء۔",
        "hi": "पाँच नमाज़ें ये हैं: फ़ज्र, ज़ुहर, अस्र, मग़रिब और इशा।",
        "bn": "পাঁচ ওয়াক্ত সালাত হলো ফজর, যোহর, আসর, মাগরিব ও ইশা।",
        "zh": "五次礼拜是：晨礼、晌礼、晡礼、昏礼和宵礼。",
    },
    "zakat": {
        "en": "A Muslim who has enough savings gives 2.5% of them each year.",
        "fr": "Un musulman qui a assez d'économies en donne 2,5 % chaque année.",
        "es": "Un musulmán que tiene suficientes ahorros da el 2,5 % cada año.",
        "pt": "Um muçulmano que tem economias suficientes dá 2,5% delas a cada ano.",
        "ru": "Мусульманин, у которого достаточно сбережений, отдаёт 2,5 % от них каждый год.",
        "ur": "جس مسلمان کے پاس کافی بچت ہو وہ ہر سال اس کا ڈھائی فیصد دیتا ہے۔",
        "hi": "जिस मुसलमान के पास काफ़ी बचत हो, वह हर साल उसका ढाई प्रतिशत देता है।",
        "bn": "যে মুসলিমের যথেষ্ট সঞ্চয় আছে, সে প্রতি বছর তার ২.৫% দেয়।",
        "zh": "存款足够的穆斯林，每年拿出其中的百分之二点五。",
    },
    "sawm": {
        "en": "From dawn until sunset there is no food or drink, and Muslims try to be extra patient and kind.",
        "fr": "De l'aube au coucher du soleil, on ne mange ni ne boit, et les musulmans s'efforcent d'être plus patients et bienveillants.",
        "es": "Desde el amanecer hasta la puesta del sol no se come ni se bebe, y los musulmanes procuran ser más pacientes y amables.",
        "pt": "Do amanhecer ao pôr do sol não se come nem se bebe, e os muçulmanos procuram ser mais pacientes e gentis.",
        "ru": "От рассвета до заката не едят и не пьют, а мусульмане стараются быть особенно терпеливыми и добрыми.",
        "ur": "فجر سے غروبِ آفتاب تک کھانا پینا نہیں ہوتا، اور مسلمان خاص طور پر صبر اور نرمی اختیار کرتے ہیں۔",
        "hi": "फ़ज्र से सूरज डूबने तक खाना-पीना नहीं होता, और मुसलमान ख़ास तौर पर सब्र और नरमी रखते हैं।",
        "bn": "ভোর থেকে সূর্যাস্ত পর্যন্ত কিছু খাওয়া বা পান করা হয় না, আর মুসলিমরা বিশেষভাবে ধৈর্যশীল ও দয়ালু হওয়ার চেষ্টা করে।",
        "zh": "从黎明到日落不吃不喝，穆斯林还努力更加耐心、更加友善。",
    },
    "hajj": {
        "en": "Pilgrims come from all over the world and go round the Kaaba together.",
        "fr": "Les pèlerins viennent du monde entier et tournent ensemble autour de la Kaaba.",
        "es": "Los peregrinos llegan de todo el mundo y dan vueltas juntos alrededor de la Kaaba.",
        "pt": "Os peregrinos vêm do mundo inteiro e dão voltas juntos ao redor da Kaaba.",
        "ru": "Паломники приезжают со всего мира и вместе обходят Каабу.",
        "ur": "حاجی دنیا بھر سے آتے ہیں اور سب مل کر کعبہ کا طواف کرتے ہیں۔",
        "hi": "हाजी दुनिया भर से आते हैं और सब मिलकर काबा का तवाफ़ करते हैं।",
        "bn": "হাজীরা সারা বিশ্ব থেকে আসেন এবং সবাই মিলে কাবা তাওয়াফ করেন।",
        "zh": "朝觐者来自世界各地，一起环绕天房。",
    },
}
