# server.py
from __future__ import annotations

import io
import json
import os
import re
import threading
import traceback
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape as xml_escape

from flask import Flask, Response, jsonify, render_template, request, send_file

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        HRFlowable,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
CACHE_DIR = BASE_DIR / ".portrait_cache"
PDF_ROOT_DIR = BASE_DIR / "PDF"

CACHE_DIR.mkdir(parents=True, exist_ok=True)
PDF_ROOT_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = "AzEdebiyyatArxivi/4.0 (https://localhost; edu@archive.az)"

app = Flask(__name__, template_folder=str(TEMPLATES_DIR))
app.config["JSON_AS_ASCII"] = False

PERIODS: List[str] = [
    "Hamısı",
    "XIX əsr maarifçiliyi",
    "XX əsrin əvvəlləri",
    "Mühacirət ədəbiyyatı",
    "XX əsr nəsr və poeziyası",
]

QUOTES: List[Dict[str, str]] = [
    {
        "text": "Həqiqi tərəqqi xalqın öz dilində elm öyrənməsindən, cəhalət və xürafat zülmətindən azad olmasından başlanır.",
        "author": "Mirzə Fətəli Axundzadə",
        "source": "Maarifçilik ideyaları",
    },
    {
        "text": "Azadlıq yalnız sözlə deyil, insanın öz iradəsini, mənliyini və cəmiyyətdəki ləyaqətli yerini dərk etməsi ilə qazanılır.",
        "author": "Cəfər Cabbarlı",
        "source": "Dramaturgiya düşüncələri",
    },
    {
        "text": "Ana dilini, milli yaddaşını və mənəvi birliyini itirən cəmiyyət gələcəyinə aparan yolu tapa bilməz.",
        "author": "Cəlil Məmmədquluzadə",
        "source": "Milli özünüdərk irsi",
    },
    {
        "text": "Şərqlə Qərbin qovuşduğu torpaqda insanın ən böyük sınağı öz kimliyini qoruyaraq sevgiyə və şərəfə sadiq qalmaqdır.",
        "author": "Qurban Səid",
        "source": "Əli və Nino motivləri",
    },
    {
        "text": "Vətəndən uzaqda keçən ömürdə uşaqlıq xatirələri insanın yaddaşında sönməyən bir ocaq kimi yaşayır.",
        "author": "Ümmülbanu (Banin)",
        "source": "Mühacirət xatirələri",
    },
    {
        "text": "Ədəbiyyatın gücü ən sadə insanın qəlbindəki ləyaqəti, zəhməti və ədalət arzusunu görməkdədir.",
        "author": "Mir Cəlal Paşayev",
        "source": "Nəsr poetikası",
    },
    {
        "text": "Xalqın azadlıq eşqi və dilinə bağlılığı heç bir zülm qarşısında sönmür; hər qaranlıq gecənin aydın sabahı var.",
        "author": "Mirzə İbrahimov",
        "source": "İctimai-siyasi nəsr irsi",
    },
    {
        "text": "Doğma kəndin dağları, bulaqları və ana laylası şairin ruhunda ömür boyu səslənən ən doğma nəğmədir.",
        "author": "Məhəmmədhüseyn Şəhriyar",
        "source": "Lirik-epik irs",
    },
    {
        "text": "Tarixin dönüş anlarında insanın əsl böyüklüyü köhnəliklə yenilik arasında vicdanlı seçim edə bilməsindədir.",
        "author": "İsmayıl Şıxlı",
        "source": "Tarixi-psixoloji nəsr",
    },
]

