"""Örnek soru havuzu. ÖNEMLİ: yayına almadan önce içerik doğruluğu gözden geçirilmelidir.

Çoktan seçmeli: (kategori, soru, [4 şık], doğru_şık_indeksi)
Sayısal tahmin: (soru, doğru_değer, birim, tolerans_oranı) -> kategori `closest_guess`
"""

MULTIPLE_CHOICE = [
    # --- Genel Kültür ---
    ("general_knowledge", "Türkiye'nin başkenti neresidir?", ["İstanbul", "Ankara", "İzmir", "Bursa"], 1),
    ("general_knowledge", "Dünyanın en büyük okyanusu hangisidir?", ["Atlas", "Hint", "Pasifik", "Arktik"], 2),
    ("general_knowledge", "'Kızıl Gezegen' olarak bilinen gezegen hangisidir?", ["Venüs", "Mars", "Jüpiter", "Merkür"], 1),
    ("general_knowledge", "İstanbul Boğazı hangi iki denizi birbirine bağlar?", ["Karadeniz - Marmara", "Marmara - Ege", "Ege - Akdeniz", "Karadeniz - Akdeniz"], 0),
    ("general_knowledge", "Aşağıdakilerden hangisi bir kıta değildir?", ["Avustralya", "Antarktika", "Grönland", "Afrika"], 2),
    ("general_knowledge", "Mona Lisa tablosunun ressamı kimdir?", ["Michelangelo", "Leonardo da Vinci", "Raffaello", "Van Gogh"], 1),
    ("general_knowledge", "Türkiye'nin en yüksek dağı hangisidir?", ["Erciyes", "Uludağ", "Kaçkar", "Ağrı Dağı"], 3),
    ("general_knowledge", "Japonya'nın başkenti neresidir?", ["Osaka", "Kyoto", "Tokyo", "Nagoya"], 2),
    ("general_knowledge", "Aşağıdaki hayvanlardan hangisi memeli değildir?", ["Yarasa", "Yunus", "Penguen", "Fok"], 2),
    ("general_knowledge", "İnsan vücudundaki en büyük organ hangisidir?", ["Karaciğer", "Deri", "Akciğer", "Beyin"], 1),
    ("general_knowledge", "Futbolda bir takım sahaya kaç oyuncuyla çıkar?", ["9", "10", "11", "12"], 2),
    ("general_knowledge", "Dünyada en çok kişinin ana dili olarak konuştuğu dil hangisidir?", ["İngilizce", "İspanyolca", "Hintçe", "Çince (Mandarin)"], 3),
    # --- Kimya ---
    ("chemistry", "Suyun kimyasal formülü nedir?", ["CO2", "H2O", "O2", "NaCl"], 1),
    ("chemistry", "Altının element simgesi nedir?", ["Ag", "Fe", "Au", "Cu"], 2),
    ("chemistry", "Periyodik tabloda atom numarası 1 olan element hangisidir?", ["Helyum", "Hidrojen", "Lityum", "Oksijen"], 1),
    ("chemistry", "Sofra tuzunun kimyasal adı nedir?", ["Sodyum klorür", "Potasyum klorür", "Kalsiyum karbonat", "Sodyum hidroksit"], 0),
    ("chemistry", "pH değeri 7 olan bir çözelti nasıl adlandırılır?", ["Asidik", "Bazik", "Nötr", "Tuzlu"], 2),
    ("chemistry", "Havada en fazla bulunan gaz hangisidir?", ["Oksijen", "Karbondioksit", "Argon", "Azot"], 3),
    ("chemistry", "Demirin element simgesi nedir?", ["Fe", "D", "Dm", "Ir"], 0),
    ("chemistry", "Aşağıdakilerden hangisi bir soy gazdır?", ["Klor", "Neon", "Azot", "Flor"], 1),
    ("chemistry", "Karbondioksitin kimyasal formülü nedir?", ["CO", "C2O", "CO2", "CH4"], 2),
    ("chemistry", "Elmas hangi elementin bir türüdür?", ["Silisyum", "Karbon", "Kalsiyum", "Kükürt"], 1),
    ("chemistry", "Oksijenin atom numarası kaçtır?", ["6", "7", "8", "16"], 2),
    ("chemistry", "Deniz seviyesinde saf su kaç °C'de kaynar?", ["90", "100", "110", "120"], 1),
    # --- Tarih ---
    ("history", "Türkiye Cumhuriyeti hangi yıl ilan edilmiştir?", ["1920", "1921", "1923", "1938"], 2),
    ("history", "İstanbul hangi yıl fethedilmiştir?", ["1389", "1453", "1517", "1071"], 1),
    ("history", "Malazgirt Savaşı hangi yıl yapılmıştır?", ["1071", "1176", "1243", "1299"], 0),
    ("history", "Çanakkale Deniz Zaferi hangi yıl kazanılmıştır?", ["1912", "1914", "1915", "1918"], 2),
    ("history", "Osmanlı Devleti'nin kurucusu kimdir?", ["Orhan Bey", "Osman Bey", "Ertuğrul Gazi", "I. Murad"], 1),
    ("history", "Lozan Barış Antlaşması hangi yıl imzalanmıştır?", ["1920", "1922", "1923", "1924"], 2),
    ("history", "Fransız İhtilali hangi yıl başlamıştır?", ["1689", "1789", "1815", "1848"], 1),
    ("history", "Keops Piramidi hangi ülkededir?", ["Irak", "Sudan", "Mısır", "Meksika"], 2),
    ("history", "Soyadı Kanunu hangi yıl kabul edilmiştir?", ["1928", "1930", "1934", "1938"], 2),
    ("history", "Birinci Dünya Savaşı hangi yıl başlamıştır?", ["1908", "1912", "1914", "1918"], 2),
    ("history", "Ayasofya'yı inşa ettiren Bizans imparatoru kimdir?", ["I. Justinianus", "Konstantin", "Herakleios", "Basileios"], 0),
    ("history", "Bizans döneminde İstanbul'un en bilinen adı neydi?", ["Konstantinopolis", "Bizantion", "Roma", "Atina"], 0),
    # --- Popüler Kültür ---
    ("pop_culture", "Harry Potter serisinin yazarı kimdir?", ["J.R.R. Tolkien", "J.K. Rowling", "Suzanne Collins", "Stephen King"], 1),
    ("pop_culture", "Titanic filminde Jack karakterini hangi oyuncu canlandırmıştır?", ["Brad Pitt", "Tom Cruise", "Leonardo DiCaprio", "Johnny Depp"], 2),
    ("pop_culture", "Squid Game dizisi hangi ülkede çekilmiştir?", ["Japonya", "Güney Kore", "Çin", "Tayland"], 1),
    ("pop_culture", "Lionel Messi hangi ülkenin milli takımında oynar?", ["Brezilya", "İspanya", "Arjantin", "Portekiz"], 2),
    ("pop_culture", "Mario'nun kardeşinin adı nedir?", ["Wario", "Luigi", "Yoshi", "Toad"], 1),
    ("pop_culture", "'G.O.R.A.' filminde başrolü kim oynamıştır?", ["Yılmaz Erdoğan", "Cem Yılmaz", "Şahan Gökbakar", "Ata Demirer"], 1),
    ("pop_culture", "TikTok hangi ülkedeki bir şirkete aittir?", ["ABD", "Çin", "Japonya", "Hindistan"], 1),
    ("pop_culture", "Marvel'ın Iron Man karakterinin gerçek adı nedir?", ["Steve Rogers", "Bruce Banner", "Tony Stark", "Peter Parker"], 2),
    ("pop_culture", "Minecraft'ta patlayan yeşil yaratığın adı nedir?", ["Zombi", "Creeper", "Enderman", "Iskelet"], 1),
    ("pop_culture", "Among Us oyununda hain karakterlere ne ad verilir?", ["Mühendis", "Sahtekâr (Impostor)", "Dedektif", "Casus"], 1),
    ("pop_culture", "Pikachu hangi serinin maskotudur?", ["Digimon", "Pokémon", "Yu-Gi-Oh!", "Naruto"], 1),
    ("pop_culture", "Spotify hangi türde bir hizmettir?", ["Müzik akışı", "Video kiralama", "Yemek siparişi", "Harita"], 0),
]

