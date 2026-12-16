# Clubs by region and landskap (stats.swehockey.se/District/<slug>)

The federation's Clubs menu groups its 22 districts (landskap) into four regions. `/District/<slug>` lists every club currently entered in league games:
one `<figure>` per club, an `<img src="https://blob.api.swehockey.net/blob/<uuid>.png">` logo followed by a `<figcaption>` with the club's name
(the link beside it goes to the club's schedule, `/District/<slug>/<Club>/ScheduleAndResults/...`). The names are short (`Piteå`, `Visby Roma`, `Troja/Ljungby`),
not the full names of the league tables (`Piteå HC`), so a name matches a table's name by being contained in it (`counts.TeamMatcher`).
The app uses these pages for logos: `Swehockey.clubs()` reads all 22 (`models.REGIONS` holds region → landskap → slug), `Importer.import_club_logos`
sets `team.logo_url` for Swehockey-only clubs that have none, and `fetch_logos` downloads them (PNG: the bar colour is read from the pixels; no logo: a colour from the club's id).

## Region Syd

### Blekinge (`/District/Blekinge`, 9 clubs)

Carlshamns Crusaders HC; Jämshög Saints Hockeyclub; Karlskrona HK; KRIF; Mörrum; Olofströms IK; Ronneby IK; Sölvesborgs IK; Örlogsstaden HK Admirals

### Bohuslän-Dals (`/District/BohuslanDals`, 7 clubs)

Lions HC Strömstad; Lysekils HK Viking; Munkedals BK; Rönnängs IK; Stenungsund HF; Uddevalla HC; Åmåls SK

### Göteborg (`/District/Goteborg`, 26 clubs)

Bokasport Sportklubb; Bäcken HC; Chalmers Blue Mcrangers; Falkenbergs HK; Flyers HC; Frölunda HC; Göteborg HC; Göteborgs IK; Hanhals; Herrings HC; Hisingens IK; Hovås HC; Härryda HC; IF Mölndal Hockey; IK Raid; Järnbrotts HK; Kungsbacka HC; Kungälvs IK; Kållered SK; Lerums BK; Partille HK; Rambergets HC; Skärgårdens SK; Slottsskogen HC; Varberg; Åby HC

### Skåne (`/District/Skane`, 18 clubs)

BK Flagg; Frosta Hockey; Glimma HK; Hammers; Helsingborg HC Ungdom; IF Lejonet; IF Malmö Redhawks; Jonstorps IF IshF; Kristianstad; Limhamn HK; Lund Giants HC; Osby IK; Rögle BK; Starducks Idrottsförening; Trelleborgs IF; Tyringe; Wästra Allmänna FF; Åstorps IK

### Småland (`/District/Smaland`, 26 clubs)

Alvesta SK; Boro/Vetlanda HC; Dalen; Diö GoIF HK; Eksjö HC; Gislaveds SK; HA74; Hageskruvs Flyers HF; HV 71; IK Oskarshamn; Kalmar; Lakers Lakejers IF; Lenhovda IF; Nybro Vikings; Nässjö HC; Rydaholms SK; Skillingaryds IS; Tingsryds AIF; Tranås; Troja/Ljungby; Vimmerby; Virserums SGF; Värnamo GIK; Västerviks IK; Växjö Lakers HC; Åseda IF

### Västergötland (`/District/Vastergotland`, 19 clubs)

Borås; Fotskäls HC; Fritsla HK; Grästorp; HC Lidköping Red Roosters; IFK Falköping IK; LN 70 HC; Mariestad; Nittorps IK; Skara IK; Skövde Hockey Club; Sörhaga/Alingsås HK; Tibro IK; Tidaholms HF; Trollhättans HC; Töreboda HF; Ulricehamns IF; Vänersborgs HC; Vårgårda HC

### Östergötland (`/District/Ostergotland`, 10 clubs)

HC Vita Hästen; HC Wettern; HKL Make Believes; IK Guts Finspång; LHC UNGDOM; Linköping HC; Linköping Mighty Ravens HC; Mjölby HC; Motala AIF HK; Valdemarsviks IF

## Region Väst

### Dalarna (`/District/Dalarna`, 21 clubs)

Avesta BK; Björbo IF; BK Ockra Hockey; Borlänge; Falu IF; Hedemora SK; Häradsbygdens Sportsällskap; IFK Ore; Kvarnsvedens GoIF IK; Leksands IF; Ludvika Hockey Förening; Malung; Mora IK; Orsa IK; Sellnäs Idrottsförening; Skedvi/Säter IF; Skogsbo SK; Smedjebackens HC; Säters IF; Vansbro AIK IK; Älvdalens HK

### Gästrikland (`/District/Gastrikland`, 12 clubs)

Brynäs IF; Gävle GIK; Hedesunda IF; Hille/Åbyggeby IK; Hofors HC; IK Huge; IK Sätra; Ockelbo HC; Sandvikens IK; Skutskärs SK; Strömsbro; Valbo

### Hälsingland (`/District/Halsingland`, 7 clubs)

Alfta GIF Hockey; Bollnäs IS; Gällsta IK; Hudiksvall; Järvsö IK; Lindefallets SK; Söderhamns IK

### Värmland (`/District/Varmland`, 18 clubs)

Arvika HC; Bofors IK Karlskoga; Bofors IK Ungdom HK; Charlottenbergs HC; Filipstads IF:s Ishockeyklubb; Forshaga; Färjestad BK; Grums; Hammarö HC; IFK Munkfors; Karlskoga Ishockeyklubb; Kils AIK IK; Kristinehamns HT; Nor IK Karlstad Hockey; Solstad Hockey Club; Sunne IK; Säffle HC; Viking HC

### Västmanland (`/District/Vastmanland`, 11 clubs)

Arboga; Fagersta AIK; Hallstahammars HK; Kungsörs IK; Köping IF; Sala HK; Surahammar; Västerås; Västerås IK Ungdom; Västerås Pickels HC; Västerås SK Hockeyklubb

### Örebro (`/District/Orebro`, 10 clubs)

Fellingsbro/Frövi IK; Guldsmedshytte SK; HC Örnen; Hällefors IK; IFK Hallsberg Hockey; Kumla; Lindlöven; Nora HC; Örebro HK; Örebro Hockey UF

## Region Öst

### Gotland (`/District/Gotland`, 4 clubs)

IK Graip; Sudrets HC; Visby Roma; Visby-Roma HK Ungdom

### Stockholm (`/District/Stockholm`, 52 clubs)

AC Camelen; AIK; Arken HC; Boo HC; Brinkens IF; Bäverdalens Ishockeyklubb; Djurgårdens IF; Flemingsbergs IK; FOC Farsta IF; Grantorp AIK; Hammarby; Haninge; Hanviken; Hovet HC; Huddinge; Hässelby Kälvesta HC; IFK Salem; IFK Täby HC; IFK Österåker Hockey; IK Göta; IK Waxholm; Järfälla HC; Kallhälls IF; Kista HC; KTH:s Ishockeyförening; Lidingö Islanders HC; Lidingö Vikings HC; MB Hockey; Mälarö Hockeyförening; Nacka; Norrort HC; Norsborgs IF; Nynäshamns IF HC; Saltsjöbadens IF; SDE HF; Segeltorp; SKÅ IK & Bygdegård; Sollentuna; Solna SK; Spånga IS IK; Sundbybergs HS; Sundbybergs IK; Trångsund; Tullinge TP HC; Tumba; Täby Titans IF; Vallentuna; Viggbyholms IK; Värmdö HC; Väsby; Älta IF; Örby IS

### Södermanland (`/District/Sodermanland`, 11 clubs)

Flens HC Flames; Gnesta IK; IFK Mariefred; Järna SK; Katrineholms HF 95; Kringelstan Veteran HK; Linden; Nyköping; Nyköpings AIK; Södertälje SK; Åker/Strängnäs

### Uppland (`/District/Uppland`, 17 clubs)

Almtuna IS; Bålsta HC; Enköping; Gimo IF HC; Hallsta IK; Knivsta Idrottsklubb; Knivsta IS; Norrtälje IK; Rimbo IF; SHK Hockey Club; SK Iron Hockey; Tierps HK; Ullfors Hockeyklubb; Uppsala Young Hockey Club; Wings; Östervåla IF; Östhammars SK

## Region Norr

### Jämtl. Härjedalen (`/District/JamtlHarjedalen`, 9 clubs)

Brunflo; Bräcke IK; Frösö IK; IFK Strömsund; Järpens IF; Näldens IF; Svegs IK; Svenstaviks HK; Östersund

### Medelpad (`/District/Medelpad`, 5 clubs)

Kovlands IshF; Njurunda SK; Sundsvall; Timrå IK; Ånge IK

### Norrbotten (`/District/Norrbotten`, 25 clubs)

Asplöven Haparanda Hockey Förening; Boden; Bodens Ishockeyklubb; Brooklyn Tigers HF; Brooklyn Tigers UHF; HaparandaTornio UHC; Hertsörinken IF; IF Kalix Hockey; IFK Arvidsjaur; Jokkmokks HF; Kalix; Kiruna AIF; Kiruna IF; Kiruna IF Ungdom; Luleå HF; Malmbergets AIF; Munksund-Skuthamns SK; Pajala HC; Piteå; Rosvik IK; StiL Hockeyförening; Sunderby SK; Älvsby IF HK; Överkalix IF; Övertorneå HF

### Västerbotten (`/District/Vasterbotten`, 22 clubs)

Bolidens FFI; Bureå IF; Burträsk HC; Clemensnäs HC; IF Björklöven; Lejon; Lycksele SK; Lögdeå Nordmaling Hockey; Malå IF; Norsjö HC; Skellefteå AIK; Storumans IK; Teg; Tegs SK Hockey Ungdom; Trixa Hockey; Umeå Dragons HC; Umeå Hockey Klubb; Vilhelmina IK; Vindelns HF; Vitbergets Hockey Club; Vännäs; Åsele IK

### Ångermanland (`/District/Angermanland`, 16 clubs)

AIK-Hockey Härnösand; Anundsjö IF; Hotings IF; Husum HK; Härnö Ishockeyklubb; Höga Kusten HF; Järveds IF; KB65 HK; Kramfors-Alliansen; MoDo Hockey; Ramsele IK; Sollefteå; Svedjeholmens IF; Team Härnösand HC; Örnsköldsvik; ÖSK HK

## Logo colours reference (`logo-colours.csv`)

`logo-colours.csv` holds the bar colour ``importer.brand_colour_image`` reads from each logo of the three sources, 64px thumbnail,
for HockeyAllsvenskan (its club map on hockeyallsvenskan.se/pages/stats: 600px WebP), Hockeyettan (`/tabeller/` logos: 120-1500px PNG) and
the Swehockey district pages (355 clubs). Empty colour = no strong colour in the logo (the importer then uses the club's fallback colour).
Map these into `team.colour` by hand (`UPDATE team SET colour=…`) or let the importer's `logo_colour` pick them up when the logo is stored.

## Older logos from the Wayback Machine

`ha-archive-logos.csv` (HockeyAllsvenskan, one row per club and capture year, 2006-2024, 2014-2015 from CloudFront at 18px) and
`hockeyettan-archive-logos.csv` (Hockeyettan, captures from 2016-2019) list every archived logo with its pixel size and Wayback URL.
Gaps are real: no club-logo captures for HockeyAllsvenskan 2010 and 2012-2013, nor Hockeyettan 2011-2015; the live pages show current logos only.