AUTHORS_DATA: List[Dict[str, Any]] = [
    {
        "id": "mirze-feteli-axundzade",
        "pdf_folder": "Axundov",
        "name": "Mirzə Fətəli Axundzadə",
        "years": "1812–1878",
        "birthplace": "Nuxa (indiki Şəki)",
        "period": "XIX əsr maarifçiliyi",
        "role": "Dramaturq, nasir, filosof, ədəbi tənqidçi",
        "initials": "MFA",
        "quote": "Cəmiyyətin dirçəlişi ağılın üstünlüyündən, elmin yayılmasından və ədalətli qanunların bərqərar olmasından keçir.",
        "themes": [
            "Maarifçilik",
            "Realist dramaturgiya",
            "Xürafatın tənqidi",
            "Əlifba islahatı",
            "Qadın azadlığı",
        ],
        "wiki_titles": {
            "az": "Mirzə Fətəli Axundov",
            "en": "Mirza Fatali Akhundov",
            "ru": "Ахундов, Мирза Фатали",
            "tr": "Mirza Fetali Ahundov",
        },
        "biography": (
            "Mirzə Fətəli Axundzadə 1812-ci ildə Nuxa (indiki Şəki) şəhərində anadan olmuşdur. Uşaqlıq illərinin bir hissəsini Cənubi Azərbaycanda — Xamnə və Əhərdə keçirmiş, əmisi Axund Hacı Ələsgərin himayəsində mükəmməl klassik Şərq təhsili almış, ərəb və fars dillərini dərindən mənimsəmişdir. 1832-ci ildə Gəncədə məşhur şair Mirzə Şəfi Vazehdən xəttatlıq dərsi alması onun dünyagörüşündə əsaslı dönüş yaratmış, onu ruhani yolundan çəkindirərək dünyəvi elmlərə və rus dilini öyrənməyə yönəltmişdir.\n\n"
            "1834-cü ildə Tiflisə köçən Axundzadə Qafqaz canişinliyinin baş dəftərxanasında Şərq dilləri mütərcimi kimi fəaliyyətə başlamış və ömrünün sonuna qədər bu sahədə çalışmışdır. Tiflis mühiti onu Avropa və rus maarifçi ədəbiyyatı, qabaqcıl fəlsəfi cərəyanlar və teatr sənəti ilə yaxından tanış etmişdir. 1850–1855-ci illərdə qələmə aldığı altı komediya ilə o, nəinki Azərbaycanda, bütün Yaxın və Orta Şərqdə realist dramaturgiyanın əsasını qoymuşdur.\n\n"
            "Axundzadə həm də yeni dövr Azərbaycan nəsrinin, realist ədəbi tənqidin və materialist fəlsəfi fikrin banisidir. Ömrünün son iyirmi ilini ərəb əlifbasının islahatı uğrunda mübarizəyə həsr etmiş, bu məqsədlə İstanbula səfər edərək layihəsini Osmanlı elmi dairələrinə təqdim etmişdir. 1878-ci ildə Tiflisdə vəfat etmiş və şəhərin müsəlman qəbiristanlığında (indiki Botanika bağı ərazisində) dəfn olunmuşdur."
        ),
        "background": (
            "XIX əsrin ortalarında Şimali Azərbaycan Çar Rusiyasının tərkibində müstəmləkə idarəçiliyi altında idi, lakin eyni zamanda feodal-patriarxal münasibətlər, mövhumat, savadsızlıq və rüşvətxor məmur özbaşınalığı cəmiyyətin inkişafını ciddi şəkildə ləngidirdi. Axundzadə bu ikili geriliyin səbəblərini dərindən təhlil edərək belə qənaətə gəlmişdi ki, xalqı tərəqqiyə çıxarmağın yolu yalnız maariflənmə, elmi təfəkkür və qanunun aliliyindən keçir.\n\n"
            "O, yaradıcılığında Şərq despotizminə, riyakar ruhaniliyə, mülkədar-məmur zülmünə, qadın hüquqsuzluğuna və insanları istismar edən xürafata qarşı kəskin satira ilə çıxış etmişdir. Onun bütün komediyaları, povesti və fəlsəfi traktatları cəmiyyəti öz qüsurlarına güzgü tutub gülməyə, bu gülüş vasitəsilə isə mənəvi oyanışa və islahata çağırmaq məqsədi daşıyırdı."
        ),
        "works": [
            {
                "id": "aldanmis-kevakib",
                "pdf_folder": "Aldanmis_Kevakib",
                "title": "Aldanmış kəvakib (Hekayəti-Yusif şah)",
                "year": "1857",
                "genre": "Realist-tarixi povest",
                "characters": [
                    "Şah Abbas",
                    "Yusif Sərrac",
                    "Münəccimbaşı Mirzə Sədrəddin",
                    "Vəzir Mirzə Möhsün",
                    "Sərdar Zaman xan",
                    "Müstəvfi Mirzə Yəhya",
                    "Axund Səməd",
                    "Molla Ramazan",
                ],
                "summary": (
                    "Povestin hadisələri Səfəvilər dövründə, Şah Abbasın hakimiyyəti illərində baş verir. Münəccimbaşı Mirzə Sədrəddin ulduzların düzülüşünə əsasən xəbər verir ki, Novruzdan on beş gün sonra Mərrix və Əqrəb bürcünün qovuşması nəticəsində İran hökmdarını qaçılmaz ölüm təhlükəsi gözləyir. Qorxuya düşən Şah Abbas saray əyanlarını toplayır və vəziyyətdən çıxış yolu axtarır. Münəccimbaşı təklif edir ki, şah müvəqqəti olaraq taxtdan əl çəksin, yerinə günahkar və ya sadə bir adam oturdulsun ki, ulduzların bəlası onun başına gəlsin.\n\n"
                    "Saray əyanlarının seçimi zalım hakimiyyəti və riyakar ruhaniləri açıq tənqid edən sərrac (yəhər düzəldən) Yusifin üzərində dayanır. Yusif Sərrac taxta çıxarıldıqdan sonra özünü oyuncaq hökmdar kimi aparmır; əksinə, dərhal ədalətli islahatlara başlayır. O, rüşvətxor məmurları vəzifədən kənarlaşdırır, ədalətsiz vergiləri ləğv edir, məhkəmə sistemini qaydaya salır, yollar və körpülər tikdirir, elm və sənət adamlarına himayə göstərir.\n\n"
                    "Lakin Yusif şahın xalqın rifahına yönəlmiş bu siyasəti imtiyazlarını itirən saray əyanlarını və ruhaniləri qəzəbləndirir. Onlar xalqın avamlığından istifadə edərək qiyam qaldırırlar. Nəticədə Yusif Sərrac devrilir və qətlə yetirilir, ulduzların təhlükə müddəti bitdikdən sonra isə Şah Abbas yenidən taxta qayıdır. Beləliklə, müəllif cəmiyyətin hələ maariflənmədiyi bir mühitdə tək bir ədalətli hökmdarın islahatlarının faciəvi aqibətini göstərir."
                ),
                "background": (
                    "Axundzadə bu əsəri Səfəvi salnaməçisi İsgəndər bəy Münşinin 'Tarixi-aləmarayi-Abbasi' əsərindəki qısa tarixi epizod əsasında qələmə almışdır. Lakin onun məqsədi sadəcə tarixi hadisəni nəql etmək deyil, XIX əsrdə hələ də hökm sürən Şərq istibdadını, saray çəkişmələrini və mövhumatın dövlət idarəçiliyindəki dağıdıcı rolunu ifşa etmək idi.\n\n"
                    "Müəllif Yusif Sərrac obrazı vasitəsilə özünün maarifçi hökmdar idealını təqdim edir, eyni zamanda xalqa mühüm bir dərs verir: əgər cəmiyyət öz hüquqlarını dərk etmirsə və cəhalət içindədirsə, hətta ən ədalətli hakimiyyət belə mürtəce qüvvələrin fitnəsi qarşısında tab gətirə bilmir."
                ),
            },
            {
                "id": "kemaluddovle-mektublari",
                "pdf_folder": "Kemaluddovle_Mektublari",
                "title": "Kəmalüddövlə məktubları",
                "year": "1865",
                "genre": "Fəlsəfi-publisistik traktat (epistolyar nəsr)",
                "characters": [
                    "Kəmalüddövlə (Hindistan şahzadəsi)",
                    "Cəlalüddövlə (Misir şahzadəsi)",
                ],
                "summary": (
                    "Əsər Hindistan şahzadəsi Kəmalüddövlənin Avropa və Amerika səyahətindən sonra İrana gəlməsi və burada müşahidə etdiyi acınacaqlı mənzərəni dostu, Misir şahzadəsi Cəlalüddövləyə yazdığı üç geniş məktub, eləcə də Cəlalüddövlənin ona verdiyi cavab məktubu üzərində qurulmuşdur. Kəmalüddövlə İrandakı şəhərlərin xarabalığa çevrildiyini, xalqın yoxsulluq və hüquqsuzluq içində yaşadığını, elm və sənayenin tənəzzülə uğradığını dərin kədərlə təsvir edir.\n\n"
                    "Məktublarda Kəmalüddövlə Şərq cəmiyyətlərinin geriliyinin əsas səbəblərini sistemli şəkildə təhlil edir: mütləqiyyət və qanunsuzluq, təhsil sisteminin köhnəlməsi, ərəb əlifbasının mürəkkəbliyi, fanatizm və qadınların ictimai həyatdan təcrid olunması. O, Avropa ölkələrinin tərəqqisini qanunun aliliyi, konstitusiya, mətbuat azadlığı və dünyəvi elmlərin inkişafı ilə əlaqələndirir.\n\n"
                    "Cəlalüddövlənin cavab məktubu isə mühafizəkar, köhnəlik tərəfdarı olan düşüncə tərzini əks etdirir. O, dostunun tənqidlərini qəbul etmir və mövcud qaydalara bəraət qazandırmağa çalışır. İki şahzadənin yazışması vasitəsilə köhnə feodal təfəkkürü ilə yeni maarifçi-rasionalist dünyagörüşünün kəskin ideya toqquşması ortaya qoyulur."
                ),
                "background": (
                    "Axundzadə 'Kəmalüddövlə məktubları'nı XIX əsr Şərq dünyasının sosial-siyasi böhranına fəlsəfi cavab kimi yazmışdır. O, bu əsərdə ilk dəfə olaraq Azərbaycan və Şərq ictimai fikrində xalq hakimiyyəti, insan hüquqları, vicdan azadlığı və dünyəvi dövlət quruluşu kimi anlayışları sistemli şəkildə irəli sürmüşdür.\n\n"
                    "Sərt tənqidi məzmununa görə əsər müəllifin sağlığında çap oluna bilməmiş, lakin əlyazma şəklində ziyalılar arasında yayılmışdır. Müəllifin əsas məqsədi Şərq ziyalılarını oyatmaq, kor-koranə itaət əvəzinə tənqidi düşüncə və elmi tərəqqi yolunu seçməyə çağırmaq idi."
                ),
            },
            {
                "id": "molla-ibrahim-xelil-kimyager",
                "pdf_folder": "Molla_Ibrahim_Xelil_Kimyager",
                "title": "Hekayəti Molla İbrahim-Xəlil Kimyagər",
                "year": "1850",
                "genre": "Satirik komediya",
                "characters": [
                    "Molla İbrahim-Xəlil",
                    "Molla Həmid",
                    "Dərviş Abbas",
                    "Hacı Kərim",
                    "Ağa Zaman",
                    "Molla Salman",
                    "Məşədi Cabbar",
                    "Səfər bəy",
                    "Şeyx Salah",
                    "Hacı Nuru",
                ],
                "summary": (
                    "Azərbaycan dramaturgiyasının ilk nümunəsi olan bu komediyada hadisələr Nuxa şəhərində cərəyan edir. Kələkbaz Molla İbrahim-Xəlil özünü misi gümüşə çevirə bilən böyük kimyagər kimi qələmə verir. O, köməkçiləri Molla Həmid və Dərviş Abbasın vasitəsilə şəhərin varlı, lakin tamahkar və avam adamlarını — Hacı Kərimi, Ağa Zamanı, Molla Salmanı, Məşədi Cabbarı və Səfər bəyi öz çadırına toplayır.\n\n"
                    "Fırıldaqçı kimyagər onlardan xeyli pul alaraq əvəzində hər kəsə külli miqdarda gümüş hazırlayacağını vəd edir. Lakin əməliyyatın baş tutması üçün qəribə bir şərt qoyur: əgər gümüş bişirilərkən iştirakçılardan kimsə meymun haqqında düşünsə, iksir pozulacaq və mis gümüşə çevrilməyəcək. Təbii ki, bu psixoloji tələ nəticəsində hamının fikri məhz meymuna yönəlir.\n\n"
                    "Əsərdəki yeganə ayıq və məntiqli obraz olan şair Hacı Nuru əvvəldən kimyagərin fırıldaqçı olduğunu anlayır və həmyerlilərini xəbərdar edir. Lakin tamah gözlərini tutan nuxalılar ona inanmırlar. Nəhayət, Molla İbrahim-Xəlil pulları götürüb gecə ilə qaçır, səhər isə aldadılmış adamlar boş çadırla üz-üzə qalaraq öz səfehliklərini dərk edirlər."
                ),
                "background": (
                    "Axundzadə bu komediya ilə XIX əsr cəmiyyətində geniş yayılmış şarlatanlığı, yalançı elmlərə inamı və zəhmətsiz varlanmaq hərisliyini kəskin gülüş hədəfinə çevirmişdir. O göstərir ki, fırıldaqçıların meydan sulamasının əsas səbəbi cəmiyyətdəki savadsızlıq və asan qazanc tamahıdır.\n\n"
                    "Şair Hacı Nuru obrazı vasitəsilə müəllif əsl sərvətin sehr və kimyagərlikdə deyil, halal zəhmətdə, sənətdə və ağıllı təsərrüfatçılıqda olduğunu oxucuya və tamaşaçıya aşılayır."
                ),
            },
            {
                "id": "musyo-jordan-ve-dervis-mesteli-sah",
                "pdf_folder": "Musyo_Jordan_ve_Dervis_Mesteli_Sah",
                "title": "Hekayəti Müsyö Jordan həkimi-nəbatat və Dərviş Məstəli Şah cadükuni-məşhur",
                "year": "1850",
                "genre": "Satirik komediya",
                "characters": [
                    "Müsyö Jordan",
                    "Dərviş Məstəli şah",
                    "Hatəmxan ağa",
                    "Şahbaz bəy",
                    "Şəhrəbanu xanım",
                    "Şərəfnisə xanım",
                    "Xanpəri",
                    "Qulaməli",
                ],
                "summary": (
                    "Hadisələr 1848-ci ildə Qarabağda, mülkədar Hatəmxan ağanın yaylağında baş verir. Fransız botanika alimi Müsyö Jordan Qarabağın zəngin florasını öyrənmək üçün buraya qonaq gəlmişdir. O, Hatəmxan ağanın bacısı oğlu, maarifpərvər və elmə həvəsli gənc Şahbaz bəyi özü ilə Parisə aparmaq, ona fransız dili və müasir elmlər öyrətmək istəyir. Şahbaz bəy bu təklifi böyük sevinclə qəbul edir.\n\n"
                    "Lakin Şahbaz bəyin nişanlısı Şərəfnisə xanım və anası Şəhrəbanu xanım onun Parisə getməsinə qəti etiraz edirlər; qorxurlar ki, Şahbaz orada başqa qadına vurular və geri qayıtmaz. Onlar Şahbazı yolundan döndərmək üçün məşhur cadugər Dərviş Məstəli şahı çağırırlar. Məstəli şah külli miqdarda pul müqabilində Paris şəhərini cadu ilə 'dağıdacağına' söz verir və gülünc bir ayin icra edir.\n\n"
                    "Məhz bu ərəfədə Fransadan məktub gəlir: 1848-ci il inqilabı nəticəsində Parisdə iğtişaşlar baş vermiş və kral taxtdan salınmışdır. Müsyö Jordan təcili Fransaya qayıtmalı olur və Şahbazı özü ilə apara bilmir. Qadınlar elə bilirlər ki, Parisi həqiqətən Dərviş Məstəli şah dağıdıb; bu təsadüf xürafatın avam insanlar üzərindəki təsirini daha da ironik şəkildə üzə çıxarır."
                ),
                "background": (
                    "Komediyada iki fərqli dünya — Avropa elmi-maarifçilik təfəkkürü (Müsyö Jordan və Şahbaz bəy) ilə Şərq feodal-patriarxal geriliyi və mövhumatı (Şəhrəbanu xanım və Dərviş Məstəli şah) qarşı-qarşıya qoyulur. Axundzadə göstərir ki, 1848-ci il Fransa inqilabı kimi böyük tarixi hadisə belə cahil mühitdə cadugərin 'möcüzəsi' kimi yozula bilər.\n\n"
                    "Müəllif əsərlə gənc nəslin müasir təhsil almasının vacibliyini vurğulayır, eyni zamanda ailə tərbiyəsindəki geriliyin və qadınların təhsilsizliyinin cəmiyyətin tərəqqisinə necə mane olduğunu ustalıqla göstərir."
                ),
            },
            {
                "id": "serguzesti-veziri-xani-lenkeran",
                "pdf_folder": "Veziri_Xani_Lenkeran",
                "title": "Sərgüzəşti-vəziri-xani-Lənkəran",
                "year": "1850",
                "genre": "İctimai-siyasi komediya",
                "characters": [
                    "Mirzə Həbib (Vəzir)",
                    "Lənkəran xanı",
                    "Teymur ağa",
                    "Nisə xanım",
                    "Ziba xanım",
                    "Şölə xanım",
                    "Pəri xanım",
                    "Ağa Bəşir",
                ],
                "summary": (
                    "Əsərdə hadisələr XVIII əsrin sonu — XIX əsrin əvvəllərində Lənkəran xanlığında cərəyan edir. Xanın baş vəziri Mirzə Həbib evdə iki arvadı — Ziba xanım və Şölə xanımın əlində aciz, iradəsiz bir adamdır, lakin divanxanada xalqın qarşısında özünü zalım və əzəmətli dövlət adamı kimi aparır. Onun bacısı qızı Nisə xanım xanın qardaşı oğlu, cəsur və ağıllı gənc Teymur ağanı sevir.\n\n"
                    "Vəzirin arvadları Nisə xanımı xana ərə verməyə çalışırlar ki, sarayda nüfuzları artsın. Teymur ağa isə sevgilisini qorumaq üçün vəzirin evinə gizlicə girir. Arvadların çəkişməsi, vəzirin gülünc qısqanclıqları və Teymur ağanın hazırcavablığı bir sıra komik situasiyalar yaradır. Bu arada xanın dənizdə gəzintiyə çıxarkən boğulub ölməsi xəbəri gəlir.\n\n"
                    "Xanın ölümü ilə taxta Teymur ağa çıxır. O, ədalətsiz və aciz Mirzə Həbibi vəzirlikdən azad edir və sevdiyi Nisə xanımla evlənir. Beləliklə, köhnəlik və riyakarlıq üzərində gəncliyin, saf məhəbbətin və ədalətin qələbəsi təmin olunur."
                ),
                "background": (
                    "Axundzadə bu əsərdə xanlıqlar dövrünün çürümüş idarəetmə aparatını, saray intriqalarını, məmur yaltaqlığını və çoxarvadlılığın ailə daxilində yaratdığı mənəvi aşınmanı satira atəşinə tutur. Xanın məhkəmə səhnəsi feodal dövlətdə qanunsuzluğun və özbaşınalığın canlı təsviridir.\n\n"
                    "Eyni zamanda müəllif Nisə xanım və Teymur ağa obrazları vasitəsilə azad sevgi hüququnu müdafiə edir, qadınların öz talelərini seçmək iradəsini ön plana çıxarır."
                ),
            },
            {
                "id": "hekayeti-xirsi-quldurbasan",
                "pdf_folder": "Xirsi_Quldurbasan",
                "title": "Hekayəti-xırsi-quldurbasan",
                "year": "1851",
                "genre": "Məişət-satirik komediya",
                "characters": [
                    "Bayram",
                    "Pərzad",
                    "Tarverdi",
                    "Məşədi Qurban",
                    "Zalxa",
                    "Matvey",
                    "Kamalov",
                    "Divanbəyi",
                ],
                "summary": (
                    "Hadisələr Şəmkir mahalının kəndlərindən birində baş verir. Zəhmətkeş və qoçaq gənc Bayram kəndin gözəl qızı Pərzadı sevir, Pərzad da ona könül verib. Lakin Pərzadın əmisi Məşədi Qurban qızı özünün qorxaq, tənbəl və səfeh oğlu Tarverdiyə almaq istəyir. Tarverdi Pərzadın gözündə 'igid' görünmək üçün quldurluq etməyə, yəni gecə yoldan keçən erməni taciri Matveyin arabasını soymağa razılaşır.\n\n"
                    "Pərzadın sevgilisi Bayram isə əvvəlcədən bu plandan xəbər tutur. O, əyninə ayı dərisi geyinərək gecə meşədə Tarverdinin qarşısına çıxır. Ayını görən 'igid' Tarverdi qorxudan özünü itirir, silahını atır və gülünc vəziyyətə düşür. Məşədi Qurban və onun əlaltıları isə Matveyin arabasını soymağa çalışarkən ələ keçirlər.\n\n"
                    "Məsələ çar məhkəməsinə — divanbəyinin qarşısına çıxır. İşi araşdıran rus dilmancı və məmurların bürokratik davranışları da komik şəkildə təsvir olunur. Sonda həqiqət üzə çıxır: Tarverdi və Məşədi Qurban ifşa olunur, Bayramla Pərzad isə bir-birinə qovuşurlar."
                ),
                "background": (
                    "Axundzadə bu komediya ilə kənd mühitindəki zərərli adət-ənənələri — qızın razılığı olmadan məcburi nikaha verilməsini, quldurluğun və qoçuluğun 'igidlik' kimi təqdim olunmasını tənqid edir. Müəllif göstərir ki, əsl mərdlik başqasının malına göz dikməkdə deyil, dürüstlükdə və ağıllı davranışdadır.\n\n"
                    "Komediya həm də çar məmurlarının yerli xalqın dilini və məişətini bilməməsindən doğan bürokratik anlaşılmazlıqları incə yumorla əks etdirir."
                ),
            },
            {
                "id": "serguzesti-merdi-xesis-haci-qara",
                "pdf_folder": "Haci_Qara",
                "title": "Sərgüzəşti-mərdi-xəsis (Hacı Qara)",
                "year": "1852",
                "genre": "Realist-satirik komediya",
                "characters": [
                    "Hacı Qara",
                    "Heydər bəy",
                    "Sona xanım",
                    "Əsgər bəy",
                    "Səfər bəy",
                    "Tükəz",
                    "Bədəl",
                    "Kərəməli",
                    "Naçalnik",
                ],
                "summary": (
                    "Komediya Qarabağda, iki fərqli sosial zümrənin — müflisləşmiş mülkədar Heydər bəyin və son dərəcə xəsis tacir Hacı Qaranın kəsişən talelərindən bəhs edir. Nişanlısı Sona xanımla evlənmək üçün pul tapa bilməyən Heydər bəy köhnə feodal vərdişlərinə uyğun olaraq qaçaqmalçılıqla pul qazanmaq qərarına gəlir. O, Arazın o tayından — İrandan ucuz mal gətirib satmaq üçün Hacı Qaranı bu işə şərik olmağa razı salır.\n\n"
                    "Hacı Qara həyatında hər şeyi pula qurban verən, hətta ac qalmağa razı olub bir qəpik xərcləməyən bir xəsisdir. Asan və böyük qazanc vədi onu təhlükəli səfərə sövq edir. Lakin sərhədi keçib geri qayıdarkən onları sərhəd gözətçiləri yaxalayırlar. Qarışıqlıq zamanı Heydər bəy və yoldaşları qaçıb canlarını qurtarırlar, Hacı Qara isə malları buraxıb qaça bilmədiyi üçün ələ keçir.\n\n"
                    "Sonda Hacı Qara həm bütün sərmayəsini, həm də azadlığını itirmək təhlükəsi ilə üz-üzə qalır, böyük rüsvayçılıqla üzləşir. Heydər bəy isə bu hadisədən dərs çıxararaq quldurluq və qaçaqmalçılıq yolundan əl çəkir, halal əməklə yaşamağa söz verir və Sona xanımla ailə qurur."
                ),
                "background": (
                    "XIX əsrin ortalarında kapitalist münasibətlərinin Azərbaycana nüfuz etməsi ilə köhnə bəy-mülkədar təbəqəsi iqtisadi böhran yaşayır, onların yerini isə pul yığmaq hərisi olan yeni tacir-burjua zümrəsi tuturdu. Axundzadə Hacı Qara obrazında mülkiyyət hərisliyinin insanı necə mənəvi cəhətdən eybəcərləşdirdiyini dünya ədəbiyyatının (Molyerin Harpaqonu, Balzakın Qobseki) səviyyəsində ümumiləşdirmişdir.\n\n"
                    "Heydər bəy xətti ilə isə müəllif feodal təkəbbürünün və zəhmətə xor baxmağın artıq tarixdə qaldığını, yeni dövrün insanından əmək və qanuna hörmət tələb etdiyini göstərir."
                ),
            },
            {
                "id": "murafie-vekillerinin-hekayeti",
                "pdf_folder": "Murafie_Vekilleri",
                "title": "Mürafiə vəkillərinin hekayəti",
                "year": "1855",
                "genre": "Satirik komediya",
                "characters": [
                    "Ağa Mərdan",
                    "Səkinə xanım",
                    "Ağa Həsən",
                    "Zübeydə",
                    "Ağa Salman",
                    "Ağa Kərim",
                    "Ağa Rəhim",
                    "Ağa Cabbar",
                    "Hakim",
                ],
                "summary": (
                    "Hadisələr Təbriz şəhərində cərəyan edir. Varlı tacir Hacı Qafur vəfat etdikdən sonra onun böyük mirası bacısı Səkinə xanıma qalır. Lakin acgöz və fırıldaqçı qohumu Ağa Həsən bu mirasa sahib çıxmaq üçün məhkəməyə iddia qaldırır. Bu işdə ona şəhərin ən hiyləgər və vicdansız mürafiə vəkili (məhkəmə vəkili) Ağa Mərdan kömək edir.\n\n"
                    "Ağa Mərdan saxta şahidlər — Ağa Salman, Ağa Kərim və başqalarını pulla ələ alaraq yalan ifadələr hazırlayır. Digər tərəfdən, Səkinə xanımın hüquqlarını müdafiə etməli olan vəkil də rüşvətə meyllidir. Ağa Mərdan ədaləti ayaqlar altına ataraq həm qanunu, həm də dini hökmləri öz mənfəətinə uyğun şəkildə saxtalaşdırır.\n\n"
                    "Lakin Səkinə xanımın nişanlısı Ağa Cabbar və sadiq xidmətçisi Zübeydənin ayıqlığı, həmçinin hakimin məsələnin dərinliyinə varması nəticəsində saxta şahidlərin yalanı ifşa olunur. Ağa Mərdan və Ağa Həsənin hiyləsi boşa çıxır, miras qanuni sahibinə — Səkinə xanıma qalır."
                ),
                "background": (
                    "Axundzadənin son komediyası olan bu əsər İran və Şərq məhkəmə sistemindəki rüşvətxorluğu, saxta şahidliyi və qanunların pullu şəxslərin əlində oyuncağa çevrilməsini ifşa edir. Müəllif göstərir ki, ədalətli məhkəmə olmayan cəmiyyətdə vətəndaşın mülkiyyət və şərəf hüququ daim təhlükə altındadır.\n\n"
                    "Eyni zamanda Səkinə xanım obrazı ilə Şərq qadınının öz hüquqları uğrunda mübarizə aparmaq əzmi və mənəvi təmizliyi önə çəkilir."
                ),
            },
        ],
    },
    {
        "id": "cefer-cabbarli",
        "pdf_folder": "Cabbarli",
        "name": "Cəfər Cabbarlı",
        "years": "1899–1934",
        "birthplace": "Xızı",
        "period": "XX əsrin əvvəlləri",
        "role": "Dramaturq, şair, nasir, teatr rejissoru, ssenarist",
        "initials": "CC",
        "quote": "Yeni cəmiyyətin qurulması insanın öz daxili zəncirlərini qırmasından və qadının azad nəfəs almasından başlanır.",
        "themes": [
            "Qadın azadlığı",
            "Sosial ədalət",
            "Milli teatr islahatı",
            "Köhnəliklə yeniliyin mübarizəsi",
            "Gənclik və tərəqqi",
        ],
        "wiki_titles": {
            "az": "Cəfər Cabbarlı",
            "en": "Jafar Jabbarly",
            "ru": "Джаббарлы, Джафар Кафар оглы",
            "tr": "Cafer Cabbarlı",
        },
        "biography": (
            "Cəfər Qafar oğlu Cabbarlı 1899-cu il martın 20-də Xızı kəndində yoxsul bir ailədə anadan olmuşdur. Uşaq yaşlarında atasını itirdikdən sonra ailəsi ilə birlikdə Bakıya köçmüş, ağır maddi çətinliklər içində böyümüşdür. Bakıda rus-tatar məktəbində, daha sonra isə Politexnik məktəbində və Azərbaycan Dövlət Universitetinin Şərqşünaslıq fakültəsində təhsil almışdır.\n\n"
            "Ədəbi fəaliyyətə hələ yeniyetməlik illərində satirik şeirlər və hekayələrlə başlayan Cabbarlı qısa müddətdə Azərbaycan dramaturgiyasının ən parlaq simasına çevrilmişdir. 1915–1920-ci illərdə tarixi və sosial mövzulu pyeslər yazmış, 1920-ci illərin ikinci yarısından etibarən isə 'Aydın', 'Oqtay Eloğlu', 'Od gəlini', 'Sevil', 'Almaz', '1905-ci ildə' və 'Yaşar' kimi ölməz dram əsərləri ilə milli teatr sənətini yeni mərhələyə qaldırmışdır.\n\n"
            "Cabbarlı yalnız dramaturq deyil, həm də Azərbaycan kinosunun ilk ssenaristlərindən biri, peşəkar rejissor və tərcüməçi olmuş, Şekspirin 'Hamlet' faciəsini Azərbaycan dilinə tərcümə etmişdir. Cəmi 35 il ömür sürməsinə baxmayaraq, 1934-cü il dekabrın 31-də vəfat edən ədib özündən sonra zəngin və əbədiyaşar bir ədəbi irs qoyub getmişdir."
        ),
        "background": (
            "XX əsrin əvvəlləri və 1920–1930-cu illər Azərbaycan cəmiyyəti üçün köklü sosial-siyasi təlatümlər, köhnə patriarxal qaydalarla yeni həyat tərzinin kəskin toqquşması dövrü idi. Xüsusilə qadınların çadra altında hüquqsuz qalması, kəndlərdə savadsızlıq və mülkədar qalıqlarının müqaviməti cəmiyyətin ən ağrılı problemləri idi.\n\n"
            "Cəfər Cabbarlı teatrı xalqın tərbiyə və oyanış tribunası hesab edirdi. Onun əsərləri səhnədə oynanıldıqca tamaşaçı zalında real ictimai dəyişikliklər baş verirdi; məsələn, 'Sevil' pyesinin tamaşasından sonra bir çox qadınların çadrasını atması onun yaradıcılığının canlı təsir gücünün sübutudur."
        ),
        "works": [
            {
                "id": "sevil",
                "pdf_folder": "Sevil",
                "title": "Sevil",
                "year": "1928",
                "genre": "İctimai-psixoloji dram",
                "characters": [
                    "Sevil",
                    "Balaş",
                    "Dilbər (Edilya)",
                    "Atakişi",
                    "Babakişi",
                    "Gülüş",
                    "Əbdüləli bəy",
                    "Məmmədəli bəy",
                    "Gündüz",
                ],
                "summary": (
                    "Pyesin baş qəhrəmanı Sevil sadə, zəhmətkeş və sədaqətli bir Azərbaycan qadınıdır. O, əri Balaşla birlikdə çətinliklərə dözərək yaşayır, lakin Balaş bankda yüksək vəzifəyə keçdikdən sonra dəyişir. Köhnə mülkədar dairələrinin — Əbdüləli bəyin və onun ətrafının təsirinə düşən Balaş öz keçmişindən, kəndli atasından (Atakişi) və sadə, çadralı arvadı Sevildən utanmağa başlayır.\n\n"
                    "Balaş zahirən 'müasir' görünən, lakin əslində mənəviyyatsız və mənfəətpərəst Dilbər (Edilya) adlı qadına bağlanır. O, Sevili övladı Gündüzdən ayıraraq evdən qovur. Bu ağır zərbə Sevilin həyatında dönüş nöqtəsi olur. Balaşın bacısı Gülüşün dəstəyi ilə Sevil çadrasını atır, təhsil almaq üçün Moskvaya gedir, oxuyub savadlı və müstəqil bir mütəxəssisə çevrilir.\n\n"
                    "İllər sonra Bakıya qayıdan Sevil artıq öz hüquqlarını bilən, qürurlu və azad bir qadındır. Bu müddətdə isə Balaş Dilbərin xəyanəti və ətrafındakı riyakarların fırıldaqları nəticəsində hər şeyini itirib müflis olmuşdur. O, Sevilin qarşısında peşmanlıqla baş əysə də, Sevil köhnə əsarətə qayıtmır və yeni, azad həyat yoluna davam edir."
                ),
                "background": (
                    "Cəfər Cabbarlı 'Sevil' pyesini 1920-ci illərin sonunda Azərbaycanda genişlənən qadın azadlığı hərəkatının ən qızğın mərhələsində yazmışdır. Müəllif göstərmək istəyirdi ki, əsl müasirlik Dilbərin timsalındakı zahiri bəzək-düzək və mənəvi boşluq deyil, Sevilin timsalındakı təhsil, əmək, mənəvi təmizlik və şəxsiyyət azadlığıdır.\n\n"
                    "Pyes 1928-ci ildə səhnəyə qoyulduqdan sonra misilsiz uğur qazanmış, 1929-cu ildə isə eyniadlı bədii film çəkilərək Azərbaycan qadınının azadlıq rəmzinə çevrilmişdir."
                ),
            },
            {
                "id": "almaz",
                "pdf_folder": "Almaz",
                "title": "Almaz",
                "year": "1931",
                "genre": "İctimai-dramatik pyes",
                "characters": [
                    "Almaz",
                    "Fuad",
                    "Hacı Əhməd",
                    "Şərif",
                    "Baloğlan",
                    "İbad",
                    "Yaxşı",
                    "Ocaqqulu",
                    "Fatmanisə",
                    "Aftil",
                ],
                "summary": (
                    "Gənc və idealist müəllimə Almaz şəhərdən ucqar bir dağ kəndinə — geriliyin, savadsızlığın və gizli mülkədar nüfuzunun hökm sürdüyü bir mühitə dərs deməyə gəlir. O, yalnız uşaqlara yazıb-oxumaq öyrətməklə kifayətlənmir, həm də kənddə qadınların hüquqlarını müdafiə edir, tikiş emalatxanası açır və yoxsul kəndliləri maarifləndirməyə çalışır.\n\n"
                    "Almazın fəaliyyəti kənddə gizli ağalıq edən Hacı Əhmədin, onun əlaltısı Şərifin və riyakar məmur İbadın maraqlarına zərbə vurur. Onlar Almazı ləkələmək və kənddən qovmaq üçün çirkin böhtanlar uydururlar; hətta kənddəki bədbəxt qadın Yaxşının faciəsindən istifadə edərək Almazı əxlaqsızlıqda günahlandırırlar. Almazın nişanlısı Fuad da bu böhtanlara inanaraq ondan üz döndərir.\n\n"
                    "Ağır psixoloji təzyiqlərə, təhdidlərə və tənhalığa baxmayaraq, Almaz geri çəkilmir. Kəndin sadə, zəhmətkeş insanlarının — xüsusilə Ocaqqulu, Fatmanisə və gənclərin köməyi ilə həqiqət üzə çıxır. Hacı Əhməd və Şərifin cinayətləri ifşa olunur, Almaz isə kənddə yeni, işıqlı həyatın qurulmasında qələbə qazanır."
                ),
                "background": (
                    "'Almaz' pyesi 1930-cu illərin əvvəllərində Azərbaycan kəndlərində baş verən sosial-mədəni dəyişikliklərə, maarifçilik hərəkatına və köhnəlik tərəfdarlarının buna göstərdiyi kəskin müqavimətə həsr olunmuşdur.\n\n"
                    "Cabbarlı Almaz obrazı ilə yeni ziyalı qadın tipini yaratmışdır: o, yalnız öz azadlığını qazanan insan deyil, həm də başqalarını cəhalətdən çıxarmaq üçün mübarizə aparan fədakar müəllim və ictimai xadimdir."
                ),
            },
        ],
    },
    {
        "id": "celil-memmedquluzade",
        "pdf_folder": "Memmedquluzade",
        "name": "Cəlil Məmmədquluzadə",
        "years": "1869–1932",
        "birthplace": "Naxçıvan",
        "period": "XX əsrin əvvəlləri",
        "role": "Yazıçı, dramaturq, publisist, 'Molla Nəsrəddin' jurnalının banisi",
        "initials": "CM",
        "quote": "Millətin yaşaması onun öz dilinə, mədəniyyətinə və cəhalətə qarşı ayıq təfəkkürünə sahib çıxmasından asılıdır.",
        "themes": [
            "Tənqidi realizm",
            "Ana dili və milli birlik",
            "Mövhumatın ifşası",
            "Molla Nəsrəddin məktəbi",
            "Kiçik insanın faciəsi",
        ],
        "wiki_titles": {
            "az": "Cəlil Məmmədquluzadə",
            "en": "Jalil Mammadguluzadeh",
            "ru": "Мамедкулизаде, Джалил Гусейнкули оглы",
            "tr": "Celil Memmedkuluzade",
        },
        "biography": (
            "Cəlil Məmmədquluzadə (Mirzə Cəlil) 1869-cu il fevralın 22-də Naxçıvan şəhərində anadan olmuşdur. İlk təhsilini mollaxanada və Naxçıvan şəhər məktəbində almış, 1882–1887-ci illərdə isə Qori Müəllimlər Seminariyasında oxuyaraq dövrünün ən qabaqcıl pedaqoji və dünyəvi biliklərinə yiyələnmişdir. Seminariyanı bitirdikdən sonra İrəvan və Naxçıvan quberniyalarının kəndlərində müəllimlik etmiş, xalqın ağır həyatını yaxından müşahidə etmişdir.\n\n"
            "1903-cü ildə Tiflisə köçərək 'Şərqi-Rus' qəzetində çalışmağa başlayan ədib, 1906-cı il aprelin 7-də bütün Yaxın Şərqdə və türk-müsəlman dünyasında əks-səda doğuran məşhur 'Molla Nəsrəddin' satirik jurnalını təsis etmişdir. Bu jurnal ətrafında Mirzə Ələkbər Sabir, Əbdürrəhim bəy Haqverdiyev, Ömər Faiq Nemanzadə kimi böyük sənətkarları birləşdirərək Azərbaycan ədəbiyyatında güclü tənqidi realizm məktəbi yaratmışdır.\n\n"
            "Hekayələri ('Poçt qutusu', 'Usta Zeynal', 'İranda hürriyyət', 'Qurbanəli bəy'), pyesləri ('Ölülər', 'Anamın kitabı', 'Dəli yığıncağı') və yüzlərlə felyetonu ilə xalqın milli oyanışına misilsiz xidmət göstərmişdir. 1932-ci il yanvarın 4-də Bakıda vəfat etmiş və Fəxri Xiyabanda dəfn olunmuşdur."
        ),
        "background": (
            "XX əsrin əvvəlləri Azərbaycan xalqı üçün həm milli intibah, həm də dərin sosial ziddiyyətlər dövrü idi. Bir tərəfdə mətbuat, məktəb və azadlıq uğrunda mübarizə aparan ziyalılar, digər tərəfdə isə xalqı cəhalətdə saxlayan fanatizm, çar müstəmləkəçiliyi və milli kimlikdən uzaqlaşan yad təsirlər mövcud idi.\n\n"
            "Mirzə Cəlilin yaradıcılığı 'ağlayan gülüş' üzərində qurulmuşdur. O, xalqının qüsurlarına nifrətlə deyil, dərin məhəbbət və ürək ağrısı ilə gülür, onu mənəvi ətalətdən, qul psixologiyasından və milli parçalanmadan xilas etməyə çalışırdı."
        ),
        "works": [
            {
                "id": "oluler",
                "pdf_folder": "Oluler",
                "title": "Ölülər",
                "year": "1909",
                "genre": "Tragikomediya",
                "characters": [
                    "Kefli İsgəndər",
                    "Şeyx Nəsrullah",
                    "Şeyx Əhməd",
                    "Hacı Həsən ağa",
                    "Məşədi Oruc",
                    "Kərbəlayı Fatma",
                    "Nazlı",
                    "Mir Bağır ağa",
                    "Hacı Baxşəli",
                ],
                "summary": (
                    "Pyesin hadisələri geridə qalmış bir Azərbaycan qəsəbəsində baş verir. Fransada ali təhsil alıb vətənə qayıtmış gənc ziyalı İsgəndər ətrafındakı cəhaləti, riyakarlığı və avamlığı görərək dərin mənəvi sarsıntı keçirir, çıxış yolunu içkidə tapdığı üçün el arasında 'Kefli İsgəndər' adlandırılır. Bir gün qəsəbəyə İsfahandan gəldiyini iddia edən fırıldaqçı Şeyx Nəsrullah və köməkçisi Şeyx Əhməd təşrif buyurur.\n\n"
                    "Şeyx Nəsrullah guya ölüləri diriltmək qüdrətinə malik olduğunu elan edir. Qəsəbənin varlı və mövhumatçı sakinləri — Hacı Həsən ağa, Məşədi Oruc, Hacı Baxşəli ona kor-koranə inanır, əllərindəki pulları və hətta yeniyetmə qızlarını (o cümlədən İsgəndərin kiçik bacısı Nazlını) müvəqqəti kəbinlə ona təqdim edirlər. Təkcə Kefli İsgəndər şeyxin yalançı olduğunu anlayır və bacısını onun əlindən xilas etməyə çalışır.\n\n"
                    "Nəhayət, qəbiristanlıqda ölülərin dirildilməsi mərasimi təşkil olunur. Lakin qəribə bir mənzərə yaranır: Hacı Həsən ağa və digərləri əslində ölülərinin dirilməsini istəmirlər, çünki miraslarını və rahatlıqlarını itirməkdən qorxurlar. Şeyx Nəsrullah bu riyakarlıqdan məharətlə istifadə edib aradan çıxır. Finalda İsgəndər qəsəbə əhlinin üzünə acı həqiqəti çırpır: əsl ölülər qəbirdəkilər deyil, diri ikən ağılsız və iradəsiz yaşayan bu insanlardır."
                ),
                "background": (
                    "'Ölülər' Azərbaycan dramaturgiyasının zirvələrindən biri olub, dini fanatizmin və mənəvi korluğun ən kəskin bədii ittihamnaməsidir. Mirzə Cəlil bu əsəri cəmiyyətdə fırıldaqçı ruhanilərin xalqı necə istismar etdiyini və savadsızlığın insanı ləyaqətdən necə məhrum etdiyini göstərmək üçün yazmışdır.\n\n"
                    "Əsər 1916-cı ildə Bakıda ilk dəfə səhnəyə qoyulanda böyük ictimai rezonans doğurmuş, müəllifin əsas ideyası — insanın öz ağlına və vicdanına güvənməsi çağırışı bütün Qafqazda əks-səda vermişdir."
                ),
            },
            {
                "id": "anamin-kitabi",
                "pdf_folder": "Anamin_Kitabi",
                "title": "Anamın kitabı",
                "year": "1920",
                "genre": "İctimai-fəlsəfi tragikomediya",
                "characters": [
                    "Zəhra bəyim (Ana)",
                    "Rüstəm bəy",
                    "Mirzə Məhəmmədəli",
                    "Səməd Vahid",
                    "Gülbahar",
                    "Aslan bəy",
                    "Qənbər",
                    "Qurban",
                    "Zaman",
                ],
                "summary": (
                    "Pyes bir azərbaycanlı ailəsinin — Zəhra bəyimin və onun üç oğlunun timsalında xalqın milli parçalanma faciəsini əks etdirir. Böyük qardaş Rüstəm bəy Rusiyada təhsil alıb ruslaşmış, ortancıl qardaş Mirzə Məhəmmədəli İranda oxuyub fars mədəniyyətinin təsirinə düşmüş, kiçik qardaş Səməd Vahid isə İstanbulda təhsil alaraq Osmanlı-türk ədəbi dilinin qapalı çərçivəsinə qapılmışdır.\n\n"
                    "Üç qardaş eyni evdə yaşasalar da, nə bir-birinin dilini anlayır, nə də ortaq bir məqsəd ətrafında birləşə bilirlər. Onlar öz sadə kəndlilərinə, hətta doğma analarına yadlaşmışlar. Evdəki yeganə saf və milli ruhlu obraz olan bacıları Gülbahar qardaşlarının bu ayrılığından dərin əzab çəkir. Bir gün qardaşlar yad təsirlərin gətirdiyi siyasi şübhələr üzündən polis tərəfindən həbs edilmək təhlükəsi ilə üzləşirlər.\n\n"
                    "Əsərin kulminasiyasında Gülbahar qardaşlarının yad dillərdə yazılmış və onları bir-birindən ayıran kitablarını sobada yandırır, əvəzində isə analarının sandığından 'Anamın kitabı'nı — ata-baba vəsiyyətini çıxarır. Bu vəsiyyətdə qardaşlara bir-birini sevmək, ana dilinə və doğma yurda sadiq qalmaq tapşırılır. Lakin qardaşların bu həqiqəti nə dərəcədə dərk edəcəyi açıq və düşündürücü sual kimi qalır."
                ),
                "background": (
                    "1918–1920-ci illər — Azərbaycan Xalq Cümhuriyyəti dövrü və bölgədəki mürəkkəb geosiyasi proseslər fonunda yazılmış bu pyes milli birlik və ana dili məsələsini ön plana çıxarır. Mirzə Cəlil görürdü ki, xaricdə təhsil almış ziyalıların müxtəlif imperiya və ideoloji mərkəzlərin təsirinə düşməsi gənc dövlətin və millətin gələcəyi üçün ciddi təhlükə yaradır.\n\n"
                    "'Anamın kitabı' rəmzi anlam daşıyır: o, xalqın milli yaddaşı, ana dili və mənəvi bütövlüyüdür. Müəllifin oxucuya verdiyi əsas mesaj budur ki, başqa mədəniyyətləri öyrənmək faydalıdır, lakin öz kökünü və dilini unudan ziyalı xalqına xidmət edə bilməz."
                ),
            },
            {
                "id": "iranda-hurriyyet",
                "pdf_folder": "Iranda_Hurriyyet",
                "title": "İranda hürriyyət",
                "year": "1906",
                "genre": "Satirik-psixoloji hekayə",
                "characters": [
                    "Kərbəlayı Məmmədəli",
                    "Əli (Kərbəlayının həmyerlisi)",
                    "Müəllif-təhkiyəçi",
                ],
                "summary": (
                    "Hekayə 1906-cı ildə İranda Məşrutə inqilabı nəticəsində konstitusiya ('hürriyyət') elan edilməsi xəbərinin Tiflisdə ağır zəhmətlə çörək pulu qazanan cənublu fəhlələr arasında necə qarşılandığını təsvir edir. Qəhrəman Kərbəlayı Məmmədəli Tiflisdə yükdaşıyan (hambal) işləyir və bütün ömrünü yoxsulluq içində keçirmişdir.\n\n"
                    "Bir gün o, Tiflisdəki dostundan eşidir ki, İranda şah fərman verib və artıq 'hürriyyət' elan olunub. Kərbəlayı Məmmədəli bu sözün mənasını tam anlamasa da, böyük sevinclə soruşur ki, hürriyyət nə deməkdir. Ona izah edirlər ki, bundan sonra zülm olmayacaq, hər kəs azad olacaq, məclis açılacaq və kasıbların haqqı qorunacaq.\n\n"
                    "Sadəlövh fəhlə bu sözlərə o qədər ürəkdən inanır ki, elə bilir sabahdan etibarən bütün çətinlikləri bitəcək. Lakin reallıqla üzləşdikdə — yenə də ağır yükün altında əzildikdə və azadlığın kağız üzərində qaldığını hiss etdikdə, 'hürriyyət' sözünün acı ironiyası bütün çılpaqlığı ilə ortaya çıxır."
                ),
                "background": (
                    "Mirzə Cəlil bu hekayəni 1906-cı il İran Məşrutə hərəkatının ilk aylarında, xalqın böyük ümidlər bəslədiyi, lakin siyasi maariflənmənin hələ zəif olduğu bir şəraitdə yazmışdır.\n\n"
                    "Müəllifin məqsədi göstərmək idi ki, əgər sadə xalq öz hüquqlarını və azadlığın mahiyyətini dərk etmirsə, yuxarıdan elan olunan fərmanlar zəhmətkeş insanın real həyatını dəyişmir. Hekayə həm də kiçik, məzlum insanın taleyinə dərin humanist rəğbətlə yazılmışdır."
                ),
            },
        ],
    },
    {
        "id": "qurban-seid",
        "pdf_folder": "Qurban_Seid",
        "name": "Qurban Səid",
        "years": "1905–1942",
        "birthplace": "Bakı (təxəllüs mübahisəlidir; əsasən Məhəmməd Əsəd bəy və Yusif Vəzir Çəmənzəminli ilə əlaqələndirilir)",
        "period": "Mühacirət ədəbiyyatı",
        "role": "Mühacir nasir, dünya şöhrətli roman müəllifi",
        "initials": "QS",
        "quote": "Şərqlə Qərbin qovuşduğu Bakıda insanın ən ali dəyəri vətəninə sədaqət və sevgisindəki dürüstlükdür.",
        "themes": [
            "Şərq və Qərb sintezi",
            "Bakı və Qafqaz mədəniyyəti",
            "Azərbaycan Xalq Cümhuriyyəti",
            "Məhəbbət və şərəf",
            "Mühacirət həsrəti",
        ],
        "wiki_titles": {
            "az": "Qurban Səid",
            "en": "Kurban Said",
            "ru": "Курбан Саид",
            "tr": "Kurban Said",
        },
        "biography": (
            "Qurban Səid XX əsr dünya ədəbiyyatında 'Əli və Nino' (1937) və 'Altunsaçlı qız' (1938) romanları ilə şöhrət qazanmış ədəbi təxəllüsdür. Bu təxəllüsün kimə məxsus olması ədəbiyyatşünaslıqda uzun illərdir araşdırılır. Ən geniş yayılmış elmi versiyalara görə, əsərin arxasında Bakıda doğulub sonradan Avropaya mühacirət etmiş yazıçı Məhəmməd Əsəd bəy (Lev Nussimbaum, 1905–1942) və ya görkəmli Azərbaycan yazıçısı, diplomat Yusif Vəzir Çəmənzəminlinin (1887–1943) əlyazma və yaradıcılıq irsi dayanır; bəzi mənbələrdə isə avstriyalı baronessa Elfrida fon Erenfelsin adı qeyd olunur.\n\n"
            "Məhəmməd Əsəd bəy 1905-ci ildə Bakıda neft sənayeçisi ailəsində dünyaya gəlmiş, 1920-ci ilin aprel hadisələrindən sonra ailəsi ilə birlikdə vətəni tərk edərək İstanbul, Berlin və Vyanada yaşamışdır. O, alman dilində Qafqaz, Şərq tarixi və İslam mədəniyyəti haqqında çoxsaylı kitablar yazaraq Qərb oxucusuna Şərq dünyasını tanıtmışdır.\n\n"
            "1937-ci ildə Vyanada alman dilində nəşr olunan 'Əli və Nino' romanı qısa müddətdə 30-dan çox dilə tərcümə edilmiş, Azərbaycanın XX əsrin əvvəllərindəki tarixi-mədəni simasını, Bakının çoxmədəniyyətli mühitini və azadlıq mübarizəsini bütün dünyaya çatdıran əvəzsiz bədii abidəyə çevrilmişdir."
        ),
        "background": (
            "1920-ci ildə Azərbaycan Xalq Cümhuriyyətinin süqutundan sonra Avropaya üz tutan mühacirlər üçün vətən həsrəti və itirilmiş müstəqillik ağrısı əsas yaradıcılıq mövzusuna çevrilmişdi. Eyni zamanda 1930-cu illər Avropasında kəskin siyasi böhranlar yaşanırdı.\n\n"
            "Qurban Səidin yaradıcılığı Qərb oxucusunun Şərq haqqındakı səthi təsəvvürlərini dağıtmaq, Azərbaycanı və Qafqazı özünəməxsus şərəf kodeksinə, zəngin mədəniyyətə və azadlıq ruhuna malik bir məkan kimi təqdim etmək məqsədi daşıyırdı."
        ),
        "works": [
            {
                "id": "eli-ve-nino",
                "pdf_folder": "Eli_ve_Nino",
                "title": "Əli və Nino",
                "year": "1937",
                "genre": "Tarixi-romantik roman",
                "characters": [
                    "Əli xan Şirvanşir",
                    "Nino Kipiani",
                    "Səfər xan",
                    "Məlik Naxararyan",
                    "İlyas bəy",
                    "Seyid Mustafa",
                    "Knyaz Kipiani",
                    "Əsədulla",
                ],
                "summary": (
                    "Roman Birinci Dünya müharibəsi ərəfəsində və 1918–1920-ci illərdə Bakıda, Qarabağda, Dağıstanda, Tiflisdə və Tehranda cərəyan edən hadisələri əhatə edir. Baş qəhrəman Əli xan Şirvanşir qədim zadəgan nəslindən olan azərbaycanlı müsəlman gəncdir; o, Şərq ənənələrinə, çölün azadlığına və doğma Bakısına dərindən bağlıdır. Onun sevdiyi Nino Kipiani isə Avropa təhsilli, xristian gürcü knyazının qızıdır.\n\n"
                    "Fərqli dinlərə və mədəni dünyalara mənsub olmalarına baxmayaraq, Əli və Ninonun məhəbbəti bütün maneələri aşır. Bir gün erməni zadəganı Məlik Naxararyan Ninonu qaçırmağa cəhd göstərir; Əli xan qafqazlı şərəf kodeksinə uyğun olaraq onu izləyir və dueldə öldürür. Qan davasından qorunmaq üçün Əli və Nino Dağıstan dağlarına, daha sonra isə İrana sığınırlar. Tehranda saray mühiti Ninonu sıxır, lakin 1918-ci ildə Azərbaycan Xalq Cümhuriyyətinin elan edilməsi ilə onlar sevinclə azad Bakıya qayıdırlar.\n\n"
                    "Gənc cümhuriyyətin qurulması illərində Əli xan diplomatik fəaliyyətə qoşulur, onların qız övladı dünyaya gəlir. Lakin 1920-ci ilin aprelində Qızıl Ordunun hücumu ilə müstəqillik təhlükə altına düşür. Əli xan Ninonu və körpə qızını Tiflisə yola salır, özü isə vətənin müdafiəsi uğrunda Gəncə körpüsü üzərində döyüşərək qəhrəmancasına həlak olur."
                ),
                "background": (
                    "Roman Azərbaycanın XX əsrin əvvəllərində yaşadığı ən taleyüklü mərhələni — neft bumunu, mədəniyyətlərin qovuşmasını, Birinci Dünya müharibəsini, 1918-ci il istiqlalını və 1920-ci il işğalını bədii dillə əbədiləşdirir.\n\n"
                    "Müəllifin əsas ideyası budur ki, Şərq və Qərb bir-birinə düşmən deyil, bir-birini tamamlayan dəyərlərdir; insanın həqiqi böyüklüyü isə sevgi, tolerantlıq və vətən azadlığı naminə fədakarlıq göstərə bilməsindədir."
                ),
            }
        ],
    },
    {
        "id": "ummulbanu-banin",
        "pdf_folder": "Banin",
        "name": "Ümmülbanu (Banin)",
        "years": "1905–1992",
        "birthplace": "Bakı",
        "period": "Mühacirət ədəbiyyatı",
        "role": "Mühacir yazıçı, memuarist, publisist",
        "initials": "ÜB",
        "quote": "İtirilmiş uşaqlıq vətəni insanın qəlbində yalnız xatirə deyil, həm də kimliyini qoruyan əbədi dayağadır.",
        "themes": [
            "Mühacirət memuaristikası",
            "XX əsr əvvəli Bakı mühiti",
            "Qadın baxış bucağı",
            "Şərq-Qərb kimlik axtarışı",
            "Tarixi yaddaş",
        ],
        "wiki_titles": {
            "az": "Ümmülbanu",
            "en": "Banine",
            "fr": "Banine",
            "ru": "Банин",
        },
        "biography": (
            "Ümmülbanu Mirzə qızı Əsədullayeva (ədəbi təxəllüsü Banin) 1905-ci il dekabrın 18-də Bakıda məşhur azərbaycanlı neft milyonçuları — Şəmsi Əsədullayev və Musa Nağıyevin nəvəsi olaraq dünyaya gəlmişdir. Atası Mirzə Əsədullayev Azərbaycan Xalq Cümhuriyyəti hökumətində ticarət və sənaye naziri vəzifəsində çalışmışdır. Ümmülbanu uşaqlıqdan fransız və alman mürəbbiyələrinin nəzarətində yüksək Avropa təhsili almış, eyni zamanda doğma Bakının Şərq ənənələri içində böyümüşdür.\n\n"
            "1920-ci ildə sovet hakimiyyətinin qurulmasından sonra ailəsi ağır təqiblərə məruz qalmış, 1924-cü ildə Ümmülbanu əvvəlcə İstanbula, oradan isə Parisə mühacirət etmişdir. Fransada yeni həyata sıfırdan başlayan yazıçı əvvəlcə modelyer, satıcı və tərcüməçi kimi işləmiş, daha sonra fransız ədəbi mühitinə daxil olaraq İvan Bunin, Andre Malro, Ernst Yünger kimi dünya şöhrətli ədiblərlə yaxın dostluq qurmuşdur.\n\n"
            "1945-ci ildə Parisdə nəşr etdirdiyi 'Qafqaz günləri' ('Qafqaz gündəliyi') avtobioqrafik romanı ona Avropada böyük şöhrət gətirmişdir. Ardından 'Paris günləri' və digər əsərlərini qələmə alan Banin 1992-ci il oktyabrın 23-də Parisdə vəfat etmişdir."
        ),
        "background": (
            "Banin yaradıcılığı XX əsrin əvvəllərində Bakının sürətlə dəyişən ictimai həyatını, neft milyonçuları dövrünün dəbdəbəsini, 1918–1920-ci illərin siyasi sarsıntılarını və mühacirətin psixoloji ağrılarını qadın baxış bucağından sənədləşdirir.\n\n"
            "Onun əsas məqsədi Qərb oxucusuna Azərbaycanı ekzotik bir nağıl kimi deyil, öz ziddiyyətləri, ənənələri, qadın taleləri və azadlıq istəyi ilə real bir məkan kimi tanıtmaq, eyni zamanda tarixi yaddaşı qoruyub saxlamaq idi."
        ),
        "works": [
            {
                "id": "qafqaz-gundeliyi",
                "pdf_folder": "Qafqaz_Gundeliyi",
                "title": "Qafqaz gündəliyi",
                "year": "1945",
                "genre": "Avtobioqrafik-memuar roman",
                "characters": [
                    "Banin (Ümmülbanu)",
                    "Mirzə Əsədullayev (Ata)",
                    "Nənə (Şəmsi Əsədullayevin həyat yoldaşı)",
                    "Fröylayn Anna (Alman mürəbbiyə)",
                    "Zöhrə və Kübra (Bacılar)",
                    "Musa Nağıyev (Baba)",
                ],
                "summary": (
                    "Əsər ('Qafqaz günləri' adı ilə də tanınır) müəllifin 1905–1924-cü illər arasında Bakıda keçən uşaqlıq və yeniyetməlik illərini incə yumor, nostalgiya və kəskin müşahidə qabiliyyəti ilə təsvir edir. Hekayə Baninin zəngin ailə mühitində — bir tərəfdə ənənəvi müsəlman mərasimləri və nənəsinin qoruduğu qədim adətlər, digər tərəfdə isə fransız-alman mürəbbiyələrinin gətirdiyi Avropa tərbiyəsi arasında formalaşan dünyasını açır.\n\n"
                    "Romanın ikinci hissəsində sakit və firavan uşaqlıq illəri qəfil tarixi fırtına ilə əvəz olunur: 1918-ci il Mart hadisələri, Azərbaycan Xalq Cümhuriyyətinin qurulması, atasının nazir təyin olunması və nəhayət 1920-ci ilin aprelində bolşeviklərin Bakını ələ keçirməsi. Ailənin malikanələri müsadirə olunur, atası həbs edilir, dünənə qədər təmtəraq içində yaşayan insanlar yoxsulluq və qorxu ilə üzləşirlər.\n\n"
                    "Gənc Banin atasını həbsdən xilas etmək üçün sevdiyi insanı deyil, başqa bir şəxsi seçmək məcburiyyətində qalır. Nəhayət, pasport əldə edərək Bakını və doğma Qafqazı tərk edib Parisə yola düşür. Gəmi Bakı sahillərindən uzaqlaşarkən gənc qızın qəlbində həm azadlıq ümidi, həm də bir daha qayıda bilməyəcəyi vətənin əbədi nisgili qalır."
                ),
                "background": (
                    "Banin bu əsəri İkinci Dünya müharibəsinin sonunda Parisdə, doğma vətənindən uzaqda qələmə almışdır. Əsər Azərbaycanın XX əsrin əvvəllərindəki məişətini, Bakı burjuaziyasının həyat tərzini və 1920-ci il faciəsini canlı şahidin gözü ilə təqdim edən nadir ədəbi sənəddir.\n\n"
                    "Müəllifin əsas ideyası tarixi kataklizmlərin insan talelərini necə kökündən dəyişdiyini göstərmək, bununla yanaşı, insanın mənəvi müstəqilliyini və vətən yaddaşını qorumaq gücünü vurğulamaqdır."
                ),
            }
        ],
    },
    {
        "id": "mir-celal-pasayev",
        "pdf_folder": "Mir_Celal",
        "name": "Mir Cəlal Paşayev",
        "years": "1908–1978",
        "birthplace": "Əndəbil (Ərdəbil mahalı)",
        "period": "XX əsr nəsr və poeziyası",
        "role": "Yazıçı, ədəbiyyatşünas alim, pedaqoq",
        "initials": "MC",
        "quote": "Sadə insanın mənəvi böyüklüyü və halal zəhmətə bağlılığı cəmiyyətin ən möhkəm mənəvi sütunudur.",
        "themes": [
            "Sosial ədalət və humanizm",
            "Satirik yumor",
            "Sadə insanın ləyaqəti",
            "Ailə və mənəvi dəyərlər",
            "Ədəbiyyatşünaslıq",
        ],
        "wiki_titles": {
            "az": "Mir Cəlal Paşayev",
            "en": "Mir Jalal Pashayev",
            "ru": "Пашаев, Мир Джалал Али оглы",
            "tr": "Mir Celal Paşayev",
        },
        "biography": (
            "Mir Cəlal Əli oğlu Paşayev 1908-ci il aprelin 26-da Cənubi Azərbaycanın Əndəbil kəndində anadan olmuş, uşaq yaşlarında ailəsi ilə birlikdə Gəncəyə köçmüşdür. Gəncə Pedaqoji Texnikumunu, daha sonra Kazan Şərq Pedaqoji İnstitutunu və Azərbaycan Dövlət Universitetinin aspiranturasını bitirmişdir. 1933-cü ildən ömrünün sonuna qədər Bakı Dövlət Universitetində dərs demiş, uzun illər Azərbaycan ədəbiyyatı kafedrasına rəhbərlik etmişdir.\n\n"
            "Ədəbiyyata 1920-ci illərin sonunda şeir və oçerklərlə gələn Mir Cəlal qısa müddətdə XX əsr Azərbaycan nəsrinin ən görkəmli ustadlarından birinə çevrilmişdir. Onun 'Dirilən adam', 'Bir gəncin manifesti', 'Açıq kitab', 'Yaşıdlarım' romanları, eləcə də 'Anket Anketov', 'Badam ağacları', 'Kəmtərovlar ailəsi' kimi yüzlərlə satirik və lirik hekayəsi geniş oxucu rəğbəti qazanmışdır.\n\n"
            "Mir Cəlal həm də böyük alim idi; onun Füzuli sənətkarlığı və XX əsr Azərbaycan ədəbiyyatı tarixinə dair fundamental tədqiqatları bu gün də ali məktəblərdə əsas dərslik kimi istifadə olunur. 1978-ci il sentyabrın 28-də Bakıda vəfat etmiş və Fəxri Xiyabanda dəfn olunmuşdur."
        ),
        "background": (
            "Mir Cəlalın yaradıcılığı XX əsrin mürəkkəb sosial-tarixi şəraitində formalaşmışdır. O, inqilabdan əvvəlki yoxsul Azərbaycan kəndinin və şəhər fəhlələrinin ağır məişətini, eyni zamanda yeni dövrdə yaranan bürokratizm, riyakarlıq və məmur biganəliyini dərindən bilirdi.\n\n"
            "Yazıçı bütün əsərlərində insan ləyaqətini, ana məhəbbətini, xalqın mənəvi saflığını uca tutmuş, səmimi və təbii bir üslubla zəhmətkeş insanların haqq səsini ədəbiyyata gətirmişdir."
        ),
        "works": [
            {
                "id": "bir-gencin-manifesti",
                "pdf_folder": "Bir_Gencin_Manifesti",
                "title": "Bir gəncin manifesti",
                "year": "1937–1939",
                "genre": "İctimai-psixoloji roman",
                "characters": [
                    "Sona",
                    "Mərdan",
                    "Bahar",
                    "Səməd",
                    "Yusif",
                    "Vahab",
                    "Mirhəsən",
                    "İngilis zabiti",
                ],
                "summary": (
                    "Roman XX əsrin əvvəllərində, ağır sosial bərabərsizlik və müharibə dövründə sadə azərbaycanlı ailəsinin — dul qadın Sonanın və onun iki oğlu Mərdanla Baharın, həmçinin kiçik qızının faciəli, lakin qürurlu həyat mübarizəsindən bəhs edir. Sona əri vəfat etdikdən sonra övladlarını böyütmək üçün gecə-gündüz əziyyət çəkir; ailənin yeganə qiymətli yadigarı olan 'Yusif və Züleyxa' xalçasını belə satmaq istəmir.\n\n"
                    "Böyük oğlu Mərdan Bakıya gedib fəhlə hərəkatına qoşulur, kiçik oğlu Bahar isə kənddə mülkədarların və yerli istismarçıların zülmünə qarşı çıxır. Sona nəhayət ağır ehtiyac üzündən xalçanı satmaq üçün bazara çıxaranda, ingilis zabiti bu milli sənət əsərini dəyər-dəyməzinə almaq və onu təhqir etmək istəyir. Sona isə aclığa dözməyə razı olur, lakin qürurunu və xalçanı yadelliyə vermir — 'İtə ataram, yada satmaram!' sözləri əsərin mənəvi zirvəsinə çevrilir.\n\n"
                    "Romanın sonunda Bahar inqilabi mübarizə yolunda həlak olur, lakin onun və Mərdanın apardığı ədalət mübarizəsi gənc nəslin azadlıq manifestinə çevrilir. Sona isə Azərbaycan ədəbiyyatında yenilməz ana qürurunun rəmzi kimi yadda qalır."
                ),
                "background": (
                    "Mir Cəlal bu romanı XX əsrin əvvəllərində Azərbaycan xalqının yaşadığı sosial ədalətsizliyi, yoxsul təbəqənin milli-mənəvi qürurunu və gənc nəslin azadlıq uğrunda oyanışını təsvir etmək üçün yazmışdır.\n\n"
                    "Əsərdəki xalça epizodu təkcə bir məişət detalı deyil, xalqın mənəvi sərvətini və ləyaqətini heç bir maddi çətinliyə qurban verməməsinin güclü bədii simvoludur."
                ),
            },
            {
                "id": "dirilen-adam",
                "pdf_folder": "Dirilen_Adam",
                "title": "Dirilən adam",
                "year": "1935–1936",
                "genre": "Sosial-psixoloji roman",
                "characters": [
                    "Qədir",
                    "Qumru",
                    "Bəkir bəy",
                    "Vəli bəy",
                    "Məşədi İslam",
                    "Səfər",
                    "Molla",
                ],
                "summary": (
                    "Romanın baş qəhrəmanı Qədir XX əsrin əvvəllərində Gəncəbasar kəndlərindən birində yaşayan sadə, sakit və zəhmətkeş bir kəndlidir. O, sevdiyi qız Qumru ilə ailə qurub halal zəhmətlə yaşamaq istəyir. Lakin kəndin zalım mülkədarı Bəkir bəy Qumruya göz dikir və Qədiri aradan götürmək üçün hər cür haqsızlığa əl atır.\n\n"
                    "Bəkir bəyin fitnəsi və polis məmurlarının köməyi ilə Qədir ağır döyülür, təhqir olunur və ölümcül vəziyyətdə atılır; kənddə hamı onun öldüyünü zənn edir. Lakin Qədir sağ qalır, Gəncəyə gedib fəhlə mühitinə düşür. Burada o, yalnız fiziki cəhətdən deyil, həm də mənəvi və siyasi cəhətdən 'dirilir': başa düşür ki, susmaq və itaət etmək zülmü daha da artırır.\n\n"
                    "Əsərin sonunda artıq qorxmaz və şüurlu bir mübarizə çevrilmiş Qədir kəndə qayıdır, Bəkir bəydən və onun əlaltılarından haqqını tələb edir, Qumruya qovuşur və kəndliləri öz hüquqları uğrunda birləşməyə səsləyir."
                ),
                "background": (
                    "Mir Cəlalın ilk romanı olan 'Dirilən adam' feodal-mülkədar zülmü altında əzilən sadə kəndlinin itaətkarlıqdan fəal mübarizliyə doğru keçdiyi psixoloji təkamülü göstərir.\n\n"
                    "Müəllifin çatdırmaq istədiyi əsas ideya budur ki, insanın əsl 'dirilməsi' onun qorxuya qalib gəlib öz şərəf və hüququnu müdafiə etməyə başladığı andır."
                ),
            },
        ],
    },
    {
        "id": "mirze-ibrahimov",
        "pdf_folder": "Mirze_Ibrahimov",
        "name": "Mirzə İbrahimov",
        "years": "1911–1993",
        "birthplace": "Eyvəq (Sərab mahalı, Cənubi Azərbaycan)",
        "period": "XX əsr nəsr və poeziyası",
        "role": "Xalq yazıçısı, dramaturq, akademik, ictimai-siyasi xadim",
        "initials": "Mİ",
        "quote": "Ana dilini və azadlıq arzusunu qəlbində yaşadan xalq gec-tez öz gələcək gününə qovuşacaqdır.",
        "themes": [
            "Cənubi Azərbaycan mövzusu",
            "Ana dili uğrunda mübarizə",
            "Milli azadlıq hərəkatı",
            "Sosial ədalət",
            "İctimai-siyasi nəsr",
        ],
        "wiki_titles": {
            "az": "Mirzə İbrahimov",
            "en": "Mirza Ibrahimov",
            "ru": "Ибрагимов, Мирза Аждар оглы",
            "tr": "Mirza İbrahimov",
        },
        "biography": (
            "Mirzə Əjdər oğlu İbrahimov 1911-ci il oktyabrın 15-də Cənubi Azərbaycanın Sərab mahalının Eyvəq kəndində yoxsul kəndli ailəsində anadan olmuşdur. Uşaq yaşlarında atası ilə birlikdə Bakıya — Balaxanı neft mədənlərinə işləməyə gəlmişdir. Gənc yaşlarında fəhləlik etməklə yanaşı təhsil almış, daha sonra SSRİ Elmlər Akademiyasının Şərqşünaslıq İnstitutunun aspiranturasını bitirərək filologiya elmləri doktoru və akademik adına layiq görülmüşdür.\n\n"
            "Ədəbi fəaliyyətə 1930-cu illərdə başlayan Mirzə İbrahimov 'Həyat', 'Məhəbbət', 'Kəndçi qızı' pyesləri, 'Gələcək gün', 'Böyük dayaq', 'Pərvanə' romanları və çoxsaylı hekayələri ilə XX əsr Azərbaycan ədəbiyyatının aparıcı simalarından birinə çevrilmişdir. 1941–1946-cı illərdə Cənubi Azərbaycanda baş verən milli-demokratik hərəkatda fəal iştirak etməsi onun yaradıcılığında dərin iz buraxmışdır.\n\n"
            "Dövlət xadimi kimi də böyük xidmətlər göstərən yazıçı Azərbaycan SSR Ali Soveti Rəyasət Heyətinin sədri olduğu dövrdə (1956) Azərbaycan dilinin dövlət dili kimi Konstitusiyada təsbit olunması uğrunda prinsipial mövqe tutmuşdur. 1993-cü il dekabrın 17-də Bakıda vəfat etmiş və Fəxri Xiyabanda dəfn olunmuşdur."
        ),
        "background": (
            "Mirzə İbrahimovun yaradıcılığının mərkəzində iki yerə bölünmüş Azərbaycanın ağrısı, Cənubi Azərbaycanda yaşayan soydaşlarımızın milli və sosial hüquqsuzluğu, ana dilinə qoyulan qadağalar və azadlıq uğrunda mübarizə dayanır.\n\n"
            "O, əsərləri vasitəsilə xalqın mənəvi bütövlüyünü qorumağa, zülm və ədalətsizliyə qarşı barışmaz mövqe formalaşdırmağa və oxucuda işıqlı sabaha inam oyatmağa çalışmışdır."
        ),
        "works": [
            {
                "id": "gelecek-gun",
                "pdf_folder": "Gelecek_Gun",
                "title": "Gələcək gün",
                "year": "1948",
                "genre": "İctimai-siyasi roman",
                "characters": [
                    "Firudin İbrahimli",
                    "Musa kişi",
                    "Səriyyə xala",
                    "Həsənəli",
                    "Hikmət İsfahani",
                    "Ərbab Rəhim",
                    "Rza şah məmurları",
                    "Fərhad",
                ],
                "summary": (
                    "Roman 1930-cu illərin sonu və 1940-cı illərin əvvəllərində Cənubi Azərbaycanda — Təbrizdə və ətraf kəndlərdə Rza şah diktaturası dövründə xalqın yaşadığı ağır zülmü və milli-demokratik oyanışı təsvir edir. Baş qəhrəman Firudin gənc, savadlı və vicdanlı bir müəllimdir. O, kəndli ailələrinin — xüsusilə Musa kişinin və Səriyyə xalanın ərbablar və jandarmlar tərəfindən necə istismar edildiyini, uşaqların doğma ana dilində təhsil almaqdan məhrum qoyulduğunu görür.\n\n"
                    "Firudin Tehranda yaşayan varlı və hiyləgər siyasətçi Hikmət İsfahaninin məkrli oyunları ilə üzləşir, lakin rüşvətə və təhdidlərə boyun əymir. O, gizli mübarizəyə qoşulur, fəhlələri, kəndliləri və ziyalıları milli hüquqlar, ana dili və demokratik islahatlar uğrunda birləşdirməyə çalışır. Bu yolda ağır həbslər, işgəncələr və itkilər yaşanır.\n\n"
                    "1941-ci ildə Rza şah rejiminin süqutu ilə xalqın azadlıq hərəkatı yeni vüsət alır. Romanın finalında bütün çətinliklərə baxmayaraq, Firudin və onun məsləkdaşları azad, ədalətli 'gələcək gün'ə olan sarsılmaz inamla mübarizəni davam etdirirlər."
                ),
                "background": (
                    "Mirzə İbrahimov 'Gələcək gün' romanını 1941–1946-cı illərdə Cənubi Azərbaycanda şahidi olduğu real tarixi hadisələr və 21 Azər hərəkatının təəssüratları əsasında yazmışdır.\n\n"
                    "Əsər SSRİ Dövlət Mükafatına layiq görülmüş, bir çox xarici dillərə tərcümə edilərək Cənubi Azərbaycan xalqının azadlıq və ana dili uğrunda mübarizəsini dünya ictimaiyyətinə çatdırmışdır."
                ),
            }
        ],
    },
    {
        "id": "mehemmedhuseyn-sehriyar",
        "pdf_folder": "Sehriyar",
        "name": "Məhəmmədhüseyn Şəhriyar",
        "years": "1906–1988",
        "birthplace": "Təbriz (uşaqlığı Xoşginab və Qayışqurşaq kəndlərində keçmişdir)",
        "period": "XX əsr nəsr və poeziyası",
        "role": "Şair, XX əsr Azərbaycan və İran poeziyasının klassiki",
        "initials": "MŞ",
        "quote": "Ana dilində yazılan misra xalqın qəlbinə birbaşa yol tapır və zamanın sınağından əbədi çıxır.",
        "themes": [
            "Vətən və uşaqlıq xatirələri",
            "Ana dili sevgisi",
            "Xalq folkloru və etnoqrafiyası",
            "Təbiət və kənd həyatı",
            "Milli birliyə çağırış",
        ],
        "wiki_titles": {
            "az": "Məhəmmədhüseyn Şəhriyar",
            "en": "Mohammad-Hossein Shahriar",
            "ru": "Шахрияр, Мухаммед Хусейн",
            "tr": "Muhammed Hüseyin Şehriyar",
        },
        "biography": (
            "Seyid Məhəmmədhüseyn Behcət Təbrizi (təxəllüsü Şəhriyar) 1906-cı ildə Təbriz şəhərində tanınmış hüquqşünas Hacı Mir Ağa Xoşginabinin ailəsində anadan olmuşdur. Uşaqlıq illərini anası Kövkəb xanımla birlikdə Təbriz yaxınlığındakı Xoşginab kəndində, Heydərbaba dağının ətəklərində keçirmişdir. İlk təhsilini Təbrizdə almış, daha sonra Tehrana gedərək Darülfünun məktəbində və Tibb Universitetində oxumuşdur.\n\n"
            "Gənclik illərində fars dilində yazdığı incə qəzəllərlə bütün İranda böyük şöhrət qazanmış, Hafiz Şirazi ənənələrinin ən güclü davamçısı kimi tanınmışdır. Lakin onun yaradıcılığının ən böyük zirvəsi 1954-cü ildə anasının xahişi ilə ana dilində — Azərbaycan türkcəsində qələmə aldığı 'Heydərbabaya salam' poeması olmuşdur.\n\n"
            "Şəhriyar bu əsəri ilə Cənubi Azərbaycanda ana dilində ədəbiyyatın qadağan olunduğu bir dövrdə milli poeziyaya yeni nəfəs vermiş, Şimali və Cənubi Azərbaycan ziyalıları arasında güclü mənəvi körpü qurmuşdur. 1988-ci il sentyabrın 18-də Tehranda vəfat etmiş və Təbrizdəki Şairlər Məqbərəsində (Məqbərətüş-şüəra) dəfn olunmuşdur."
        ),
        "background": (
            "XX əsrin ortalarında İranda Azərbaycan dilində məktəblərin və mətbuatın qadağan edilməsi, assimilyasiya siyasətinin güclənməsi milli kimlik üçün ciddi təhlükə yaradırdı. Hətta bir çox azərbaycanlı şairlər yalnız fars dilində yazmağa məcbur qalırdılar.\n\n"
            "Şəhriyarın ana dilinə qayıdışı sadəcə ədəbi hadisə deyil, böyük bir milli-mənəvi dirçəliş aktı idi. O, xalqın canlı danışıq dilini, bayatılarını, mərasimlərini və kənd məişətini yüksək sənət zirvəsinə qaldıraraq ana dilinin tükənməz gözəlliyini sübut etdi."
        ),
        "works": [
            {
                "id": "heyderbabaya-salam",
                "pdf_folder": "Heyderbabaya_Salam",
                "title": "Heydərbabaya salam",
                "year": "1954",
                "genre": "Lirik-epik poema",
                "characters": [
                    "Lirik qəhrəman (Şəhriyar)",
                    "Heydərbaba dağı (rəmzi obraz)",
                    "Ana (Kövkəb xanım)",
                    "Nənə",
                    "Mirzə Tağı",
                    "Məmmədsadıq",
                    "Xəlil",
                    "Rüstəm",
                    "Kənd uşaqları və ağsaqqalları",
                ],
                "summary": (
                    "İki hissədən ibarət olan (birinci hissə 76, ikinci hissə 49 bənd) bu ölməz lirik-epik poema şairin uşaqlığının keçdiyi Xoşginab kəndinin başı üstündə ucalan Heydərbaba dağına səmimi müraciəti ilə başlanır. Şair uzaqlardan doğma dağa salam göndərərək onun ətəyində keçən qayğısız uşaqlıq illərini, şimşək çaxmasını, sellərin axmasını, kəndin bulaqlarını və bağlarını canlı lövhələrlə xatırlayır.\n\n"
                    "Poemanın gedişində bütöv bir Azərbaycan kəndinin etnoqrafik mənzərəsi canlanır: Novruz bayramı çərşənbələri, şal sallamaq adəti, yumurta döyüşdürmək, toylar, qış gecələrində nənənin nağılları, kənd məktəbi, əkin-biçin mövsümü və qonşuların mehriban ünsiyyəti. Şair uşaqlıq dostlarını, qohumlarını və kəndin ağsaqqallarını adbaad yada salır.\n\n"
                    "İkinci hissədə isə illər sonra doğma kəndə qayıdan şairin dərin kədəri ifadə olunur: zaman hər şeyi dəyişib, əziz insanların çoxu dünyasını dəyişib, kənd əvvəlki qaynar həyatını itirib. Buna baxmayaraq, Heydərbaba dağı xalqın əbədi yaddaşı, dözümü və milli varlığının sarsılmaz simvolu kimi ucalmaqda davam edir."
                ),
                "background": (
                    "Şəhriyar bu poemanı anası Kövkəb xanımın 'Oğlum, fars dilində gözəl şeirlər yazırsan, amma elə bir şeir yaz ki, mən də oxuyub başa düşüm' istəyindən ilhamlanaraq yazmışdır. Əsər 1954-cü ildə Təbrizdə nəşr olunduğu gündən bütün türk dünyasında misilsiz əks-səda doğurmuşdur.\n\n"
                    "Poema təkcə uşaqlıq xatirəsi deyil, parçalanmış vətənin həsrəti, ana dilinin qüdrəti və xalqın mənəvi dəyərlərinin qorunması haqqında əbədi bir himndir."
                ),
            }
        ],
    },
    {
        "id": "ismayil-sixli",
        "pdf_folder": "Ismayil_Sixli",
        "name": "İsmayıl Şıxlı",
        "years": "1919–1995",
        "birthplace": "İkinci Şıxlı (Qazax rayonu)",
        "period": "XX əsr nəsr və poeziyası",
        "role": "Xalq yazıçısı, ədəbiyyatşünas, ictimai xadim",
        "initials": "İŞ",
        "quote": "Zaman dəyişəndə insanın əsl sınağı mərdliyini itirmədən yeni dövrün həqiqətini dərk etməkdir.",
        "themes": [
            "Tarixi-psixoloji nəsr",
            "Köhnəliklə yeniliyin toqquşması",
            "Mərdlik və şərəf kodeksi",
            "Maarifçilik və Qori seminariyası",
            "Xalq xarakteri",
        ],
        "wiki_titles": {
            "az": "İsmayıl Şıxlı",
            "en": "Ismayil Shykhly",
            "ru": "Шихлы, Исмаил Кахраман оглы",
            "tr": "İsmail Şıhlı",
        },
        "biography": (
            "İsmayıl Qəhrəman oğlu Şıxlı 1919-cu il martın 22-də Qazax rayonunun İkinci Şıxlı kəndində müəllim ailəsində anadan olmuşdur. 1936-cı ildə Qazax Pedaqoji Texnikumunu, 1941-ci ildə isə Azərbaycan Dövlət Pedaqoji İnstitutunun dil və ədəbiyyat fakültəsini bitirmişdir. İkinci Dünya müharibəsində ön cəbhədə — Şimali Qafqazdan Şərqi Prussiyaya qədər döyüş yolu keçmiş, orden və medallarla təltif olunmuşdur.\n\n"
            "Müharibədən sonra pedaqoji və elmi fəaliyyətlə məşğul olmuş, uzun illər Azərbaycan Dövlət Pedaqoji İnstitutunda xarici ədəbiyyat kafedrasının müdiri işləmişdir. Yaradıcılığa müharibə mövzulu 'Cəbhə yolları' və 'Ayrılan yollar' əsərləri ilə başlayan yazıçı, 1962–1968-ci illərdə qələmə aldığı 'Dəli Kür' romanı ilə Azərbaycan ədəbiyyatının ən yüksək zirvələrindən birini fəth etmişdir.\n\n"
            "Ömrünün son illərində 'Ölən dünyam' romanını yazan, Azərbaycan Yazıçılar Birliyinin sədri və millət vəkili kimi ictimai proseslərdə prinsipiallıq göstərən İsmayıl Şıxlı 1995-ci il iyulun 26-da Bakıda vəfat etmiş və Fəxri Xiyabanda dəfn olunmuşdur."
        ),
        "background": (
            "1960-cı illər Azərbaycan ədəbiyyatında ideoloji qəliblərdən uzaqlaşaraq insan xarakterinin mürəkkəbliyinə, milli köklərə və tarixi yaddaşa qayıdış dövrü idi. İsmayıl Şıxlı bu dövrdə XIX əsrin sonlarında Azərbaycan kəndində baş verən mənəvi və sosial dönüşü — köhnə feodal-patriarxal dəyərlərlə yeni maarifçilik hərəkatının toqquşmasını dərindən tədqiq etmişdir.\n\n"
            "Onun əsərləri sadəcə tarixi təsvir deyil, xalqın mərdlik, qürur və şərəf kodeksinin yeni zamanın tələbləri qarşısında keçdiyi dramatik sınağın bədii fəlsəfəsidir."
        ),
        "works": [
            {
                "id": "deli-kur",
                "pdf_folder": "Deli_Kur",
                "title": "Dəli Kür",
                "year": "1962–1968",
                "genre": "Tarixi-psixoloji roman",
                "characters": [
                    "Cahandar ağa",
                    "Şamxal",
                    "Əşrəf",
                    "Zərnigar",
                    "Mələk",
                    "Allahyar",
                    "Əhməd",
                    "Rus Əhməd",
                    "Çernyayevski",
                    "Molla Sadıq",
                ],
                "summary": (
                    "Roman XIX əsrin sonlarında Kür çayı sahilindəki Göytəpə kəndində baş verən hadisələri və iki böyük tarixi xətti — köhnə patriarxal dünyanın əzəmətli nümayəndəsi Cahandar ağanın faciəsini və Qori Müəllimlər Seminariyası ilə başlayan yeni maarifçilik hərəkatını paralel şəkildə təsvir edir.\n\n"
                    "Cahandar ağa mərd, qürurlu, sözükeçən, lakin köhnə bəy-ağa qaydalarına sərt şəkildə bağlı bir insandır. O, kəndli Allahyarın arvadı Mələyi qaçıraraq öz evinə gətirir, bu isə ailə daxilində və kənddə böyük gərginlik yaradır. Böyük oğlu Şamxal atasının iradəsinə qarşı çıxaraq evi tərk edir, kiçik oğlu Əşrəf isə Qori seminariyasına gedərək yeni, maarifçi bir dünyagörüşü qazanır.\n\n"
                    "Zaman dəyişdikcə Cahandar ağa öz dünyasının — köhnə ağalıq nizamının süquta uğradığını hiss edir. Çar məmurları ilə qarşıdurma, ailədaxili parçalanma və dəyişən cəmiyyətlə barışa bilməməsi onu faciəvi sona aparır. Finalda Cahandar ağa qürurunu sındırmadan həlak olur, lakin onun oğlu Əşrəf və digər gənc ziyalılar kənddə yeni, işıqlı həyatın — məktəbin və elmin əsasını qoyurlar."
                ),
                "background": (
                    "İsmayıl Şıxlı 'Dəli Kür' romanında ilk dəfə olaraq Azərbaycan ədəbiyyatında mülkədar-ağa obrazına birtərəfli ideoloji baxışdan uzaqlaşaraq, Cahandar ağanı bütün ziddiyyətləri, mərdliyi və tarixi faciəsi ilə canlı bir insan kimi təqdim etmişdir.\n\n"
                    "Roman eyni zamanda Qori Müəllimlər Seminariyasının Azərbaycan ziyalılarının yetişməsindəki misilsiz rolunu və xalqın cəhalətdən maarifə doğru keçdiyi çətin yolu bədii dillə əbədiləşdirir."
                ),
            }
        ],
    },
]

