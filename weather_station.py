import os
import re
import math
import subprocess
import datetime
from zoneinfo import ZoneInfo
import requests
import ephem
from bs4 import BeautifulSoup
from PIL import Image

CITY_NAME = "GRUDZIĄDZ, Strzemięcin"
LAT = 53.4578
LON = 18.7556
TIMEZONE = "Europe/Warsaw"

USE_TUYA_SENSORS = False
DEFAULT_SALON = ("21.8°C", "46%")
DEFAULT_SYPIALNIA = ("19.4°C", "51%")
DEFAULT_DZIECKO = ("21.0°C", "49%")

MZK_URLS = {
    "tramwaj_2": "",
    "sniadeckich": "",
    "korczaka": "",
}

IMIENINY_DB = {
    (1, 1): "Mieczysława, Mieszka", (1, 2): "Izydora, Bazylego", (1, 3): "Danuty, Genowefy",
    (1, 4): "Anieli, Eugeniusza", (1, 5): "Hanny, Edwarda", (1, 6): "Kacpra, Melchiora",
    (1, 7): "Lucjana, Juliana", (1, 8): "Seweryna, Mścisława", (1, 9): "Marceliny, Juliana",
    (1, 10): "Wilhelma, Dobrosława", (1, 11): "Honoraty, Teodozjusza", (1, 12): "Arkadiusza, Grety",
    (1, 13): "Bogumiła, Weroniki", (1, 14): "Feliksa, Niny", (1, 15): "Pawła, Arnolda",
    (1, 16): "Marcelego, Włodzimierza", (1, 17): "Antoniego, Jana", (1, 18): "Piotra, Małgorzaty",
    (1, 19): "Henryka, Mariusza", (1, 20): "Fabiana, Sebastiana", (1, 21): "Agnieszki, Jarosława",
    (1, 22): "Anastazego, Wincentego", (1, 23): "Ildefonsa, Rajmunda", (1, 24): "Feliksa, Franciszka",
    (1, 25): "Pawła, Miłosza", (1, 26): "Tymoteusza, Michała", (1, 27): "Przybysława, Anieli",
    (1, 28): "Walerego, Radomira", (1, 29): "Zdzisława, Franciszka", (1, 30): "Macieja, Martyny",
    (1, 31): "Jana, Marceli",
    (2, 1): "Brygidy, Ignacego", (2, 2): "Marii, Miłosława", (2, 3): "Błażeja, Oskara",
    (2, 4): "Andrzeja, Weroniki", (2, 5): "Agaty, Adelajdy", (2, 6): "Doroty, Bogdana",
    (2, 7): "Ryszarda, Teodora", (2, 8): "Hieronima, Sebastiana", (2, 9): "Apolonii, Eryka",
    (2, 10): "Elwiry, Jacka", (2, 11): "Grzegorza, Lucjana", (2, 12): "Eulalii, Radosława",
    (2, 13): "Grzegorza, Katarzyny", (2, 14): "Cyryla, Metodego", (2, 15): "Jowity, Faustyna",
    (2, 16): "Danuty, Juliana", (2, 17): "Aleksego, Zbigniewa", (2, 18): "Szymona, Konstancji",
    (2, 19): "Arnolda, Konrada", (2, 20): "Leona, Ludomira", (2, 21): "Eleonory, Feliksa",
    (2, 22): "Marty, Małgorzaty", (2, 23): "Romany, Damiana", (2, 24): "Macieja, Bogusza",
    (2, 25): "Wiktora, Cezarego", (2, 26): "Mirosława, Aleksandra", (2, 27): "Gabriela, Anastazji",
    (2, 28): "Romana, Ludomira", (2, 29): "Dobrogniewa, Romana",
    (3, 1): "Antoniny, Radosława", (3, 2): "Heleny, Halszki", (3, 3): "Maryny, Kunegundy",
    (3, 4): "Kazimierza, Łucji", (3, 5): "Adriana, Fryderyka", (3, 6): "Róży, Jordana",
    (3, 7): "Tomasza, Perpetuy", (3, 8): "Beaty, Wincentego", (3, 9): "Franciszki, Dominiki",
    (3, 10): "Cypriana, Marcela", (3, 11): "Ludosława, Konstantego", (3, 12): "Grzegorza, Justyny",
    (3, 13): "Bożeny, Krystyny", (3, 14): "Leona, Matyldy", (3, 15): "Longina, Klemensa",
    (3, 16): "Izabeli, Oktawii", (3, 17): "Patryka, Zbigniewa", (3, 18): "Cyryla, Edwarda",
    (3, 19): "Józefa, Bogdana", (3, 20): "Klaudii, Eufemii", (3, 21): "Lubomira, Benedykta",
    (3, 22): "Katarzyny, Bogusława", (3, 23): "Pelagii, Oktawiana", (3, 24): "Marka, Gabriela",
    (3, 25): "Marioli, Wieńczysława", (3, 26): "Emanuela, Larysy", (3, 27): "Lidii, Ernesta",
    (3, 28): "Anieli, Sykstusa", (3, 29): "Wiktoryna, Helmuta", (3, 30): "Anieli, Leonarda",
    (3, 31): "Beniamina, Dobromira",
    (4, 1): "Hugona, Grażyny", (4, 2): "Władysława, Franciszka", (4, 3): "Ryszarda, Pankracego",
    (4, 4): "Izydora, Wacława", (4, 5): "Ireny, Wincentego", (4, 6): "Celestyna, Wilhelma",
    (4, 7): "Rufina, Donata", (4, 8): "Cezaryny, Dionizego", (4, 9): "Marii, Dymitra",
    (4, 10): "Michała, Makarego", (4, 11): "Filipa, Leona", (4, 12): "Juliusza, Lubosława",
    (4, 13): "Przemysława, Hermenegildy", (4, 14): "Bereniki, Waleriana", (4, 15): "Ludwiny, Wacławy",
    (4, 16): "Kseni, Cecylii", (4, 17): "Rudolfa, Roberta", (4, 18): "Bogusławy, Apoloniusza",
    (4, 19): "Adolfa, Tymona", (4, 20): "Czesława, Agnieszki", (4, 21): "Anzelma, Bartosza",
    (4, 22): "Kai, Łukasza", (4, 23): "Jerzego, Wojciecha", (4, 24): "Horacego, Wojciecha",
    (4, 25): "Marka, Jarosława", (4, 26): "Marzeny, Klaudiusza", (4, 27): "Zyty, Teofila",
    (4, 28): "Pawła, Walerii", (4, 29): "Rity, Katarzyny", (4, 30): "Mariana, Katarzyny",
    (5, 1): "Józefa, Jeremiasza", (5, 2): "Zygmunta, Atanazego", (5, 3): "Marii, Aleksandra",
    (5, 4): "Moniki, Floriana", (5, 5): "Ireny, Waldemara", (5, 6): "Judyty, Jakuba",
    (5, 7): "Gizeli, Ludmiły", (5, 8): "Stanisława, Lizy", (5, 9): "Bożydara, Grzegorza",
    (5, 10): "Izydora, Antoniny", (5, 11): "Igi, Miry", (5, 12): "Pankracego, Dominika",
    (5, 13): "Serwacego, Roberta", (5, 14): "Bonifacego, Dobiesława", (5, 15): "Zofii, Nadziei",
    (5, 16): "Andrzeja, Jędrzeja", (5, 17): "Sławomira, Weroniki", (5, 18): "Eryka, Feliksa",
    (5, 19): "Piotra, Iwa", (5, 20): "Bazylego, Bernardyna", (5, 21): "Wiktora, Tymoteusza",
    (5, 22): "Heleny, Wiesławy", (5, 23): "Iwony, Dezyderego", (5, 24): "Joanny, Zuzanny",
    (5, 25): "Grzegorza, Urbana", (5, 26): "Filipa, Pauliny", (5, 27): "Augustyna, Juliana",
    (5, 28): "Jaromira, Justa", (5, 29): "Magdaleny, Bogumiły", (5, 30): "Ferdynanda, Karola",
    (5, 31): "Anieli, Petroneli",
    (6, 1): "Jakuba, Justyna", (6, 2): "Marianny, Marcelina", (6, 3): "Leszka, Tamary",
    (6, 4): "Karola, Franciszka", (6, 5): "Bonifacego, Waltera", (6, 6): "Norberta, Laurentego",
    (6, 7): "Roberta, Wiesława", (6, 8): "Medarda, Maksyma", (6, 9): "Pelagii, Felicjana",
    (6, 10): "Bogumiła, Małgorzaty", (6, 11): "Barnaby, Radomiła", (6, 12): "Janiny, Jana",
    (6, 13): "Lucjana, Antoniego", (6, 14): "Bazylego, Elizy", (6, 15): "Wita, Jolanty",
    (6, 16): "Aliny, Benona", (6, 17): "Laury, Marcjana", (6, 18): "Marka, Elżbiety",
    (6, 19): "Gerwazego, Protazego", (6, 20): "Diny, Bogny", (6, 21): "Alicji, Alojzego",
    (6, 22): "Pauliny, Tomasza", (6, 23): "Wandy, Zenona", (6, 24): "Jana, Danuty",
    (6, 25): "Łucji, Wilhelma", (6, 26): "Jana, Pawła", (6, 27): "Maryli, Władysława",
    (6, 28): "Leona, Ireneusza", (6, 29): "Piotra, Pawła", (6, 30): "Emilii, Lucyny",
}
IMIENINY_DB.update({
    (7, 1): "Haliny, Mariana", (7, 2): "Jagody, Urbana", (7, 3): "Jacka, Anatola",
    (7, 4): "Odona, Malwiny", (7, 5): "Marii, Antoniego", (7, 6): "Gotarda, Dominiki",
    (7, 7): "Cyryla, Metodego", (7, 8): "Edgara, Elżbiety", (7, 9): "Lukrecji, Weroniki",
    (7, 10): "Sylwany, Witalisa", (7, 11): "Olgi, Kaliny", (7, 12): "Jana, Brunona",
    (7, 13): "Henryka, Kingi", (7, 14): "Ulryka, Bonawentury", (7, 15): "Henryka, Włodzimierza",
    (7, 16): "Mariki, Benity", (7, 17): "Aleksego, Bogdana", (7, 18): "Kamila, Szymona",
    (7, 19): "Wincentego, Wodzisława", (7, 20): "Czesława, Hieronima", (7, 21): "Daniela, Dalidy",
    (7, 22): "Marii, Magdaleny", (7, 23): "Stwosza, Bogny", (7, 24): "Kingi, Krystyny",
    (7, 25): "Jakuba, Krzysztofa", (7, 26): "Anny, Mirosławy", (7, 27): "Lilii, Natalii",
    (7, 28): "Aidy, Marceli", (7, 29): "Olafa, Marty", (7, 30): "Julity, Piotra",
    (7, 31): "Ignacego, Lubomira",
    (8, 1): "Nadieżdy, Justyna", (8, 2): "Kariny, Gustawa", (8, 3): "Lidii, Augusta",
    (8, 4): "Dominika, Jana", (8, 5): "Marii, Oswalda", (8, 6): "Sławy, Jakuba",
    (8, 7): "Klaudii, Kajetana", (8, 8): "Cypriana, Dominika", (8, 9): "Romana, Ryszarda",
    (8, 10): "Bogdana, Borysa", (8, 11): "Klary, Lidii", (8, 12): "Lecha, Euzebii",
    (8, 13): "Diany, Hipolita", (8, 14): "Alfreda, Euzebiusza", (8, 15): "Marii, Napoleona",
    (8, 16): "Stefana, Rocha", (8, 17): "Anity, Elizy", (8, 18): "Ilony, Klary",
    (8, 19): "Jana, Bolesława", (8, 20): "Bernarda, Samuela", (8, 21): "Franciszka, Joanny",
    (8, 22): "Cezarego, Tymoteusza", (8, 23): "Apolinarego, Filipa", (8, 24): "Jerzego, Bartosza",
    (8, 25): "Luizy, Ludwika", (8, 26): "Marii, Zefiryny", (8, 27): "Józefa, Moniki",
    (8, 28): "Patrycji, Wyszomira", (8, 29): "Beaty, Jana", (8, 30): "Róży, Szczęsnego",
    (8, 31): "Bohdana, Ramony",
    (9, 1): "Bronisława, Idziego", (9, 2): "Juliana, Stefana", (9, 3): "Izabeli, Szymona",
    (9, 4): "Idy, Lilianny", (9, 5): "Doroty, Wawrzyńca", (9, 6): "Beaty, Eugeniusza",
    (9, 7): "Reginy, Melchiora", (9, 8): "Marii, Adrianny", (9, 9): "Piotra, Sergiusza",
    (9, 10): "Łukasza, Mikołaja", (9, 11): "Jacka, Dagny", (9, 12): "Radzimira, Gwidona",
    (9, 13): "Eugenii, Aureliusza", (9, 14): "Roksany, Bernarda", (9, 15): "Albina, Nikodema",
    (9, 16): "Edyty, Korneliusza", (9, 17): "Franciszka, Roberta", (9, 18): "Irmy, Stanisława",
    (9, 19): "Januarego, Konstancji", (9, 20): "Filipiny, Eustachego", (9, 21): "Jonasza, Mateusza",
    (9, 22): "Tomasza, Maurycego", (9, 23): "Tekli, Bogusława", (9, 24): "Gerarda, Ruperta",
    (9, 25): "Aurelii, Władysława", (9, 26): "Justyny, Cypriana", (9, 27): "Damiana, Amadeusza",
    (9, 28): "Luby, Wacława", (9, 29): "Michała, Michaliny", (9, 30): "Wery, Honoriusza",
    (10, 1): "Danuty, Remigiusza", (10, 2): "Teofila, Dionizego", (10, 3): "Teresy, Heliodora",
    (10, 4): "Rozalii, Edwina", (10, 5): "Igora, Flawii", (10, 6): "Artura, Brunona",
    (10, 7): "Marii, Marka", (10, 8): "Pelagii, Brygidy", (10, 9): "Arnolda, Dionizego",
    (10, 10): "Pauliny, Franciszka", (10, 11): "Emila, Aldony", (10, 12): "Eustachego, Maksymiliana",
    (10, 13): "Geralda, Edwarda", (10, 14): "Alana, Kaliksta", (10, 15): "Teresy, Jadwigi",
    (10, 16): "Gawła, Florentyny", (10, 17): "Małgorzaty, Wiktora", (10, 18): "Juliusza, Łukasza",
    (10, 19): "Pelagii, Piotra", (10, 20): "Ireny, Jana", (10, 21): "Urszuli, Hilarego",
    (10, 22): "Filipa, Kordulii", (10, 23): "Marleny, Seweryna", (10, 24): "Rafała, Marcina",
    (10, 25): "Darii, Wilhelminy", (10, 26): "Lucjana, Ewarysta", (10, 27): "Iwony, Sabiny",
    (10, 28): "Szymona, Tadeusza", (10, 29): "Euzebii, Wioletty", (10, 30): "Zenobii, Przemysława",
    (10, 31): "Urbana, Saturnina",
    (11, 1): "Juliana, Łukasza", (11, 2): "Bohdany, Tobiasza", (11, 3): "Sylwii, Huberta",
    (11, 4): "Karola, Olgierda", (11, 5): "Elżbiety, Sławomira", (11, 6): "Feliksa, Leonarda",
    (11, 7): "Antoniego, Żytomira", (11, 8): "Sewera, Hadriana", (11, 9): "Ursyna, Todora",
    (11, 10): "Leny, Ludomira", (11, 11): "Marcina, Bartłomieja", (11, 12): "Renaty, Witolda",
    (11, 13): "Mikołaja, Stanisława", (11, 14): "Rogera, Serafiny", (11, 15): "Alberta, Leopolda",
    (11, 16): "Gertrudy, Edmunda", (11, 17): "Grzegorza, Salomei", (11, 18): "Romana, Klaudyny",
    (11, 19): "Elżbiety, Seweryna", (11, 20): "Anatola, Sędzimira", (11, 21): "Janusza, Konrada",
    (11, 22): "Marka, Cecylii", (11, 23): "Adeli, Klemensa", (11, 24): "Flory, Emmy",
    (11, 25): "Katarzyny, Erazma", (11, 26): "Delfiny, Sylwestra", (11, 27): "Waleriana, Wirgiliusza",
    (11, 28): "Lesława, Zdzisława", (11, 29): "Błażeja, Saturnina", (11, 30): "Andrzeja, Maury",
    (12, 1): "Natalii, Eligiusza", (12, 2): "Balbiny, Bibianny", (12, 3): "Franciszka, Ksawerego",
    (12, 4): "Barbary, Krystiana", (12, 5): "Sabiny, Krystyny", (12, 6): "Mikołaja, Jaremy",
    (12, 7): "Marcina, Ambrożego", (12, 8): "Marii, Światozara", (12, 9): "Wiesława, Leokadii",
    (12, 10): "Julii, Danieli", (12, 11): "Damazego, Waldemara", (12, 12): "Dagmary, Aleksandra",
    (12, 13): "Łucji, Otylii", (12, 14): "Alfreda, Izydora", (12, 15): "Niny, Celiny",
    (12, 16): "Albiny, Zdzisławy", (12, 17): "Olimpii, Łazarza", (12, 18): "Gracjana, Bogusława",
    (12, 19): "Gabrieli, Dariusza", (12, 20): "Bogumiły, Dominika", (12, 21): "Tomasza, Tomisława",
    (12, 22): "Zenona, Honoraty", (12, 23): "Wiktorii, Sławomiry", (12, 24): "Adama, Ewy",
    (12, 25): "Anastazji, Eugenii", (12, 26): "Dionizego, Szczepana", (12, 27): "Jana, Żanety",
    (12, 28): "Teofilii, Godzisława", (12, 29): "Dawida, Tomasza", (12, 30): "Rainera, Eugeniusza",
    (12, 31): "Sylwestra, Melanii",
})
SPECIAL_DAYS = {
    (1, 1): "Nowy Rok", (1, 2): "Dzień Introwertyka", (1, 4): "Dzień Brailla",
    (1, 6): "Święto Trzech Króli", (1, 8): "Dzień Sprzątania Biurka",
    (1, 11): "Dzień Wegetarian", (1, 13): "Dzień Wzajemnej Adoracji",
    (1, 15): "Dzień Wikipedii", (1, 16): "Dzień Pikantnych Potraw",
    (1, 18): "Dzień Kubusia Puchatka", (1, 19): "Dzień Popcornu",
    (1, 21): "Dzień Babci", (1, 22): "Dzień Dziadka", (1, 24): "Dzień Komplementów",
    (1, 26): "Dzień Celnika", (1, 28): "Dzień Ochrony Danych", (1, 29): "Dzień Łamigłówki",
    (1, 31): "Dzień Iluzjonistów",
    (2, 2): "Dzień Pozytywnego Myślenia", (2, 4): "Dzień Walki z Rakiem",
    (2, 5): "Dzień Nutelli", (2, 9): "Międzynarodowy Dzień Pizzy",
    (2, 11): "Dzień Dokarmiania Zwierząt", (2, 13): "Dzień Radia",
    (2, 14): "Walentynki", (2, 15): "Dzień Singla", (2, 17): "Światowy Dzień Kota",
    (2, 20): "Dzień Sprawiedliwości", (2, 21): "Dzień Języka Ojczystego",
    (2, 23): "Dzień Walki z Depresją", (2, 26): "Dzień Dinozaura", (2, 27): "Dzień Niedźwiedzia Polarnego",
    (3, 1): "Dzień Żołnierzy Wyklętych", (3, 3): "Dzień Dzikiej Przyrody",
    (3, 5): "Dzień Teściowej", (3, 8): "Dzień Kobiet", (3, 10): "Dzień Mężczyzn",
    (3, 12): "Dzień Matematyki", (3, 14): "Dzień Liczby Pi", (3, 15): "Dzień Konsumenta",
    (3, 17): "Dzień Św. Patryka", (3, 20): "Dzień Szczęścia", (3, 21): "Pierwszy Dzień Wiosny",
    (3, 22): "Światowy Dzień Wody", (3, 24): "Dzień Walki z Gruźlicą",
    (3, 27): "Międzynarodowy Dzień Teatru", (3, 30): "Dzień Muffinka",
    (4, 1): "Prima Aprilis", (4, 2): "Dzień Świadomości Autyzmu",
    (4, 4): "Dzień Marchewki", (4, 7): "Światowy Dzień Zdrowia",
    (4, 10): "Dzień Rodzeństwa", (4, 12): "Dzień Czekolady", (4, 14): "Dzień Patrzenia w Niebo",
    (4, 16): "Dzień Sapera", (4, 18): "Dzień Ochrony Zabytków",
    (4, 22): "Międzynarodowy Dzień Ziemi", (4, 23): "Światowy Dzień Książki",
    (4, 25): "Dzień Pingwina", (4, 29): "Międzynarodowy Dzień Tańca",
    (5, 1): "Święto Pracy", (5, 2): "Dzień Flagi RP", (5, 3): "Święto Konstytucji 3 Maja",
    (5, 4): "Dzień Strażaka", (5, 8): "Dzień Bibliotekarza",
    (5, 9): "Dzień Europy", (5, 12): "Dzień Pielęgniarek", (5, 15): "Dzień Niezapominajki",
    (5, 17): "Dzień Telekomunikacji", (5, 20): "Światowy Dzień Pszczół",
    (5, 22): "Dzień Praw Zwierząt", (5, 25): "Dzień Ręcznika", (5, 26): "Dzień Matki",
    (5, 29): "Dzień Działacza Kultury", (5, 31): "Dzień Bez Papierosa",
    (6, 1): "Dzień Dziecka", (6, 2): "Dzień Bez Krawata", (6, 4): "Dzień Wolności",
    (6, 5): "Dzień Ochrony Środowiska", (6, 8): "Dzień Oceanów", (6, 9): "Dzień Przyjaciela",
    (6, 12): "Dzień Stylisty Paznokci", (6, 14): "Dzień Krwiodawcy",
    (6, 18): "Dzień Pikniku", (6, 21): "Pierwszy Dzień Lata", (6, 23): "Dzień Ojca",
    (6, 24): "Dzień Przytulania", (6, 27): "Dzień Rybaka", (6, 30): "Dzień Asteroid",
    (7, 1): "Dzień Psa", (7, 2): "Dzień Dziennikarza Sportowego", (7, 6): "Dzień Pocałunku",
    (7, 7): "Dzień Czekolady", (7, 11): "Dzień Ludności Świata", (7, 15): "Dzień Bez Telefonu",
    (7, 17): "Światowy Dzień Emoji", (7, 20): "Dzień Księżyca", (7, 24): "Święto Policji",
    (7, 25): "Dzień Bezpiecznego Kierowcy", (7, 30): "Dzień Przyjaźni",
    (8, 1): "Rocznica Powstania Warszawskiego", (8, 3): "Dzień Arbuza",
    (8, 8): "Wielki Dzień Pszczół", (8, 9): "Dzień Miłośników Książek",
    (8, 10): "Dzień Przewodników Górskich", (8, 12): "Dzień Młodzieży",
    (8, 13): "Dzień Leworęcznych", (8, 15): "Święto Wojska Polskiego",
    (8, 19): "Światowy Dzień Fotografii", (8, 26): "Międzynarodowy Dzień Psa",
    (8, 28): "Święto Lotnictwa Polskiego", (8, 31): "Dzień Solidarności i Wolności",
    (9, 1): "Rozpoczęcie Roku Szkolnego", (9, 5): "Dzień Dobroczynności",
    (9, 8): "Dzień Marzyciela", (9, 12): "Dzień Programisty", (9, 15): "Dzień Kropki",
    (9, 19): "Dzień Dzikiej Fauny", (9, 20): "Dzień Przedszkolaka", (9, 21): "Dzień Pokoju",
    (9, 22): "Dzień Bez Samochodu", (9, 23): "Pierwszy Dzień Jesieni",
    (9, 26): "Europejski Dzień Języków", (9, 28): "Dzień Jabłka",
    (9, 30): "Dzień Chłopaka",
    (10, 1): "Międzynarodowy Dzień Kawy", (10, 2): "Światowy Dzień Uśmiechu",
    (10, 4): "Światowy Dzień Zwierząt", (10, 9): "Dzień Poczty", (10, 10): "Dzień Drzewa",
    (10, 11): "Dzień Dziewczyny", (10, 14): "Dzień Edukacji Narodowej",
    (10, 16): "Dzień Chleba", (10, 20): "Dzień Szefa Kuchni", (10, 24): "Dzień Walki z Otyłością",
    (10, 25): "Dzień Kundelka", (10, 31): "Dzień Oszczędzania",
    (11, 1): "Wszystkich Świętych", (11, 2): "Zaduszki", (11, 5): "Dzień Postaci z Bajek",
    (11, 8): "Dzień Zdrowego Śniadania", (11, 9): "Dzień Wynalazcy",
    (11, 11): "Święto Niepodległości", (11, 13): "Dzień Dobroci",
    (11, 14): "Dzień Seniora", (11, 17): "Dzień Czarnego Kota", (11, 19): "Dzień Mężczyzn",
    (11, 21): "Dzień Życzliwości", (11, 25): "Dzień Pluszowego Misia",
    (11, 28): "Dzień Bez Zakupów", (11, 29): "Dzień Podchorążego", (11, 30): "Andrzejki",
    (12, 1): "Dzień Walki z AIDS", (12, 3): "Dzień Osób Niepełnosprawnych",
    (12, 4): "Barbórka", (12, 5): "Dzień Wolontariusza",
    (12, 6): "Mikołajki", (12, 7): "Dzień Lotnictwa Cywilnego",
    (12, 10): "Dzień Praw Człowieka", (12, 13): "Dzień Księgarza",
    (12, 15): "Dzień Herbaty", (12, 20): "Dzień Ryby", (12, 22): "Pierwszy Dzień Zimy",
    (12, 24): "Wigilia", (12, 25): "Boże Narodzenie",
    (12, 26): "Drugi Dzień Świąt", (12, 31): "Sylwester"
}

