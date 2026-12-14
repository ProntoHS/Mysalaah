"""The words of the Wu'du Knowledge topic (2.95): eight pages, one a film.

Replaces the seven-step screens of Harry's own drawings with the eight films he supplied on 14 December
2026 (wudu-steps-gifs.zip): wiping the head and wiping the ears are two pages now, where there was one.
The explanations are the app's existing ones (written from myislam.org/how-to-do-wudu/ and the Wikipedia
article on Wudu, which agree on the order, the boundaries of each washing and the number of times), the
old head text split in two. The page names are the old pack names, with the head and the ears new.
Arabic is kept for every page, as the old steps had it, here in the topic file and not in the Arabic
pack. All of it is unreviewed; the Arabic page names and the new head and ears pages are mine.
"""
LANGS = ("en", "fr", "es", "pt", "ru", "ur", "hi", "bn", "zh", "ar")
ORDER = ['hands', 'mouth', 'nose', 'face', 'arms', 'head', 'ears', 'feet']
HEADS = {'arms': {'ar': 'غسل الذراعين',
          'bn': 'বাহু ধোয়া',
          'en': 'Wash Arms',
          'es': 'Lavar los brazos',
          'fr': 'Laver les bras',
          'hi': 'बाज़ू धोएँ',
          'pt': 'Lavar os braços',
          'ru': 'Вымыть руки до локтей',
          'ur': 'بازو دھوئیں',
          'zh': '洗手臂'},
 'ears': {'ar': 'مسح الأذنين',
          'bn': 'কান মাসেহ করা',
          'en': 'Wipe Ears',
          'es': 'Pasar las manos por las orejas',
          'fr': 'Essuyer les oreilles',
          'hi': 'कानों का मसह करें',
          'pt': 'Limpar as orelhas',
          'ru': 'Протереть уши',
          'ur': 'کانوں کا مسح کریں',
          'zh': '抹耳朵'},
 'face': {'ar': 'غسل الوجه',
          'bn': 'মুখ ধোয়া',
          'en': 'Wash Face',
          'es': 'Lavar la cara',
          'fr': 'Laver le visage',
          'hi': 'चेहरा धोएँ',
          'pt': 'Lavar o rosto',
          'ru': 'Умыть лицо',
          'ur': 'چہرہ دھوئیں',
          'zh': '洗脸'},
 'feet': {'ar': 'غسل القدمين',
          'bn': 'পা ধোয়া',
          'en': 'Wash Feet',
          'es': 'Lavar los pies',
          'fr': 'Laver les pieds',
          'hi': 'पैर धोएँ',
          'pt': 'Lavar os pés',
          'ru': 'Вымыть стопы',
          'ur': 'پاؤں دھوئیں',
          'zh': '洗脚'},
 'hands': {'ar': 'غسل اليدين',
           'bn': 'হাত ধোয়া',
           'en': 'Wash Hands',
           'es': 'Lavar las manos',
           'fr': 'Laver les mains',
           'hi': 'हाथ धोएँ',
           'pt': 'Lavar as mãos',
           'ru': 'Вымыть руки',
           'ur': 'ہاتھ دھوئیں',
           'zh': '洗手'},
 'head': {'ar': 'مسح الرأس',
          'bn': 'মাথা মাসেহ করা',
          'en': 'Wipe Head',
          'es': 'Pasar las manos por la cabeza',
          'fr': 'Essuyer la tête',
          'hi': 'सिर का मसह करें',
          'pt': 'Passar as mãos na cabeça',
          'ru': 'Протереть голову',
          'ur': 'سر کا مسح کریں',
          'zh': '抹头'},
 'mouth': {'ar': 'المضمضة',
           'bn': 'কুলি করা',
           'en': 'Rinse Mouth',
           'es': 'Enjuagar la boca',
           'fr': 'Rincer la bouche',
           'hi': 'कुल्ली करें',
           'pt': 'Enxaguar a boca',
           'ru': 'Прополоскать рот',
           'ur': 'کلی کریں',
           'zh': '漱口'},
 'nose': {'ar': 'الاستنشاق',
          'bn': 'নাক পরিষ্কার করা',
          'en': 'Rinse Nose',
          'es': 'Enjuagar la nariz',
          'fr': 'Rincer le nez',
          'hi': 'नाक साफ़ करें',
          'pt': 'Lavar o nariz',
          'ru': 'Промыть нос',
          'ur': 'ناک صاف کریں',
          'zh': '洗鼻'}}
