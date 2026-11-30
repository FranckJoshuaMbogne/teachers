"""Données initiales du référentiel.

Ces listes sont un point de départ à vérifier avec les programmes officiels
(MINESEC, GCE Board). L'admin les complète ensuite dans le back-office.
Exclues par décision : géographie, histoire, ECM.
"""

SUBSYSTEMS = [("FR", "Francophone"), ("EN", "Anglophone")]

P, L, U = "primary", "lower_secondary", "upper_secondary"

# (code, nom, cycle, a_des_series)
LEVELS = {
    "FR": [
        ("SIL", "SIL", P, False), ("CP", "CP", P, False), ("CE1", "CE1", P, False),
        ("CE2", "CE2", P, False), ("CM1", "CM1", P, False), ("CM2", "CM2", P, False),
        ("6E", "6e", L, False), ("5E", "5e", L, False), ("4E", "4e", L, False), ("3E", "3e", L, False),
        ("2NDE", "2nde", U, True), ("1ERE", "1ère", U, True), ("TLE", "Terminale", U, True),
    ],
    "EN": [
        ("CL1", "Class 1", P, False), ("CL2", "Class 2", P, False), ("CL3", "Class 3", P, False),
        ("CL4", "Class 4", P, False), ("CL5", "Class 5", P, False), ("CL6", "Class 6", P, False),
        ("F1", "Form 1", L, False), ("F2", "Form 2", L, False), ("F3", "Form 3", L, False),
        ("F4", "Form 4", U, True), ("F5", "Form 5", U, True),
        ("LS", "Lower Sixth", U, True), ("US", "Upper Sixth", U, True),
    ],
}

G, T = "general", "technical"
SERIES = {
    "FR": [
        ("A", "Lettres et philosophie (A)", G), ("C", "Mathématiques et sciences physiques (C)", G),
        ("D", "Mathématiques et sciences de la nature (D)", G), ("E", "Mathématiques et technique (E)", G),
        ("TI", "Technologies de l'information (TI)", G),
        ("F", "Techniques industrielles (F)", T), ("G", "Techniques commerciales et de gestion (G)", T),
    ],
    "EN": [
        ("ARTS", "Arts", G), ("SCI", "Sciences", G), ("COM", "Commercial", T), ("IND", "Industrial / Technical", T),
    ],
}

ALL = [P, L, U]
SEC = [L, U]
# (code, nom, famille, sous-systèmes, cycles)
SUBJECTS = [
    ("maths", "Mathématiques / Mathematics", "sciences", ["FR", "EN"], ALL),
    ("further-maths", "Further Mathematics", "sciences", ["EN"], [U]),
    ("physique", "Physique / Physics", "sciences", ["FR", "EN"], SEC),
    ("chimie", "Chimie / Chemistry", "sciences", ["FR", "EN"], SEC),
    ("svt", "SVT / Biology", "sciences", ["FR", "EN"], SEC),
    ("sciences-primaire", "Sciences (primaire) / Science", "primary", ["FR", "EN"], [P]),
    ("informatique", "Informatique / Computer Science", "computing", ["FR", "EN"], SEC),
    ("tic", "TIC / ICT", "computing", ["FR", "EN"], ALL),
    ("francais", "Français / French", "languages", ["FR", "EN"], ALL),
    ("anglais", "Anglais / English Language", "languages", ["FR", "EN"], ALL),
    ("espagnol", "Espagnol", "languages", ["FR"], SEC),
    ("allemand", "Allemand", "languages", ["FR"], SEC),
    ("chinois", "Chinois", "languages", ["FR"], SEC),
    ("latin", "Latin", "literature", ["FR"], SEC),
    ("litterature", "Littérature / Literature in English", "literature", ["FR", "EN"], SEC),
    ("lecture-ecriture", "Lecture et écriture / Reading and writing", "primary", ["FR", "EN"], [P]),
    ("philosophie", "Philosophie / Philosophy", "philosophy", ["FR", "EN"], [U]),
    ("logic", "Logic", "philosophy", ["EN"], [U]),
    ("economie", "Sciences économiques / Economics", "economics", ["FR", "EN"], [U]),
    ("comptabilite", "Comptabilité / Accounting", "technical", ["FR", "EN"], SEC),
    ("gestion", "Gestion et commerce / Commerce", "technical", ["FR", "EN"], SEC),
    ("genie-electrique", "Électrotechnique et électronique", "technical", ["FR", "EN"], SEC),
    ("genie-mecanique", "Construction mécanique", "technical", ["FR", "EN"], SEC),
    ("genie-civil", "Génie civil", "technical", ["FR", "EN"], SEC),
    ("dessin-technique", "Dessin technique / Technical Drawing", "technical", ["FR", "EN"], SEC),
    ("lcn", "Langues et cultures nationales", "national_languages", ["FR", "EN"], ALL),
]

# (code, nom, sous-système, code de la classe d'examen)
EXAMS = [
    ("cep", "CEP", "FR", "CM2"),
    ("bepc", "BEPC", "FR", "3E"),
    ("probatoire", "Probatoire", "FR", "1ERE"),
    ("bac", "Baccalauréat", "FR", "TLE"),
    ("fslc", "First School Leaving Certificate", "EN", "CL6"),
    ("gce-o", "GCE Ordinary Level", "EN", "F5"),
    ("gce-a", "GCE Advanced Level", "EN", "US"),
]

# Quartiers : liste de départ, à compléter par l'admin.
NEIGHBORHOODS = {
    "Douala": [
        "Akwa", "Akwa Nord", "Bali", "Bassa", "Bédi", "Bepanda", "Bonabéri", "Bonadibong", "Bonamoussadi",
        "Bonanjo", "Bonapriso", "Cité des Palmiers", "Deïdo", "Denver", "Japoma", "Kotto", "Logbaba",
        "Logbessou", "Logpom", "Makepe", "Mboppi", "Ndogbong", "Ndogpassi", "Ndokoti", "New Bell",
        "Nyalla", "PK 8", "PK 14", "Village", "Yassa",
    ],
    "Yaoundé": [
        "Ahala", "Bastos", "Biyem-Assi", "Briqueterie", "Cité Verte", "Damas", "Efoulan", "Ekoumdoum",
        "Ekounou", "Elig-Essono", "Emana", "Essos", "Etoa-Meki", "Etoudi", "Madagascar", "Melen",
        "Mendong", "Messa", "Messassi", "Mfandena", "Mimboman", "Mokolo", "Mvan", "Mvog-Ada", "Mvog-Mbi",
        "Mvolyé", "Ngoa-Ekellé", "Ngousso", "Nkolbisson", "Nkoldongo", "Nkolmesseng", "Nlongkak",
        "Nsimeyong", "Obili", "Odza", "Olembé", "Omnisport", "Oyom-Abang", "Santa Barbara", "Simbock",
        "Tsinga",
    ],
}