FULL_MOON_NAMES = {
    1: "Wilczy Księżyc", 2: "Śnieżny Księżyc", 3: "Robaczy Księżyc",
    4: "Różowy Księżyc", 5: "Kwiatowy Księżyc", 6: "Truskawkowy Księżyc",
    7: "Koźli Księżyc", 8: "Księżyc Jesiotrów", 9: "Księżyc Żniwiarzy",
    10: "Księżyc Myśliwych", 11: "Bobrzy Księżyc", 12: "Zimny Księżyc"
}

METEOR_SHOWERS = (
    {"name": "Kwadrantydy", "start": (1, 1), "end": (1, 5), "zhr": 110},
    {"name": "Lirydy", "start": (4, 21), "end": (4, 24), "zhr": 18},
    {"name": "Eta Akwarydy", "start": (5, 5), "end": (5, 7), "zhr": 50},
    {"name": "Delta Akwarydy", "start": (7, 29), "end": (7, 31), "zhr": 25},
    {"name": "Perseidy", "start": (8, 11), "end": (8, 14), "zhr": 100},
    {"name": "Drakonidy", "start": (10, 7), "end": (10, 9), "zhr": 15},
    {"name": "Orionidy", "start": (10, 20), "end": (10, 23), "zhr": 20},
    {"name": "Taurydy", "start": (11, 4), "end": (11, 6), "zhr": 10},
    {"name": "Leonidy", "start": (11, 16), "end": (11, 19), "zhr": 15},
    {"name": "Geminidy", "start": (12, 12), "end": (12, 15), "zhr": 120},
    {"name": "Ursydy", "start": (12, 21), "end": (12, 23), "zhr": 10},
)