BODIES = {'arms': {'ar': 'اغسل ذراعك اليمنى من أطراف الأصابع إلى المرفق مع المرفق، ثلاث مرات، ثم اليسرى كذلك. واحرص '
                'أن يصل الماء إلى الذراع كلها.',
          'bn': 'ডান হাত আঙুলের ডগা থেকে কনুই পর্যন্ত তিনবার ধুয়ে নিন, এরপর বাঁ হাত একইভাবে। পানি যেন '
                'চারপাশে পৌঁছায় তা নিশ্চিত করুন।',
          'en': 'Wash your right arm from the fingertips up to and including the elbow, three times, then '
                'the left arm the same way. Make sure the water reaches all the way round.',
          'es': 'Lávate el brazo derecho desde las puntas de los dedos hasta el codo incluido, tres veces, y '
                'luego el brazo izquierdo igual. Asegúrate de que el agua llegue a todo el contorno.',
          'fr': "Lavez le bras droit du bout des doigts jusqu'au coude inclus, trois fois, puis le bras "
                "gauche de la même façon. Veillez à ce que l'eau fasse tout le tour du bras.",
          'hi': 'दायाँ हाथ उँगलियों के सिरों से कोहनी समेत तीन बार धोएँ, फिर बायाँ हाथ उसी तरह। ध्यान रखें '
                'कि पानी चारों ओर पहुँचे।',
          'pt': 'Lave o braço direito, das pontas dos dedos até ao cotovelo inclusive, três vezes, e depois '
                'o esquerdo da mesma forma. Garanta que a água dá a volta toda.',
          'ru': 'Вымойте правую руку от кончиков пальцев до локтя включительно три раза, затем так же левую. '
                'Следите, чтобы вода обошла руку со всех сторон.',
          'ur': 'دایاں بازو انگلیوں کے سروں سے کہنی سمیت تین بار دھوئیں، پھر بایاں بازو اسی طرح۔ خیال رکھیں '
                'کہ پانی بازو کے چاروں طرف پہنچے۔',
          'zh': '洗右臂，从指尖到肘部（包括肘部），洗三次，然后以同样方式洗左臂。确保水绕手臂一周都洗到。'},
 'ears': {'ar': 'امسح أذنيك بالبلل نفسه، باطنهما بالسبابتين وظاهرهما بالإبهامين. الأذنان تُمسحان مرة واحدة '
                'ولا تُغسلان ثلاث مرات.',
          'bn': 'সেই ভেজা হাতেই কান মাসেহ করুন — ভিতরে শাহাদাত আঙুল দিয়ে আর পিছনে বুড়ো আঙুল দিয়ে। কান '
                'একবার মাসেহ করা হয়, তিনবার ধোয়া হয় না।',
          'en': 'Wipe your ears with the same wetness, the inside with your index fingers and behind them '
                'with your thumbs. The ears are wiped once, not washed three times.',
          'es': 'Pásate la misma humedad por las orejas, por dentro con los índices y por detrás con los '
                'pulgares. Las orejas se pasan una vez; no se lavan tres veces.',
          'fr': "Essuyez les oreilles avec la même humidité, l'intérieur avec les index et l'arrière avec "
                "les pouces. Les oreilles s'essuient une fois ; elles ne se lavent pas trois fois.",
          'hi': 'उसी गीलेपन से कानों का मसह करें, अंदर तर्जनी से और पीछे अंगूठों से। कानों का मसह एक बार '
                'होता है, उन्हें तीन बार धोया नहीं जाता।',
          'pt': 'Limpe as orelhas com a mesma humidade, por dentro com os dedos indicadores e por detrás com '
                'os polegares. As orelhas passam-se uma vez, não se lavam três.',
          'ru': 'Той же влагой протрите уши — внутри указательными пальцами, а за ушами большими. Уши '
                'протирают один раз, а не моют трижды.',
          'ur': 'اسی تری سے کانوں کا مسح کریں، اندر شہادت کی انگلیوں سے اور پیچھے انگوٹھوں سے۔ کانوں کا مسح '
                'ایک بار ہوتا ہے، انہیں تین بار دھویا نہیں جاتا۔',
          'zh': '用同样的湿气抹耳朵，用食指抹内侧，用拇指抹背面。耳朵只抹一次，不洗三次。'},
 'face': {'ar': 'اغسل وجهك كله ثلاث مرات، من منبت الشعر إلى الذقن، ومن الأذن إلى الأذن. وإن كانت لك لحية '
                'فخلّلها بأصابعك المبللة.',
          'bn': 'পুরো মুখমণ্ডল তিনবার ধুয়ে নিন — চুলের গোড়া থেকে থুতনি পর্যন্ত এবং এক কান থেকে অন্য কান '
                'পর্যন্ত। দাড়ি থাকলে ভেজা আঙুল দিয়ে খিলাল করুন।',
          'en': 'Wash your whole face three times, from where your hair begins down to your chin, and from '
                'one ear to the other. If you have a beard, run your wet fingers through it.',
          'es': 'Lávate toda la cara tres veces, desde donde empieza el pelo hasta la barbilla, y de una '
                'oreja a la otra. Si tienes barba, pásate los dedos mojados por ella.',
          'fr': "Lavez tout le visage trois fois, de la naissance des cheveux jusqu'au menton, et d'une "
                "oreille à l'autre. Si vous portez une barbe, passez-y vos doigts mouillés.",
          'hi': 'पूरा चेहरा तीन बार धोएँ, बालों की जड़ से ठोड़ी तक, और एक कान से दूसरे कान तक। अगर दाढ़ी हो '
                'तो गीली उँगलियाँ उसमें फेरें।',
          'pt': 'Lave o rosto todo três vezes, desde o nascimento do cabelo até ao queixo e de uma orelha à '
                'outra. Se tiver barba, passe os dedos molhados por ela.',
          'ru': 'Вымойте всё лицо три раза — от начала волос до подбородка и от уха до уха. Если у вас '
                'борода, проведите по ней мокрыми пальцами.',
          'ur': 'پورا چہرہ تین بار دھوئیں، بالوں کی جڑ سے ٹھوڑی تک، اور ایک کان سے دوسرے کان تک۔ اگر داڑھی '
                'ہو تو گیلی انگلیوں سے اس کا خلال کریں۔',
          'zh': '将整张脸洗三次，从发际到下巴，从一只耳朵到另一只耳朵。如果留有胡须，用湿手指穿过胡须。'},
 'feet': {'ar': 'اغسل قدمك اليمنى من الأصابع إلى الكعب مع الكعب، ثلاث مرات، ثم اليسرى كذلك. وخلّل بين أصابع '
                'قدميك بخنصرك.',
          'bn': 'ডান পা আঙুল থেকে গোড়ালি পর্যন্ত তিনবার ধুয়ে নিন, এরপর বাঁ পা একইভাবে। পায়ের আঙুলের ফাঁকে '
                'কনিষ্ঠ আঙুল চালিয়ে খিলাল করুন।',
          'en': 'Wash your right foot from the toes up to and including the ankle, three times, and then the '
                'left foot the same way. Run your little finger between the toes.',
          'es': 'Lávate el pie derecho desde los dedos hasta el tobillo incluido, tres veces, y luego el pie '
                'izquierdo igual. Pasa el dedo meñique entre los dedos del pie.',
          'fr': "Lavez le pied droit des orteils jusqu'à la cheville incluse, trois fois, puis le pied "
                'gauche de la même façon. Passez votre petit doigt entre les orteils.',
          'hi': 'दायाँ पैर उँगलियों से टखने समेत तीन बार धोएँ, फिर बायाँ पैर उसी तरह। छोटी उँगली से पैर की '
                'उँगलियों के बीच साफ़ करें।',
          'pt': 'Lave o pé direito, dos dedos até ao tornozelo inclusive, três vezes, e depois o esquerdo da '
                'mesma forma. Passe o dedo mindinho entre os dedos dos pés.',
          'ru': 'Вымойте правую ступню от пальцев до щиколотки включительно три раза, затем так же левую. '
                'Проведите мизинцем между пальцами ног.',
          'ur': 'دایاں پاؤں انگلیوں سے ٹخنے سمیت تین بار دھوئیں، پھر بایاں پاؤں اسی طرح۔ چھوٹی انگلی سے پاؤں '
                'کی انگلیوں کا خلال کریں۔',
          'zh': '洗右脚，从脚趾到脚踝（包括脚踝），洗三次，然后以同样方式洗左脚。用小指清洁脚趾之间。'},
 'hands': {'ar': 'انوِ بقلبك وقل بسم الله. اغسل يديك إلى الرسغين ثلاث مرات، مبتدئًا باليمنى. خلّل بين أصابعك '
                 'حتى لا يبقى موضع من الجلد دون ماء.',
           'bn': 'অন্তরে নিয়ত করুন এবং বিসমিল্লাহ বলুন। ডান হাত দিয়ে শুরু করে দুই হাত কবজি পর্যন্ত তিনবার '
                 'ধুয়ে নিন। আঙুলের ফাঁকে পানি পৌঁছান যেন কোনো জায়গা শুকনো না থাকে।',
           'en': 'Make the intention in your heart and say Bismillah. Wash both hands up to the wrists, '
                 'three times, starting with the right. Work the water between your fingers so none of the '
                 'skin is missed.',
           'es': 'Haz la intención en tu corazón y di Bismillah. Lávate las dos manos hasta las muñecas, '
                 'tres veces, empezando por la derecha. Pasa el agua entre los dedos para que no quede piel '
                 'sin mojar.',
           'fr': "Formez l'intention dans votre cœur et dites Bismillah. Lavez les deux mains jusqu'aux "
                 "poignets, trois fois, en commençant par la droite. Faites passer l'eau entre vos doigts "
                 'pour ne laisser aucune partie de la peau au sec.',
           'hi': 'दिल में नीयत करें और बिस्मिल्लाह कहें। दोनों हाथ कलाइयों तक तीन बार धोएँ, दाएँ हाथ से शुरू '
                 'करें। उँगलियों के बीच पानी पहुँचाएँ ताकि खाल का कोई हिस्सा सूखा न रहे।',
           'pt': 'Faça a intenção no coração e diga Bismillah. Lave as duas mãos até aos pulsos, três vezes, '
                 'começando pela direita. Passe a água entre os dedos para que não fique pele por molhar.',
           'ru': 'Сделайте намерение в сердце и скажите «Бисмиллях». Вымойте обе кисти до запястий три раза, '
                 'начиная с правой. Проведите водой между пальцами, чтобы не осталось сухого места.',
           'ur': 'دل میں نیت کریں اور بسم اللہ کہیں۔ دونوں ہاتھ کلائیوں تک تین بار دھوئیں، دائیں ہاتھ سے '
                 'شروع کریں۔ انگلیوں کے درمیان پانی پہنچائیں تاکہ کھال کا کوئی حصہ خشک نہ رہے۔',
           'zh': '心中举意，念「奉真主之名」（Bismillah）。双手洗到手腕，洗三次，从右手开始。让水流过指缝，不要漏掉任何一处皮肤。'},
 'head': {'ar': 'امسح رأسك بيدين مبللتين مرة واحدة: من الأمام إلى الخلف ثم إلى الأمام. الرأس يُمسح مرة واحدة '
                'ولا يُغسل ثلاث مرات.',
          'bn': 'ভেজা হাতে একবার মাথা মাসেহ করুন: সামনে থেকে পিছনে, আবার সামনে। মাথা একবার মাসেহ করা হয়, '
                'তিনবার ধোয়া হয় না।',
          'en': 'With wet hands, wipe over your head once: from the front to the back and then forward '
                'again. The head is wiped once, not washed three times.',
          'es': 'Con las manos mojadas, pásalas por la cabeza una sola vez: de delante hacia atrás y otra '
                'vez hacia delante. La cabeza se pasa una vez; no se lava tres veces.',
          'fr': "Avec les mains mouillées, essuyez la tête une seule fois : de l'avant vers l'arrière, puis "
                "de nouveau vers l'avant. La tête s'essuie une fois ; elle ne se lave pas trois fois.",
          'hi': 'गीले हाथों से सिर का एक बार मसह करें: आगे से पीछे और फिर पीछे से आगे। सिर का मसह एक बार '
                'होता है, उसे तीन बार धोया नहीं जाता।',
          'pt': 'Com as mãos molhadas, passe pela cabeça uma vez: da frente para trás e de volta à frente. A '
                'cabeça passa-se uma vez, não se lava três.',
          'ru': 'Мокрыми руками проведите по голове один раз: ото лба к затылку и обратно вперёд. Голову '
                'протирают один раз, а не моют трижды.',
          'ur': 'گیلے ہاتھوں سے سر کا ایک بار مسح کریں: آگے سے پیچھے اور پھر پیچھے سے آگے۔ سر کا مسح ایک بار '
                'ہوتا ہے، اسے تین بار دھویا نہیں جاتا۔',
          'zh': '用湿手抹头一次：从前往后，再从后往前。头只抹一次，不洗三次。'},
 'mouth': {'ar': 'خذ الماء بيدك اليمنى إلى فمك ومضمض جيدًا ثم أخرجه. ثلاث مرات.',
           'bn': 'ডান হাত দিয়ে মুখে পানি নিন, ভালোভাবে কুলি করে ফেলে দিন। তিনবার।',
           'en': 'Take water into your mouth with your right hand and rinse it round thoroughly, then spit '
                 'it out. Three times.',
           'es': 'Toma agua en la boca con la mano derecha y enjuágate bien, luego escúpela. Tres veces.',
           'fr': "Prenez de l'eau dans la bouche avec la main droite et rincez bien, puis recrachez. Trois "
                 'fois.',
           'hi': 'दाएँ हाथ से मुँह में पानी लें और अच्छी तरह कुल्ला करें, फिर थूक दें। तीन बार।',
           'pt': 'Leve água à boca com a mão direita, bocheche bem e cuspa. Três vezes.',
           'ru': 'Наберите воду в рот правой рукой, тщательно прополощите и выплюньте. Три раза.',
           'ur': 'دائیں ہاتھ سے منہ میں پانی لیں اور اچھی طرح کلی کریں، پھر تھوک دیں۔ تین بار۔',
           'zh': '用右手取水入口，仔细漱口，然后吐出。三次。'},
 'nose': {'ar': 'استنشق قليلًا من الماء بيدك اليمنى وانثره بيدك اليسرى. ثلاث مرات. خذ قليلًا من الماء حتى لا '
                'تشرق.',
          'bn': 'ডান হাত দিয়ে নাকে অল্প পানি টেনে নিন এবং বাঁ হাত দিয়ে ঝেড়ে ফেলুন। তিনবার। অল্প করে নিন, '
                'যেন দম আটকে না যায়।',
          'en': 'Sniff a little water up into your nose with your right hand and blow it out with your left. '
                'Three times. Take only a little, so you do not choke.',
          'es': 'Aspira un poco de agua por la nariz con la mano derecha y sóplala con la izquierda. Tres '
                'veces. Toma solo un poco, para no atragantarte.',
          'fr': "Aspirez un peu d'eau dans le nez avec la main droite et soufflez-la avec la gauche. Trois "
                "fois. Ne prenez qu'un peu d'eau, pour ne pas vous étouffer.",
          'hi': 'दाएँ हाथ से नाक में थोड़ा पानी चढ़ाएँ और बाएँ हाथ से साफ़ करें। तीन बार। थोड़ा ही पानी लें, '
                'ताकि दम न घुटे।',
          'pt': 'Aspire um pouco de água pelo nariz com a mão direita e assoe com a esquerda. Três vezes. '
                'Leve só um pouco, para não se engasgar.',
          'ru': 'Втяните немного воды в нос правой рукой и высморкайтесь левой. Три раза. Берите совсем '
                'немного, чтобы не поперхнуться.',
          'ur': 'دائیں ہاتھ سے ناک میں تھوڑا پانی چڑھائیں اور بائیں ہاتھ سے صاف کریں۔ تین بار۔ تھوڑا ہی پانی '
                'لیں تاکہ دم نہ گھٹے۔',
          'zh': '用右手将少量水吸入鼻中，再用左手擤出。三次。只取少量水，以免呛到。'}}