# ---------------------------------------------------------------------------
# Köməkçi funksiyalar və PDF qovluqlarının idarə olunması
# ---------------------------------------------------------------------------


def _safe_folder_name(text: str) -> str:
    trans = str.maketrans(
        {
            "ə": "e",
            "Ə": "E",
            "ı": "i",
            "İ": "I",
            "ö": "o",
            "Ö": "O",
            "ü": "u",
            "Ü": "U",
            "ğ": "g",
            "Ğ": "G",
            "ş": "s",
            "Ş": "S",
            "ç": "c",
            "Ç": "C",
        }
    )
    cleaned = text.translate(trans)
    cleaned = re.sub(r"[^A-Za-z0-9_\-]+", "_", cleaned).strip("_")
    return cleaned or "folder"


def get_work_pdf_dir(author: Dict[str, Any], work: Dict[str, Any]) -> Path:
    author_dir_name = author.get("pdf_folder") or _safe_folder_name(author["name"])
    work_dir_name = work.get("pdf_folder") or _safe_folder_name(work["title"])
    return PDF_ROOT_DIR / author_dir_name / work_dir_name


def ensure_pdf_folders() -> None:
    try:
        PDF_ROOT_DIR.mkdir(parents=True, exist_ok=True)
        for author in AUTHORS_DATA:
            for work in author.get("works", []):
                work_dir = get_work_pdf_dir(author, work)
                work_dir.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        print(f"[XƏBƏRDARLIQ] PDF qovluqları yaradılarkən xəta: {exc}")