ECLIPSES_PL = {
    (2026, 8, 12): ("Zaćmienie Słońca (częściowe)", "20:15"),
    (2026, 8, 28): ("Zaćmienie Księżyca", "06:12"),
    (2027, 2, 20): ("Zaćmienie Księżyca", "00:12"),
    (2027, 8, 2): ("Zaćmienie Słońca (częściowe)", "11:10"),
    (2028, 1, 12): ("Zaćmienie Księżyca", "05:13"),
    (2028, 7, 6): ("Zaćmienie Księżyca", "20:19"),
    (2028, 12, 31): ("Całkowite Zaćmienie Księżyca", "17:52"),
}

FALLBACK_MZK = {
    "tramwaj_2": {
        "roboczy": ("05:05", "05:25", "05:45", "16:05", "16:25", "16:45", "22:35"),
        "sobota":  ("06:10", "06:40", "16:10", "16:40", "22:10"),
        "swieto":  ("07:10", "07:40", "16:10", "16:40", "22:10")
    },
    "sniadeckich": (
        {"linia": "12", "kierunek": "Tarpno", "roboczy": ("06:15", "16:04", "16:34"), "sobota": ("16:30",), "swieto": ("16:30",)},
        {"linia": "14", "kierunek": "Al. 23 Stycznia", "roboczy": ("06:40", "16:12", "16:42"), "sobota": ("16:12",), "swieto": ("16:12",)},
    ),
    "korczaka": (
        {"linia": "17", "kierunek": "Tarpno", "roboczy": ("06:20", "16:08", "16:38"), "sobota": ("16:08",), "swieto": ("16:08",)},
    )
}

