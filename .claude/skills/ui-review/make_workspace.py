"""Make a workspace for reviewing InviteKit's interface with realistic data.

    python .claude/skills/ui-review/make_workspace.py FOLDER [--make] [--guests 300] [--world]

FOLDER/projects/patel-wedding   the showcase card with a long guest list: Gujarati and English names,
                                very long names, guests with no number, a wrong number, a shared
                                number. With --make: every card made, then three names changed (so
                                three cards are out of date) and a send log with some guests sent,
                                one skipped and one not on WhatsApp.
FOLDER/projects/new-invitation  the card and nothing else, for the empty states.

With --world the wedding is "A & B wedding" (FOLDER/projects/a-and-b-wedding) and its guests come
from all over the world: names in more than 30 languages and scripts (Hindi, Arabic, Chinese,
Spanish, Tamil, Russian, Japanese, Urdu, Hebrew, Thai, Amharic…), each with a city and a phone
number from their own country, and the card's fonts chosen automatically. The README's pictures
are taken from it.

The folder is replaced if it was made by this script before; any other existing folder is refused.
"""

from __future__ import annotations

import argparse
import csv
import random
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SHOWCASE = REPO / "examples" / "showcase"
MARK = ".invitekit-review-workspace"

FIRST_GU = ["રમેશભાઈ", "મનોજભાઇ", "કિરણબેન", "હિતેશભાઈ", "જ્યોત્સ્નાબેન", "પ્રવીણભાઈ", "નિલેશભાઈ",
            "ભાવનાબેન", "દિનેશભાઈ", "ઉર્વશીબેન", "ધર્મેન્દ્રભાઈ", "સ્મિતાબેન"]
LAST_GU = ["પટેલ", "શાહ", "દેસાઈ", "મહેતા", "ત્રિવેદી", "જોશી", "પંડ્યા", "ઠક્કર", "ચૌહાણ"]
FIRST_EN = ["Asha", "Bharat", "Chirag", "Divya", "Esha", "Farhan", "Gita", "Hiren", "Ishaan", "Jaya",
            "Kunal", "Leela", "Mihir", "Nisha", "Om", "Priya", "Rahul", "Sneha", "Tejas", "Vidhi",
            "Aarav", "Bhumi", "Dev", "Hetal", "Jignesh", "Komal", "Maya", "Neel", "Pooja", "Yash"]
LAST_EN = ["Patel", "Shah", "Desai", "Mehta", "Trivedi", "Joshi", "Pandya", "Thakkar", "Chauhan"]
CITIES = ["Surat", "Rajkot", "Ahmedabad", "Vadodara", "Bhavnagar", "London", "Leicester", "Nairobi",
          "Toronto", "Edison"]
LONG = ["Dr. Alexander Montgomery-Fitzgerald", "શ્રી ધર્મેન્દ્રભાઈ જયંતીલાલ ત્રિવેદી અને પરિવાર",
        "Smt. Jyotsnaben Pravinchandra Mehta-Thakkar"]


