# 🚕 TaxiBot - Haydovchi Userbot Tizimi

Ushbu loyiha Telegram guruhlarida avtomatlashtirilgan xabarlar yuborish uchun mo'ljallangan kompleks tizimdir. U ham ma'murlar (Admin Bot), ham foydalanuvchilar (Userbot) uchun qulay interfeysga ega.

## 🚀 Loyiha Maqsadi
Haydovchilar yoki xizmat ko'rsatuvchilar o'z e'lonlarini Telegram guruhlarida avtomatik ravishda, belgilangan vaqt yoki guruhdagi faollikka qarab tarqatishini ta'minlash.

## ✨ Asosiy Imkoniyatlar
- **📱 Ko'p akkauntli tizim:** Foydalanuvchilar o'zlarining shaxsiy Telegram akkauntlarini session orqali ulay oladilar.
- **🕒 Ikki xil yuborish tartibi:**
    - **Interval Mode:** Belgilangan vaqt oralig'ida (masalan, har 30 daqiqada) avtomatik xabar yuborish.
    - **Activity (Reply) Mode:** Guruhda ma'lum miqdordagi (masalan, har 10 ta) yangi xabar yozilgandan so'ng xabar yuborish.
- **🖼 Media qo'llab-quvvatlash:** Xabarlar matn, rasm yoki video ko'rinishida bo'lishi mumkin.
- **🛡 Xavfsizlik:** Sessionlar ma'lumotlar bazasida `StringSession` ko'rinishida xavfsiz saqlanadi.
- **👨‍✈️ Admin Panel:** Foydalanuvchilarni boshqarish, obuna muddatini uzaytirish va umumiy statistikani kuzatish imkoniyati.

## 🛠 Texnologiyalar
- **Python 3.10+**
- **Aiogram 3.x** — Admin bot interfeysi uchun.
- **Telethon** — Userbot (mijoz) funksiyalari uchun.
- **SQLite3** — Ma'lumotlar bazasi va FSM holatlari uchun.
- **Systemd** — Serverda doimiy va barqaror ishlash uchun.

## 📂 Fayllar Tuzilishi
- `main.py` — Loyihani ishga tushiruvchi asosiy fayl.
- `bot.py` — Admin botning mantiqi va tugmalari.
- `userbot_manager.py` — Userbotlarni boshqarish va Telegram'ga ulanish.
- `database.py` — Ma'lumotlar bazasi bilan ishlash (SQL so'rovlar).
- `scheduler.py` — Vaqt bo'yicha xabarlarni nazorat qilish.
- `config.py` — Sozlamalar va API kalitlar.
- `taxibot.db` — Asosiy ma'lumotlar bazasi fayli.

## ⚙️ Ishlash Logikasi (Qadamba-qadam)

1.  **Bot ishga tushishi (`main.py`):** 
    Dastur yoqilganda bazadagi barcha faol (`is_active = 1`) sessionlarni aniqlaydi. Har bir foydalanuvchi uchun alohida **Userbot** ulanadi.
    
2.  **Sessionlarni tekshirish:** 
    Agar session muddati o'tgan bo'lsa, u bazada avtomatik o'chiriladi. Faol sessionlar esa "Xabar eshitish" (Activity Monitoring) rejimiga o'tadi.

3.  **Guruhlarni kuzatish:** 
    Userbot o'zi a'zo bo'lgan barcha guruhlarni ko'radi, lekin **faqat siz bot orqali ro'yxatga qo'shgan** guruhlardagi faollikni nazorat qiladi.

4.  **Xabarlarni o'qish va tahlil qilish:**
    *   Agar guruhda yangi xabar yozilsa, bot uni o'qiydi.
    *   **Activity Mode:** Guruhda yozilgan xabarlar sonini sanaydi. Siz belgilagan songa (masalan, 10 ta) yetganida, bot sizning reklamangizni yuboradi.
    *   **Interval Mode:** Xabarlar soniga qaramasdan, belgilangan vaqt (masalan, har 1 soatda) o'tishi bilan xabar yuboradi.

5.  **Xabar yuborish:** 
    Bot xabarni (matn, rasm yoki video) guruhga yuborgach, biroz vaqt dam oladi (interval kutadi) va yana sanashni boshlaydi.

6.  **Log yozish:** 
    Har bir muvaffaqiyatli xabar `taxibot.log` fayliga va bazadagi `send_log` jadvaliga yozib boriladi. Admin bu orqali umumiy nazoratni olib boradi.

## 📝 O'rnatish
1. Kerakli kutubxonalarni yuklash:
   ```bash
   pip install -r requirements.txt
   ```
2. `.env` faylini yarating va API sozlamalarini kiriting:
   ```env
   BOT_TOKEN=...
   API_ID=...
   API_HASH=...
   ADMIN_IDS=...
   ```
3. Loyihani ishga tushirish:
   ```bash
   python main.py
   ```

---
*Loyiha barqaror ishlashi uchun SQLite bazasida WAL rejimi yoqilgan. Bu miltillovchi vaqtinchalik fayllar normal holat hisoblanadi.*