# (soru, değer, birim, tolerans oranı)
NUMERIC_GUESS = [
    ("Eyfel Kulesi'nin yüksekliği (anten dahil) yaklaşık kaç metredir?", 330, "metre", 0.20),
    ("Everest Dağı'nın yüksekliği kaç metredir?", 8849, "metre", 0.20),
    ("15 Temmuz Şehitler (Boğaziçi) Köprüsü'nün toplam uzunluğu kaç metredir?", 1560, "metre", 0.20),
    ("Ay'ın Dünya'ya ortalama uzaklığı kaç kilometredir?", 384400, "km", 0.20),
    ("Türkiye'de kaç il vardır?", 81, "il", 0.20),
    ("Keops Piramidi'nin orijinal yüksekliği yaklaşık kaç metredir?", 147, "metre", 0.20),
    ("Işığın boşluktaki hızı saniyede yaklaşık kaç kilometredir?", 299792, "km/sn", 0.20),
    ("Nil Nehri'nin uzunluğu yaklaşık kaç kilometredir?", 6650, "km", 0.20),
    ("Galata Kulesi'nin yüksekliği yaklaşık kaç metredir?", 67, "metre", 0.20),
    ("Yetişkin bir insanın vücudunda kaç kemik vardır?", 206, "kemik", 0.20),
    ("Dünyanın yaşı yaklaşık kaç milyar yıldır?", 4.5, "milyar yıl", 0.20),
    ("Ağrı Dağı'nın yüksekliği kaç metredir?", 5137, "metre", 0.20),
]