# --world: a guest list from many countries. Each entry: language, names (or first names and
# surnames to combine), cities, and the country calling code with the first digits and length of
# a mobile number there.
WORLD = [
    ("Hindi", ["आरती", "राजेश", "सुनीता", "अमित", "प्रिया", "विकास", "नेहा", "संजय"],
     ["शर्मा", "वर्मा", "गुप्ता", "सिंह", "यादव", "मिश्रा"], ["Delhi", "Jaipur", "Lucknow", "Varanasi"], ("91", "9", 10)),
    ("Arabic", ["فاطمة", "محمد", "ليلى", "يوسف", "مريم"], ["حداد", "منصور", "خوري", "الحسيني"],
     ["Dubai", "Abu Dhabi"], ("971", "5", 9)),
    ("Chinese", ["王小明", "李华", "张伟", "陈美丽", "刘洋", "黄静"], None, ["Shanghai", "Beijing"], ("86", "13", 11)),
    ("Spanish", ["Ana García", "José Martínez", "Lucía Fernández", "Carlos Ruiz"], None,
     ["Madrid", "Sevilla"], ("34", "6", 9)),
    ("Tamil", ["லக்ஷ்மி", "முருகன்", "கார்த்திக்", "மீனா", "செல்வி", "அருண்"],
     ["ஸ்ரீநிவாசன்", "ராமன்", "சுப்பிரமணியம்", "கிருஷ்ணன்"], ["Chennai", "Madurai", "Coimbatore"], ("91", "9", 10)),
    ("Russian", ["Анна Петрова", "Иван Смирнов", "Ольга Иванова", "Дмитрий Соколов"], None,
     ["Moscow", "Kazan"], ("7", "9", 10)),
    ("Japanese", ["山田 花子", "佐藤 健", "鈴木 さくら", "高橋 大輔"], None, ["Tokyo", "Osaka"], ("81", "90", 10)),
    ("Swahili", ["Wanjiru Kamau", "Otieno Odhiambo", "Amina Mwangi"], None, ["Nairobi", "Mombasa"], ("254", "7", 9)),
    ("Bengali", ["অনন্যা", "সৌরভ", "রিয়া", "অর্জুন", "তানিয়া"], ["চক্রবর্তী", "বসু", "মুখার্জি", "দাস"],
     ["Kolkata", "Siliguri"], ("91", "9", 10)),
    ("Korean", ["김민준", "이서연", "박지훈", "최유나"], None, ["Seoul", "Busan"], ("82", "10", 10)),
    ("Hebrew", ["שרה כהן", "דוד לוי", "נועה מזרחי"], None, ["Tel Aviv", "Haifa"], ("972", "5", 9)),
    ("Portuguese", ["João Silva", "Mariana Costa", "Beatriz Souza"], None, ["São Paulo", "Lisboa"], ("55", "119", 11)),
    ("Thai", ["สมศรี ใจดี", "อนันต์ ศรีสุข", "มาลี วงศ์ไทย"], None, ["Bangkok", "Chiang Mai"], ("66", "8", 9)),
    ("Urdu", ["عائشہ", "عمران", "فاطمہ", "زینب"], ["خان", "قریشی", "صدیقی"], ["Lahore", "Karachi"], ("92", "3", 10)),
    ("Greek", ["Ελένη Παπαδοπούλου", "Νίκος Γεωργίου"], None, ["Athens", "Thessaloniki"], ("30", "69", 10)),
    ("Gujarati", FIRST_GU, LAST_GU, ["Ahmedabad", "Surat", "Rajkot"], ("91", "9", 10)),
    ("French", ["Élodie Dubois", "François Lefèvre", "Chloé Martin"], None, ["Paris", "Lyon"], ("33", "6", 9)),
    ("Telugu", ["లక్ష్మి", "శ్రీనివాస్", "రవి", "అనిత", "కిరణ్"], ["రెడ్డి", "నాయుడు", "రావు"],
     ["Hyderabad", "Vijayawada"], ("91", "9", 10)),
    ("Turkish", ["Elif Yılmaz", "Şükrü Öztürk", "Zeynep Kaya"], None, ["İstanbul", "Ankara"], ("90", "5", 10)),
    ("Punjabi", ["ਹਰਪ੍ਰੀਤ", "ਗੁਰਪ੍ਰੀਤ", "ਮਨਦੀਪ", "ਜਸਪ੍ਰੀਤ"], ["ਕੌਰ", "ਸਿੰਘ", "ਗਿੱਲ"],
     ["Amritsar", "Ludhiana"], ("91", "9", 10)),
    ("Vietnamese", ["Nguyễn Thị Hương", "Trần Văn Minh", "Lê Thu Hà"], None, ["Hà Nội", "Đà Nẵng"], ("84", "9", 9)),
    ("German", ["Jürgen Müller", "Sophie Schäfer"], None, ["Berlin", "München"], ("49", "15", 11)),
    ("Malayalam", ["അനു", "അർജുൻ", "മീര", "ശ്രീജിത്ത്"], ["നായർ", "മേനോൻ", "പിള്ള"], ["Kochi", "Kozhikode"],
     ("91", "9", 10)),
    ("Persian", ["مریم حسینی", "علی رضایی"], None, ["Tehran", "Shiraz"], ("98", "9", 10)),
    ("Kannada", ["ಅನನ್ಯ", "ಕಿರಣ್", "ಸುಮಾ", "ರಾಘವ"], ["ಹೆಗ್ಡೆ", "ಶೆಟ್ಟಿ", "ಗೌಡ"], ["Bengaluru", "Mysuru"],
     ("91", "9", 10)),
    ("Yoruba", ["Adébáyọ̀ Ọlágúnjú", "Funmilayọ Adéyẹmí"], None, ["Lagos", "Ibadan"], ("234", "80", 10)),
    ("Marathi", ["स्नेहा", "अनिकेत", "ज्ञानेश्वरी", "मंगेश"], ["कुलकर्णी", "देशपांडे", "पाटील"], ["Pune", "Mumbai"],
     ("91", "9", 10)),
    ("Amharic", ["አበበች ተሰማ", "ዮሐንስ ገብሬ"], None, ["Addis Ababa"], ("251", "9", 9)),
    ("Sinhala", ["නිමාලි පෙරේරා", "කසුන් සිල්වා"], None, ["Colombo", "Kandy"], ("94", "7", 9)),
    ("English", ["Emily Clarke", "James O'Connor", "Grace Thompson", "Oliver Bennett"], None,
     ["London", "Manchester"], ("44", "7", 10)),
    ("English (North America)", ["Michael Johnson", "Jessica Brown", "Sophia Patel"], None,
     ["New York", "Toronto"], ("1", "2", 10)),
    ("Odia", ["ଲକ୍ଷ୍ମୀପ୍ରିୟା", "ସୌମ୍ୟ", "ସୁଧାଂଶୁ"], ["ମହାପାତ୍ର", "ମିଶ୍ର"], ["Bhubaneswar"], ("91", "9", 10)),
    ("Nepali", ["सीता श्रेष्ठ", "राम थापा"], None, ["Kathmandu", "Pokhara"], ("977", "98", 10)),
    ("Polish", ["Łucja Wiśniewska", "Tomasz Kowalski"], None, ["Warszawa", "Kraków"], ("48", "5", 9)),
    ("Assamese", ["ৰূপজ্যোতি বৰুৱা", "অনুপম গগৈ"], None, ["Guwahati"], ("91", "9", 10)),
]
WORLD_LONG = ["Dr. Alexander Montgomery-Fitzgerald", "عبد الرحمن بن محمد بن عبد الله الحسيني",
              "திருமதி லக்ஷ்மிப்ரியா ஸ்ரீநிவாசன் ராமநாதன்"]