def nth(seq, idx, default=None):
    it = list(seq)
    return it[idx] if -len(it) <= idx < len(it) else default
def met_symbol_to_wmo(sym):
    s = str(sym).lower()
    if "thunder" in s:
        return 95
    if "sleet" in s:
        return 68
    if "heavysnow" in s:
        return 75
    if "snow" in s:
        return 71
    if "heavyrain" in s:
        return 65
    if "rain" in s or "drizzle" in s:
        return 61
    if "fog" in s:
        return 45
    if "clearsky" in s:
        return 0
    if "fair" in s or "partlycloudy" in s:
        return 2
    return 3

def fetch_met_no_fallback(now):
    url = f"https://met.no{LAT}&lon={LON}"
    headers = {"User-Agent": "KindleWeatherGrudziadz/2.0 ://github.com"}
    r = requests.get(url, headers=headers, timeout=20)
    r.raise_for_status()
    ts = r.json().get("properties", {}).get("timeseries", ())
    if not ts:
        return {}
    first_inst = nth(ts, 0, {}).get("data", {}).get("instant", {}).get("details", {})
    first_next = nth(ts, 0, {}).get("data", {}).get("next_1_hours", {})
    temp_now = first_inst.get("air_temperature", 5.0)
    wind_spd = round(first_inst.get("wind_speed", 2.0) * 3.6)
    wind_dir = first_inst.get("wind_from_direction", 0)
    pressure = first_inst.get("air_pressure_at_sea_level", 1013)
    hum = first_inst.get("relative_humidity", 60)
    wmo_now = met_symbol_to_wmo(first_next.get("summary", {}).get("symbol_code", "cloudy"))

    h_temps, h_times, h_codes, h_precips, h_press, h_clouds = [], [], [], [], [], []
    for i in range(24):
        idx = min(i, len(ts) - 1)
        row = nth(ts, idx, {})
        det = row.get("data", {}).get("instant", {}).get("details", {})
        nxt = row.get("data", {}).get("next_1_hours", {})
        h_temps.append(det.get("air_temperature", temp_now))
        dt_utc = datetime.datetime.fromisoformat(row.get("time", "").replace("Z", "+00:00"))
        dt_loc = dt_utc.astimezone(ZoneInfo(TIMEZONE))
        h_times.append(dt_loc.strftime("%Y-%m-%dT%H:%M"))
        h_codes.append(met_symbol_to_wmo(nxt.get("summary", {}).get("symbol_code", "cloudy")))
        h_precips.append(nxt.get("details", {}).get("precipitation_amount", 0.0))
        h_press.append(det.get("air_pressure_at_sea_level", pressure))
        h_clouds.append(det.get("cloud_area_fraction", 50))

    d_max, d_min, d_codes, d_psum, d_pprob, d_sr, d_ss = [], [], [], [], [], [], []
    obs = ephem.Observer()
    obs.lat = str(LAT)
    obs.lon = str(LON)
    for d in range(7):
        day_dt = now + datetime.timedelta(days=d)
        obs.date = day_dt.strftime("%Y/%m/%d 00:00:00")
        try:
            sr_loc = ephem.localtime(obs.next_rising(ephem.Sun()))
            ss_loc = ephem.localtime(obs.next_setting(ephem.Sun()))
            d_sr.append(sr_loc.strftime("%Y-%m-%dT%H:%M"))
            d_ss.append(ss_loc.strftime("%Y-%m-%dT%H:%M"))
        except Exception:
            d_sr.append("2026-01-01T07:00")
            d_ss.append("2026-01-01T16:00")
        day_str = day_dt.strftime("%Y-%m-%d")
        day_t = [r.get("data", {}).get("instant", {}).get("details", {}).get("air_temperature", temp_now) for r in ts if r.get("time", "").startswith(day_str)]
        day_c = [met_symbol_to_wmo(r.get("data", {}).get("next_6_hours", r.get("data", {}).get("next_1_hours", {})).get("summary", {}).get("symbol_code", "cloudy")) for r in ts if r.get("time", "").startswith(day_str)]
        d_max.append(max(day_t) if day_t else temp_now + 2)
        d_min.append(min(day_t) if day_t else temp_now - 2)
        d_codes.append(nth(day_c, len(day_c) // 2, wmo_now) if day_c else wmo_now)
        d_psum.append(nth(h_precips, 0, 0.0))
        d_pprob.append(60 if nth(h_precips, 0, 0.0) > 0 else 10)

    return {
        "_hour_offset": 0,
        "current": {
            "temperature_2m": temp_now,
            "relative_humidity_2m": hum,
            "apparent_temperature": round(temp_now - (wind_spd * 0.15)),
            "precipitation": nth(h_precips, 0, 0.0),
            "weather_code": wmo_now,
            "surface_pressure": pressure,
            "wind_speed_10m": wind_spd,
            "wind_direction_10m": wind_dir,
        },
        "hourly": {
            "temperature_2m": h_temps,
            "time": h_times,
            "weather_code": h_codes,
            "precipitation": h_precips,
            "surface_pressure": h_press,
            "cloud_cover": h_clouds,
        },
        "daily": {
            "weather_code": d_codes,
            "temperature_2m_max": d_max,
            "temperature_2m_min": d_min,
            "sunrise": d_sr,
            "sunset": d_ss,
            "precipitation_sum": d_psum,
            "precipitation_probability_max": d_pprob,
        }
    }

def fetch_weather_data(now):
    url = (
        f"https://open-meteo.com{LAT}&longitude={LON}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,surface_pressure,wind_speed_10m,wind_direction_10m"
        "&hourly=temperature_2m,surface_pressure,precipitation_probability,precipitation,weather_code,cloud_cover"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,precipitation_sum,precipitation_probability_max"
        f"&timezone={TIMEZONE}&forecast_days=7"
    )
    try:
        headers = {"User-Agent": "KindleWeatherStation/2.0"}
        r = requests.get(url, headers=headers, timeout=15)
        r.raise_for_status()
        data = r.json()
        if "current" in data:
            data["_hour_offset"] = now.hour
            return data
    except Exception as e:
        print(f"Open-Meteo niedostępne ({e}), przełączam na MET Norway...")
    try:
        return fetch_met_no_fallback(now)
    except Exception as e2:
        print(f"Błąd zapasowego API: {e2}")
        return {"_hour_offset": 0}

def fetch_air_and_pollen():
    url = (
        f"https://open-meteo.com{LAT}&longitude={LON}"
        f"&current=pm2_5,alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,ragweed_pollen&timezone={TIMEZONE}"
    )
    aq_label, pm25, aq_level = "Dobra", 12, 1
    pollen_info = None
    try:
        headers = {"User-Agent": "KindleWeatherStation/2.0"}
        r = requests.get(url, headers=headers, timeout=12).json()
        curr = r.get("current", {})
        pm25 = round(curr.get("pm2_5") or 12)
        if pm25 <= 10:
            aq_label, aq_level = "Znakomita", 0
        elif pm25 <= 20:
            aq_label, aq_level = "Dobra", 1
        elif pm25 <= 35:
            aq_label, aq_level = "Umiarkowana", 2
        else:
            aq_label, aq_level = "Zła", 3

        pollens = (
            ("Trawa", "grass", curr.get("grass_pollen") or 0, 50.0),
            ("Brzoza", "tree", curr.get("birch_pollen") or 0, 90.0),
            ("Olcha", "tree", curr.get("alder_pollen") or 0, 90.0),
            ("Bylica", "flower", curr.get("mugwort_pollen") or 0, 40.0),
            ("Ambrozja", "flower", curr.get("ragweed_pollen") or 0, 40.0),
        )
        best_pct = 0
        for p_name, p_icon, p_val, p_max in pollens:
            pct = min(100, int(round((float(p_val) / p_max) * 100)))
            if pct > best_pct:
                best_pct = pct
                pollen_info = (p_name, p_icon, pct)
    except Exception:
        pass
    return aq_label, pm25, aq_level, pollen_info

def compute_biomet(pressure, p_prev, wind_spd, wmo_code):
    p_diff = abs(pressure - p_prev)
    if wmo_code in (95, 96, 99, 65, 75, 82, 86) or p_diff >= 3.5 or wind_spd >= 38:
        return "Niekorzystny", "☹️"
    elif wmo_code in (51, 53, 55, 61, 63, 71, 73, 80, 81, 45, 48) or p_diff >= 1.5 or wind_spd >= 22:
        return "Obojętny", "😐"
    return "Korzystny", "😊"
def fetch_aurora_data():
    kp_val, prob_pct = 0.0, 0
    try:
        kp_res = requests.get("https://noaa.gov", timeout=10).json()
        last_row = nth(kp_res, -1, ())
        kp_val = float(nth(last_row, 1, 0.0))
    except Exception:
        pass
    try:
        ov_res = requests.get("https://noaa.gov", timeout=10).json()
        target_lon = int(round(LON)) % 360
        target_lat = int(round(LAT))
        for lon_pt, lat_pt, aurora_val in ov_res.get("coordinates", ()):
            if lon_pt == target_lon and lat_pt == target_lat:
                prob_pct = int(aurora_val)
                break
    except Exception:
        pass
    return kp_val, prob_pct

def get_tuya_sensors():
    return {
        "outdoor_temp": None,
        "outdoor_hum": None,
        "salon": DEFAULT_SALON,
        "sypialnia": DEFAULT_SYPIALNIA,
        "dziecko": DEFAULT_DZIECKO,
    }

def get_zodiac_and_transit(now):
    zodiacs = (
        ((1, 20), "Koziorożec", "♑"), ((2, 19), "Wodnik", "♒"),
        ((3, 21), "Ryby", "♓"), ((4, 20), "Baran", "♈"),
        ((5, 21), "Byk", "♉"), ((6, 21), "Bliźnięta", "♊"),
        ((7, 23), "Rak", "♋"), ((8, 23), "Lew", "♌"),
        ((9, 23), "Panna", "♍"), ((10, 23), "Waga", "♎"),
        ((11, 22), "Skorpion", "♏"), ((12, 22), "Strzelec", "♐"),
        ((12, 32), "Koziorożec", "♑"),
    )
    sun_name, sun_sym = "Koziorożec", "♑"
    for (m, d), name, sym in zodiacs:
        if (now.month, now.day) < (m, d):
            sun_name, sun_sym = name, sym
            break

    now_utc = now.astimezone(datetime.timezone.utc)
    obs = ephem.Observer()
    obs.date = now_utc.strftime("%Y/%m/%d %H:%M:%S")
    obs_prev = ephem.Observer()
    obs_prev.date = (now_utc - datetime.timedelta(hours=24)).strftime("%Y/%m/%d %H:%M:%S")

    planets_to_check = (
        ("Merkury", "☿", ephem.Mercury),
        ("Wenus", "♀", ephem.Venus),
        ("Mars", "♂", ephem.Mars),
    )
    retro_list = []
    for p_name, p_sym, p_cls in planets_to_check:
        lon_now = math.degrees(ephem.Ecliptic(p_cls(obs)).lon)
        lon_prev = math.degrees(ephem.Ecliptic(p_cls(obs_prev)).lon)
        diff = (lon_now - lon_prev + 180) % 360 - 180
        if diff < 0:
            retro_list.append((p_name, p_sym))

    moon_signs_loc = (
        "Baranie", "Byku", "Bliźniętach", "Raku", "Lwie", "Pannie",
        "Wadze", "Skorpionie", "Strzelcu", "Koziorożcu", "Wodniku", "Rybach"
    )
    moon_lon = math.degrees(ephem.Ecliptic(ephem.Moon(obs)).lon) % 360
    moon_sign = nth(moon_signs_loc, int(moon_lon // 30), "Baranie")
    moon_part = f"☽ w {moon_sign}"

    sub_lines = []
    if len(retro_list) == 1:
        p_name, p_sym = nth(retro_list, 0)
        sub_lines.append(f"{p_sym} {p_name} (R)")
    elif len(retro_list) > 1:
        syms = " ".join(f"{sym} {name}" for name, sym in retro_list)
        sub_lines.append(f"{syms} (R)")

    sub_lines.append(moon_part)
    return sun_name, sun_sym, sub_lines

def get_astronomy_info(now, cloud_cover_night=30):
    now_utc = now.astimezone(datetime.timezone.utc)
    obs = ephem.Observer()
    obs.lat = str(LAT)
    obs.lon = str(LON)
    obs.date = now_utc.strftime("%Y/%m/%d %H:%M:%S")

    moon = ephem.Moon(obs)
    illum = round(moon.phase)
    moon_dist_km = moon.earth_distance * 149597870.7

    prev_obs = ephem.Observer()
    prev_obs.date = (now_utc - datetime.timedelta(hours=12)).strftime("%Y/%m/%d %H:%M:%S")
    waxing = moon.phase > ephem.Moon(prev_obs).phase

    eclipse_entry = ECLIPSES_PL.get((now.year, now.month, now.day))
    ec_title = nth(eclipse_entry, 0, "") if eclipse_entry else ""
    is_eclipse_moon = (eclipse_entry is not None) and ("Księżyca" in ec_title)

    prev_full = ephem.previous_full_moon(obs.date).datetime()
    is_blue_moon = (illum >= 97) and (prev_full.month == now.month) and ((now_utc.replace(tzinfo=None) - prev_full).days > 20)

    if illum >= 97:
        phase_name = f"Pełnia • {illum}%"
        trad_name = FULL_MOON_NAMES.get(now.month, "")
        if is_eclipse_moon:
            extra_moon = "(Krwawy Księżyc)"
        elif is_blue_moon:
            extra_moon = "(Niebieski Księżyc)"
        elif moon_dist_km < 360000:
            extra_moon = f"(Superpełnia • {trad_name})"
        else:
            extra_moon = f"({trad_name})"
    elif illum <= 3:
        phase_name = f"Nów • {illum}%"
        extra_moon = ""
    elif 47 <= illum <= 53:
        phase_name = f"{'Pierwsza' if waxing else 'Ostatnia'} kwadra • {illum}%"
        extra_moon = ""
    elif illum < 47:
        phase_name = f"Sierp {'przybywający' if waxing else 'ubywający'} • {illum}%"
        extra_moon = "(Światło popielate)" if (4 <= illum <= 14 and cloud_cover_night < 60) else ""
    else:
        phase_name = f"Garbaty {'przybywający' if waxing else 'ubywający'} • {illum}%"
        extra_moon = ""

    events = []
    kp, prob = fetch_aurora_data()
    if kp >= 7.0 or prob >= 50:
        events.append((1, "aurora_high", f"SILNA ZORZA • Kp {kp:.1f}", f"Szansa: {prob}%", f"{prob}%"))
    elif kp >= 6.0 or prob >= 20:
        events.append((2, "aurora", f"Zorza polarna • Kp {kp:.1f}", f"Szansa: {prob}%", f"{prob}%"))

    if eclipse_entry is not None:
        ec_name, ec_time = eclipse_entry
        events.append((3, "eclipse", ec_name, f"Maksimum: {ec_time}", ec_time))

    now_naive = now.replace(tzinfo=None)
    for s in METEOR_SHOWERS:
        sm, sd = s.get("start")
        em, ed = s.get("end")
        start_dt = datetime.datetime(now.year, sm, sd, 0, 0)
        end_dt = datetime.datetime(now.year, em, ed, 23, 59)
        if start_dt <= now_naive <= end_dt:
            rem_hours = max(1, int((end_dt - now_naive).total_seconds() // 3600))
            zhr = s.get("zhr", 20)
            act_pct = min(100, int((zhr / 120) * 100))
            events.append((4, "meteor", f"Noc {s.get('name')} • do {zhr}/h", f"Aktywność: ~{rem_hours} godz.", f"{act_pct}%"))

    celestial_targets = (
        ("Księżyc w Żłóbku (M44)", "M44", "08:40:24", "19:59:00", 2.5),
        ("Księżyc w Plejadach (M45)", "M45", "03:47:00", "24:07:00", 2.5),
        ("Księżyc w Hiadach", "Hiady", "04:27:00", "15:52:00", 2.5),
        ("Księżyc blisko Aldebarana", "Aldeb.", "04:35:55", "16:30:33", 2.0),
        ("Księżyc blisko Regulusa", "Regul.", "10:08:22", "11:58:02", 2.0),
        ("Księżyc blisko Spiki", "Spika", "13:25:11", "-11:09:41", 2.0),
        ("Księżyc blisko Antaresa", "Antar.", "16:29:24", "-26:25:55", 2.0),
    )
    for title_ds, short_ds, ra_str, dec_str, max_sep in celestial_targets:
        ds_obj = ephem.FixedBody()
        ds_obj._ra = ephem.hours(ra_str)
        ds_obj._dec = ephem.degrees(dec_str)
        ds_obj.compute(obs)
        if math.degrees(ephem.separation(moon, ds_obj)) <= max_sep:
            events.append((5, "cluster", title_ds, "Widoczne przez lornetkę", short_ds))
            break

    if (now.month == 6) or (now.month == 7 and now.day <= 25):
        if cloud_cover_night < 60:
            events.append((6, "nlc", "Obłoki srebrzyste (NLC)", "Szansa: 22:30–02:30", "22:30"))

    planets = (("Wenus", ephem.Venus()), ("Jowisz", ephem.Jupiter()), ("Mars", ephem.Mars()), ("Saturn", ephem.Saturn()))
    for p_name, p_obj in planets:
        p_obj.compute(obs)
        if math.degrees(ephem.separation(moon, p_obj)) <= 4.0:
            sunset_utc = obs.next_setting(ephem.Sun()).datetime()
            hhmm = (sunset_utc + datetime.timedelta(hours=2)).strftime("%H:%M")
            events.append((7, "conjunction", f"Koniunkcja: Księżyc i {p_name}", f"Widoczna ok. {hhmm}", hhmm))
            break

    events.sort(key=lambda x: nth(x, 0, 99))
    return {
        "illum": illum,
        "waxing": waxing,
        "phase_name": phase_name,
        "extra_moon": extra_moon,
        "events": events
    }

def get_polish_mzk_day_type(dt):
    y, m, d = dt.year, dt.month, dt.day
    a = y % 19
    b = y // 100
    c = y % 100
    d_e = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d_e - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m_e = (a + 11 * h + 22 * l) // 451
    easter_month = (h + l - 7 * m_e + 114) // 31
    easter_day = ((h + l - 7 * m_e + 114) % 31) + 1
    easter_date = datetime.date(y, easter_month, easter_day)
    movable_holidays = {
        easter_date,
        easter_date + datetime.timedelta(days=1),
        easter_date + datetime.timedelta(days=49),
        easter_date + datetime.timedelta(days=60),
    }
    fixed_holidays = {
        (1, 1), (1, 6), (5, 1), (5, 3), (8, 15),
        (11, 1), (11, 11), (12, 24), (12, 25), (12, 26),
    }
    if (m, d) in fixed_holidays or dt.date() in movable_holidays or dt.weekday() == 6:
        return "swieto", "Święto"
    elif dt.weekday() == 5:
        return "sobota", "Sobota"
    return "roboczy", "Roboczy"

def scrape_grudziadz_stop(url, now_hhmm, filter_line=None, limit=3):
    if not url:
        return None
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, "html.parser")
        departures = []
        for row in soup.find_all("tr"):
            cols = tuple(c.get_text(" ", strip=True) for c in row.find_all(("td", "th")))
            if len(cols) >= 2:
                line_num = nth(cols, 0, "").strip()
                if filter_line and line_num != filter_line:
                    continue
                direction = nth(cols, 1, "Centrum").strip() if len(cols) > 2 else "Centrum"
                rest_text = " ".join(cols)
                times_found = re.findall(r"\b([0-2]\d:[0-5]\d)\b", rest_text)
                for t_str in times_found:
                    if t_str >= now_hhmm:
                        departures.append((t_str, line_num, direction))