def list_work_pdfs(author: Dict[str, Any], work: Dict[str, Any]) -> List[Path]:
    try:
        work_dir = get_work_pdf_dir(author, work)
        if not work_dir.exists():
            work_dir.mkdir(parents=True, exist_ok=True)
            return []
        return sorted(
            [p for p in work_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"],
            key=lambda p: p.name.lower(),
        )
    except Exception:
        return []


def find_author(author_id: str) -> Optional[Dict[str, Any]]:
    for author in AUTHORS_DATA:
        if author["id"] == author_id:
            return author
    return None


def find_work_by_id(work_id: str) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    for author in AUTHORS_DATA:
        for work in author.get("works", []):
            if work["id"] == work_id:
                return author, work
    return None, None


def find_work(author_id: str, work_id: str) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    author = find_author(author_id)
    if not author:
        return None, None
    for work in author.get("works", []):
        if work["id"] == work_id:
            return author, work
    return author, None


def build_default_quiz(author: Dict[str, Any], work: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Əgər əsərin öz quiz sahəsi yoxdursa, avtomatik 3 suallıq tədris quizi yaradır."""
    if work.get("quiz"):
        return work["quiz"]

    other_authors = [a["name"] for a in AUTHORS_DATA if a["id"] != author["id"]]
    other_genres = [
        w["genre"]
        for a in AUTHORS_DATA
        for w in a.get("works", [])
        if w["genre"] != work["genre"]
    ]
    other_years = [
        w["year"]
        for a in AUTHORS_DATA
        for w in a.get("works", [])
        if w["year"] != work["year"]
    ]

    q1_opts = [author["name"]] + list(dict.fromkeys(other_authors))[:3]
    q2_opts = [work["genre"]] + list(dict.fromkeys(other_genres))[:3]
    q3_opts = [work["year"]] + list(dict.fromkeys(other_years))[:3]

    return [
        {
            "question": f"«{work['title']}» əsərinin müəllifi kimdir?",
            "options": q1_opts,
            "answer": 0,
        },
        {
            "question": f"«{work['title']}» əsərinin ədəbi janrı hansıdır?",
            "options": q2_opts,
            "answer": 0,
        },
        {
            "question": f"«{work['title']}» əsəri hansı ildə qələmə alınmış (və ya nəşr edilmiş)dir?",
            "options": q3_opts,
            "answer": 0,
        },
    ]


def enrich_work(author: Dict[str, Any], work: Dict[str, Any]) -> Dict[str, Any]:
    w = dict(work)
    work_dir = get_work_pdf_dir(author, work)
    pdf_files = list_work_pdfs(author, work)
    try:
        rel_folder = str(work_dir.relative_to(BASE_DIR)).replace("\\", "/")
    except ValueError:
        rel_folder = str(work_dir).replace("\\", "/")

    summary_text = work.get("summary", "")
    w["author_id"] = author["id"]
    w["author_name"] = author["name"]
    w["period"] = author["period"]
    w["excerpt"] = (summary_text[:170].rstrip() + "...") if len(summary_text) > 170 else summary_text
    w["quiz"] = build_default_quiz(author, work)
    w["pdf_folder_path"] = rel_folder
    w["has_custom_pdf"] = len(pdf_files) > 0
    w["pdf_files"] = [
        {
            "name": p.name,
            "size_kb": round(p.stat().st_size / 1024, 1),
            "url": f"/api/pdf/{author['id']}/{work['id']}/{urllib.parse.quote(p.name)}",
            "download_url": f"/api/pdf/{author['id']}/{work['id']}/{urllib.parse.quote(p.name)}?download=1",
        }
        for p in pdf_files
    ]
    w["pdf_url"] = f"/api/pdf/{author['id']}/{work['id']}?download=1"
    w["pdf_view_url"] = f"/api/pdf/{author['id']}/{work['id']}"
    return w


def enrich_author(author: Dict[str, Any]) -> Dict[str, Any]:
    enriched = dict(author)
    enriched["portrait_url"] = f"/api/portrait/{author['id']}"
    enriched_works = [enrich_work(author, w) for w in author.get("works", [])]
    enriched["works"] = enriched_works
    enriched["works_count"] = len(enriched_works)
    return enriched


def get_all_works_enriched() -> List[Dict[str, Any]]:
    works: List[Dict[str, Any]] = []
    for author in AUTHORS_DATA:
        for work in author.get("works", []):
            works.append(enrich_work(author, work))

    def _sort_key(item: Dict[str, Any]) -> int:
        m = re.search(r"\d{4}", str(item.get("year", "")))
        return int(m.group(0)) if m else 9999

    return sorted(works, key=_sort_key)


# ---------------------------------------------------------------------------
# Portret yükləmə və keşləmə (Wikipedia + SVG fallback)
# ---------------------------------------------------------------------------

_portrait_lock = threading.Lock()


def _fetch_json(url: str, timeout: int = 5) -> Optional[Dict[str, Any]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return None


def _fetch_bytes(url: str, timeout: int = 6) -> Tuple[Optional[bytes], Optional[str]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()
            return resp.read(), ctype
    except Exception:
        return None, None


def _get_wiki_portrait(author: Dict[str, Any]) -> Tuple[Optional[bytes], Optional[str]]:
    wiki_titles = author.get("wiki_titles", {})
    for lang, title in wiki_titles.items():
        encoded = urllib.parse.quote(title.replace(" ", "_"))
        api_url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded}"
        data = _fetch_json(api_url)
        if not data:
            continue
        thumb = data.get("thumbnail", {}).get("source") or data.get("originalimage", {}).get("source")
        if thumb:
            img_bytes, ctype = _fetch_bytes(thumb)
            if img_bytes and ctype and ctype.startswith("image/"):
                return img_bytes, ctype
    return None, None


def _svg_fallback(initials: str, name: str) -> bytes:
    safe_init = xml_escape(initials)
    safe_name = xml_escape(name)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="500" viewBox="0 0 400 500">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#2c1e16"/>
      <stop offset="100%" stop-color="#5c3d2e"/>
    </linearGradient>
  </defs>
  <rect width="400" height="500" fill="url(#bg)"/>
  <circle cx="200" cy="210" r="95" fill="rgba(255,248,235,0.12)" stroke="#d4af37" stroke-width="2"/>
  <text x="200" y="228" font-family="Georgia, serif" font-size="64" font-weight="bold" fill="#f5e6c8" text-anchor="middle">{safe_init}</text>
  <text x="200" y="360" font-family="Georgia, serif" font-size="20" fill="#e6d2b5" text-anchor="middle">{safe_name}</text>
</svg>"""
    return svg.encode("utf-8")


def get_cached_portrait(author: Dict[str, Any]) -> Tuple[bytes, str]:
    try:
        author_id = author["id"]
        for ext, mime in ((".jpg", "image/jpeg"), (".png", "image/png"), (".webp", "image/webp")):
            cached = CACHE_DIR / f"{author_id}{ext}"
            if cached.exists() and cached.stat().st_size > 0:
                return cached.read_bytes(), mime

        with _portrait_lock:
            for ext, mime in ((".jpg", "image/jpeg"), (".png", "image/png"), (".webp", "image/webp")):
                cached = CACHE_DIR / f"{author_id}{ext}"
                if cached.exists() and cached.stat().st_size > 0:
                    return cached.read_bytes(), mime

            img_bytes, ctype = _get_wiki_portrait(author)
            if img_bytes and ctype:
                ext = ".png" if "png" in ctype else (".webp" if "webp" in ctype else ".jpg")
                try:
                    (CACHE_DIR / f"{author_id}{ext}").write_bytes(img_bytes)
                except Exception:
                    pass
                return img_bytes, ctype
    except Exception:
        pass

    return _svg_fallback(author.get("initials", "AZ"), author.get("name", "")), "image/svg+xml"


# ---------------------------------------------------------------------------
# PDF Generasiyası (ReportLab + Minimal Fallback)
# ---------------------------------------------------------------------------

_PDF_FONT_REGULAR = "Helvetica"
_PDF_FONT_BOLD = "Helvetica-Bold"


def _register_unicode_fonts() -> None:
    if not REPORTLAB_AVAILABLE:
        return
    global _PDF_FONT_REGULAR, _PDF_FONT_BOLD
    candidates = [
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\DejaVuSans.ttf", r"C:\Windows\Fonts\DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ]
    for reg_path, bold_path in candidates:
        if os.path.exists(reg_path):
            try:
                pdfmetrics.registerFont(TTFont("AzRegular", reg_path))
                _PDF_FONT_REGULAR = "AzRegular"
                if os.path.exists(bold_path):
                    pdfmetrics.registerFont(TTFont("AzBold", bold_path))
                    _PDF_FONT_BOLD = "AzBold"
                else:
                    _PDF_FONT_BOLD = "AzRegular"
                return
            except Exception:
                continue


def _build_minimal_ascii_pdf(title: str, subtitle: str) -> bytes:
    """ReportLab quraşdırılmadıqda belə etibarlı PDF faylı qaytarır."""
    trans = str.maketrans("əƏıİöÖüÜğĞşŞçÇ", "eEiIoOuUgGsScC")
    safe_title = re.sub(r"[^\x20-\x7E]", "", title.translate(trans))[:80]
    safe_sub = re.sub(r"[^\x20-\x7E]", "", subtitle.translate(trans))[:90]
    stream = f"BT /F1 18 Tf 50 760 Td ({safe_title}) Tj /F1 12 Tf 0 -28 Td ({safe_sub}) Tj ET".encode("ascii")
    objects = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def generate_work_pdf_bytes(author: Dict[str, Any], work: Dict[str, Any]) -> bytes:
    if not REPORTLAB_AVAILABLE:
        return _build_minimal_ascii_pdf(work["title"], f"{author['name']} ({work['year']})")

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=22 * mm,
        rightMargin=22 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title=work["title"],
        author=author["name"],
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "AzTitle",
        parent=styles["Title"],
        fontName=_PDF_FONT_BOLD,
        fontSize=20,
        leading=26,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#2c1e16"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "AzSubtitle",
        parent=styles["Normal"],
        fontName=_PDF_FONT_REGULAR,
        fontSize=12,
        leading=16,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#6b4f3b"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "AzH2",
        parent=styles["Heading2"],
        fontName=_PDF_FONT_BOLD,
        fontSize=13,
        leading=18,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#3e2723"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "AzBody",
        parent=styles["Normal"],
        fontName=_PDF_FONT_REGULAR,
        fontSize=10.5,
        leading=16,
        alignment=TA_JUSTIFY,
        textColor=colors.HexColor("#1f1f1f"),
        spaceAfter=8,
    )

    story: List[Any] = []
    story.append(Paragraph(xml_escape(work["title"]), title_style))
    story.append(
        Paragraph(
            xml_escape(f"{author['name']} ({author['years']}) • {work['year']} • {work['genre']}"),
            subtitle_style,
        )
    )
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#c8a97e"), spaceAfter=12))

    meta_data = [
        ["Müəllif", author["name"]],
        ["Dövr", author["period"]],
        ["Yazılma tarixi", work["year"]],
        ["Janr", work["genre"]],
        ["Əsas obrazlar", ", ".join(work.get("characters", []))],
    ]
    table_rows = [
        [
            Paragraph(f"<b>{xml_escape(k)}</b>", body_style),
            Paragraph(xml_escape(v), body_style),
        ]
        for k, v in meta_data
    ]
    tbl = Table(table_rows, colWidths=[38 * mm, 128 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f7f1e5")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dccbb1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Əsərin qısa məzmunu", h2_style))
    for para in work.get("summary", "").split("\n\n"):
        if para.strip():
            story.append(Paragraph(xml_escape(para.strip()), body_style))

    story.append(Paragraph("Tarixi-ədəbi kontekst və ideya", h2_style))
    for para in work.get("background", "").split("\n\n"):
        if para.strip():
            story.append(Paragraph(xml_escape(para.strip()), body_style))

    doc.build(story)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Global Xəta İdarəetməsi (API üçün JSON cavabı)
# ---------------------------------------------------------------------------


@app.errorhandler(Exception)
def handle_unexpected_error(err: Exception):
    traceback.print_exc()
    status = getattr(err, "code", 500) or 500
    return jsonify({"error": str(err), "status": status}), status


# ---------------------------------------------------------------------------
# Flask Routes (Frontend ilə 100% uyğunlaşdırılmış)
# ---------------------------------------------------------------------------


@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.route("/api/quotes")
def api_quotes() -> Response:
    try:
        return jsonify({"quotes": QUOTES})
    except Exception as exc:
        return jsonify({"quotes": [], "error": str(exc)}), 500


@app.route("/api/authors")
def api_authors() -> Response:
    try:
        authors = [enrich_author(a) for a in AUTHORS_DATA]
        total_works = sum(len(a.get("works", [])) for a in AUTHORS_DATA)
        return jsonify(
            {
                "authors": authors,
                "periods": PERIODS,
                "stats": {
                    "authors_count": len(authors),
                    "works_count": total_works,
                },
            }
        )
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500


@app.route("/api/authors/<author_id>")
@app.route("/api/author/<author_id>")
def api_author_detail(author_id: str) -> Response:
    try:
        author = find_author(author_id)
        if not author:
            return jsonify({"error": "Yazıçı tapılmadı."}), 404
        return jsonify(enrich_author(author))
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500


@app.route("/api/works")
def api_works() -> Response:
    try:
        works = get_all_works_enriched()
        return jsonify({"works": works, "count": len(works)})
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500


@app.route("/api/works/<work_id>")
def api_work_detail(work_id: str) -> Response:
    try:
        author, work = find_work_by_id(work_id)
        if not author or not work:
            return jsonify({"error": "Əsər tapılmadı."}), 404
        return jsonify(enrich_work(author, work))
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500


@app.route("/api/data")
def api_data() -> Response:
    authors = [enrich_author(a) for a in AUTHORS_DATA]
    works = get_all_works_enriched()
    return jsonify(
        {
            "periods": PERIODS,
            "quotes": QUOTES,
            "authors": authors,
            "works": works,
            "stats": {
                "authors_count": len(authors),
                "works_count": len(works),
            },
        }
    )


@app.route("/api/portrait/<author_id>")
def api_portrait(author_id: str) -> Response:
    author = find_author(author_id)
    if not author:
        return Response(_svg_fallback("AZ", "Tapılmadı"), mimetype="image/svg+xml", status=404)
    data, mime = get_cached_portrait(author)
    return Response(data, mimetype=mime, headers={"Cache-Control": "public, max-age=86400"})


@app.route("/api/pdf/<author_id>/<work_id>")
@app.route("/api/pdf/<author_id>/<work_id>/<path:filename>")
@app.route("/pdf/<author_id>/<work_id>")
def api_work_pdf(author_id: str, work_id: str, filename: Optional[str] = None) -> Response:
    try:
        author, work = find_work(author_id, work_id)
        if not author or not work:
            return jsonify({"error": "Əsər tapılmadı."}), 404

        as_attachment = request.args.get("download", "").lower() in ("1", "true", "yes")
        pdf_files = list_work_pdfs(author, work)

        if pdf_files:
            chosen: Optional[Path] = None
            if filename:
                for p in pdf_files:
                    if p.name == filename:
                        chosen = p
                        break
                if chosen is None:
                    return jsonify({"error": "Göstərilən PDF faylı tapılmadı."}), 404
            else:
                chosen = pdf_files[0]

            return send_file(
                chosen,
                mimetype="application/pdf",
                as_attachment=as_attachment,
                download_name=chosen.name,
            )

        pdf_bytes = generate_work_pdf_bytes(author, work)
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=as_attachment,
            download_name=f"{work['id']}.pdf",
        )
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"error": f"PDF yaradılarkən xəta baş verdi: {exc}"}), 500


@app.route("/api/pdf/<work_id>")
def api_work_pdf_short(work_id: str) -> Response:
    """Qısa /api/pdf/<work_id> formatını da dəstəkləyir."""
    author, work = find_work_by_id(work_id)
    if not author or not work:
        return jsonify({"error": "Əsər tapılmadı."}), 404
    return api_work_pdf(author["id"], work["id"])


# ---------------------------------------------------------------------------
# Başlanğıc
# ---------------------------------------------------------------------------

_register_unicode_fonts()
ensure_pdf_folders()

if __name__ == "__main__":
    print(f"PDF qovluqları hazırdır: {PDF_ROOT_DIR}")
    app.run(host="127.0.0.1", port=5000, debug=True)