def world_rows(count: int, seed: int = 7) -> list[list[str]]:
    """Guests from all over the world: the first one from each language in turn, then the rest."""
    rng = random.Random(seed)
    pools = []
    for _lang, names, surnames, cities, phone in WORLD:
        people = [f"{f} {s}" for f in names for s in surnames] if surnames else list(names)
        rng.shuffle(people)
        pools.append((people, cities, phone))

    def number(code: str, start: str, length: int) -> str:
        digits = start + "".join(str(rng.randrange(10)) for _ in range(length - len(start)))
        return digits if code == "91" and rng.random() < 0.6 else f"+{code} {digits}"  # India: often without +91

    rows = [["Name", "City", "Side", "Family", "Seat", "Map", "Phone"]]
    turn = 0
    for i in range(count):
        for _ in range(len(pools)):  # the next language that still has someone
            people, cities, phone = pools[turn % len(pools)]
            turn += 1
            if people:
                break
        name = people.pop() if people else f"Guest {i + 1}"
        if i in (33, 61, 150):
            name = WORLD_LONG[(33, 61, 150).index(i)]
        elif i == 77:
            name = rows[21][0]  # two different guests with the same name
        tel = number(*phone)
        if i % 47 == 9:
            tel = ""  # no number
        if i % 61 == 20:
            tel = "12"  # not a phone number
        if i == 30:
            tel = rows[12][6]  # the same number as an earlier guest
        rows.append([name, rng.choice(cities), rng.choice(["Bride", "Groom"]), rng.choice(["yes", ""]),
                     f"{rng.choice('ABCDEF')}{rng.randrange(1, 20)}", "", tel])
    return rows


def guest_rows(count: int, seed: int = 7) -> list[list[str]]:
    rng = random.Random(seed)
    # every name once, as in a real list; one deliberate pair of guests with the same name below
    gujarati = [f"{f} {last}" for f in FIRST_GU for last in LAST_GU]
    english = [f"{f} {last}" for f in FIRST_EN for last in LAST_EN]
    rng.shuffle(gujarati)
    rng.shuffle(english)
    rows = [["Name", "City", "Side", "Family", "Seat", "Map", "Phone"]]
    for i in range(count):
        if i in (3, 41, 150):
            name = LONG[(3, 41, 150).index(i)]
        elif i == 77:
            name = rows[21][0]  # two different guests with the same name
        elif i % 3 == 0 and gujarati:
            name = gujarati.pop()
        else:
            name = english.pop() if english else f"Guest {i + 1}"
        city = rng.choice(CITIES)
        phone = f"9{rng.randrange(100000000, 999999999)}"
        if city in ("London", "Leicester"):
            phone = f"+44 7{rng.randrange(100000000, 999999999)}"
        if i % 47 == 9:
            phone = ""  # no number
        if i % 61 == 20:
            phone = "12"  # not a phone number
        if i == 30:
            phone = rows[12][6]  # the same number as an earlier guest
        rows.append([name, city, rng.choice(["Bride", "Groom"]), rng.choice(["yes", ""]),
                     f"{rng.choice('ABCDEF')}{rng.randrange(1, 20)}", "", phone])
    return rows


def write_csv(path: Path, rows: list[list[str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--make", action="store_true", help="make the cards and a send log too")
    ap.add_argument("--guests", type=int, default=300)
    ap.add_argument("--world", action="store_true", help="guests from all over the world, in many languages")
    args = ap.parse_args()

    root = args.folder.resolve()
    if root.exists():
        if not (root / MARK).exists():
            print(f"{root} exists and was not made by this script; choose another folder.", file=sys.stderr)
            return 1
        shutil.rmtree(root)
    projects = root / "projects"
    projects.mkdir(parents=True)
    (root / MARK).write_text("made by .claude/skills/ui-review/make_workspace.py\n", encoding="utf-8")

    wedding = projects / ("a-and-b-wedding" if args.world else "patel-wedding")
    shutil.copytree(SHOWCASE, wedding, ignore=shutil.ignore_patterns("output", "*.bak"))
    rows = world_rows(args.guests) if args.world else guest_rows(args.guests)
    write_csv(wedding / "guests.csv", rows)
    yaml = (wedding / "project.yaml").read_text(encoding="utf-8")
    message = "Dear {Name}, we would love you to celebrate with us." if args.world else "Jai Shree Krishna {Name}, please join us."
    if "\nwhatsapp:" not in yaml:
        yaml += f'\nwhatsapp:\n  phone: "{{Phone}}"\n  message: "{message}"\n'
    if args.world:
        # every script: the example uses the built-in fonts, chosen for each guest's name
        yaml = yaml.replace("version: 1\n", 'version: 1\nname: "A & B wedding"\n', 1)
    else:
        # a Gujarati invitation: one Gujarati font for every box, and the family line in Gujarati
        defaults = "defaults:                           # every text field starts from this\n"
        assert defaults in yaml and 'text: "together with your family"' in yaml
        yaml = yaml.replace(defaults, f"fonts:\n  gujarati: NotoSansGujarati-Regular.ttf\n\n{defaults}  font: gujarati\n")
        yaml = yaml.replace('text: "together with your family"', 'text: "આપ સહપરિવાર પધારશો"')
    (wedding / "project.yaml").write_text(yaml, encoding="utf-8")

    empty = projects / "new-invitation"
    empty.mkdir()
    shutil.copy(SHOWCASE / "template.pdf", empty / "template.pdf")
    (empty / "project.yaml").write_text("version: 1\ntemplate: template.pdf\nfields: []\n", encoding="utf-8")

    if args.make:
        sys.path.insert(0, str(REPO / "src"))
        from invitekit import build, load_project
        from invitekit.engine import load_table
        from invitekit.whatsapp import append_log, plan_sends

        project = load_project(wedding / "project.yaml")
        result = build(project)
        print(f"made {len(result.files)} cards")
        out = project.resolve(project.output.folder)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        for item in items[:24]:
            append_log(out, item, "sent")
        append_log(out, items[24], "skipped")
        append_log(out, items[25], "not_on_whatsapp")
        for n in (5, 6, 7) if not args.world else (40, 41, 42):  # three guests corrected after the cards were made
            if args.world:
                rows[n][1] = rows[n][1] + " (new address)"
            else:
                rows[n][0] = rows[n][0] + " Kumar"
        write_csv(wedding / "guests.csv", rows)

    print(f"workspace ready: {root}")
    print(f"open it with:   invitekit ui {root} --port 8799 --no-browser")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
